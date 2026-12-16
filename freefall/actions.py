"""Carries out Claude's computer actions with the real mouse and keyboard."""

from __future__ import annotations

import threading
import time

from . import keys as keyparse
from . import winutil

READ_ONLY_ACTIONS = {"screenshot", "zoom", "cursor_position", "wait"}


class Stopped(Exception):
    """The user stopped Claude (Esc Esc, Stop button, or took the mouse)."""


class PynputBackend:
    def __init__(self):
        from pynput import keyboard, mouse

        self._kb_mod = keyboard
        self._mouse_mod = mouse
        self.kb = keyboard.Controller()
        self.mouse = mouse.Controller()

    # --- mouse ---
    def get_pos(self) -> tuple[int, int]:
        x, y = self.mouse.position
        return int(x), int(y)

    def set_pos(self, x: int, y: int) -> None:
        self.mouse.position = (x, y)

    def click(self, button: str, count: int) -> None:
        self.mouse.click(getattr(self._mouse_mod.Button, button), count)

    def press_button(self, button: str = "left") -> None:
        self.mouse.press(getattr(self._mouse_mod.Button, button))

    def release_button(self, button: str = "left") -> None:
        self.mouse.release(getattr(self._mouse_mod.Button, button))

    def scroll(self, dx: int, dy: int) -> None:
        self.mouse.scroll(dx, dy)

    # --- keyboard ---
    def _key(self, kind: str, name: str):
        if kind == "special":
            return getattr(self._kb_mod.Key, name)
        return self._kb_mod.KeyCode.from_char(name)

    def press_key(self, kind: str, name: str) -> None:
        self.kb.press(self._key(kind, name))

    def release_key(self, kind: str, name: str) -> None:
        self.kb.release(self._key(kind, name))

    def type_text(self, text: str) -> None:
        self.kb.type(text)


