"""
pipeline.py — Điều phối toàn bộ quy trình 4 bước.
"""

from __future__ import annotations
import os, time, threading
from dataclasses import dataclass, field
from typing import Callable

from config import LANG_MAP
from step1_stt import run_stt
from step2_translate import run_translate
from step3_voiceover import run_voiceover
from step4_render import run_render, RenderOptions, SubtitleStyle, LogoOptions, TextWatermarkOptions, TextOverlayStyle, TextOverlayItem, AntiCopyrightOptions, BgmOptions


@dataclass
class PipelineConfig:
    video_path:    str
    output_dir:    str              = ""
    logo:          LogoOptions      = field(default_factory=LogoOptions)
    watermark:     TextWatermarkOptions = field(default_factory=TextWatermarkOptions)
    text_overlay_style: TextOverlayStyle       = field(default_factory=TextOverlayStyle)
    text_overlays:      list[TextOverlayItem]  = field(default_factory=list)
    bgm:           BgmOptions           = field(default_factory=BgmOptions)
    # STT
    whisper_model: str  = "base"
    whisper_prompt: str = ""
    lang_label:    str  = "Trung Quốc (zh-CN)"
    capitalize:    bool = True
    stt_preprocess: bool = True
    stt_smart_split: bool = True
    stt_max_words: int = 12
    stt_ai_correct: bool = False
    stt_min_silence_ms: int = 500
    stt_speech_pad_ms: int = 200
    stt_condition_prev: bool = False
    stt_engine: str = "whisper"   # "whisper" | "quan" (QUAN-Transcribe, chỉ tiếng Việt)
    hf_token:   str = ""
    # Translate
    engine:         str  = "gemini"
    gemini_key:     str  = ""
    gemini_model:   str  = "gemini-2.0-flash"
    ms_key:         str  = ""
    ms_region:      str  = "eastasia"
    deepseek_key:   str  = ""
    deepseek_model: str  = "deepseek-chat"
    m2m_model:      str  = "facebook/m2m100_418M"
    zipu_key:       str  = ""
    # Voice / TTS
    tts_engine:    str   = "edge"
    voice_id:      str   = "vi-VN-HoaiMyNeural"
    voice_speed:   str   = "+0%"
    tts_api_key:   str   = ""        # azure/elevenlabs/omnivoice key
    az_region:     str   = "eastasia"
    el_voice_id:   str   = ""
    el_model:      str   = "eleven_multilingual_v2"
    cosy_url:      str   = "http://localhost:9880"
    omni_voice:    str   = "vi-female-1"
    omni_url:      str   = ""
    omni_api_key:  str   = ""
    vits_model:    str   = ""
    vits_config:   str   = ""
    vits_speaker:  str   = "0"
    piper_model:   str   = ""
    piper_exe:     str   = "piper"
    piper_length:  float = 1.0
    # Style
    style:         SubtitleStyle = field(default_factory=SubtitleStyle)
    anti_copyright: AntiCopyrightOptions = field(default_factory=AntiCopyrightOptions)
    # Export
    keep_orig:       bool  = True
    keep_resolution: bool  = False
    separate_vocals: bool  = False
    demucs_model:    str   = "htdemucs"
    mix_ratio:     float = 0.4
    crf:           int   = 22
    preset:        str   = "fast"
    audio_bitrate: str   = "192k"
    bg_color:      str   = "3a3a3a"
    # Tools
    ffmpeg:        str   = "ffmpeg"
    ffprobe:       str   = "ffprobe"


@dataclass
class PipelineResult:
    success:        bool
    output_path:    str   = ""
    error:          str   = ""
    srt_raw:        str   = ""
    srt_translated: str   = ""
    voiceover_mp3:  str   = ""
    duration_s:     float = 0.0


