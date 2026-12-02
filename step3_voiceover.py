"""
step3_voiceover.py
Module điều phối TTS — hỗ trợ:
  edge, azure, elevenlabs, vbee, vieneu, vieneu_conv, piper, omnivoice
"""
import os, asyncio, tempfile, threading

# ─── Edge TTS ──────────────────────────────────────────────────────────────────
from engines.edge_engine import tts_edge

# ─── VieNeu TTS ────────────────────────────────────────────────────────────────
try:
    from engines.vieneu_engine import (
        tts_vieneu, tts_vieneu_conversation, detect_speakers,
        parse_srt_conversation, list_preset_voices as vieneu_list_preset_voices,
    )
except Exception:
    tts_vieneu = tts_vieneu_conversation = detect_speakers = None
    parse_srt_conversation = vieneu_list_preset_voices = None

# ─── Piper TTS ─────────────────────────────────────────────────────────────────
try:
    from engines.piper_engine import tts_piper
    _PIPER_OK = True
except Exception:
    tts_piper = None
    _PIPER_OK = False

# ─── OmniVoice (k2-fsa) ────────────────────────────────────────────────────────
try:
    from engines.omnivoice_engine import (
        tts_omnivoice, is_omnivoice_running,
        list_omnivoice_voices, DEFAULT_OMNIVOICE_URL,
        detect_speakers_omnivoice,
    )
    _OMNI_OK = True
except Exception:
    tts_omnivoice = None
    is_omnivoice_running = None
    list_omnivoice_voices = None
    DEFAULT_OMNIVOICE_URL = "http://localhost:8080"
    detect_speakers_omnivoice = None
    _OMNI_OK = False

# ─── Azure / ElevenLabs (optional) ────────────────────────────────────────────
try:
    from engines.azure_engine import tts_azure
except Exception:
    tts_azure = None
try:
    from engines.elevenlabs_engine import tts_elevenlabs, get_elevenlabs_voices
except Exception:
    tts_elevenlabs = None
    def get_elevenlabs_voices(key): return []

# ─── Vbee TTS (Realtime + Batch) ───────────────────────────────────────────────
try:
    from engines.vbee_engine import (
        tts_vbee, list_vbee_voices, DEFAULT_BATCH_VOICES,
        REALTIME_VOICE_CODE, REALTIME_VOICE_LABEL,
    )
except Exception:
    tts_vbee = None
    list_vbee_voices = None
    DEFAULT_BATCH_VOICES = {}
    REALTIME_VOICE_CODE = "hn_female_ngochuyen_full_48k-fhg"
    REALTIME_VOICE_LABEL = "Ngọc Huyền (duy nhất hỗ trợ Realtime)"

# ══════════════════════════════════════════════════════════════════════════════
# REGISTRY
# ══════════════════════════════════════════════════════════════════════════════

TTS_ENGINES = {
    "edge":        "Microsoft Edge TTS (Miễn phí, Online)",
    "azure":       "Azure TTS (Cần API Key)",
    "elevenlabs":  "ElevenLabs (Cần API Key)",
    "vbee":        "Vbee TTS (Cần App-Id + Token)",
    "vieneu":      "VieNeu-TTS (Tiếng Việt, Offline)",
    "vieneu_conv": "VieNeu-TTS Hội thoại (đa nhân vật)",
    "piper":       "Piper TTS (Offline, .onnx model)",
    "omnivoice":   "OmniVoice k2-fsa (Local Server :8090)",
}

DEFAULT_VOICES = {
    "edge":        "vi-VN-HoaiMyNeural",
    "azure":       "vi-VN-HoaiMyNeural",
    "elevenlabs":  "Rachel",
    "vbee":        REALTIME_VOICE_CODE,
    "vieneu":      "Bình An",
    "vieneu_conv": "",
    "piper":       "",   # đường dẫn .onnx nhập tay
    "omnivoice":   "",   # speaker name tùy model
}

