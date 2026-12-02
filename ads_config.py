"""
ads_config.py — Cấu hình banner tài trợ tĩnh trong app.

QUAN TRỌNG: App desktop KHÔNG nhúng Google AdSense trực tiếp.
AdSense chỉ chạy hợp lệ trên website crawl được — nhúng vào app
đóng gói .exe vi phạm chính sách Invalid Traffic của Google và
có thể bị khoá tài khoản AdSense vĩnh viễn.

Thay vào đó, app hiển thị MỘT banner tĩnh tự host (ảnh + link),
banner này dẫn người dùng ra trang landing page riêng — nơi
AdSense thật được đặt đúng chuẩn. Vòng kiếm tiền thực tế xảy ra
ở phía website, không phải trong app.

Cấu trúc:
  - banner_image: đường dẫn ảnh banner (PNG/JPG, ~728x90 hoặc 300x60)
  - banner_url:    URL landing page khi click vào banner
  - enabled:       người dùng có thể tắt banner trong tab Config
"""

from __future__ import annotations
import os, json
from typing import Callable

_SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
_ADS_CONFIG  = os.path.join(_SCRIPT_DIR, "ads_config.json")

DEFAULT_ADS_CFG = {
    "enabled":      True,
    "banner_image": os.path.join(_SCRIPT_DIR, "assets", "sponsor_banner.png"),
    "banner_url":   "https://kudenkudo.com/?ref=app_banner",
    # Vị trí: "topbar" (cạnh nút Light/Dark) hoặc "statusbar" (chân app)
    "position":     "topbar",
}


def load_ads_config() -> dict:
    cfg = dict(DEFAULT_ADS_CFG)
    if os.path.exists(_ADS_CONFIG):
        try:
            with open(_ADS_CONFIG, encoding="utf-8") as f:
                saved = json.load(f)
            cfg.update(saved)
        except Exception:
            pass
    return cfg


def save_ads_config(cfg: dict) -> None:
    with open(_ADS_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def open_landing_page(url: str = "", log_fn: Callable[[str], None] = print) -> None:
    """Mở landing page bằng browser mặc định của hệ thống."""
    import webbrowser
    cfg = load_ads_config()
    target = url or cfg.get("banner_url", "")
    if not target:
        log_fn("[ADS] Không có URL banner để mở.")
        return
    try:
        webbrowser.open(target)
        log_fn(f"[ADS] Đã mở: {target}")
    except Exception as e:
        log_fn(f"[ADS] Lỗi mở trình duyệt: {e}")
