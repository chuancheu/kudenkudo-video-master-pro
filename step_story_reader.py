"""
step_story_reader.py
Module "Đọc Story" — chuyển văn bản dài (truyện, kịch bản, bài viết) thành
audio bằng TTS, tái sử dụng toàn bộ hạ tầng multi-engine đã có ở
step3_voiceover.py (Edge, Azure, ElevenLabs, VietTTS, OmniVoice, Piper, ...).

Cách hoạt động:
  văn bản → (tuỳ chọn) chia chương → chunk thành các đoạn ngắn
  → ghi ra 1 file SRT tạm (timestamp giả, chỉ dùng làm input)
  → gọi lại run_voiceover() có sẵn → audio .mp3/.wav

Không đụng tới step3_voiceover.py — chỉ gọi qua API run_voiceover() sẵn có,
nên mọi engine mới thêm vào Bước 3 sau này tự động dùng được ở đây.
"""
import os
import re
import subprocess
import tempfile

from step3_voiceover import run_voiceover  # noqa: F401  (re-export cho app.py)

# ══════════════════════════════════════════════════════════════════════════
# ĐỌC FILE .txt / .docx
# ══════════════════════════════════════════════════════════════════════════

SUPPORTED_EXTS = (".txt", ".docx")


def load_text_from_file(path: str) -> str:
    """Đọc nội dung văn bản từ .txt hoặc .docx. Ném RuntimeError nếu lỗi."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".txt":
        for enc in ("utf-8", "utf-8-sig", "cp1258", "latin-1"):
            try:
                with open(path, "r", encoding=enc) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise RuntimeError(f"Không đọc được encoding của file: {path}")

    elif ext == ".docx":
        try:
            import docx  # python-docx
        except ImportError:
            raise RuntimeError(
                "Chưa cài python-docx để đọc file .docx.\n"
                "Cài bằng: pip install python-docx"
            )
        try:
            d = docx.Document(path)
        except Exception as e:
            raise RuntimeError(f"Lỗi mở file .docx: {e}")
        return "\n".join(p.text for p in d.paragraphs)

    else:
        raise RuntimeError(
            f"Không hỗ trợ định dạng file '{ext}'. Chỉ hỗ trợ: {', '.join(SUPPORTED_EXTS)}"
        )


# ══════════════════════════════════════════════════════════════════════════
# CHIA CHƯƠNG
# ══════════════════════════════════════════════════════════════════════════

# Nhận diện dòng tiêu đề chương kiểu: "Chương 1", "Chapter 12: ...", "Hồi thứ 3",
# "Phần I", v.v. — chỉ áp dụng khi dòng đó đứng riêng (không phải giữa câu).
_CHAPTER_PATTERN = re.compile(
    r"^[ \t]*(chương|chapter|phần|hồi)[ \t]+[\divxlcIVXLC]+.{0,80}$",
    re.IGNORECASE | re.MULTILINE,
)


def split_chapters(text: str) -> list[dict]:
    """
    Trả về list [{"title": str, "body": str}, ...].
    Nếu không tìm thấy tag chương nào → trả về 1 chương duy nhất chứa toàn bộ.
    """
    matches = list(_CHAPTER_PATTERN.finditer(text))
    if not matches:
        return [{"title": "Toàn bộ", "body": text.strip()}]

    chapters = []
    for i, m in enumerate(matches):
        title = m.group(0).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            chapters.append({"title": title, "body": body})
    return chapters or [{"title": "Toàn bộ", "body": text.strip()}]


# ══════════════════════════════════════════════════════════════════════════
# CHUNK VĂN BẢN THÀNH CÁC ĐOẠN NGẮN
# ══════════════════════════════════════════════════════════════════════════

_SENTENCE_SPLIT = re.compile(r"(?<=[\.\!\?…»”\"])\s+")


def _has_readable_content(s: str) -> bool:
    """
    True nếu chuỗi có ít nhất 1 chữ hoặc số để đọc. Dùng để loại các dòng
    phân cách kiểu "---", "***", "___", "===", "•••" (thường dùng ngăn
    cách đoạn/chương trong file truyện) — các engine TTS như Edge-TTS trả
    về audio rỗng cho những chuỗi này, gây lỗi "No audio was received".
    """
    return any(ch.isalnum() for ch in s)


def chunk_text(text: str, max_chars: int = 220) -> list[str]:
    """
    Tách văn bản dài thành các đoạn ngắn (~1-3 câu, tối đa max_chars ký tự).
    Cần thiết vì nhiều engine TTS (Edge, VietTTS, OmniVoice...) giới hạn độ
    dài input mỗi lần gọi, hoặc chất lượng giảm nếu câu quá dài.

    Các dòng thuần ký tự phân cách (---, ***, ___...) bị loại bỏ vì không
    có nội dung để đọc — nếu gửi cho engine TTS sẽ gây lỗi audio rỗng.
    """
    text = re.sub(r"[ \t]+", " ", text)
    paragraphs = [p.strip() for p in text.split("\n") if p.strip() and _has_readable_content(p)]

    segments: list[str] = []
    for para in paragraphs:
        sentences = _SENTENCE_SPLIT.split(para)
        buf = ""
        for s in sentences:
            s = s.strip()
            if not s or not _has_readable_content(s):
                continue
            if len(buf) + len(s) + 1 <= max_chars:
                buf = (buf + " " + s).strip()
            else:
                if buf:
                    segments.append(buf)
                if len(s) > max_chars:
                    # câu quá dài tự nó -> cắt cứng theo cụm ký tự
                    for i in range(0, len(s), max_chars):
                        segments.append(s[i:i + max_chars])
                    buf = ""
                else:
                    buf = s
        if buf:
            segments.append(buf)
    return segments


# ══════════════════════════════════════════════════════════════════════════
# TEXT -> SRT TẠM (timestamp giả — chỉ dùng làm input cho run_voiceover)
# ══════════════════════════════════════════════════════════════════════════

def _sec_to_srt_ts(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_srt(segments: list[str], min_sec_per_seg: float = 3.0) -> str:
    """
    Sinh nội dung SRT — mỗi segment = 1 block. Thời lượng chỉ là ước lượng
    (không cần khớp thật vì Story Reader chỉ xuất audio, không ghép video),
    dùng để engine không bị nhầm log tiến trình hoặc timeout nội bộ.
    """
    lines = []
    t = 0.0
    for i, seg in enumerate(segments, 1):
        dur = max(min_sec_per_seg, len(seg) / 12.0)  # ~12 ký tự/giây tiếng Việt
        start, end = t, t + dur
        lines.append(str(i))
        lines.append(f"{_sec_to_srt_ts(start)} --> {_sec_to_srt_ts(end)}")
        lines.append(seg)
        lines.append("")
        t = end
    return "\n".join(lines)


def write_temp_srt(segments: list[str]) -> str:
    content = segments_to_srt(segments)
    path = tempfile.mktemp(suffix=".srt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


# ══════════════════════════════════════════════════════════════════════════
# GHÉP NHIỀU FILE AUDIO THÀNH 1 (dùng khi split_by_chapter=True)
# ══════════════════════════════════════════════════════════════════════════

def merge_audio_files(
    paths: list[str],
    output_path: str,
    ffmpeg_path: str = "ffmpeg",
    log_fn=print,
) -> str:
    """
    Ghép nối tiếp nhiều file audio (cùng định dạng, ví dụ các chương) thành
    1 file duy nhất bằng ffmpeg concat demuxer.

    Thử trước bằng `-c copy` (nhanh, không mất chất lượng, yêu cầu các file
    cùng codec/sample rate — đúng vì cùng 1 engine/voice tạo ra). Nếu thất
    bại (một số engine xuất codec không đồng nhất giữa các lần gọi) thì tự
    động fallback sang re-encode.
    """
    if not paths:
        raise RuntimeError("Không có file audio nào để ghép.")
    if len(paths) == 1:
        # Chỉ 1 file -> copy luôn thành file merge, không cần ffmpeg
        if os.path.abspath(paths[0]) != os.path.abspath(output_path):
            with open(paths[0], "rb") as src, open(output_path, "wb") as dst:
                dst.write(src.read())
        return output_path

    list_file = tempfile.mktemp(suffix=".txt")
    with open(list_file, "w", encoding="utf-8") as f:
        for p in paths:
            escaped = os.path.abspath(p).replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")

    def _run_ffmpeg(extra_args: list[str]) -> subprocess.CompletedProcess:
        cmd = [ffmpeg_path, "-y", "-f", "concat", "-safe", "0",
               "-i", list_file, *extra_args, output_path]
        return subprocess.run(cmd, capture_output=True, text=True)

    try:
        log_fn(f"[Story] Ghép {len(paths)} file audio (concat -c copy)...")
        result = _run_ffmpeg(["-c", "copy"])
        if result.returncode != 0 or not os.path.exists(output_path):
            log_fn("[Story] -c copy thất bại, thử re-encode...")
            ext = os.path.splitext(output_path)[1].lower()
            reencode_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if ext == ".mp3" \
                else ["-c:a", "pcm_s16le"]
            result = _run_ffmpeg(reencode_args)
            if result.returncode != 0 or not os.path.exists(output_path):
                raise RuntimeError(f"ffmpeg ghép audio thất bại:\n{result.stderr[-800:]}")
        log_fn(f"[Story] ✔ Đã ghép → {output_path}")
        return output_path
    finally:
        try:
            os.remove(list_file)
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════════════
# CORE: run_story_reader
# ══════════════════════════════════════════════════════════════════════════

def run_story_reader(
    text: str = "",
    file_path: str = "",
    output_dir: str = "",
    output_name: str = "story",
    engine: str = "edge",
    voice: str = "",
    rate: str = "+0%",
    split_by_chapter: bool = False,
    max_chars_per_seg: int = 220,
    prefer_wav: bool = False,
    merge_output: bool = False,
    keep_chapter_files: bool = True,
    ffmpeg_path: str = "ffmpeg",
    log_fn=print,
    cancel_fn=None,
    progress_fn=None,
    **kwargs,
) -> list[str]:
    """
    Chuyển văn bản dài thành (các) file audio.

    Args:
        text:              Văn bản dán trực tiếp — ưu tiên nếu có.
        file_path:         Đường dẫn .txt/.docx — dùng nếu `text` để trống.
        output_dir:        Thư mục lưu audio đầu ra.
        output_name:       Tên gốc file (không đuôi), dùng làm prefix.
        engine/voice/rate: Giống run_voiceover() ở step3_voiceover.py.
        split_by_chapter:  True -> mỗi chương xuất riêng 1 file audio.
        max_chars_per_seg: Giới hạn ký tự/đoạn khi chunk văn bản.
        prefer_wav:        True -> xuất .wav, mặc định .mp3.
        merge_output:      True (chỉ có tác dụng khi split_by_chapter=True) ->
                            sau khi tạo xong từng chương, ghép tất cả thành
                            1 file "{output_name}_full.{ext}" bằng ffmpeg.
        keep_chapter_files: False -> xoá các file audio từng chương sau khi
                            ghép xong, chỉ giữ lại file merge.
        ffmpeg_path:       Đường dẫn ffmpeg (mặc định lấy trong PATH).
        **kwargs:          Truyền thẳng xuống run_voiceover (az_key, el_key,
                            viettts_url, omnivoice_url, piper_exe, v.v.)

    Returns:
        list[str] đường dẫn các file audio đã tạo. Nếu merge_output=True,
        phần tử cuối cùng của list là file đã ghép.
    """
    if not text and file_path:
        log_fn(f"[Story] Đọc file: {file_path}")
        text = load_text_from_file(file_path)
    if not text or not text.strip():
        raise RuntimeError("Không có nội dung văn bản để đọc.")

    output_dir = output_dir or tempfile.gettempdir()
    os.makedirs(output_dir, exist_ok=True)
    ext = "wav" if prefer_wav else "mp3"

    chapters = split_chapters(text) if split_by_chapter else [{"title": "Toàn bộ", "body": text}]
    log_fn(f"[Story] Tổng số chương sẽ đọc: {len(chapters)}")

    outputs: list[str] = []
    total = len(chapters)
    for idx, chap in enumerate(chapters, 1):
        if cancel_fn and cancel_fn():
            log_fn("⛔ Đã hủy.")
            break

        segments = chunk_text(chap["body"], max_chars=max_chars_per_seg)
        if not segments:
            continue
        log_fn(f"[Story] Chương {idx}/{total} — '{chap['title']}' — {len(segments)} đoạn")

        srt_path = write_temp_srt(segments)
        safe_title = re.sub(r"[^\w\-]+", "_", chap["title"]).strip("_") or f"chuong_{idx}"
        if split_by_chapter:
            out_path = os.path.join(output_dir, f"{output_name}_{idx:02d}_{safe_title}.{ext}")
        else:
            out_path = os.path.join(output_dir, f"{output_name}.{ext}")

        def _chap_progress(p, idx=idx, total=total):
            if progress_fn:
                progress_fn((idx - 1 + p) / total)

        try:
            # sequential=True mặc định cho Đọc Story: SRT tạm ở đây chỉ chứa
            # timestamp ƯỚC LƯỢNG (xem segments_to_srt), không phải thời
            # gian thật -> nếu để engine (omnivoice) định vị theo timestamp
            # này, audio thật (thường ngắn hơn ước lượng) sẽ bị kéo giãn ra
            # thành khoảng lặng lớn giữa các câu. sequential=True bảo engine
            # ghép nối tiếp theo đúng độ dài audio thật thay vì theo SRT.
            # Cho phép caller tự override qua **kwargs (vd truyền
            # sequential=False) nếu có nhu cầu khác.
            kwargs.setdefault("sequential", True)
            # Lưu vĩnh viễn audio từng đoạn (nếu engine hỗ trợ, hiện tại là
            # omnivoice) để dễ nghe/debug xem đoạn nào bị lỗi (thiếu chữ,
            # dính transcript...) mà không cần chạy lại từ đầu. Không ảnh
            # hưởng các engine khác (họ không đọc kwarg này).
            kwargs.setdefault("keep_segments", True)
            run_voiceover(
                srt_path, out_path,
                engine=engine, voice=voice, rate=rate,
                log_fn=log_fn, cancel_fn=cancel_fn, progress_fn=_chap_progress,
                **kwargs,
            )
            outputs.append(out_path)
        finally:
            try:
                os.remove(srt_path)
            except Exception:
                pass

    # ── Ghép tất cả chương thành 1 file duy nhất ─────────────────────────
    if split_by_chapter and merge_output and len(outputs) > 1:
        merged_path = os.path.join(output_dir, f"{output_name}_full.{ext}")
        try:
            merge_audio_files(outputs, merged_path, ffmpeg_path=ffmpeg_path, log_fn=log_fn)
            if not keep_chapter_files:
                for p in outputs:
                    try:
                        os.remove(p)
                    except Exception:
                        pass
                outputs = [merged_path]
            else:
                outputs.append(merged_path)
        except Exception as e:
            log_fn(f"⚠ Ghép file thất bại (vẫn giữ các file từng chương): {e}")

    log_fn(f"✅ Story Reader hoàn tất — {len(outputs)} file audio.")
    return outputs