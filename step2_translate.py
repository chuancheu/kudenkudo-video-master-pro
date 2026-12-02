"""
step2_translate.py — Bước 2: Dịch phụ đề đa engine

Hỗ trợ:
  1. Gemini API     (google-generativeai hoặc google-genai)
  2. Microsoft Translator (Azure Cognitive Services)
  3. DeepSeek API   (REST)
  5. Zitrus/Zipu    (zipu.ai REST)
  6. Google Translate (deep_translator, fallback miễn phí)

CLI:
  python step2_translate.py raw.srt --engine gemini   -k AIza...
  python step2_translate.py raw.srt --engine microsoft -k <key> --az-region eastasia
  python step2_translate.py raw.srt --engine deepseek  -k sk-...
  python step2_translate.py raw.srt --engine zipu      -k <key>
  python step2_translate.py raw.srt --engine google
"""
from __future__ import annotations
import json, os, shutil, time, re, urllib.request, urllib.error
import pysubs2
from typing import Callable

BATCH_SIZE  = 25
MAX_RETRIES = 4

# ── Engine availability check ────────────────────────────────────────────────
def _check_imports():
    avail = {}
    # Gemini — chỉ hỗ trợ google-genai (package mới, thay thế google-generativeai đã deprecated)
    # Cài: pip install google-genai
    try:
        from google import genai as _g; avail["gemini"] = ("new", _g)
    except ImportError:
        avail["gemini"] = None
    # Google Translate fallback
    try:
        from deep_translator import GoogleTranslator as _gt
        avail["google"] = _gt
    except ImportError:
        avail["google"] = None

_AVAIL = _check_imports()

ENGINES = ["gemini", "microsoft", "deepseek", "zipu", "google"]
ENGINE_LABELS = {
    "gemini":    "Gemini AI (Google)",
    "microsoft": "Microsoft Translator",
    "deepseek":  "DeepSeek AI",
    "zipu":      "Zipu AI",
    "google":    "Google Translate (miễn phí)",
}


# ── Helpers ──────────────────────────────────────────────────────────────────
def _postprocess(text: str, capitalize: bool) -> str:
    text = (text
            .replace("。", ".").replace("，", ",")
            .replace("？", "?").replace("！", "!")
            .replace("：", ":").replace("…", "...")
            .strip())
    if capitalize and text:
        text = text[0].upper() + text[1:]
    return text


def _parse_json_array(raw: str, expected: int) -> list[str]:
    """Parse JSON array từ response, xử lý mọi kiểu markdown wrapper."""
    clean = raw.strip()
    clean = re.sub(r"^```(?:json)?\s*", "", clean)
    clean = re.sub(r"\s*```$", "", clean)
    # Tìm array [...] đầu tiên
    m = re.search(r"\[.*\]", clean, re.DOTALL)
    if m:
        clean = m.group(0)
    try:
        parsed = json.loads(clean)
        if isinstance(parsed, list) and len(parsed) == expected:
            return [str(x).strip() for x in parsed]
    except json.JSONDecodeError:
        pass
    # Fallback: tách dòng
    lines = [l.strip().strip('"').strip("'").rstrip(",")
             for l in clean.splitlines() if l.strip()]
    if len(lines) == expected:
        return lines
    return []


def _build_prompt(texts: list[str], src: str, style: str = "standard", is_first_batch: bool = False) -> str:
    numbered = "\n".join(f"{i+1}. {t}" for i, t in enumerate(texts))
    style_instruction = ""
    if style == "viral_hook":
        if is_first_batch:
            style_instruction = (
                "ĐẶC BIỆT: Câu đầu tiên (dòng 1) PHẢI được viết lại thành một câu mở đầu giật gân (Viral Hook 3 giây đầu) "
                "kích thích tò mò cực độ cho người xem TikTok/Shorts, ngắn gọn và cuốn hút! "
                "Các câu sau dịch tự nhiên, chuẩn văn phong đời thường hiện đại. "
            )
        else:
            style_instruction = "Dịch tự nhiên, chuẩn văn phong đời thường ngắn gọn, cuốn hút. "
    elif style == "concise":
        style_instruction = (
            "YÊU CẦU: Rút gọn tối đa, cắt bỏ từ đệm thừa thãi, mỗi câu ngắn gọn dưới 8-10 từ để người thuyết minh đọc nhanh, "
            "dồn dập, cuốn hút chuẩn phong cách TikTok/Shorts. "
        )
    elif style == "storytelling":
        style_instruction = (
            "YÊU CẦU: Dịch theo văn phong kể chuyện kịch tính, lôi cuốn, tạo sự hồi hộp và cao trào cảm xúc như phim tài liệu hoặc review phim. "
        )
    elif style == "humorous":
        style_instruction = (
            "YÊU CẦU: Dịch theo văn phong hài hước, dí dỏm, châm biếm nhẹ nhàng, sử dụng các từ ngữ trending mạng xã hội của giới trẻ Việt Nam. "
        )

    return (
        f"Translate the following lines from {src} to Vietnamese (Tiếng Việt). "
        f"{style_instruction}"
        f"Keep original tone and emotion. "
        f"Return ONLY a JSON array of strings in the same order, no explanation.\n\n"
        f"{numbered}"
    )


