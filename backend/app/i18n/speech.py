"""Speech adapters (Developer B).

Voice is the lowest-priority feature in the plan ("cut first if time is
short"). The browser provides speech recognition and synthesis through the
Web Speech API (see frontend VoiceButton), so the backend adapter is optional
and only enabled when a Groq key is configured for speech-to-text.

Every failure is raised as SpeechError with a clear message; callers can fall
back to typing without breaking the demo.
"""

from __future__ import annotations

from app.config import settings

LANG_TAGS = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN"}


class SpeechError(Exception):
    """Speech-to-text or text-to-speech could not be completed."""


def speech_to_text_enabled() -> bool:
    """True when a server-side STT provider (Groq Whisper) is configured."""
    return bool(settings.groq_api_key)


def text_to_speech_enabled() -> bool:
    """Server-side TTS is intentionally not configured; use browser speechSynthesis."""
    return False


async def transcribe(audio: bytes, filename: str = "audio.webm", language: str = "en") -> str:
    """Transcribe a recorded audio clip with Groq Whisper.

    Raises SpeechError when no key is configured or the provider fails.
    """
    if not settings.groq_api_key:
        raise SpeechError("Speech-to-text is not configured. Set GROQ_API_KEY or type your question.")
    if not audio:
        raise SpeechError("No audio was received.")
    try:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=settings.groq_api_key, timeout=settings.llm_timeout_s)
        resp = await client.audio.transcriptions.create(
            model="whisper-large-v3-turbo",
            file=(filename, audio),
            response_format="text",
            language=language if language in LANG_TAGS else "en",
        )
        text = resp if isinstance(resp, str) else getattr(resp, "text", "")
        if not text.strip():
            raise SpeechError("No speech was recognised.")
        return text.strip()
    except SpeechError:
        raise
    except Exception as e:  # network, auth, bad audio
        raise SpeechError(f"Speech-to-text failed: {type(e).__name__}") from e


def synthesize(text: str, language: str = "en") -> None:
    """Server-side TTS placeholder.

    The frontend speaks answers with the browser's speechSynthesis API, which
    keeps the demo offline-safe and needs no extra API key.
    """
    raise SpeechError("Server-side text-to-speech is not configured; use browser speech synthesis.")
