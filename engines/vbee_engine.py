"""
engines/vbee_engine.py — Tích hợp Vbee TTS API vào pipeline run_voiceover()
có sẵn ở step3_voiceover.py.

Yêu cầu: App-Id + Access Token (tạo tại studio.vbee.vn/apps).

2 chế độ:
  - "realtime" (sync, mặc định): 1 request/đoạn, nhận thẳng audio binary
    trong response — nhanh, đơn giản, giống Azure/ElevenLabs. HIỆN TẠI
    Vbee chỉ hỗ trợ đúng 1 giọng ở mode này: Ngọc Huyền.
  - "batch" (async): hỗ trợ toàn bộ thư viện giọng Vbee, nhưng phải POST
    rồi poll GET /requests/{id} tới khi COMPLETED, tải audioLink NGAY vì
    link chỉ tồn tại 3 phút.

Cả 2 mode đều tổng hợp từng dòng SRT rồi overlay vào track theo đúng
timestamp gốc — cùng cách các engine khác (Azure, ElevenLabs...) đang làm,
để giữ khớp thời gian với video/phụ đề.
"""
import os
import re
import time
import tempfile

import requests
import pysrt
from pydub import AudioSegment

API_BASE = "https://api.vbee.vn/v1/tts"
VOICES_API = "https://vbee.vn/api/public/v1/voices"

# Duy nhất hỗ trợ ở mode Realtime (sync) tính tới thời điểm viết engine này.
REALTIME_VOICE_CODE = "hn_female_ngochuyen_full_48k-fhg"
REALTIME_VOICE_LABEL = "Ngọc Huyền (duy nhất hỗ trợ Realtime)"

# Danh sách giọng phổ biến cho Batch mode — dùng làm fallback tĩnh nếu
# list_vbee_voices() gọi API thất bại (mất mạng, token hết hạn...).
DEFAULT_BATCH_VOICES = {
    "HN - Ngọc Huyền":    "hn_female_ngochuyen_full_48k-fhg",
    "HN - Mai Phương":    "hn_female_maiphuong_vdts_48k-fhg",
    "SG - Lan Trinh":     "sg_female_lantrinh_vdts_48k-fhg",
    "Huế - Hương Giang":  "hue_female_huonggiang_full_48k-fhg",
    "SG - Thảo Trinh":    "sg_female_thaotrinh_full_48k-fhg",
    "SG - Trung Kiên":    "sg_male_trungkien_vdts_48k-fhg",
    "Huế - Duy Phương":   "hue_male_duyphuong_full_48k-fhg",
    "SG - Minh Hoàng":    "sg_male_minhhoang_full_48k-fhg",
    "HN - Mạnh Dũng":     "hn_male_manhdung_news_48k-fhg",
    "HN - Thanh Long":    "hn_male_thanhlong_talk_48k-fhg",
}


# ══════════════════════════════════════════════════════════════════════════
# DANH SÁCH GIỌNG (dùng cho Batch mode)
# ══════════════════════════════════════════════════════════════════════════

def list_vbee_voices(app_id: str, token: str, language_code: str = "vi-VN", limit: int = 100) -> list:
    """
    Gọi API lấy danh sách giọng thật (có phân trang qua cursor).
    Trả về [] nếu lỗi — nơi gọi nên fallback sang DEFAULT_BATCH_VOICES.
    """
    headers = {"Authorization": f"Bearer {token}", "App-Id": app_id}
    voices = []
    cursor = None
    try:
        while True:
            params = {"voiceOwnership": "VBEE", "languageCode": language_code, "limit": limit}
            if cursor:
                params["cursor"] = cursor
            resp = requests.get(VOICES_API, headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            result = resp.json().get("result", {})
            voices.extend(result.get("voices", []))
            pagination = result.get("pagination", {})
            if pagination.get("has_next_page") and pagination.get("next_cursor"):
                cursor = pagination["next_cursor"]
            else:
                break
    except Exception:
        return []
    return voices


# ══════════════════════════════════════════════════════════════════════════
# GỌI API (Realtime / Batch)
# ══════════════════════════════════════════════════════════════════════════

def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _rate_to_speed(rate: str) -> float:
    """"+10%" → 1.1 | "-20%" → 0.8 | "+0%" → 1.0 — giới hạn 0.25-1.9 theo API Vbee."""
    try:
        pct = float(str(rate).strip().replace("%", ""))
        speed = round(1.0 + pct / 100.0, 3)
    except Exception:
        speed = 1.0
    return max(0.25, min(1.9, speed))


def _raise_api_error(resp, label: str):
    try:
        err = resp.json().get("error", {})
        raise RuntimeError(f"Vbee {label} lỗi {resp.status_code}: {err.get('code')} - {err.get('message')}")
    except ValueError:
        raise RuntimeError(f"Vbee {label} lỗi {resp.status_code}: {resp.text[:300]}")


def _synth_realtime(text, app_id, token, output_format="mp3", bitrate=128, speed=1.0,
                     sample_rate=None, timeout=30) -> bytes:
    """Gọi Realtime API (sync) — trả về bytes audio ngay trong response."""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
        "App-Id": app_id,
    }
    body = {
        "text": text,
        "mode": "sync",
        "voiceCode": REALTIME_VOICE_CODE,
        "outputFormat": output_format,
        "bitrate": bitrate,
        "speed": speed,
    }
    if sample_rate:
        body["sampleRate"] = sample_rate

    resp = requests.post(API_BASE, json=body, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        _raise_api_error(resp, "Realtime")
    return resp.content


def _synth_batch(text, app_id, token, voice_code, output_format="mp3", bitrate=128,
                  speed=1.0, sample_rate=None, poll_interval=1.5, poll_timeout=90,
                  log_fn=print) -> bytes:
    """
    Gọi Batch API (async) rồi poll GET /requests/{id} tới khi COMPLETED,
    tải audioLink NGAY (chỉ tồn tại 3 phút). Trả về bytes audio.
    """
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
        "App-Id": app_id,
    }
    body = {
        "text": text,
        "mode": "async",
        "voiceCode": voice_code,
        "outputFormat": output_format if output_format in ("mp3", "wav") else "mp3",
        "bitrate": bitrate,
        "speed": speed,
        # webhookUrl bắt buộc theo API nhưng app desktop không chạy server
        # công khai — dùng URL giả, vẫn lấy kết quả qua polling bên dưới,
        # không phụ thuộc việc webhook có thực sự nhận được hay không.
        "webhookUrl": "https://example.com/vbee-callback",
    }
    if sample_rate:
        body["sampleRate"] = sample_rate

    resp = requests.post(API_BASE, json=body, headers=headers, timeout=30)
    if resp.status_code not in (200, 201):
        _raise_api_error(resp, "Batch")

    data = resp.json()
    request_id = data.get("requestId") or data.get("result", {}).get("requestId")
    if not request_id:
        raise RuntimeError(f"Vbee Batch không trả về requestId: {data}")

    get_url = f"{API_BASE}/requests/{request_id}"
    waited = 0.0
    while waited < poll_timeout:
        time.sleep(poll_interval)
        waited += poll_interval
        r = requests.get(get_url, headers=headers, timeout=15)
        try:
            d = r.json()
            d = d.get("result", d)
        except ValueError:
            continue

        status = d.get("status")
        if status == "COMPLETED":
            audio_link = d.get("audioLink")
            if not audio_link:
                raise RuntimeError("Vbee Batch báo COMPLETED nhưng không có audioLink.")
            audio_resp = requests.get(audio_link, timeout=30)
            audio_resp.raise_for_status()
            return audio_resp.content
        elif status == "FAILED":
            err = d.get("error", {})
            raise RuntimeError(f"Vbee Batch thất bại: {err.get('code')} - {err.get('message')}")
        # PROCESSING -> poll tiếp

    raise RuntimeError(f"Vbee Batch timeout sau {poll_timeout}s (requestId={request_id}).")


