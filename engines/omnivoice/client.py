# OmniVoice Client fixed v2 — session reuse + submit/wait tách riêng + backoff poll + cleanup
import requests, time

class OmniVoiceError(Exception):
    pass

class OmniVoiceClient:
    def __init__(self,url="http://localhost:8090",api_key=""):
        self.url=url.rstrip("/")
        self.api_key=api_key
        self.session=requests.Session()

    def health(self):
        try:
            return self.session.get(self.url+"/health",timeout=5).status_code==200
        except Exception:
            return False

    def submit(self,text,voice="",speed=1.0,reference_audio=None):
        """Gửi job lên server, trả về job_id ngay — KHÔNG đợi xong.
        Dùng để submit hàng loạt job trước, giữ server bận liên tục."""
        payload={"text":text,"voice":voice,"speed":speed}
        # reference_audio hiện server /tts chưa nhận field riêng (server chọn
        # voice theo tên trong voices/), giữ tham số để tương thích API và
        # phòng khi server hỗ trợ sau này.
        if reference_audio:
            payload["reference_audio"]=reference_audio

        r=self.session.post(self.url+"/tts",json=payload,timeout=180)
        r.raise_for_status()
        return r.json()["job_id"]

    def wait_and_download(self,job_id,max_wait=180):
        """Poll job_id tới khi done/error rồi tải audio về.
        Backoff tăng dần thay vì sleep(1) cố định — giảm độ trễ chờ vô ích
        với job ngắn (chunk vài giây), tránh chờ oan hàng trăm lần trong 1 SRT."""
        delay=0.2
        elapsed=0.0

        while elapsed<max_wait:
            time.sleep(delay)
            elapsed+=delay

            s=self.session.get(self.url+"/job/"+job_id,timeout=10).json()
            status=s.get("status")

            if status=="done":
                break
            if status=="error":
                raise OmniVoiceError(s.get("message","TTS job failed"))

            delay=min(delay*1.5,1.0)
        else:
            raise OmniVoiceError(f"Timeout waiting job {job_id}")

        data=self.session.get(self.url+"/download/"+job_id,timeout=60).content
        if not data.startswith(b"RIFF"):
            raise OmniVoiceError("Invalid WAV response")
        return data

    def synthesize(self,text,voice="",speed=1.0,reference_audio=None):
        """Giữ lại API cũ (submit + wait gộp) cho chỗ nào còn gọi kiểu cũ /
        chỉ cần synth 1 câu đơn lẻ, không cần pipeline hàng loạt."""
        job_id=self.submit(text,voice,speed,reference_audio)
        return self.wait_and_download(job_id)

    def cleanup(self):
        """Gọi server dọn sạch cache + segment (nút thủ công, không tự động).
        Server sẽ tự chối nếu đang có job queued/processing — trả về dict
        {"error": "..."} trong trường hợp đó thay vì raise, để UI hiển thị
        thông báo thân thiện thay vì crash."""
        try:
            r=self.session.post(self.url+"/cleanup",timeout=30)
        except Exception as e:
            raise OmniVoiceError(f"Không kết nối được server để dọn dẹp: {e}")

        if r.status_code==409:
            return {"error":r.json().get("error","Server đang bận, thử lại sau")}

        r.raise_for_status()
        return r.json()
