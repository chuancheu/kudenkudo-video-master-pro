import os
import tempfile

import pysrt

from pydub import AudioSegment
from pydub.effects import normalize

from .cache import VoiceCache

from .client import OmniVoiceError



class OmniVoiceEngine:



    def __init__(
        self,
        client
    ):

        self.client=client

        self.cache=VoiceCache()



    def generate(

        self,

        srt_file,

        output,

        voice="",

        speed=1.0,

        reference_audio=None,

        log=print,

        progress=None,

        cancel=None

    ):



        if not self.client.health():

            raise RuntimeError(
                "OmniVoice server offline"
            )



        subs=pysrt.open(
            srt_file,
            encoding="utf-8"
        )


        tmp=tempfile.mkdtemp()

        timeline=None



        try:


            total=len(subs)


            # ── Bước 1: submit HẾT job lên server trước (hoặc lấy path cache
            # nếu đã có sẵn) — không đợi từng job xong mới gửi job kế tiếp.
            # Server có queue + 1 worker GPU riêng, nên submit dồn trước giúp
            # GPU luôn có việc để làm ngay khi rảnh, không có khoảng chờ chết
            # giữa lúc job A xong và lúc client kịp gửi job B. ──

            pending=[]


            for idx,sub in enumerate(subs):


                if cancel and cancel():

                    return None



                text=sub.text.replace(
                    "\n",
                    " "
                ).strip()


                if not text:

                    continue



                key=self.cache.key(
                    text,
                    voice,
                    speed
                )


                cached=self.cache.get(
                    key
                )


                if cached:

                    pending.append(
                        (
                        idx,
                        sub,
                        key,
                        None,
                        cached
                        )
                    )


                else:

                    job_id=self.client.submit(

                        text,

                        voice,

                        speed,

                        reference_audio

                    )


                    pending.append(
                        (
                        idx,
                        sub,
                        key,
                        job_id,
                        None
                        )
                    )



            # ── Bước 2: đợi/tải kết quả theo đúng thứ tự sub gốc. Vì mỗi job
            # đã nằm sẵn trong queue của server từ bước 1, thời gian chờ ở
            # đây chỉ còn là thời gian GPU thực sự xử lý, không cộng thêm
            # độ trễ round-trip giữa các lần gọi tuần tự như trước. ──

            segments=[]


            for i,(idx,sub,key,job_id,cached_path) in enumerate(pending):


                if cancel and cancel():

                    return None



                if cached_path:

                    path=cached_path


                else:

                    log(
                    f"🎙 {i+1}/{total}: {sub.text[:40]}"
                    )


                    try:

                        audio=self.client.wait_and_download(
                            job_id
                        )

                    except OmniVoiceError as e:

                        raise RuntimeError(
                            f"Lỗi sinh giọng đọc dòng {idx+1}: {e}"
                        )


                    path=self.cache.save(
                        key,
                        audio
                    )



                start=(

                    sub.start.ordinal

                )


                end=(

                    sub.end.ordinal

                )


                segments.append(
                    (
                    start,
                    end,
                    path
                    )
                )



                if progress:

                    progress(
                        i+1,
                        total
                    )




            duration=segments[-1][1]+1000


            timeline=AudioSegment.silent(
                duration=duration
            )



            for start,end,path in segments:


                audio=AudioSegment.from_file(
                    path
                )


                audio=normalize(audio)


                slot=end-start


                if len(audio)>slot:

                    audio=audio.speedup(
                        playback_speed=
                        min(
                        len(audio)/slot,
                        2
                        )
                    )



                timeline=timeline.overlay(

                    audio,

                    position=start

                )



            timeline.export(

                output,

                format=os.path.splitext(
                    output
                )[1][1:] or "mp3"

            )


            return output


        finally:

            pass



    def cleanup(
        self,
        log=print
    ):

        """Dọn thủ công: xóa cache .wav ở client (cache/omnivoice/) VÀ
        segment từng chunk lưu trên server (SEGMENTS_DIR). Gọi khi bấm nút
        'Dọn cache & segment' trên UI — KHÔNG tự động chạy sau mỗi lần
        export, để giữ nguyên cache cho các lần export lại cùng nội dung.

        Trả về dict tóm tắt để UI hiển thị, ví dụ:
        {
            "cache_removed": 42,
            "server": {"cache_removed": 42, "segments_removed": 130},
            "error": None
        }
        Nếu server đang bận (có job queued/processing), phần "server" sẽ có
        "error" thay vì số liệu — cache local vẫn được xóa bình thường vì
        không phụ thuộc trạng thái server."""

        result={
            "cache_removed":0,
            "server":{},
            "error":None
        }


        try:

            result["cache_removed"]=self.cache.clear_all()

            log(
                f"🗑 Đã xóa {result['cache_removed']} file cache local"
            )

        except Exception as e:

            result["error"]=f"Lỗi xóa cache local: {e}"

            log(
                "⚠",
                result["error"]
            )

            return result



        try:

            server_result=self.client.cleanup()

            result["server"]=server_result


            if server_result.get("error"):

                log(
                    "⚠ Server:",
                    server_result["error"]
                )

            else:

                log(
                    f"🗑 Server đã xóa {server_result.get('cache_removed',0)} "
                    f"cache + {server_result.get('segments_removed',0)} thư mục segment"
                )


        except Exception as e:

            result["server"]={"error":str(e)}

            log(
                "⚠ Không gọi được server để dọn segment:",
                e
            )


        return result