class Pipeline:
    STEPS = ["STT", "Dịch thuật (Gemini)", "Voiceover", "Render 9:16"]

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self._cancel_event = threading.Event()
        self.on_log:      Callable[[str], None]            = print
        self.on_step:     Callable[[int, str], None]       = lambda i, s: None
        self.on_progress: Callable[[float], None]          = lambda p: None
        self.on_done:     Callable[[PipelineResult], None] = lambda r: None

    def cancel(self):
        self._cancel_event.set()

    def _cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def _base(self) -> str:
        name = os.path.splitext(os.path.basename(self.cfg.video_path))[0]
        d = self.cfg.output_dir.strip() or os.path.dirname(self.cfg.video_path)
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, name)

    def run(self) -> PipelineResult:
        self._cancel_event.clear()
        t0   = time.time()
        base = self._base()

        srt_raw = base + "_raw.srt"
        srt_vi  = base + "_vi.srt"
        vo_mp3  = base + "_voiceover.mp3"
        final   = base + "_FINAL_916.mp4"

        whisper_code, google_code = LANG_MAP.get(self.cfg.lang_label, ("zh", "zh-CN"))

        # Step 0 (tùy chọn): Tách lời & nhạc nền bằng Demucs (1 lần dùng chung cho cả STT lẫn Render)
        stt_source = self.cfg.video_path
        demucs_no_vocals = ""
        demucs_tmp_dir = None
        if getattr(self.cfg, "separate_vocals", False):
            self.on_log(f"[Demucs] 🎵 Đang tách giọng nói & nhạc nền gốc (model={self.cfg.demucs_model})...")
            try:
                import tempfile, shutil
                from engines.demucs_engine import extract_audio_from_video, separate_vocals as _demucs_sep
                demucs_tmp_dir = tempfile.mkdtemp(prefix="demucs_pipe_")
                ext_wav = extract_audio_from_video(self.cfg.video_path, ffmpeg=self.cfg.ffmpeg, log_fn=self.on_log)
                stems = _demucs_sep(ext_wav, output_dir=demucs_tmp_dir, model=self.cfg.demucs_model, log_fn=self.on_log)
                if stems.get("vocals") and os.path.exists(stems["vocals"]):
                    stt_source = stems["vocals"]
                    self.on_log("[Demucs] ✔ Sẽ chạy STT trên giọng nói sạch (vocals.wav).")
                if stems.get("no_vocals") and os.path.exists(stems["no_vocals"]):
                    demucs_no_vocals = stems["no_vocals"]
                    self.on_log("[Demucs] ✔ Sẽ giữ nhạc nền & SFX gốc (no_vocals.wav) khi Render.")
            except Exception as e:
                self.on_log(f"[Demucs] ⚠ Tách vocal thất bại ({e}) — tiếp tục dùng audio gốc.")

        # Step 1: STT
        self.on_step(0, self.STEPS[0])
        use_quan = self.cfg.stt_engine == "quan"
        try:
          if use_quan:
            import step1_quan
            step1_quan.run_quan_stt(
                stt_source, srt_raw,
                ffmpeg=self.cfg.ffmpeg,
                preprocess_audio=self.cfg.stt_preprocess,
                max_words_per_line=self.cfg.stt_max_words,
                min_silence_ms=self.cfg.stt_min_silence_ms,
                speech_pad_ms=self.cfg.stt_speech_pad_ms,
                hf_token=self.cfg.hf_token,
                log_fn=self.on_log, cancel_fn=self._cancelled,
            )
            detected = "vi"
          else:
            _, detected = run_stt(
                video_path    = stt_source,
                output_srt    = srt_raw,
                whisper_model = self.cfg.whisper_model,
                language      = None if whisper_code == "auto" else whisper_code,
                initial_prompt = self.cfg.whisper_prompt.strip() or None,
                preprocess_audio = self.cfg.stt_preprocess,
                ffmpeg        = self.cfg.ffmpeg,
                smart_split   = self.cfg.stt_smart_split,
                max_words_per_line = self.cfg.stt_max_words,
                condition_on_previous_text = self.cfg.stt_condition_prev,
                min_silence_duration_ms = self.cfg.stt_min_silence_ms,
                speech_pad_ms = self.cfg.stt_speech_pad_ms,
                ai_correct    = self.cfg.stt_ai_correct,
                ai_engine     = self.cfg.engine if self.cfg.engine in ("gemini", "deepseek") else "gemini",
                ai_key        = self.cfg.gemini_key if self.cfg.engine != "deepseek" else self.cfg.deepseek_key,
                ai_model      = self.cfg.gemini_model if self.cfg.engine != "deepseek" else self.cfg.deepseek_model,
                log_fn        = self.on_log,
                cancel_fn     = self._cancelled,
            )
        except Exception as e:
            return self._fail(f"STT: {e}")
        self.on_progress(0.25)

        # Step 2: Translate (Gemini)
        self.on_step(1, self.STEPS[1])
        src = google_code if google_code != "auto" else detected
        try:
          if use_quan:
            self.on_log("[Dịch] Nguồn đã là tiếng Việt (QUAN) — bỏ qua bước dịch.")
            with open(srt_raw, encoding="utf-8") as f:
                lines = f.read().split("\n")
            if self.cfg.capitalize:   # khối SRT: số thứ tự, thời gian, chữ, dòng trống
                lines[2::4] = [t[:1].upper() + t[1:] for t in lines[2::4]]
            with open(srt_vi, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
          else:
            run_translate(
                input_srt      = srt_raw,
                output_srt     = srt_vi,
                source_lang    = src,
                capitalize     = self.cfg.capitalize,
                engine         = self.cfg.engine,
                gemini_key     = self.cfg.gemini_key,
                gemini_model   = self.cfg.gemini_model,
                ms_key         = self.cfg.ms_key,
                ms_region      = self.cfg.ms_region,
                deepseek_key   = self.cfg.deepseek_key,
                deepseek_model = self.cfg.deepseek_model,
                m2m_model      = self.cfg.m2m_model,
                zipu_key       = self.cfg.zipu_key,
                log_fn         = self.on_log,
                cancel_fn      = self._cancelled,
                progress_fn    = lambda p: self.on_progress(0.25 + p * 0.25),
            )
        except Exception as e:
            return self._fail(f"Dịch: {e}")
        self.on_progress(0.50)

        # Step 3: Voiceover
        self.on_step(2, self.STEPS[2])
        try:
            c    = self.cfg
            eng  = c.tts_engine
            key  = c.tts_api_key
            run_voiceover(
                srt_file       = srt_vi,
                output_audio   = vo_mp3,
                engine         = eng,
                voice          = (c.omni_voice if eng == "omnivoice" else c.voice_id),
                rate           = c.voice_speed,
                az_key         = key if eng == "azure"       else "",
                az_region      = c.az_region,
                az_voice       = c.voice_id,
                el_key         = key if eng == "elevenlabs"  else "",
                el_voice_id    = c.el_voice_id or c.voice_id,
                el_model       = c.el_model,
                cosy_url       = c.cosy_url,
                cosy_voice     = c.voice_id,
                omni_key       = key if eng == "omnivoice"   else "",
                omni_voice     = c.omni_voice,
                **({"omnivoice_url": c.omni_url, "omnivoice_key": c.omni_api_key}
                   if eng == "omnivoice" and c.omni_url else {}),
                vits_model     = c.vits_model,
                vits_config    = c.vits_config,
                vits_speaker   = c.vits_speaker,
                piper_model    = c.piper_model,
                piper_exe      = c.piper_exe,
                piper_length   = c.piper_length,
                vieneu_ref     = key if eng == "vieneu"      else "",
                log_fn         = self.on_log,
                cancel_fn      = self._cancelled,
                progress_fn    = lambda p: self.on_progress(0.50 + p * 0.25),
            )
        except Exception as e:
            return self._fail(f"Voiceover: {e}")
        self.on_progress(0.75)

        # Step 3b: Karaoke timing (tuỳ chọn, chỉ chạy khi bật self.cfg.style.karaoke)
        karaoke_words: dict = {}
        if self.cfg.style.karaoke:
            self.on_log("[Karaoke] Đang phân tích timing từng từ...")
            try:
                import karaoke_align
                karaoke_words = karaoke_align.build_karaoke_words(
                    srt_vi, vo_mp3, whisper_model=self.cfg.whisper_model,
                    log_fn=self.on_log, cancel_fn=self._cancelled,
                )
            except Exception as e:
                self.on_log(f"⚠ Lỗi phân tích karaoke: {e} — render phụ đề bình thường (không có hiệu ứng).")
                self.cfg.style.karaoke = False

        # Step 4: Render 9:16
        self.on_step(3, self.STEPS[3])
        opts = RenderOptions(
            video_path    = self.cfg.video_path,
            srt_path      = srt_vi,
            audio_path    = vo_mp3,
            output_path   = final,
            logo          = self.cfg.logo,
            watermark     = self.cfg.watermark,
            text_overlay_style = self.cfg.text_overlay_style,
            text_overlays      = self.cfg.text_overlays,
            style         = self.cfg.style,
            anti_copyright = self.cfg.anti_copyright,
            bgm           = self.cfg.bgm,
            karaoke_words = karaoke_words,
            keep_orig     = self.cfg.keep_orig,
            keep_resolution = self.cfg.keep_resolution,
            separate_vocals = (self.cfg.separate_vocals and not demucs_no_vocals),
            demucs_model    = self.cfg.demucs_model,
            pre_separated_bg_audio = demucs_no_vocals,
            mix_ratio     = self.cfg.mix_ratio,
            crf           = self.cfg.crf,
            preset        = self.cfg.preset,
            audio_bitrate = self.cfg.audio_bitrate,
            bg_color      = self.cfg.bg_color,
            ffmpeg        = self.cfg.ffmpeg,
            ffprobe       = self.cfg.ffprobe,
        )
        try:
            run_render(
                opts        = opts,
                log_fn      = self.on_log,
                cancel_fn   = self._cancelled,
                progress_fn = lambda p: self.on_progress(0.75 + p * 0.25),
            )
        except Exception as e:
            return self._fail(f"Render: {e}")
        finally:
            if demucs_tmp_dir and os.path.isdir(demucs_tmp_dir):
                try:
                    import shutil as _sh
                    _sh.rmtree(demucs_tmp_dir, ignore_errors=True)
                except Exception:
                    pass

        self.on_progress(1.0)
        elapsed = time.time() - t0
        self.on_log(f"🎉 HOÀN TẤT trong {elapsed:.0f}s → {final}")

        result = PipelineResult(
            success=True, output_path=final,
            srt_raw=srt_raw, srt_translated=srt_vi,
            voiceover_mp3=vo_mp3, duration_s=elapsed,
        )
        self.on_done(result)
        return result

    def _fail(self, msg: str) -> PipelineResult:
        self.on_log(f"❌ LỖI: {msg}")
        r = PipelineResult(success=False, error=msg)
        self.on_done(r)
        return r

    def run_async(self) -> threading.Thread:
        t = threading.Thread(target=self.run, daemon=True)
        t.start()
        return t