VIENEU_PRESET_VOICES = [
    "Bình An", "Ngọc Lan", "Gia Bảo", "Thái Sơn", "Đức Trí",
    "Mỹ Duyên", "Trúc Ly", "Xuân Vĩnh", "Trọng Hữu", "Ngọc Linh",
]

VOICES_PER_ENGINE = {
    "edge":        ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural", "en-US-JennyNeural"],
    "azure":       ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"],
    "elevenlabs":  ["Rachel", "Domi", "Bella", "Antoni"],
    "vbee":        [REALTIME_VOICE_LABEL] + list(DEFAULT_BATCH_VOICES.keys()),
    "vieneu":      list(VIENEU_PRESET_VOICES),
    "vieneu_conv": ["(cấu hình giọng theo nhân vật ở panel bên dưới)"],
    "piper":       ["(nhập đường dẫn .onnx vào ô Voice)"],
    "omnivoice":   ["(để trống = giọng mặc định, hoặc nhập speaker name)"],
}

# ══════════════════════════════════════════════════════════════════════════════
# CORE: run_voiceover
# ══════════════════════════════════════════════════════════════════════════════

def run_voiceover(
    srt_file: str,
    output_audio: str,
    engine: str = "edge",
    voice: str = "",
    rate: str = "+0%",
    log_fn=print,
    cancel_fn=None,
    progress_fn=None,
    **kwargs,
):
    """
    Đọc file SRT và tạo audio voiceover.

    Args:
        srt_file:     Đường dẫn .srt (tiếng Việt)
        output_audio: Đường dẫn đầu ra (.mp3 / .wav)
        engine:       Tên engine (xem TTS_ENGINES)
        voice:        Giọng / speaker / model path
        rate:         Tốc độ ("+0%", "+10%", "-10%")
        log_fn:       Callback log(str)
        cancel_fn:    Callback kiểm tra hủy → bool
        progress_fn:  Callback tiến trình → float 0..1
        **kwargs:     Tham số riêng từng engine (xem bên dưới)

    Kwargs per engine:
        vieneu:      vieneu_ref (str)
        vieneu_conv: vieneu_speaker_map (dict)
        azure:       az_key (str), az_voice (str)
        elevenlabs:  el_key (str), el_voice_id (str), el_stability (float 0-1),
                     el_similarity (float 0-1), el_speed (float, vd 0.7-1.2) —
                     3 cái sau chỉ có tác dụng nếu elevenlabs_engine.py hỗ trợ.
        vbee:        vbee_app_id (str), vbee_token (str),
                     vbee_mode (str) - "realtime" (mặc định, 1 giọng Ngọc
                     Huyền, nhanh) hoặc "batch" (toàn bộ giọng, chậm hơn vì
                     phải poll kết quả)
        piper:       piper_exe (str) - đường dẫn binary piper
        omnivoice:   omnivoice_url (str) / api_key dùng làm URL nếu bắt đầu bằng http,
                     sequential (bool, mặc định False) - True để ghép nối tiếp
                     theo độ dài audio thật thay vì khớp timestamp SRT (dùng
                     cho Đọc Story), omnivoice_gap_ms (int, mặc định 300) -
                     khoảng lặng giữa các câu khi sequential=True,
                     keep_segments (bool, mặc định False) - True để lưu vĩnh
                     viễn audio từng dòng (debug), segments_dir (str) - thư
                     mục lưu, mặc định "<output không đuôi>_segments/",
                     omnivoice_speaker_map (dict, mặc định None) - đa giọng
                     theo nhân vật: {"Tên": {"voice": "voice_id"}} hoặc
                     {"Tên": "voice_id"}. Dòng SRT viết "Tên: lời thoại" sẽ
                     tự đổi giọng theo entry khớp tên; dòng không theo định
                     dạng này hoặc tên không khớp -> dùng `voice` mặc định.
                     Xem parse_speaker_line() trong engines/omnivoice_engine.py.
                     omnivoice_fit_to_timing (bool, mặc định False) - True
                     để tự tăng tốc audio khớp khung thời gian từng dòng SRT
                     khi audio dài hơn khung (chỉ có tác dụng khi sequential
                     =False). omnivoice_max_speed_ratio (float, mặc định
                     2.0) - giới hạn tăng tốc tối đa khi fit_to_timing=True,
                     tránh giọng bị méo nếu khung quá ngắn so với câu dài.
    """
    log_fn(f"[TTS] Engine={engine} | Voice={voice or '(default)'}")

    # ── Edge TTS ────────────────────────────────────────────────────────────
    if engine == "edge":
        return tts_edge(
            srt_file, output_audio,
            voice or DEFAULT_VOICES["edge"],
            rate, log_fn,
        )

    # ── Azure ───────────────────────────────────────────────────────────────
    elif engine == "azure":
        if tts_azure is None:
            raise RuntimeError("Chưa cài azure-cognitiveservices-speech.\npip install azure-cognitiveservices-speech")
        return tts_azure(
            srt_file, output_audio,
            key=kwargs.get("az_key", ""),
            voice=kwargs.get("az_voice", voice) or DEFAULT_VOICES["azure"],
            rate=rate,
            log_fn=log_fn,
        )

    # ── ElevenLabs ──────────────────────────────────────────────────────────
    elif engine == "elevenlabs":
        if tts_elevenlabs is None:
            raise RuntimeError("Chưa cài elevenlabs.\npip install elevenlabs")
        el_base_kwargs = dict(
            api_key=kwargs.get("el_key", ""),
            voice_id=kwargs.get("el_voice_id", voice),
            log_fn=log_fn,
        )
        # stability/similarity_boost/speed từ panel "Voice Settings" — chỉ có
        # tác dụng nếu engines/elevenlabs_engine.py đã được cập nhật để nhận các
        # tham số này. Thử truyền vào trước, nếu bản engine hiện tại chưa hỗ trợ
        # (TypeError do tham số lạ) thì tự động gọi lại KHÔNG kèm chúng, tránh
        # crash toàn bộ tiến trình chỉ vì 1 tham số optional.
        el_extra_kwargs = {}
        if "el_stability" in kwargs:
            el_extra_kwargs["stability"] = kwargs["el_stability"]
        if "el_similarity" in kwargs:
            el_extra_kwargs["similarity_boost"] = kwargs["el_similarity"]
        if "el_speed" in kwargs:
            el_extra_kwargs["speed"] = kwargs["el_speed"]
        try:
            return tts_elevenlabs(srt_file, output_audio, **el_base_kwargs, **el_extra_kwargs)
        except TypeError as te:
            if el_extra_kwargs:
                log_fn(
                    f"[ElevenLabs] ⚠ engine hiện tại chưa hỗ trợ stability/similarity/speed ({te}). "
                    "Chạy lại KHÔNG kèm các tham số này — cần cập nhật engines/elevenlabs_engine.py "
                    "để dùng đầy đủ Voice Settings."
                )
                return tts_elevenlabs(srt_file, output_audio, **el_base_kwargs)
            raise

    # ── Vbee TTS (Realtime + Batch) ─────────────────────────────────────────
    elif engine == "vbee":
        if tts_vbee is None:
            raise RuntimeError(
                "Lỗi import vbee_engine.\n"
                "Cài: pip install requests pysrt pydub\n"
                "Thử chạy thủ công để xem lỗi đầy đủ:\n"
                "  python -c \"from engines.vbee_engine import tts_vbee\""
            )
        mode = kwargs.get("vbee_mode", "realtime")
        # Voice truyền vào có thể là LABEL hiển thị (vd "HN - Mai Phương") —
        # cần đổi ngược sang voiceCode thật để gọi API.
        label_to_code = dict(DEFAULT_BATCH_VOICES)
        label_to_code[REALTIME_VOICE_LABEL] = REALTIME_VOICE_CODE
        voice_code = label_to_code.get(voice, voice)  # nếu không khớp label nào, coi như đã là code
        return tts_vbee(
            srt_file, output_audio,
            app_id=kwargs.get("vbee_app_id", ""),
            token=kwargs.get("vbee_token", ""),
            voice_code=voice_code,
            mode=mode,
            rate=rate,
            log_fn=log_fn,
            cancel_fn=cancel_fn,
            progress_fn=progress_fn,
        )

    # ── VieNeu đơn giọng ────────────────────────────────────────────────────
    elif engine == "vieneu":
        if tts_vieneu is None:
            raise RuntimeError("Chưa cài vieneu.\npip install vieneu soundfile numpy")
        return tts_vieneu(
            srt_file, output_audio,
            voice or VIENEU_PRESET_VOICES[0],
            kwargs.get("vieneu_ref"),
            log_fn,
        )

    # ── VieNeu hội thoại ────────────────────────────────────────────────────
    elif engine == "vieneu_conv":
        if tts_vieneu_conversation is None:
            raise RuntimeError("Chưa cài vieneu.\npip install vieneu soundfile numpy")
        return tts_vieneu_conversation(
            srt_file, output_audio,
            speaker_map=kwargs.get("vieneu_speaker_map") or {},
            log_fn=log_fn,
        )

    # ── Piper TTS ───────────────────────────────────────────────────────────
    elif engine == "piper":
        if tts_piper is None:
            raise RuntimeError(
                "Lỗi import piper_engine.\n"
                "Cài: pip install pysrt pydub\n"
                "Tải binary: https://github.com/rhasspy/piper/releases"
            )
        # Parse speed từ rate string: "+10%" → 1.1, "-20%" → 0.8
        speed = _rate_to_speed(rate)
        return tts_piper(
            srt_file, output_audio,
            model_path=voice,   # voice field chứa đường dẫn .onnx
            piper_exe=kwargs.get("piper_exe", ""),
            speed=speed,
            log_fn=log_fn,
            cancel_fn=cancel_fn,
        )

    # ── OmniVoice (k2-fsa) ──────────────────────────────────────────────────
    elif engine == "omnivoice":
        if tts_omnivoice is None:
            raise RuntimeError(
                "Lỗi import omnivoice_engine.\n"
                "Clone: https://github.com/k2-fsa/OmniVoice\n"
                "Chạy server: python server.py"
            )
        # api_key có thể là URL hoặc key thực
        api_key = kwargs.get("api_key", "") or kwargs.get("omnivoice_key", "")
        url = kwargs.get("omnivoice_url", DEFAULT_OMNIVOICE_URL)
        speed = _rate_to_speed(rate)
        # sequential=True: ghép nối tiếp theo độ dài audio thật, bỏ qua
        # timestamp trong SRT (dùng cho Đọc Story — SRT chỉ là ước lượng
        # tạm, không phản ánh đúng độ dài audio thật -> nếu định vị theo
        # timestamp sẽ tạo khoảng trống lớn). Mặc định False để giữ đúng
        # hành vi khớp video/phụ đề gốc cho use case lồng tiếng thông thường.
        sequential = kwargs.get("sequential", False)
        gap_ms = kwargs.get("omnivoice_gap_ms", 300)
        keep_segments = kwargs.get("keep_segments", False)
        segments_dir = kwargs.get("segments_dir", None)
        # speaker_map cho đa giọng theo nhân vật, dòng SRT dạng "Tên: lời
        # thoại" — xem parse_speaker_line() trong omnivoice_engine.py. Để
        # trống/None -> mọi dòng dùng chung 1 giọng `voice`, hành vi cũ.
        speaker_map = kwargs.get("omnivoice_speaker_map") or None
        # fit_to_timing: tự tăng tốc audio để khớp khung thời gian của
        # từng dòng SRT (chỉ có tác dụng khi sequential=False). Mặc định
        # False để giữ hành vi cũ cho chỗ gọi chưa truyền tham số này.
        fit_to_timing = kwargs.get("omnivoice_fit_to_timing", False)
        max_speed_ratio = kwargs.get("omnivoice_max_speed_ratio", 2.0)
        return tts_omnivoice(
            srt_file, output_audio,
            voice=voice,
            url=url,
            api_key=api_key,
            speed=speed,
            log_fn=log_fn,
            cancel_fn=cancel_fn,
            sequential=sequential,
            gap_ms=gap_ms,
            keep_segments=keep_segments,
            segments_dir=segments_dir,
            # BUG CŨ: progress_fn nhận ở run_voiceover() nhưng chưa từng
            # được forward xuống tts_omnivoice() — khiến thanh tiến trình
            # trên UI đứng yên suốt quá trình chạy OmniVoice, chỉ nhảy
            # 100% khi xong hẳn. Đã sửa ở đây.
            progress_fn=progress_fn,
            speaker_map=speaker_map,
            fit_to_timing=fit_to_timing,
            max_speed_ratio=max_speed_ratio,
        )


    # ── CosyVoice2-Ex đã bị loại bỏ khỏi tool (không hỗ trợ tiếng Việt chính
    # thức, không còn dùng). Nếu thấy engine="cosyvoice" trong config cũ, báo
    # lỗi rõ ràng thay vì crash khó hiểu.
    elif engine == "cosyvoice":
        raise RuntimeError(
            "CosyVoice đã được gỡ bỏ khỏi tool. Vui lòng chọn engine khác "
            f"(vd: {list(TTS_ENGINES.keys())})."
        )

    else:
        raise RuntimeError(f"Engine không hỗ trợ: '{engine}'\nCác engine hợp lệ: {list(TTS_ENGINES.keys())}")


