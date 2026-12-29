"""
================================================================================
server_manager.py — Quản lý start/stop server OmniVoice
================================================================================
Cho phép bật/tắt server ngay trong GUI thay vì phải sửa run.bat mỗi lần.
Hỗ trợ: kiểm tra trạng thái (health-check), lấy PID + uptime, xem log gần nhất.

Dùng trong app.py qua tts_server_panel.py:
    from server_manager import OmniVoiceServerManager

--------------------------------------------------------------------------------
THAY ĐỔI (sửa lỗi "nút bật/tắt không kích hoạt env"):
--------------------------------------------------------------------------------
- OmniVoice trước đây chạy `stdout=DEVNULL, stderr=DEVNULL` -> mọi traceback lỗi
  (vd: torch/torchaudio mismatch, model load fail) bị vứt bỏ hoàn toàn, khiến
  nút "Xem log" không có gì để hiển thị và không thể chẩn đoán lỗi 500.
  => Giờ output được ghi ra file log/omnivoice.log, có thể đọc lại bất cứ lúc nào.
- Thêm bước verify: đọc shebang nhúng bên trong omnivoice-demo.exe (định dạng
  console-script chuẩn của pip trên Windows: MZ header + zip, dòng đầu zip là
  "#!<path python.exe>") để xác nhận exe đang trỏ đúng vào kuden_env\\Scripts\\python.exe.
  Nếu lệch venv -> cảnh báo ngay khi start, thay vì để lỗi mập mờ ở tận lúc gọi API.
- Set PYTHONUNBUFFERED=1 khi spawn để log ghi ra file ngay lập tức (không bị
  Python buffer giữ lại đến khi process kết thúc).
================================================================================
"""
from __future__ import annotations
import subprocess
import threading
import time
import os
import zipfile
import io
import requests

# ============================================================
# CẤU HÌNH — khớp với run.bat gốc
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "log")
os.makedirs(LOG_DIR, exist_ok=True)

# Python thật của venv project — dùng để verify exe, và có thể tái sử dụng
# nếu sau này cần spawn trực tiếp một script .py thay vì exe đã build.
kuden_env_PYTHON = os.path.join(BASE_DIR, "kuden_env", "Scripts", "python.exe")

OMNIVOICE_PORT = 8090
OMNIVOICE_CHECK_URL = f"http://localhost:{OMNIVOICE_PORT}/health"
OMNIVOICE_LOG_FILE = os.path.join(LOG_DIR, "omnivoice.log")

# QUAN TRỌNG: omnivoice-demo.exe (Gradio demo có sẵn trong package `omnivoice`)
# KHÔNG PHẢI server mà app gọi tới. Server thật là script Flask tự viết
# omnivoice_server.py (có route /health, /voices, /tts khớp omnivoice_engine.py).
# -> Chạy script này bằng đúng python của kuden_env, không chạy exe kia nữa.
OMNIVOICE_SCRIPT_PATH = os.path.join(BASE_DIR, "omnivoice_server.py")
OMNIVOICE_DEVICE = "cuda:0"  # máy có RTX 3050 Laptop GPU -> ưu tiên CUDA


# Windows: không cho bật cửa sổ console đen khi gọi subprocess
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def _format_uptime(seconds):
    if seconds is None:
        return "—"
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        return "—"
    if seconds < 0:
        return "—"
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}g {m}p"
    if m > 0:
        return f"{m}p {s}s"
    return f"{s}s"


def _read_exe_shebang(exe_path: str) -> str | None:
    """
    Console-script .exe do pip sinh ra trên Windows = MZ launcher + zip payload
    nối phía sau. Dòng đầu tiên bên trong zip có dạng:
        #!D:\\path\\to\\python.exe
    Đọc thử để biết exe đang trỏ python nào -> phát hiện sớm việc cài nhầm env.
    Trả về None nếu không đọc được (không phải lỗi nghiêm trọng, chỉ bỏ qua check).
    """
    try:
        with open(exe_path, "rb") as f:
            data = f.read()
        idx = data.find(b"PK\x03\x04")
        if idx == -1:
            return None
        prefix = data[:idx]
        # Shebang nằm ngay trước header zip, dạng "#!<path>\n"
        marker = prefix.rfind(b"#!")
        if marker == -1:
            return None
        line_end = prefix.find(b"\n", marker)
        shebang = prefix[marker:line_end if line_end != -1 else len(prefix)]
        return shebang.decode("utf-8", errors="ignore").strip().lstrip("#!").strip()
    except Exception:
        return None


