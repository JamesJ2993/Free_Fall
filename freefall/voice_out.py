"""Text-to-speech with the voices built into Windows (SAPI). Offline and free."""

from __future__ import annotations

import logging
import queue
import re
import sys
import threading

log = logging.getLogger(__name__)

SVSF_ASYNC = 1
SVSF_PURGE = 2


def speakable(text: str) -> str:
    """Strip markdown and links so the voice doesn't read symbols aloud."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "the link", text)
    text = re.sub(r"[*_`#>|]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    def __init__(self, cfg: dict):
        v = cfg["voice"]
        self.enabled = bool(v.get("speak_replies", True))
        self.voice_name = (v.get("voice_name") or "").lower()
        self.rate = int(v.get("speech_rate", 1))
        self._q: queue.Queue = queue.Queue()
        if self.enabled:
            threading.Thread(target=self._run, name="speaker", daemon=True).start()

    def say(self, text: str) -> None:
        text = speakable(text)
        if self.enabled and text:
            self._q.put(("say", text))

    def stop(self) -> None:
        if self.enabled:
            self._q.put(("stop", None))

    def _run(self) -> None:
        voice = None
        if sys.platform == "win32":
            try:
                import pythoncom
                import win32com.client

                pythoncom.CoInitialize()
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                voice.Rate = max(-10, min(10, self.rate))
                if self.voice_name:
                    for token in voice.GetVoices():
                        if self.voice_name in token.GetDescription().lower():
                            voice.Voice = token
                            break
            except Exception:
                log.exception("Windows speech unavailable; replies will be shown, not spoken")
                voice = None
        while True:
            cmd, text = self._q.get()
            try:
                if voice is None:
                    if cmd == "say":
                        log.info("SAY: %s", text)
                elif cmd == "say":
                    voice.Speak(text, SVSF_ASYNC | SVSF_PURGE)
                else:
                    voice.Speak("", SVSF_ASYNC | SVSF_PURGE)
            except Exception:
                log.exception("Speech failed")