# ── Engine: Gemini ────────────────────────────────────────────────────────────
def _translate_gemini(
    texts: list[str], src: str,
    api_key: str, model: str,
    log_fn: Callable,
    style: str = "standard",
    is_first_batch: bool = False,
) -> list[str]:
    _, genai = _AVAIL.get("gemini") or (None, None)
    if genai is None:
        raise RuntimeError(
            "Chưa cài google-genai. Chạy: pip install google-genai\n"
            "(Package google-generativeai cũ đã bị deprecated và không còn được hỗ trợ)"
        )

    client   = genai.Client(api_key=api_key)
    prompt   = _build_prompt(texts, src, style=style, is_first_batch=is_first_batch)
    response = client.models.generate_content(model=model, contents=prompt)
    raw      = response.text
    result   = _parse_json_array(raw, len(texts))
    return result if result else texts


# ── Engine: Microsoft Translator ──────────────────────────────────────────────
def _translate_microsoft(
    texts: list[str], src: str,
    api_key: str, region: str = "eastasia",
    log_fn: Callable = print,
) -> list[str]:
    """
    Azure Cognitive Services Translator v3.
    Cần: api_key từ Azure portal, region (vd: eastasia, southeastasia).
    Pip: không cần SDK, dùng REST trực tiếp.
    """
    # Chuẩn hoá source lang: zh-CN → zh-Hans
    src_map = {
        "zh-CN": "zh-Hans", "zh": "zh-Hans",
        "zh-TW": "zh-Hant", "ja": "ja", "ko": "ko",
        "en": "en", "fr": "fr", "de": "de",
    }
    src_ms = src_map.get(src, src.split("-")[0])

    url = "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&to=vi"
    if src_ms:
        url += f"&from={src_ms}"

    payload = json.dumps([{"text": t} for t in texts]).encode("utf-8")
    headers = {
        "Ocp-Apim-Subscription-Key": api_key,
        "Ocp-Apim-Subscription-Region": region,
        "Content-Type": "application/json; charset=UTF-8",
    }

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return [item["translations"][0]["text"] for item in data]
        except Exception as e:
            if attempt == MAX_RETRIES - 1:
                raise RuntimeError(f"Microsoft Translator lỗi: {e}")
            time.sleep(2 * (attempt + 1))
    return texts


# ── Engine: DeepSeek ──────────────────────────────────────────────────────────
def _translate_deepseek(
    texts: list[str], src: str,
    api_key: str,
    model: str = "deepseek-chat",
    log_fn: Callable = print,
    style: str = "standard",
    is_first_batch: bool = False,
) -> list[str]:
    """
    DeepSeek Chat API — tương thích OpenAI format.
    Pip: không cần SDK, dùng REST.
    """
    url     = "https://api.deepseek.com/chat/completions"
    prompt  = _build_prompt(texts, src, style=style, is_first_batch=is_first_batch)
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system",
             "content": "You are a professional translator. Always return valid JSON arrays."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 4096,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    for attempt in range(MAX_RETRIES):
        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=30) as resp:
                data    = json.loads(resp.read().decode("utf-8"))
            raw     = data["choices"][0]["message"]["content"]
            result  = _parse_json_array(raw, len(texts))
            return result if result else texts
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if attempt == MAX_RETRIES - 1:
                raise RuntimeError(f"DeepSeek lỗi HTTP {e.code}: {body[:200]}")
        except Exception as e:
            if attempt == MAX_RETRIES - 1:
                raise RuntimeError(f"DeepSeek lỗi: {e}")
        time.sleep(2 * (attempt + 1))
    return texts


