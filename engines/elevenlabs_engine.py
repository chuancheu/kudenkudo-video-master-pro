import requests
import tempfile
import pysubs2

from pydub import AudioSegment


ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech"


def tts_elevenlabs(
    srt_file,
    output_audio,
    api_key,
    voice_id,
    model_id="eleven_multilingual_v2",
    log_fn=print
):

    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json"
    }

    subs = pysubs2.load(srt_file)

    combined = AudioSegment.silent(duration=0)

    for i, line in enumerate(subs):

        text = line.text.replace("\\N", " ")

        url = f"{ELEVENLABS_URL}/{voice_id}"

        payload = {
            "text": text,
            "model_id": model_id
        }

        r = requests.post(
            url,
            json=payload,
            headers=headers
        )

        if r.status_code != 200:
            raise RuntimeError(
                f"ElevenLabs API Error: {r.text}"
            )

        tmp = tempfile.mktemp(suffix=".mp3")

        with open(tmp, "wb") as f:
            f.write(r.content)

        seg = AudioSegment.from_file(tmp)

        combined += seg

        log_fn(f"[ELEVENLABS] {i+1}/{len(subs)}")

    combined.export(
        output_audio,
        format="mp3"
    )