class Executor:
    """Runs one computer-toolset member at a time.

    `acting` is set while we are moving the mouse or pressing keys, so the
    input monitor can tell our synthetic input from the user's.
    """

    def __init__(self, screen, stop_event: threading.Event, cfg: dict, ui=None, backend=None):
        self.screen = screen
        self.mapper = screen.mapper
        self.stop_event = stop_event
        self.ui = ui
        self.backend = backend or PynputBackend()
        self.acting = threading.Event()
        # Set while the user holds push-to-talk: their held ctrl/alt would mix
        # with our keystrokes, so we wait until they let go.
        self.paused = threading.Event()
        self.last_agent_pos: tuple[int, int] | None = None
        self.settle = float(cfg["screen"].get("settle_seconds", 0.4))
        self.glide = float(cfg["screen"].get("mouse_glide_seconds", 0.12))
        self.blocked = [b.lower() for b in cfg["safety"].get("blocked_apps", []) if b]

    # --- helpers -------------------------------------------------------
    def _check_stop(self) -> None:
        while self.paused.is_set() and not self.stop_event.is_set():
            self.stop_event.wait(0.05)
        if self.stop_event.is_set():
            raise Stopped()

    def _sleep(self, seconds: float) -> None:
        if self.stop_event.wait(max(0.0, seconds)):
            raise Stopped()

    def _check_blocked(self) -> None:
        if not self.blocked:
            return
        title = winutil.foreground_window_title().lower()
        for word in self.blocked:
            if word in title:
                raise PermissionError(
                    f"The active window ({title!r}) is on the user's off-limits list. "
                    "Don't act in it; tell the user."
                )

    def _target(self, coordinate) -> tuple[int, int] | None:
        if coordinate is None:
            return None
        if not isinstance(coordinate, (list, tuple)) or len(coordinate) != 2:
            raise ValueError("coordinate must be [x, y].")
        return self.mapper.to_screen(coordinate[0], coordinate[1])

    def _move_to(self, pos: tuple[int, int], show: bool = True) -> None:
        if show and self.ui:
            self.ui.show_target(*pos)
        start = self.backend.get_pos()
        steps = max(1, int(self.glide / 0.012)) if self.glide > 0 else 1
        for i in range(1, steps + 1):
            self._check_stop()
            t = i / steps
            t = t * t * (3 - 2 * t)  # ease in/out
            x = round(start[0] + (pos[0] - start[0]) * t)
            y = round(start[1] + (pos[1] - start[1]) * t)
            self.backend.set_pos(x, y)
            if steps > 1:
                time.sleep(self.glide / steps)
        self.backend.set_pos(*pos)
        self.last_agent_pos = pos

    def _with_modifiers(self, mods: list[str], fn) -> None:
        pressed = []
        try:
            for m in mods:
                self.backend.press_key("special", m)
                pressed.append(m)
            fn()
        finally:
            for m in reversed(pressed):
                self.backend.release_key("special", m)

    def _press_combo(self, combo: list[tuple[str, str]]) -> None:
        pressed = []
        try:
            for kind, name in combo:
                self.backend.press_key(kind, name)
                pressed.append((kind, name))
                time.sleep(0.01)
        finally:
            for kind, name in reversed(pressed):
                self.backend.release_key(kind, name)

    # --- dispatch ------------------------------------------------------
    def run(self, name: str, inp: dict):
        """Run one member. Returns a string or a list of content blocks."""
        self._check_stop()
        if name not in READ_ONLY_ACTIONS:
            self._check_blocked()
        handler = getattr(self, f"do_{name}", None)
        if handler is None:
            raise NotImplementedError(f"Action {name!r} is not supported.")
        self.acting.set()
        try:
            return handler(inp or {})
        finally:
            # Let the OS deliver our own events before we count moves as the user's.
            time.sleep(0.05)
            self.acting.clear()

    def do_screenshot(self, inp):
        return [self.screen.screenshot_block()]

    def do_zoom(self, inp):
        return [self.screen.zoom_block(list(inp["region"]))]

    def _click(self, inp, button: str, count: int):
        target = self._target(inp.get("coordinate"))
        mods = keyparse.parse_modifiers(inp.get("text"))
        if target:
            self._move_to(target)
        else:
            self.last_agent_pos = self.backend.get_pos()
        self._check_stop()
        self._with_modifiers(mods, lambda: self.backend.click(button, count))
        self._sleep(self.settle)
        return "OK"

    def do_left_click(self, inp):
        return self._click(inp, "left", 1)

    def do_right_click(self, inp):
        return self._click(inp, "right", 1)

    def do_middle_click(self, inp):
        return self._click(inp, "middle", 1)

    def do_double_click(self, inp):
        return self._click(inp, "left", 2)

    def do_triple_click(self, inp):
        return self._click(inp, "left", 3)

    def do_left_click_drag(self, inp):
        start = self._target(inp["start_coordinate"])
        end = self._target(inp["coordinate"])
        mods = keyparse.parse_modifiers(inp.get("text"))

        def drag():
            self.backend.press_button("left")
            try:
                time.sleep(0.05)
                self._move_to(end, show=False)
                time.sleep(0.05)
            finally:
                self.backend.release_button("left")

        self._move_to(start)
        self._with_modifiers(mods, drag)
        self._sleep(self.settle)
        return "OK"

    def do_mouse_move(self, inp):
        self._move_to(self._target(inp["coordinate"]), show=False)
        return "OK"

    def do_left_mouse_down(self, inp):
        self.backend.press_button("left")
        return "OK"

    def do_left_mouse_up(self, inp):
        self.backend.release_button("left")
        self._sleep(self.settle)
        return "OK"

    def do_cursor_position(self, inp):
        sx, sy = self.backend.get_pos()
        x, y = self.mapper.to_shot(sx, sy)
        return f"X={x}, Y={y}"

    def do_scroll(self, inp):
        target = self._target(inp.get("coordinate"))
        amount = int(inp.get("scroll_amount", 3))
        direction = inp["scroll_direction"]
        dx, dy = {"up": (0, amount), "down": (0, -amount), "left": (-amount, 0), "right": (amount, 0)}[direction]
        mods = keyparse.parse_modifiers(inp.get("text"))
        if target:
            self._move_to(target, show=False)
        self._with_modifiers(mods, lambda: self.backend.scroll(dx, dy))
        self._sleep(self.settle)
        return "OK"

    def do_type(self, inp):
        text = inp["text"]
        # Type in small chunks so a stop request is honoured quickly.
        for i in range(0, len(text), 20):
            self._check_stop()
            self.backend.type_text(text[i : i + 20])
            time.sleep(0.01)
        self._sleep(self.settle)
        return "OK"

    def do_key(self, inp):
        combo = keyparse.parse_combo(inp["text"])
        repeat = max(1, min(100, int(inp.get("repeat") or 1)))
        for _ in range(repeat):
            self._check_stop()
            self._press_combo(combo)
            time.sleep(0.03)
        self._sleep(self.settle)
        return "OK"

    def do_hold_key(self, inp):
        combo = keyparse.parse_combo(inp["text"])
        duration = max(0.0, min(300.0, float(inp["duration"])))
        pressed = []
        try:
            for kind, name in combo:
                self.backend.press_key(kind, name)
                pressed.append((kind, name))
            self._sleep(duration)
        finally:
            for kind, name in reversed(pressed):
                self.backend.release_key(kind, name)
        return "OK"

    def do_wait(self, inp):
        self._sleep(max(0.0, min(300.0, float(inp.get("duration", 1)))))
        return "OK"
