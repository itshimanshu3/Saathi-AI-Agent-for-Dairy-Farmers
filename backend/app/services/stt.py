"""Speech-to-text for voice notes.

* Browser: the web app uses the Web Speech API (en-IN or hi-IN, by the farmer's language) on the device, so no server STT is needed.
* Server (Telegram voice notes / uploads): ``STT_PROVIDER=faster-whisper`` loads a local Whisper
  model (downloads weights on first use; needs internet once - BLOCKERS.md B4).
"""

from __future__ import annotations

import logging
import tempfile
from functools import lru_cache

from app.config import get_settings

log = logging.getLogger(__name__)


def provider() -> str:
    return (get_settings().stt_provider or "none").lower()


def available() -> bool:
    if provider() != "faster-whisper":
        return False
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache
def _model():
    from faster_whisper import WhisperModel

    return WhisperModel(get_settings().whisper_model, device="cpu", compute_type="int8")


def transcribe(audio: bytes, suffix: str = ".ogg", language: str = "hi") -> str | None:
    if not available() or not audio:
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix) as f:
            f.write(audio)
            f.flush()
            segments, _info = _model().transcribe(f.name, language=language, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments).strip()
            return text or None
    except Exception as e:  # noqa: BLE001 - model download / decode problems must not crash a turn
        log.warning("transcription failed: %s", e)
        return None


def status() -> dict:
    return {"provider": provider(), "available": available(), "model": get_settings().whisper_model if provider() != "none" else None,
            "browser_stt": "Web Speech API (en-IN / hi-IN) in the web app"}