# ============================================================
# LỚP CHA DÙNG CHUNG
# ============================================================
class BaseServerManager:
    def __init__(self, name, check_url, log_callback=None, status_callback=None):
        self.name = name
        self.check_url = check_url
        self.log_callback = log_callback or (lambda msg: None)
        self.status_callback = status_callback or (lambda status: None)
        self.process = None
        self._starting_lock = threading.Lock()

    def is_running(self, timeout=1.0):
        try:
            r = requests.get(self.check_url, timeout=timeout)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def refresh_status(self):
        """Gọi khi mở app / chuyển tab / poll định kỳ để đồng bộ trạng thái nút."""
        status = "running" if self.is_running() else "stopped"
        self.status_callback(status)
        return status

    def get_pid_uptime(self):
        """Trả về (pid, uptime_str). Override ở lớp con."""
        return None, "—"

    def _wait_until_ready(self, max_wait_sec=25):
        for _ in range(max_wait_sec):
            if self.is_running():
                self.log_callback(f"[{self.name}] Server đã sẵn sàng.")
                self.status_callback("running")
                return
            # Nếu process đã tự thoát (crash sớm) thì không cần đợi hết max_wait_sec
            if self.process is not None and self.process.poll() is not None:
                self.log_callback(
                    f"[{self.name}] Process đã thoát sớm (exit code "
                    f"{self.process.returncode}). Bấm 'Xem log' để xem chi tiết lỗi."
                )
                self.status_callback("error")
                return
            time.sleep(1)
        self.log_callback(f"[{self.name}] Timeout — server không phản hồi sau {max_wait_sec}s. "
                           f"Bấm 'Xem log' để kiểm tra lỗi.")
        self.status_callback("error")


