"""Push-to-talk recording and on-device speech-to-text (faster-whisper).

Audio never leaves the PC: only the transcribed text goes to Claude.
"""

from __future__ import annotations

import logging
import threading

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


class Recorder:
    def __init__(self, cfg: dict):
        self.model_name = cfg["voice"].get("whisper_model", "base.en")
        self._model = None
        self._model_error: Exception | None = None
        self._model_ready = threading.Event()
        self._chunks: list = []
        self._stream = None
        self._lock = threading.Lock()

    # --- model -----------------------------------------------------------
    def load_in_background(self, on_status=None) -> None:
        def load():
            try:
                if on_status:
                    on_status(f"Loading speech model ({self.model_name})… first run downloads it.")
                from faster_whisper import WhisperModel

                self._model = WhisperModel(self.model_name, device="auto", compute_type="int8")
                if on_status:
                    on_status("Ready. Hold the push-to-talk keys and speak.")
            except Exception as e:  # noqa: BLE001 - shown to the user
                log.exception("Speech model failed to load")
                self._model_error = e
                if on_status:
                    on_status(f"Speech-to-text unavailable ({e}). You can still type commands.")
            finally:
                self._model_ready.set()

        threading.Thread(target=load, name="whisper-load", daemon=True).start()

    # --- recording -------------------------------------------------------
    def start(self) -> None:
        import sounddevice as sd

        with self._lock:
            if self._stream is not None:
                return
            self._chunks = []

            def callback(indata, frames, time_info, status):  # noqa: ARG001
                self._chunks.append(indata.copy())

            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=callback
            )
            self._stream.start()

    def stop(self):
        """Stop recording and return the audio as a 1-D float32 array (or None)."""
        import numpy as np

        with self._lock:
            stream, self._stream = self._stream, None
        if stream is None:
            return None
        stream.stop()
        stream.close()
        if not self._chunks:
            return None
        audio = np.concatenate(self._chunks)[:, 0]
        if len(audio) < SAMPLE_RATE * 0.3:  # under 0.3 s: an accidental tap
            return None
        return audio

    def transcribe(self, audio) -> str:
        self._model_ready.wait(timeout=600)
        if self._model is None:
            raise RuntimeError(f"Speech model not available: {self._model_error}")
        language = "en" if self.model_name.endswith(".en") else None
        segments, _info = self._model.transcribe(
            audio, language=language, beam_size=1, vad_filter=True
        )
        return " ".join(s.text.strip() for s in segments).strip()