# ── Engine: Zipu AI ───────────────────────────────────────────────────────────
def _translate_zipu(
    texts: list[str], src: str,
    api_key: str,
    log_fn: Callable = print,
) -> list[str]:
    """
    Zipu AI Translation API.
    Endpoint: https://api.zipu.ai/v1/translate (REST).
    """
    src_map = {"zh-CN": "zh", "zh": "zh"}
    src_code = src_map.get(src, src.split("-")[0])

    url     = "https://api.zipu.ai/v1/translate"
    results = []

    for text in texts:
        payload = json.dumps({
            "text": text,
            "source": src_code,
            "target": "vi",
        }).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        for attempt in range(MAX_RETRIES):
            try:
                req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                translated = (data.get("translation")
                              or data.get("result")
                              or data.get("text")
                              or text)
                results.append(str(translated))
                break
            except Exception as e:
                if attempt == MAX_RETRIES - 1:
                    log_fn(f"[DỊCH] ⚠ Zipu lỗi: {e} — giữ nguyên câu")
                    results.append(text)
                time.sleep(1.5 * (attempt + 1))
    return results


# ── Engine: Google Translate (fallback) ───────────────────────────────────────
def _translate_google(
    texts: list[str], src: str,
    log_fn: Callable = print,
) -> list[str]:
    gt = _AVAIL.get("google")
    if gt is None:
        raise RuntimeError("Chưa cài deep-translator. Chạy: pip install deep-translator")
    translator = gt(source=src, target="vi")
    results = []
    for text in texts:
        for attempt in range(MAX_RETRIES):
            try:
                results.append(translator.translate(text) or text)
                break
            except Exception:
                if attempt == MAX_RETRIES - 1:
                    results.append(text)
                time.sleep(1.5 * (attempt + 1))
    return results


# ── Dispatch ──────────────────────────────────────────────────────────────────
def _translate_batch(
    engine: str,
    texts: list[str],
    src: str,
    api_key: str,
    az_region: str,
    gemini_model: str,
    deepseek_model: str,
    log_fn: Callable = print,
    style: str = "standard",
    is_first_batch: bool = False,
) -> list[str]:
    if engine == "gemini":
        return _translate_gemini(texts, src, api_key, gemini_model, log_fn, style=style, is_first_batch=is_first_batch)
    elif engine == "microsoft":
        return _translate_microsoft(texts, src, api_key, az_region, log_fn)
    elif engine == "deepseek":
        return _translate_deepseek(texts, src, api_key, deepseek_model, log_fn, style=style, is_first_batch=is_first_batch)
    elif engine == "zipu":
        return _translate_zipu(texts, src, api_key, log_fn)
    else:  # google fallback
        return _translate_google(texts, src, log_fn)


# ── AI Hook & Script Rewriter ─────────────────────────────────────────────────
def generate_viral_hook(
    first_sentence: str,
    context: str = "",
    engine: str = "gemini",
    api_key: str = "",
    model: str = "gemini-2.0-flash",
) -> str:
    """Tạo câu mở đầu giật gân (Viral Hook 3 giây đầu) cho video ngắn bằng AI."""
    first_sentence = first_sentence.strip()
    if not first_sentence:
        return ""

    prompt = (
        f"Bạn là chuyên gia sáng tạo nội dung video ngắn triệu view trên TikTok, Reels và Shorts. "
        f"Hãy viết lại câu mở đầu dưới đây thành 1 câu duy nhất thật GIẬT GÂN, KÍCH THÍCH TÒ MÒ CỰC ĐỘ (Viral Hook) "
        f"để giữ chân người xem trong 3 giây đầu tiên của video. "
        f"Yêu cầu: Dưới 15 từ, tiếng Việt tự nhiên, cuốn hút, không dùng từ sáo rỗng. "
        f"Chỉ trả về DUY NHẤT nội dung câu đã viết lại, không thêm bất kỳ lời giải thích nào.\n\n"
        f"Câu gốc: \"{first_sentence}\"\n"
    )
    if context:
        prompt += f"Ngữ cảnh video: \"{context[:200]}\"\n"

    try:
        if engine == "gemini":
            _, genai = _AVAIL.get("gemini") or (None, None)
            if genai and api_key:
                client = genai.Client(api_key=api_key)
                resp = client.models.generate_content(model=model or "gemini-2.0-flash", contents=prompt)
                return resp.text.strip().strip('"').strip("'")
        elif engine == "deepseek" and api_key:
            req = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                data=json.dumps({
                    "model": model or "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.8
                }).encode("utf-8"),
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                res = json.loads(r.read())
                return res["choices"][0]["message"]["content"].strip().strip('"').strip("'")
    except Exception:
        pass

    return first_sentence


