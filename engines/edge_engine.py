import asyncio
import os
import tempfile
import time
import edge_tts
import pysubs2

from pydub import AudioSegment


async def _tts(text, voice, rate, output_file):

    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate
    )

    await communicate.save(output_file)


def _tts_with_retry(text, voice, rate, output_file, retries=3, log_fn=print, line_no=None):
    """Run _tts with retries for transient 'No audio was received' failures."""

    last_err = None

    for attempt in range(1, retries + 1):
        try:
            asyncio.run(_tts(text, voice, rate, output_file))
            # edge_tts can "succeed" but still write an empty/near-empty file
            if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                return
            last_err = RuntimeError("Output file was empty")
        except Exception as e:
            last_err = e

        log_fn(
            f"[EDGE] retry {attempt}/{retries} for line {line_no} "
            f"after error: {last_err}"
        )
        time.sleep(1.5 * attempt)  # simple backoff

    raise RuntimeError(
        f"[EDGE] Failed to synthesize line {line_no} after {retries} attempts: {last_err}"
    )


def tts_edge(
    srt_file,
    output_audio,
    voice="vi-VN-HoaiMyNeural",
    rate="+0%",
    log_fn=print,
    silence_ms_for_empty=500,
):

    subs = pysubs2.load(srt_file)

    combined = AudioSegment.silent(duration=0)

    for i, line in enumerate(subs):

        text = line.text.replace("\\N", " ").strip()

        # Skip lines that are empty (or become empty) after cleanup - edge_tts
        # raises "No audio was received" if you send it blank text.
        if not text:
            log_fn(f"[EDGE] {i+1}/{len(subs)} skipped (empty text), inserting silence")
            combined += AudioSegment.silent(duration=silence_ms_for_empty)
            continue

        tmp = tempfile.mktemp(suffix=".mp3")

        try:
            _tts_with_retry(
                text,
                voice,
                rate,
                tmp,
                log_fn=log_fn,
                line_no=f"{i+1}/{len(subs)}",
            )

            seg = AudioSegment.from_file(tmp)
            combined += seg

            log_fn(f"[EDGE] {i+1}/{len(subs)}")
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    combined.export(
        output_audio,
        format="mp3"
    )
