"""Speech-to-text transcription via mlx-whisper."""

import os
import tempfile
import wave

import numpy as np
import mlx_whisper

_model_name: str | None = None


def load_model(model_name: str = "mlx-community/whisper-large-v3-turbo"):
    """Pre-load the whisper model by running a silent warm-up transcription."""
    global _model_name
    _model_name = model_name

    # Create a tiny silent WAV to force model download + load into memory
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    try:
        silence = np.zeros(1600, dtype=np.int16)  # 0.1s at 16kHz
        with wave.open(tmp.name, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(silence.tobytes())
        mlx_whisper.transcribe(tmp.name, path_or_hf_repo=model_name)
    finally:
        os.unlink(tmp.name)


def transcribe(audio_path: str, language: str | None = None) -> str:
    """Transcribe an audio file and return the text."""
    model = _model_name or "mlx-community/whisper-large-v3-turbo"
    result = mlx_whisper.transcribe(
        audio_path,
        path_or_hf_repo=model,
        language=language,
    )
    return result["text"].strip()