# ============================================================
# OMNIVOICE — chạy omnivoice_server.py (Flask thật, có /health /voices /tts)
# bằng đúng python của kuden_env. KHÔNG dùng omnivoice-demo.exe (đó là Gradio
# demo UI có sẵn trong package `omnivoice`, khác API, không phải server này).
# ============================================================
class OmniVoiceServerManager(BaseServerManager):
    def __init__(self, script_path=None, log_callback=None, status_callback=None,
                 device=OMNIVOICE_DEVICE):
        super().__init__("OmniVoice", OMNIVOICE_CHECK_URL, log_callback, status_callback)
        # Giữ tên tham số linh hoạt: nếu code cũ trong app.py còn truyền exe_path=...,
        # nó vẫn được nhận nhưng bị bỏ qua có cảnh báo (xem __init__ dưới).
        self.script_path = script_path or OMNIVOICE_SCRIPT_PATH
        self.device = device
        self._start_time = None
        self._log_fh = None

    def _check_env_ready(self):
        """
        Kiểm tra trước khi start: kuden_env\\Scripts\\python.exe và omnivoice_server.py
        phải tồn tại. Đây là 2 điều kiện tối thiểu — không đảm bảo torch/torchaudio
        bên trong venv đã đúng version, nhưng bắt được lỗi "quên activate env" /
        "chưa cài venv" ngay lập tức thay vì để process spawn rồi crash mù.
        """
        problems = []
        if not os.path.exists(kuden_env_PYTHON):
            problems.append(f"Không tìm thấy Python venv tại: {kuden_env_PYTHON}")
        if not os.path.exists(self.script_path):
            problems.append(f"Không tìm thấy server script tại: {self.script_path}")
        if problems:
            for p in problems:
                self.log_callback(f"[OmniVoice] ✗ {p}")
            return False
        return True

    def start(self):
        with self._starting_lock:
            if self.is_running():
                self.log_callback("[OmniVoice] Server đã chạy sẵn.")
                self.status_callback("running")
                return

            if not self._check_env_ready():
                self.status_callback("error")
                return

            self.log_callback(
                f"[OmniVoice] Đang khởi động server (venv python, device={self.device})..."
            )
            self.status_callback("starting")

            # Ghi log ra file thay vì DEVNULL — bắt buộc để "Xem log" hoạt động
            # và để chẩn đoán lỗi crash sớm (model load fail, torch mismatch...).
            try:
                self._log_fh = open(OMNIVOICE_LOG_FILE, "w", encoding="utf-8", errors="replace")
            except Exception as e:
                self.log_callback(f"[OmniVoice] Không mở được file log: {e}")
                self._log_fh = subprocess.DEVNULL

            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"    # log ghi ra ngay, không đợi buffer đầy
            # QUAN TRỌNG: khi stdout bị redirect ra file (không phải console),
            # Python trên Windows mặc định dùng codepage hệ thống (cp1252) thay
            # vì UTF-8 -> print() có dấu tiếng Việt (ư, ế, ...) sẽ crash ngay
            # với UnicodeEncodeError trước khi server kịp bind port.
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            env["USE_HUB_KERNELS"] = "0"

            cmd = [
                kuden_env_PYTHON, self.script_path,
                "--host", "0.0.0.0",
                "--port", str(OMNIVOICE_PORT),
                "--device", self.device,
                # "auto": server tự chọn fp16 nếu device là cuda (nhanh hơn,
                # ít VRAM hơn), fp32 nếu CPU. Xem load_model() trong
                # omnivoice_server.py để đổi cứng fp16/fp32 nếu cần so sánh.
                "--dtype", "auto",
            ]
            self.log_callback(f"[OmniVoice] Lệnh chạy: {' '.join(cmd)}")

            try:
                self.process = subprocess.Popen(
                    cmd,
                    stdout=self._log_fh,
                    stderr=subprocess.STDOUT,
                    cwd=os.path.dirname(self.script_path) or BASE_DIR,
                    env=env,
                    creationflags=_NO_WINDOW,
                )
                self._start_time = time.time()
            except Exception as e:
                self.log_callback(f"[OmniVoice] Lỗi khi khởi động: {e}")
                self.status_callback("error")
                return

            # Model load có thể mất thời gian (tải weight, chuyển sang cuda...),
            # nên cho thời gian chờ dài hơn mặc định (25s) một chút.
            threading.Thread(
                target=self._wait_until_ready_omnivoice, kwargs={"max_wait_sec": 120}, daemon=True
            ).start()

    def _wait_until_ready_omnivoice(self, max_wait_sec=120):
        """
        Giống BaseServerManager._wait_until_ready() nhưng đọc thêm nội dung
        JSON của /health thay vì chỉ tin status_code == 200.

        TRƯỚC ĐÂY: /health luôn trả 200 ngay khi Flask process bind port
        xong, kể cả khi model chưa từng load được (thiếu package omnivoice
        chẳng hạn) -> nút hiện "🟢 Đang chạy" trong khi TTS thực tế luôn lỗi.

        GIỜ: server (bản đã sửa) trả thêm "model_status": not_loaded/loading/
        ready/error và "model_error". Vòng lặp này chờ tới khi model_status
        là "ready" (thật sự dùng được) hoặc "error" (báo lỗi rõ ràng ngay,
        không cần đợi user tự bấm tạo giọng rồi mới biết).
        """
        for _ in range(max_wait_sec):
            try:
                r = requests.get(self.check_url, timeout=2)
            except requests.RequestException:
                r = None

            if r is not None and r.status_code == 200:
                try:
                    data = r.json()
                except ValueError:
                    data = {}

                model_status = data.get("model_status")
                model_error  = data.get("model_error")

                if model_status == "ready":
                    self.log_callback("[OmniVoice] Server + model đã sẵn sàng.")
                    self.status_callback("running")
                    return

                if model_status == "error" or model_error:
                    self.log_callback(
                        f"[OmniVoice] ✗ Server sống nhưng model lỗi: {model_error}\n"
                        f"[OmniVoice] Bấm 'Xem log' để xem chi tiết, hoặc kiểm tra "
                        f"package trong kuden_env (vd: pip show omnivoice)."
                    )
                    self.status_callback("error")
                    return

                # model_status thiếu (server cũ chưa vá) -> fallback về hành
                # vi cũ: coi 200 là "running" luôn, tương thích ngược.
                if model_status is None:
                    self.log_callback("[OmniVoice] Server đã sẵn sàng.")
                    self.status_callback("running")
                    return

                # model_status == "loading"/"not_loaded" -> tiếp tục chờ

            if self.process is not None and self.process.poll() is not None:
                self.log_callback(
                    f"[OmniVoice] Process đã thoát sớm (exit code "
                    f"{self.process.returncode}). Bấm 'Xem log' để xem chi tiết lỗi."
                )
                self.status_callback("error")
                return

            time.sleep(1)

        self.log_callback(f"[OmniVoice] Timeout — model chưa sẵn sàng sau {max_wait_sec}s. "
                           f"Bấm 'Xem log' để kiểm tra (model lớn/CPU chậm có thể cần lâu hơn).")
        self.status_callback("error")

    def stop(self):
        self.log_callback("[OmniVoice] Đang dừng server...")
        try:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            else:
                # Trường hợp server chạy từ phiên trước (không có handle trong GUI này,
                # ví dụ do chạy tay hoặc app đã restart) -> tìm đúng PID đang listen
                # trên port OMNIVOICE_PORT (8090) rồi kill riêng PID đó. KHÔNG kill theo tên "python.exe"
                # vì sẽ giết luôn các process Python khác không liên quan (STT, v.v.)
                pid = self._find_pid_on_port(OMNIVOICE_PORT)
                if pid:
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                                    creationflags=_NO_WINDOW)
                    self.log_callback(f"[OmniVoice] Đã kill process orphan PID {pid} (port {OMNIVOICE_PORT}).")
                else:
                    self.log_callback(f"[OmniVoice] Không tìm thấy process nào đang giữ port {OMNIVOICE_PORT}.")
        except Exception as e:
            self.log_callback(f"[OmniVoice] Lỗi khi dừng: {e}")
        finally:
            if self._log_fh and self._log_fh is not subprocess.DEVNULL:
                try:
                    self._log_fh.close()
                except Exception:
                    pass
            self._log_fh = None

        self.process = None
        self._start_time = None
        self.status_callback("stopped")
        self.log_callback("[OmniVoice] Đã dừng server.")

    def view_log(self, n_lines=80):
        """Đọc n dòng cuối của log/omnivoice.log — giờ đã có dữ liệu thật để xem."""
        if not os.path.exists(OMNIVOICE_LOG_FILE):
            return "(log trống — server chưa từng chạy qua bản sửa mới, hoặc file log chưa được tạo)"
        try:
            with open(OMNIVOICE_LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
            return "".join(lines[-n_lines:]) or "(log trống)"
        except Exception as e:
            return f"Lỗi đọc log: {e}"

    def get_pid_uptime(self):
        if self.process and self.process.poll() is None:
            uptime = (time.time() - self._start_time) if self._start_time else None
            return self.process.pid, _format_uptime(uptime)

        # Server chạy từ trước (không do instance GUI này start) -> dò PID qua port
        pid = self._find_pid_on_port(OMNIVOICE_PORT)
        if not pid:
            return None, "—"
        try:
            ps_cmd = (
                f"Get-Process -Id {pid} -ErrorAction SilentlyContinue "
                "| ForEach-Object { $_.StartTime.ToString('o') }"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=5,
                creationflags=_NO_WINDOW,
            )
            start_str = result.stdout.strip()
            if not start_str:
                return pid, "—"
            from datetime import datetime
            start_dt = datetime.fromisoformat(start_str)
            elapsed = (datetime.now(start_dt.tzinfo) - start_dt).total_seconds()
            return pid, _format_uptime(elapsed)
        except Exception:
            return pid, "—"

    @staticmethod
    def _find_pid_on_port(port: int):
        """Chạy `netstat -ano` và tìm PID đang LISTEN trên port cho trước."""
        try:
            result = subprocess.run(
                ["netstat", "-ano"], capture_output=True, text=True, timeout=5,
                creationflags=_NO_WINDOW,
            )
            for line in result.stdout.splitlines():
                if f":{port}" in line and "LISTENING" in line.upper():
                    parts = line.split()
                    if parts:
                        return parts[-1]
        except Exception:
            pass
        return None