# ══════════════════════════════════════════════════════════════════════════════
# PREVIEW
# ══════════════════════════════════════════════════════════════════════════════

_PREVIEW_TEXT = "Đây là giọng đọc thử nghiệm. Kudenkudo Video Master Pro."

def preview_voice(
    text: str = _PREVIEW_TEXT,
    engine: str = "edge",
    voice: str = "vi-VN-HoaiMyNeural",
    output_file: str = None,
    **kwargs,
) -> str:
    """Tổng hợp 1 câu thử nghiệm → trả về đường dẫn file audio."""
    tmp_srt = tempfile.mktemp(suffix=".srt")
    with open(tmp_srt, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,000 --> 00:00:05,000\n" + text + "\n")

    if output_file is None:
        output_file = tempfile.mktemp(suffix=".mp3")

    run_voiceover(
        srt_file=tmp_srt,
        output_audio=output_file,
        engine=engine,
        voice=voice,
        log_fn=kwargs.get("log_fn", print),
        **{k: v for k, v in kwargs.items() if k != "log_fn"},
    )
    return output_file


async def preview_voice_async(
    text: str = _PREVIEW_TEXT,
    engine: str = "edge",
    voice: str = "vi-VN-HoaiMyNeural",
    rate: str = "+0%",
    output_file: str = None,
    **kwargs,
) -> str:
    """
    Async wrapper cho preview — chạy preview_voice trong executor
    để không block event loop.
    """
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        lambda: preview_voice(
            text=text,
            engine=engine,
            voice=voice,
            output_file=output_file,
            **kwargs,
        )
    )
    return result


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _rate_to_speed(rate: str) -> float:
    """Chuyển rate string Edge-TTS format sang speed float.
    "+10%" → 1.1 | "-20%" → 0.8 | "+0%" → 1.0
    """
    try:
        rate = rate.strip().replace("%", "")
        pct = float(rate)
        return round(1.0 + pct / 100.0, 3)
    except Exception:
        return 1.0