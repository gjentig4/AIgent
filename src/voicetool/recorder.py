"""Audio recording via sounddevice."""

import tempfile
import threading
import wave

import numpy as np
import sounddevice as sd

_stop_event = threading.Event()
_recording_thread: threading.Thread | None = None
_audio_chunks: list[np.ndarray] = []


def start_recording(sample_rate: int = 16000) -> None:
    """Start recording audio from the default microphone in a background thread."""
    global _recording_thread
    _stop_event.clear()
    _audio_chunks.clear()

    def _record():
        def _callback(indata, frames, time_info, status):
            _audio_chunks.append(indata.copy())

        with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32",
                            callback=_callback):
            _stop_event.wait()

    _recording_thread = threading.Thread(target=_record, daemon=True)
    _recording_thread.start()


def stop_recording() -> np.ndarray:
    """Stop the current recording and return the captured audio as a numpy array."""
    global _recording_thread
    _stop_event.set()
    if _recording_thread is not None:
        _recording_thread.join()
        _recording_thread = None
    if not _audio_chunks:
        return np.array([], dtype="float32")
    return np.concatenate(_audio_chunks, axis=0).flatten()


def save_temp_wav(audio: np.ndarray, sample_rate: int = 16000) -> str:
    """Save audio numpy array to a temporary WAV file and return its path."""
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    int16_audio = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(tmp.name, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(int16_audio.tobytes())
    return tmp.name