def rewrite_script_lines(
    lines: list[str],
    style: str = "concise",
    engine: str = "gemini",
    api_key: str = "",
    model: str = "gemini-2.0-flash",
    log_fn: Callable = print,
) -> list[str]:
    """Viết lại toàn bộ danh sách câu kịch bản phụ đề theo phong cách (concise, storytelling, humorous...)."""
    if not lines:
        return []

    numbered = "\n".join(f"{i+1}. {t}" for i, t in enumerate(lines))
    if style == "concise":
        req = "Rút gọn tối đa, cắt bỏ hoàn toàn từ ngữ đệm thừa, mỗi câu dưới 8-10 từ để người thuyết minh đọc nhanh, dồn dập, chuẩn nhịp video ngắn."
    elif style == "storytelling":
        req = "Viết lại theo văn phong kể chuyện kịch tính, lôi cuốn, tạo sự hồi hộp và cao trào cảm xúc như phim tài liệu hoặc review phim."
    elif style == "humorous":
        req = "Viết lại theo văn phong hài hước, dí dỏm, châm biếm nhẹ nhàng, sử dụng các từ ngữ trending mạng xã hội của giới trẻ Việt Nam."
    else:
        req = "Tối ưu hóa câu chữ cho mượt mà, tự nhiên và giàu cảm xúc hơn."

    prompt = (
        f"Bạn là chuyên gia biên kịch video ngắn TikTok / YouTube Shorts. "
        f"Hãy viết lại từng câu trong danh sách tiếng Việt sau đây theo yêu cầu: {req}\n"
        f"QUAN TRỌNG: Giữ nguyên số lượng câu ({len(lines)} câu). "
        f"Trả về DUY NHẤT một mảng JSON các chuỗi (JSON array of strings) đúng thứ tự, không giải thích gì thêm.\n\n"
        f"{numbered}"
    )

    try:
        if engine == "gemini":
            _, genai = _AVAIL.get("gemini") or (None, None)
            if genai and api_key:
                client = genai.Client(api_key=api_key)
                resp = client.models.generate_content(model=model or "gemini-2.0-flash", contents=prompt)
                parsed = _parse_json_array(resp.text, len(lines))
                if parsed: return parsed
        elif engine == "deepseek" and api_key:
            req_obj = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                data=json.dumps({
                    "model": model or "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7
                }).encode("utf-8"),
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req_obj, timeout=30) as r:
                res = json.loads(r.read())
                raw = res["choices"][0]["message"]["content"]
                parsed = _parse_json_array(raw, len(lines))
                if parsed: return parsed
    except Exception as e:
        log_fn(f"[REWRITE] ⚠️ Lỗi gọi AI: {e}")

    return lines


