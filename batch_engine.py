"""
batch_engine.py — Bộ điều phối và xử lý video hàng loạt thông minh (Bulk Automation Engine).

Hỗ trợ 3 chế độ xử lý hàng loạt:
  1. Full Pipeline: STT -> Dịch AI -> TTS Lồng tiếng -> Render 9:16 (+ Subtitle Effects + Anti-Copyright)
  2. Anti-Copyright Reup: Lách bản quyền (Lật, Zoom, Tốc độ, Lệch màu, Noise, Pitch) & Render 9:16 siêu tốc
  3. Subtitle Burn-in: Tự quét SRT cùng tên bên cạnh video -> Render 9:16 theo mẫu CapCut

Cung cấp:
  - Quét thư mục tự động (lọc định dạng video, bỏ qua video thành phẩm cũ)
  - Hàng đợi an toàn (bỏ qua file lỗi, tiếp tục file kế tiếp)
  - Theo dõi tiến độ từng file và tiến độ tổng thể kèm ước tính thời gian ETA
  - Khả năng tạm dừng, huỷ an toàn
"""

from __future__ import annotations
import os, sys, time, threading
from dataclasses import dataclass, field
from typing import Callable, Optional

from step4_render import (
    run_render, RenderOptions, SubtitleStyle, AntiCopyrightOptions, BgmOptions,
    LogoOptions, TextWatermarkOptions, TextOverlayStyle, TextOverlayItem,
    _get_duration
)
from pipeline import PipelineConfig, Pipeline, PipelineResult

SUPPORTED_VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts")
OUTPUT_EXCLUDE_SUFFIXES = ("_final_916.mp4", "_anticp.mp4", "_916.mp4", "_out.mp4")


class BatchMode:
    FULL_PIPELINE   = "full_pipeline"    # STT + Dịch + Voice + Sub
    ANTI_COPYRIGHT  = "anti_copyright"   # Lách bản quyền + Reup
    SUB_BURNIN      = "sub_burnin"       # Ghép SRT sẵn có


@dataclass
class BatchItem:
    index:        int
    video_path:   str
    filename:     str
    status:       str   = "pending"   # pending | running | done | error | cancelled
    progress:     float = 0.0         # 0.0 -> 1.0
    step_name:    str   = "Chờ xử lý"
    output_path:  str   = ""
    error_msg:    str   = ""
    elapsed_s:    float = 0.0
    duration_s:   float = 0.0


@dataclass
class BatchSummary:
    total:       int   = 0
    completed:   int   = 0
    failed:      int   = 0
    cancelled:   int   = 0
    total_time_s: float = 0.0
    output_files: list[str] = field(default_factory=list)


def scan_video_files(folder_path: str, recursive: bool = False) -> list[str]:
    """Quét tìm tất cả các file video hợp lệ trong thư mục.
    Tự động loại bỏ các file video xuất thành phẩm để tránh render lặp."""
    if not os.path.isdir(folder_path):
        return []
    results = []
    if recursive:
        for root, _, files in os.walk(folder_path):
            for f in files:
                low = f.lower()
                if low.endswith(SUPPORTED_VIDEO_EXTS) and not any(low.endswith(s) for s in OUTPUT_EXCLUDE_SUFFIXES):
                    results.append(os.path.join(root, f))
    else:
        for f in os.listdir(folder_path):
            p = os.path.join(folder_path, f)
            if os.path.isfile(p):
                low = f.lower()
                if low.endswith(SUPPORTED_VIDEO_EXTS) and not any(low.endswith(s) for s in OUTPUT_EXCLUDE_SUFFIXES):
                    results.append(p)
    return sorted(results)


