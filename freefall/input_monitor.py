"""Watches the real keyboard and mouse.

* Push-to-talk: hold the hotkey to record, release to send.
* Esc pressed twice quickly: stop Claude.
* You move the mouse while Claude is working: Claude stops and you're in control.

Events Claude itself generates are ignored (the executor's `acting` flag, and
Windows' "injected" marker when pynput provides it).
"""

from __future__ import annotations

import math
import time

from .keys import hotkey_names

DOUBLE_ESC_SECONDS = 0.6


def key_name(key) -> str | None:
    """pynput key -> canonical lower-case name matching keys.hotkey_names."""
    name = getattr(key, "name", None)
    if name:  # a special Key
        name = name.lower()
        for suffix in ("_l", "_r", "_gr"):
            if name.endswith(suffix):
                name = name[: -len(suffix)]
        return name
    vk = getattr(key, "vk", None)
    # With ctrl held, Windows reports letters as control characters; use the vk.
    if vk is not None and (0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39):
        return chr(vk).lower()
    char = getattr(key, "char", None)
    return char.lower() if char else None


class InputMonitor:
    def __init__(self, cfg, executor, is_busy, on_ptt_start, on_ptt_end, on_stop, on_takeover):
        self.combo = hotkey_names(cfg["voice"]["push_to_talk"])
        self.takeover_enabled = bool(cfg["safety"].get("mouse_takeover", True))
        self.takeover_px = float(cfg["safety"].get("takeover_pixels", 40))
        self.executor = executor
        self.is_busy = is_busy
        self.on_ptt_start = on_ptt_start
        self.on_ptt_end = on_ptt_end
        self.on_stop = on_stop
        self.on_takeover = on_takeover
        self.pressed: set[str] = set()
        self.recording = False
        self.last_esc = 0.0
        self._kb = None
        self._mouse = None

    def start(self) -> None:
        from pynput import keyboard, mouse

        self._kb = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._mouse = mouse.Listener(on_move=self._on_move)
        self._kb.daemon = True
        self._mouse.daemon = True
        self._kb.start()
        self._mouse.start()

    def _synthetic(self, args) -> bool:
        """True for input Claude generated rather than the user.

        pynput 1.8+ passes an `injected` flag as the last argument; trust it
        when present, so Esc Esc works even while Claude is typing. Otherwise
        fall back to "is the executor acting right now".
        """
        if len(args) >= 2 and isinstance(args[-1], bool):
            return args[-1]
        return self.executor.acting.is_set()

    # --- keyboard ----------------------------------------------------------
    def _on_press(self, key, *args):
        if self._synthetic((key, *args)):
            return
        name = key_name(key)
        if name is None:
            return
        if name == "esc":
            now = time.monotonic()
            if now - self.last_esc < DOUBLE_ESC_SECONDS:
                self.last_esc = 0.0
                self.on_stop("Stopped (Esc pressed twice).")
            else:
                self.last_esc = now
        self.pressed.add(name)
        if not self.recording and self.combo <= self.pressed:
            self.recording = True
            self.on_ptt_start()

    def _on_release(self, key, *args):
        if self._synthetic((key, *args)):
            return
        name = key_name(key)
        self.pressed.discard(name)
        if self.recording and name in self.combo:
            self.recording = False
            self.pressed.clear()
            self.on_ptt_end()

    # --- mouse -------------------------------------------------------------
    def _on_move(self, x, y, *args):
        if not self.takeover_enabled or not self.is_busy():
            return
        if self._synthetic(((x, y), *args)):
            return
        anchor = self.executor.last_agent_pos
        if anchor is None:
            return
        if math.dist((x, y), anchor) > self.takeover_px:
            self.executor.last_agent_pos = None
            self.on_takeover("You moved the mouse, so I've stopped. You're in control.")