# ── Main public function ──────────────────────────────────────────────────────
def run_translate(
    input_srt:      str,
    output_srt:     str,
    source_lang:    str      = "zh-CN",
    target_lang:    str      = "vi",
    capitalize:     bool     = True,
    engine:         str      = "gemini",
    gemini_key:     str      = "",
    gemini_model:   str      = "gemini-2.0-flash",
    ms_key:         str      = "",
    ms_region:      str      = "eastasia",
    deepseek_key:   str      = "",
    deepseek_model: str      = "deepseek-chat",
    zipu_key:       str      = "",
    style:          str      = "standard",
    log_fn:         Callable = print,
    cancel_fn:      Callable = lambda: False,
    progress_fn:    Callable = lambda p: None,
) -> pysubs2.SSAFile:
    """
    Dịch file SRT sang Tiếng Việt.
    engine: "gemini" | "microsoft" | "deepseek" | "zipu" | "google"
    style: "standard" | "viral_hook" | "concise" | "storytelling" | "humorous"
    """
    subs      = pysubs2.load(input_srt, encoding="utf-8")
    non_empty = [(i, l) for i, l in enumerate(subs) if l.text.strip()]
    total     = len(non_empty)

    key_map = {
        "gemini":    gemini_key,
        "microsoft": ms_key,
        "deepseek":  deepseek_key,
        "zipu":      zipu_key,
        "google":    "",
    }
    api_key = key_map.get(engine, "")

    log_fn(f"[DỊCH] Engine: {ENGINE_LABELS.get(engine, engine)} | Phong cách: {style} | {total} câu | batch={BATCH_SIZE}")

    done   = 0
    errors = 0

    for bs in range(0, total, BATCH_SIZE):
        if cancel_fn():
            raise RuntimeError("Đã huỷ.")

        batch = non_empty[bs: bs + BATCH_SIZE]
        texts = [l.text.replace("\\N", " ").strip() for _, l in batch]
        is_first = (bs == 0)

        try:
            results = _translate_batch(
                engine, texts, source_lang,
                api_key, ms_region,
                gemini_model, deepseek_model,
                log_fn,
                style=style,
                is_first_batch=is_first,
            )
        except Exception as e:
            errors += 1
            log_fn(f"[DỊCH] ⚠ Batch {bs}-{bs+len(batch)} lỗi: {e}")
            log_fn("[DỊCH]   → Fallback: Google Translate")
            try:
                results = _translate_google(texts, source_lang, log_fn)
            except Exception as fe:
                log_fn(f"[DỊCH]   ⚠ Fallback cũng lỗi: {fe} — giữ nguyên")
                results = texts

        # Ghi kết quả trở lại subs
        for (idx, _), translated in zip(batch, results):
            subs[idx].text = _postprocess(translated, capitalize)
            done += 1

        progress_fn(done / total)
        log_fn(f"[DỊCH] {done}/{total} câu ✓")

    subs.save(output_srt, encoding="utf-8")
    log_fn(f"[DỊCH] ✅ Xong — {done} câu, {errors} batch lỗi → {output_srt}")
    return subs


# ── CLI ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse, os, sys
    p = argparse.ArgumentParser(
        description="Bước 2 — Dịch SRT sang Tiếng Việt (đa engine)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python step2_translate.py raw.srt --engine google
  python step2_translate.py raw.srt --engine gemini   -k AIzaSy...
  python step2_translate.py raw.srt --engine microsoft -k <azure_key> --az-region eastasia
  python step2_translate.py raw.srt --engine deepseek  -k sk-...
  python step2_translate.py raw.srt --engine zipu      -k <zipu_key>
""")
    p.add_argument("input",            help="File SRT đầu vào")
    p.add_argument("-o","--output",    default="", help="File SRT đầu ra")
    p.add_argument("-l","--lang",      default="zh-CN", help="Ngôn ngữ gốc (mặc định: zh-CN)")
    p.add_argument("--engine",         default="google",
                   choices=ENGINES,    help="Engine dịch (mặc định: google)")
    p.add_argument("-k","--key",       default="", help="API key cho engine đã chọn")
    p.add_argument("--az-region",      default="eastasia", help="Azure region (cho Microsoft)")
    p.add_argument("--gemini-model",   default="gemini-2.0-flash")
    p.add_argument("--deepseek-model", default="deepseek-chat")
    p.add_argument("--no-cap",         action="store_true", help="Không viết hoa đầu dòng")
    args = p.parse_args()

    if not os.path.exists(args.input):
        print(f"❌ Không tìm thấy: {args.input}", file=sys.stderr); sys.exit(1)

    out = args.output or os.path.splitext(args.input)[0] + "_vi.srt"

    # Map key vào đúng tham số
    kw = dict(
        engine       = args.engine,
        source_lang  = args.lang,
        capitalize   = not args.no_cap,
        gemini_key   = args.key if args.engine == "gemini"    else "",
        ms_key       = args.key if args.engine == "microsoft" else "",
        ms_region    = args.az_region,
        deepseek_key = args.key if args.engine == "deepseek"  else "",
        zipu_key     = args.key if args.engine == "zipu"      else "",
        gemini_model   = args.gemini_model,
        deepseek_model = args.deepseek_model,
    )
    try:
        run_translate(args.input, out, **kw)
    except Exception as e:
        print(f"❌ LỖI: {e}", file=sys.stderr); sys.exit(1)