class BatchRunner:
    """Quản lý thực thi hàng đợi video hàng loạt."""

    def __init__(
        self,
        mode: str,
        items: list[BatchItem],
        output_dir: str = "",
        pipeline_cfg_base: Optional[PipelineConfig] = None,
        anti_cp_opts: Optional[AntiCopyrightOptions] = None,
        subtitle_style: Optional[SubtitleStyle] = None,
        logo_opts: Optional[LogoOptions] = None,
        watermark_opts: Optional[TextWatermarkOptions] = None,
        bg_color: str = "3a3a3a",
        crf: int = 22,
        preset: str = "fast",
        keep_orig_audio: bool = True,
        mix_ratio: float = 0.4,
        bgm_opts: Optional[BgmOptions] = None,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        channel_preset: str = "",
    ):
        self.mode = mode
        self.items = items
        self.output_dir = output_dir.strip()
        self.pipeline_cfg_base = pipeline_cfg_base
        self.anti_cp_opts = anti_cp_opts or AntiCopyrightOptions()
        self.subtitle_style = subtitle_style or SubtitleStyle()
        self.logo_opts = logo_opts or LogoOptions()
        self.watermark_opts = watermark_opts or TextWatermarkOptions()
        self.bgm_opts = bgm_opts or BgmOptions()
        self.bg_color = bg_color.lstrip("#") or "3a3a3a"
        self.crf = crf
        self.preset = preset
        self.keep_orig_audio = keep_orig_audio
        self.mix_ratio = mix_ratio
        self.ffmpeg = ffmpeg_path
        self.ffprobe = ffprobe_path
        self.channel_preset = channel_preset.strip()
        if self.channel_preset:
            self._apply_channel_preset(self.channel_preset)

        self._cancel_flag = False
        self._is_running = False
        self._thread: Optional[threading.Thread] = None
        self._current_item: Optional[BatchItem] = None

        # Callbacks
        self.on_log:           Callable[[str], None]              = print
        self.on_item_update:   Callable[[BatchItem], None]        = lambda item: None
        self.on_overall_progress: Callable[[float, str], None]    = lambda pct, eta: None
        self.on_complete:      Callable[[BatchSummary], None]     = lambda summary: None

    def _apply_channel_preset(self, preset_name: str):
        """Áp dụng 1-click Profile Kênh từ channel_presets.json vào BatchRunner."""
        try:
            import channel_presets
            p = channel_presets.get_preset(preset_name)
            if not p:
                return
            self.subtitle_style = SubtitleStyle(
                font_name=p.get("font_name", self.subtitle_style.font_name),
                font_size=int(p.get("font_size", self.subtitle_style.font_size)),
                bold=bool(p.get("bold", self.subtitle_style.bold)),
                primary_color=p.get("primary_color", self.subtitle_style.primary_color),
                outline_color=p.get("outline_color", self.subtitle_style.outline_color),
                shadow=int(p.get("shadow", self.subtitle_style.shadow)),
                outline=int(p.get("outline_w", self.subtitle_style.outline)),
                alignment=int(p.get("alignment", self.subtitle_style.alignment)),
                margin_v=int(p.get("margin_v", self.subtitle_style.margin_v)),
            )
            self.logo_opts = LogoOptions(
                path=p.get("logo_path", self.logo_opts.path),
                scale=float(p.get("logo_scale", self.logo_opts.scale)),
                position=p.get("logo_position", self.logo_opts.position),
                margin_y=int(p.get("logo_margin_y", self.logo_opts.margin_y)),
            )
            self.watermark_opts = TextWatermarkOptions(
                text=p.get("watermark_text", self.watermark_opts.text),
                font_path=p.get("watermark_font", self.watermark_opts.font_path),
                font_size=int(p.get("watermark_size", self.watermark_opts.font_size)),
                color=str(p.get("watermark_color", self.watermark_opts.color)).lstrip("#"),
                opacity=float(p.get("watermark_opacity", self.watermark_opts.opacity)),
                position=p.get("watermark_position", self.watermark_opts.position),
                box=bool(p.get("watermark_box", self.watermark_opts.box)),
            )
            self.anti_cp_opts = AntiCopyrightOptions(
                enabled=bool(p.get("anti_cp_enabled", False)),
                hflip=bool(p.get("anti_cp_hflip", False)),
                zoom=float(p.get("anti_cp_zoom", 0.0)),
                speed=float(p.get("anti_cp_speed", 1.0)),
                color_shift=bool(p.get("anti_cp_color", False)),
                noise=bool(p.get("anti_cp_noise", False)),
                pitch_shift=float(p.get("anti_cp_pitch", 0.0)),
            )
            self.bg_color = str(p.get("bg_color", self.bg_color)).lstrip("#") or "3a3a3a"
            if "keep_orig_audio" in p:
                self.keep_orig_audio = bool(p["keep_orig_audio"])
            if "mix_ratio" in p:
                self.mix_ratio = float(p["mix_ratio"])
            if self.pipeline_cfg_base is not None:
                if "tts_engine" in p: self.pipeline_cfg_base.tts_engine = p["tts_engine"]
                if "voice_id" in p: self.pipeline_cfg_base.voice_id = p["voice_id"]
                if "voice_speed" in p: self.pipeline_cfg_base.voice_speed = p["voice_speed"]
                if "separate_vocals" in p: self.pipeline_cfg_base.separate_vocals = bool(p["separate_vocals"])
                if "demucs_model" in p: self.pipeline_cfg_base.demucs_model = p["demucs_model"]
        except Exception:
            pass

    def cancel(self):
        """Yêu cầu huỷ toàn bộ hàng đợi batch."""
        self._cancel_flag = True

    def is_running(self) -> bool:
        return self._is_running

    def _determine_output_path(self, video_path: str, suffix: str = "_FINAL_916.mp4") -> str:
        base_name = os.path.splitext(os.path.basename(video_path))[0]
        out_folder = self.output_dir if self.output_dir else os.path.dirname(video_path)
        os.makedirs(out_folder, exist_ok=True)
        return os.path.join(out_folder, f"{base_name}{suffix}")

    def run(self):
        """Thực thi tuần tự từng video trong danh sách."""
        self._cancel_flag = False
        self._is_running = True
        total = len(self.items)
        summary = BatchSummary(total=total)
        start_time_all = time.time()

        self.on_log(f"🚀 BẮT ĐẦU BATCH: Tổng cộng {total} video (Chế độ: {self.mode})")

        completed_times: list[float] = []

        for idx, item in enumerate(self.items):
            if self._cancel_flag:
                item.status = "cancelled"
                item.step_name = "Đã huỷ"
                self.on_item_update(item)
                summary.cancelled += 1
                continue

            self._current_item = item
            item.status = "running"
            item.progress = 0.0
            item.step_name = "Bắt đầu..."
            self.on_item_update(item)

            item_start_time = time.time()
            self.on_log(f"\n=======================================================")
            self.on_log(f"▶ [{idx+1}/{total}] Đang xử lý: {item.filename}")
            self.on_log(f"=======================================================")

            # Tính toán ETA tổng thể
            if completed_times:
                avg_time = sum(completed_times) / len(completed_times)
                remaining_items = total - idx
                eta_s = int(avg_time * remaining_items)
                eta_str = f"{eta_s // 60:02d}:{eta_s % 60:02d}"
            else:
                eta_str = "--:--"

            overall_pct = idx / total
            self.on_overall_progress(overall_pct, eta_str)

            try:
                # Xử lý theo từng chế độ
                if self.mode == BatchMode.FULL_PIPELINE:
                    out_path = self._process_full_pipeline(item)
                elif self.mode == BatchMode.ANTI_COPYRIGHT:
                    out_path = self._process_anti_copyright(item)
                elif self.mode == BatchMode.SUB_BURNIN:
                    out_path = self._process_sub_burnin(item)
                else:
                    raise ValueError(f"Chế độ không hợp lệ: {self.mode}")

                item_dur = time.time() - item_start_time
                completed_times.append(item_dur)

                item.status = "done"
                item.progress = 1.0
                item.step_name = "✅ Xong"
                item.output_path = out_path
                item.elapsed_s = item_dur
                self.on_item_update(item)

                summary.completed += 1
                summary.output_files.append(out_path)
                self.on_log(f"✅ Hoàn tất [{idx+1}/{total}] trong {item_dur:.1f}s → {out_path}")

            except Exception as e:
                item_dur = time.time() - item_start_time
                item.status = "error"
                item.step_name = "❌ Lỗi"
                item.error_msg = str(e)
                item.elapsed_s = item_dur
                self.on_item_update(item)

                summary.failed += 1
                self.on_log(f"❌ Thất bại [{idx+1}/{total}]: {e}")
                # Không dừng cả batch: tiếp tục video kế tiếp

        # Tổng kết batch
        summary.total_time_s = time.time() - start_time_all
        self._is_running = False
        self._current_item = None
        self.on_overall_progress(1.0, "00:00")

        self.on_log(f"\n=======================================================")
        self.on_log(f"🏁 BATCH KẾT THÚC trong {summary.total_time_s:.1f}s")
        self.on_log(f"   • Tổng số:   {summary.total}")
        self.on_log(f"   • Thành công: {summary.completed} ✅")
        self.on_log(f"   • Thất bại:   {summary.failed} ❌")
        if summary.cancelled > 0:
            self.on_log(f"   • Đã huỷ:    {summary.cancelled} ⏸")
        self.on_log(f"=======================================================")

        self.on_complete(summary)

    def _process_full_pipeline(self, item: BatchItem) -> str:
        """Xử lý toàn bộ quy trình: STT -> Dịch AI -> TTS -> Render 9:16."""
        out_folder = self.output_dir if self.output_dir else os.path.dirname(item.video_path)
        base_cfg = self.pipeline_cfg_base or PipelineConfig(video_path=item.video_path)

        cfg = PipelineConfig(
            video_path=item.video_path,
            output_dir=out_folder,
            logo=self.logo_opts,
            watermark=self.watermark_opts,
            whisper_model=base_cfg.whisper_model,
            whisper_prompt=base_cfg.whisper_prompt,
            lang_label=base_cfg.lang_label,
            capitalize=base_cfg.capitalize,
            engine=base_cfg.engine,
            gemini_key=base_cfg.gemini_key,
            gemini_model=base_cfg.gemini_model,
            ms_key=base_cfg.ms_key,
            ms_region=base_cfg.ms_region,
            deepseek_key=base_cfg.deepseek_key,
            deepseek_model=base_cfg.deepseek_model,
            m2m_model=base_cfg.m2m_model,
            zipu_key=base_cfg.zipu_key,
            tts_engine=base_cfg.tts_engine,
            voice_id=base_cfg.voice_id,
            voice_speed=base_cfg.voice_speed,
            tts_api_key=base_cfg.tts_api_key,
            az_region=base_cfg.az_region,
            el_voice_id=base_cfg.el_voice_id,
            el_model=base_cfg.el_model,
            cosy_url=base_cfg.cosy_url,
            omni_voice=base_cfg.omni_voice,
            vits_model=base_cfg.vits_model,
            vits_config=base_cfg.vits_config,
            vits_speaker=base_cfg.vits_speaker,
            piper_model=base_cfg.piper_model,
            piper_exe=base_cfg.piper_exe,
            piper_length=base_cfg.piper_length,
            style=self.subtitle_style,
            anti_copyright=self.anti_cp_opts,
            bgm=self.bgm_opts,
            keep_orig=self.keep_orig_audio,
            separate_vocals=getattr(self.pipeline_cfg_base, "separate_vocals", False) if self.pipeline_cfg_base else False,
            demucs_model=getattr(self.pipeline_cfg_base, "demucs_model", "htdemucs") if self.pipeline_cfg_base else "htdemucs",
            mix_ratio=self.mix_ratio,
            crf=self.crf,
            preset=self.preset,
            bg_color=self.bg_color,
            ffmpeg=self.ffmpeg,
            ffprobe=self.ffprobe,
        )

        pipe = Pipeline(cfg)
        pipe.on_log = self.on_log

        def _step_cb(step_idx, step_name):
            item.step_name = step_name
            self.on_item_update(item)

        def _prog_cb(p):
            item.progress = p
            self.on_item_update(item)

        pipe.on_step = _step_cb
        pipe.on_progress = _prog_cb

        result = pipe.run()
        if not result.success:
            raise RuntimeError(result.error)
        return result.output_path

    def _process_anti_copyright(self, item: BatchItem) -> str:
        """Chế độ Reup siêu tốc: Áp dụng Anti-Copyright Engine & Render sang 9:16."""
        out_path = self._determine_output_path(item.video_path, suffix="_ANTICOPYRIGHT_916.mp4")

        item.step_name = "Lách bản quyền & Render"
        self.on_item_update(item)

        opts = RenderOptions(
            video_path=item.video_path,
            output_path=out_path,
            logo=self.logo_opts,
            watermark=self.watermark_opts,
            anti_copyright=self.anti_cp_opts,
            bgm=self.bgm_opts,
            keep_orig=True,
            crf=self.crf,
            preset=self.preset,
            bg_color=self.bg_color,
            ffmpeg=self.ffmpeg,
            ffprobe=self.ffprobe,
        )

        def _prog_cb(p):
            item.progress = p
            self.on_item_update(item)

        run_render(
            opts=opts,
            log_fn=self.on_log,
            cancel_fn=lambda: self._cancel_flag,
            progress_fn=_prog_cb,
        )
        return out_path

    def _process_sub_burnin(self, item: BatchItem) -> str:
        """Ghép phụ đề SRT có sẵn vào video (tự dò SRT cùng tên)."""
        video_dir = os.path.dirname(item.video_path)
        base_name = os.path.splitext(os.path.basename(item.video_path))[0]
        possible_srts = [
            os.path.join(video_dir, f"{base_name}.srt"),
            os.path.join(video_dir, f"{base_name}_vi.srt"),
            os.path.join(video_dir, f"{base_name}.vi.srt"),
        ]
        srt_path = ""
        for s in possible_srts:
            if os.path.isfile(s):
                srt_path = s
                break

        if not srt_path:
            self.on_log(f"⚠ Không tìm thấy file SRT tương ứng cho {item.filename} — render không phụ đề.")

        out_path = self._determine_output_path(item.video_path, suffix="_SUB_916.mp4")
        item.step_name = "Ghép phụ đề & Render"
        self.on_item_update(item)

        opts = RenderOptions(
            video_path=item.video_path,
            srt_path=srt_path,
            output_path=out_path,
            style=self.subtitle_style,
            logo=self.logo_opts,
            watermark=self.watermark_opts,
            anti_copyright=self.anti_cp_opts,
            bgm=self.bgm_opts,
            keep_orig=self.keep_orig_audio,
            separate_vocals=getattr(self.pipeline_cfg_base, "separate_vocals", False) if self.pipeline_cfg_base else False,
            demucs_model=getattr(self.pipeline_cfg_base, "demucs_model", "htdemucs") if self.pipeline_cfg_base else "htdemucs",
            mix_ratio=self.mix_ratio,
            crf=self.crf,
            preset=self.preset,
            bg_color=self.bg_color,
            ffmpeg=self.ffmpeg,
            ffprobe=self.ffprobe,
        )

        def _prog_cb(p):
            item.progress = p
            self.on_item_update(item)

        run_render(
            opts=opts,
            log_fn=self.on_log,
            cancel_fn=lambda: self._cancel_flag,
            progress_fn=_prog_cb,
        )
        return out_path

    def start_async(self) -> threading.Thread:
        """Chạy batch trên một thread nền độc lập."""
        t = threading.Thread(target=self.run, daemon=True)
        self._thread = t
        t.start()
        return t