# ══════════════════════════════════════════════════════════════════════════
# CORE: tts_vbee — đọc SRT, tổng hợp từng dòng, ghép theo timeline
# ══════════════════════════════════════════════════════════════════════════

def tts_vbee(
    srt_file: str,
    output_audio: str,
    app_id: str = "",
    token: str = "",
    voice_code: str = "",
    mode: str = "realtime",
    rate: str = "+0%",
    output_format: str = "mp3",
    bitrate: int = 128,
    sample_rate: int = None,
    poll_interval: float = 1.5,
    poll_timeout: float = 90.0,
    log_fn=print,
    cancel_fn=None,
    progress_fn=None,
) -> str:
    if not app_id or not token:
        raise RuntimeError(
            "Thiếu App-Id / Token của Vbee.\nTạo tại: https://studio.vbee.vn/apps"
        )

    subs = pysrt.open(srt_file, encoding="utf-8")
    if len(subs) == 0:
        raise RuntimeError("File SRT rỗng.")

    speed = _rate_to_speed(rate)
    total_ms = subs[-1].end.ordinal
    track = AudioSegment.silent(duration=total_ms)

    n = len(subs)
    n_err = 0
    for i, sub in enumerate(subs):
        if cancel_fn and cancel_fn():
            log_fn("⛔ Đã hủy.")
            break

        text = _clean_text(sub.text.replace("\n", " "))
        if not text:
            continue

        log_fn(f"[VBEE-{mode.upper()}] {i + 1}/{n}")

        try:
            if mode == "batch":
                audio_bytes = _synth_batch(
                    text, app_id, token,
                    voice_code=voice_code or list(DEFAULT_BATCH_VOICES.values())[0],
                    output_format=output_format, bitrate=bitrate, speed=speed,
                    sample_rate=sample_rate, poll_interval=poll_interval,
                    poll_timeout=poll_timeout, log_fn=log_fn,
                )
            else:
                audio_bytes = _synth_realtime(
                    text, app_id, token,
                    output_format=output_format, bitrate=bitrate, speed=speed,
                    sample_rate=sample_rate,
                )
        except Exception as e:
            n_err += 1
            log_fn(f"⚠ Lỗi đoạn {i + 1}: {e} — bỏ qua, giữ khoảng lặng.")
            continue

        tmp_seg = tempfile.mktemp(suffix=f".{output_format}")
        try:
            with open(tmp_seg, "wb") as f:
                f.write(audio_bytes)
            seg_audio = AudioSegment.from_file(tmp_seg)
            track = track.overlay(seg_audio, position=sub.start.ordinal)
        finally:
            try:
                os.remove(tmp_seg)
            except Exception:
                pass

        if progress_fn:
            progress_fn((i + 1) / n)

    out_fmt = "mp3" if output_audio.lower().endswith(".mp3") else "wav"
    track.export(output_audio, format=out_fmt)
    if n_err:
        log_fn(f"⚠ Vbee TTS hoàn tất với {n_err}/{n} đoạn lỗi (đã bỏ qua) → {output_audio}")
    else:
        log_fn(f"✅ Vbee TTS hoàn tất → {output_audio}")
    return output_audio
