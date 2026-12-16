"""Wires everything together and runs the app."""

from __future__ import annotations

import logging
import re
import sys
import threading

from . import __version__
from .config import config_dir, config_path, load_config

log = logging.getLogger("freefall")

YES = re.compile(r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm|approved?|go ahead|do it|send it|proceed)\b", re.I)
STOP_WORDS = re.compile(r"^\s*(stop|cancel|halt|abort|never ?mind)\W*$", re.I)


def setup_logging() -> None:
    log_dir = config_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_dir / "freefall.log", encoding="utf-8"), logging.StreamHandler()],
    )
    for noisy in ("httpx", "httpcore", "anthropic", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


class App:
    def __init__(self, cfg: dict):
        from .actions import Executor
        from .agent import Agent, Hooks
        from .input_monitor import InputMonitor
        from .screen import Screen
        from .ui import Ui
        from .voice_in import Recorder
        from .voice_out import Speaker

        self.cfg = cfg
        self.stop_event = threading.Event()
        self._confirm_event = threading.Event()
        self._confirm_answer = False
        self._confirm_pending = False

        s = cfg["screen"]
        self.screen = Screen(int(s["monitor"]), int(s["max_long_edge"]), s.get("image_format", "jpeg"))
        hotkey = cfg["voice"]["push_to_talk"]
        self.ui = Ui(
            self.screen.monitor,
            on_submit=self.handle_utterance,
            on_stop=self.stop,
            on_new_chat=self.new_chat,
            on_confirm=self.answer_confirm,
            hotkey_label=hotkey.upper(),
        )
        self.speaker = Speaker(cfg)
        self.executor = Executor(self.screen, self.stop_event, cfg, ui=self.ui)

        app = self

        class AppHooks(Hooks):
            def status(self, text):
                app.ui.set_status(text)

            def caption(self, text):
                app.ui.caption(text)

            def say(self, text):
                app.speaker.say(text)

            def busy(self, is_busy):
                pass

            def confirm(self, action):
                return app.ask_confirm(action)

        self.agent = Agent(cfg, self.screen, self.executor, AppHooks(), self.stop_event)
        self.recorder = Recorder(cfg)
        self.monitor = InputMonitor(
            cfg,
            self.executor,
            is_busy=self.agent.running.is_set,
            on_ptt_start=self.ptt_start,
            on_ptt_end=self.ptt_end,
            on_stop=self.stop,
            on_takeover=self.stop,
        )

    # --- lifecycle -----------------------------------------------------------
    def run(self) -> None:
        threading.Thread(target=self.agent.serve_forever, name="agent", daemon=True).start()
        self.recorder.load_in_background(on_status=self.ui.set_status)
        self.monitor.start()
        log.info("Freefall %s started; monitor %s; settings %s", __version__, self.screen.monitor, config_path())
        self.ui.mainloop()

    # --- voice -----------------------------------------------------------------
    def ptt_start(self) -> None:
        self.executor.paused.set()  # Claude waits while you hold the talk keys
        self.speaker.stop()  # talking over Claude interrupts it
        try:
            self.recorder.start()
            self.ui.set_status("Listening…")
        except Exception as e:  # noqa: BLE001
            log.exception("Microphone failed")
            self.ui.set_status(f"Microphone error: {e}")

    def ptt_end(self) -> None:
        self.executor.paused.clear()
        audio = self.recorder.stop()
        if audio is None:
            self.ui.set_status("Didn't catch that. Hold the keys a bit longer while you talk.")
            return
        self.ui.set_status("Transcribing…")

        def work():
            try:
                text = self.recorder.transcribe(audio)
            except Exception as e:  # noqa: BLE001
                log.exception("Transcription failed")
                self.ui.set_status(f"Speech-to-text error: {e}")
                return
            if not text:
                self.ui.set_status("Didn't catch that. Try again.")
                return
            self.handle_utterance(text)

        threading.Thread(target=work, name="transcribe", daemon=True).start()

    # --- commands ----------------------------------------------------------------
    def handle_utterance(self, text: str) -> None:
        self.ui.set_heard(f"You: {text}")
        if self._confirm_pending:
            self.answer_confirm(bool(YES.search(text)))
            return
        if STOP_WORDS.match(text):
            self.stop("Stopped.")
            return
        self.agent.submit(text)

    def stop(self, message: str = "Stopped.") -> None:
        self.stop_event.set()
        self.speaker.stop()
        if self._confirm_pending:
            self.answer_confirm(False)
        # Drop anything queued so the stop really means stop.
        self.agent.drain_inbox()
        self.ui.set_status(message)
        if self.agent.running.is_set():
            self.ui.caption(message)

    def new_chat(self) -> None:
        self.agent.new_chat()
        self.ui.set_status("New chat: Claude has forgotten the earlier conversation.")

    # --- confirmations ---------------------------------------------------------------
    def ask_confirm(self, action: str, timeout: float = 120.0) -> bool:
        self._confirm_answer = False
        self._confirm_event.clear()
        self._confirm_pending = True
        self.ui.ask_confirm(action)
        self.speaker.say(f"Should I {action}? Say yes or no.")
        answered = self._confirm_event.wait(timeout)
        self._confirm_pending = False
        self.ui.clear_confirm()
        if self.stop_event.is_set():
            return False
        return answered and self._confirm_answer

    def answer_confirm(self, approved: bool) -> None:
        if not self._confirm_pending:
            return
        self._confirm_answer = approved
        self._confirm_event.set()
        self.ui.set_status("Approved." if approved else "Denied.")


def self_check() -> int:
    """`python -m freefall --check`: verify the install without calling Claude."""
    ok = True
    print(f"Freefall {__version__} on Python {sys.version.split()[0]} ({sys.platform})")
    print(f"Settings file: {config_path()}")
    cfg = load_config()
    checks = [
        ("anthropic", "import anthropic; print('  anthropic', anthropic.__version__)"),
        ("pynput", "import pynput.keyboard, pynput.mouse"),
        ("mss", "import mss"),
        ("Pillow", "import PIL.Image"),
        ("sounddevice", "import sounddevice"),
        ("faster-whisper", "import faster_whisper"),
        ("tkinter", "import tkinter"),
    ]
    if sys.platform == "win32":
        checks.append(("pywin32", "import win32com.client, pythoncom"))
    for name, code in checks:
        try:
            exec(code, {})
            print(f"[ok]   {name}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"[FAIL] {name}: {e}")
    try:
        from .screen import Screen

        scr = Screen(int(cfg["screen"]["monitor"]), int(cfg["screen"]["max_long_edge"]))
        m = scr.monitor
        print(f"[ok]   screen: {scr.monitor_count} monitor(s); using {m.width}x{m.height} at ({m.left},{m.top}); "
              f"Claude sees {scr.mapper.shot_w}x{scr.mapper.shot_h}")
    except Exception as e:  # noqa: BLE001
        print(f"[warn] screen capture: {e}")
    try:
        import sounddevice as sd

        dev = sd.query_devices(kind="input")
        print(f"[ok]   microphone: {dev['name']}")
    except Exception as e:  # noqa: BLE001
        print(f"[warn] microphone: {e}")
    return 0 if ok else 1


def _ensure_std_streams() -> None:
    """The packaged .exe has no console, so stdout/stderr are None. Libraries
    that print progress bars (the speech-model download) would crash on that."""
    import os

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def main(argv: list[str] | None = None) -> int:
    _ensure_std_streams()
    argv = sys.argv[1:] if argv is None else argv
    if "--version" in argv:
        print(__version__)
        return 0
    if "--check" in argv:
        return self_check()
    from .screen import enable_dpi_awareness

    enable_dpi_awareness()  # before any window exists
    setup_logging()
    cfg = load_config()
    App(cfg).run()
    return 0
