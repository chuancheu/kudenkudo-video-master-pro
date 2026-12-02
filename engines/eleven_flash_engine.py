import os
from elevenlabs.client import ElevenLabs
from elevenlabs import save


client = ElevenLabs(
    api_key=os.getenv(
        "ELEVENLABS_API_KEY"
    )
)


def tts_eleven_flash(
        text,
        output="temp/eleven_flash.wav",
        voice="21m00Tcm4TlvDq8ikWAM"
):

    audio = client.text_to_speech.convert(
        text=text,
        voice_id=voice,
        model_id="eleven_flash_v2_5",
        output_format="wav_44100_16"
    )

    save(
        audio,
        output
    )

    return output