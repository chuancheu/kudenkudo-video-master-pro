import os
import hashlib


class VoiceCache:


    def __init__(self,path="cache/omnivoice"):

        self.path=path

        os.makedirs(
            path,
            exist_ok=True
        )



    def key(
        self,
        text,
        voice,
        speed
    ):

        raw=f"{text}|{voice}|{speed}"

        return hashlib.md5(
            raw.encode()
        ).hexdigest()



    def get(self,key):

        f=os.path.join(
            self.path,
            key+".wav"
        )

        if os.path.exists(f):

            return f

        return None



    def save(
        self,
        key,
        data
    ):

        f=os.path.join(
            self.path,
            key+".wav"
        )


        # Ghi ra file tạm rồi rename — tránh trường hợp job bị crash/ngắt
        # giữa lúc đang ghi khiến file .wav trong cache bị dở dang, mà lần
        # sau get() vẫn coi là cache hợp lệ (os.path.exists = True) rồi phát
        # ra audio lỗi/im lặng. os.replace là atomic trên cả Windows lẫn
        # Linux.
        tmp=f+".tmp"

        with open(tmp,"wb") as w:

            w.write(data)


        os.replace(
            tmp,
            f
        )


        return f



    def clear_all(self):

        """Xóa toàn bộ file .wav (và .tmp còn sót nếu có) trong cache local.
        Dùng cho nút 'Dọn cache' thủ công — KHÔNG tự động gọi sau mỗi lần
        export, để tránh xóa cache đang có ích cho lần chạy kế tiếp (ví dụ
        export lại cùng SRT sau khi chỉnh sửa video)."""

        removed=0

        for fname in os.listdir(self.path):

            if not (fname.endswith(".wav") or fname.endswith(".tmp")):

                continue

            fpath=os.path.join(
                self.path,
                fname
            )

            try:

                os.remove(fpath)

                removed+=1

            except OSError as e:

                print(
                    "[VoiceCache] ⚠ Không xóa được",
                    fpath,
                    e
                )


        return removed
