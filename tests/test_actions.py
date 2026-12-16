import threading

import pytest

from freefall.actions import Executor, Stopped
from freefall.config import defaults
from freefall.screen import CoordinateMapper, Monitor


class FakeBackend:
    def __init__(self):
        self.pos = (0, 0)
        self.events = []

    def get_pos(self):
        return self.pos

    def set_pos(self, x, y):
        self.pos = (x, y)

    def click(self, button, count):
        self.events.append(("click", button, count, self.pos))

    def press_button(self, b="left"):
        self.events.append(("down", b, self.pos))

    def release_button(self, b="left"):
        self.events.append(("up", b, self.pos))

    def scroll(self, dx, dy):
        self.events.append(("scroll", dx, dy, self.pos))

    def press_key(self, kind, name):
        self.events.append(("press", name))

    def release_key(self, kind, name):
        self.events.append(("release", name))

    def type_text(self, text):
        self.events.append(("type", text))


class FakeScreen:
    def __init__(self):
        self.mapper = CoordinateMapper(Monitor(0, 0, 3200, 1800), 1600, 900)


@pytest.fixture
def ex():
    cfg = defaults()
    cfg["screen"]["settle_seconds"] = 0
    cfg["screen"]["mouse_glide_seconds"] = 0
    return Executor(FakeScreen(), threading.Event(), cfg, backend=FakeBackend())


def test_click_scales_coordinates_and_holds_modifiers(ex):
    assert ex.run("left_click", {"coordinate": [100, 50], "text": "ctrl+shift"}) == "OK"
    ev = ex.backend.events
    assert ev[0] == ("press", "ctrl") and ev[1] == ("press", "shift")
    assert ev[2] == ("click", "left", 1, (201, 101))
    assert ev[3:] == [("release", "shift"), ("release", "ctrl")]
    assert ex.last_agent_pos == (201, 101)
    assert not ex.acting.is_set()


def test_double_and_triple_click(ex):
    ex.run("double_click", {"coordinate": [1, 1]})
    ex.run("triple_click", {})
    assert [e[2] for e in ex.backend.events] == [2, 3]


def test_key_combo_and_repeat(ex):
    ex.run("key", {"text": "ctrl+s"})
    assert ex.backend.events == [("press", "ctrl"), ("press", "s"), ("release", "s"), ("release", "ctrl")]
    ex.backend.events.clear()
    ex.run("key", {"text": "Tab", "repeat": 3})
    assert ex.backend.events.count(("press", "tab")) == 3


def test_scroll_direction(ex):
    ex.run("scroll", {"scroll_direction": "down", "scroll_amount": 5, "coordinate": [10, 10]})
    assert ex.backend.events[-1][:3] == ("scroll", 0, -5)


def test_drag(ex):
    ex.run("left_click_drag", {"start_coordinate": [10, 10], "coordinate": [20, 10]})
    kinds = [e[0] for e in ex.backend.events]
    assert kinds == ["down", "up"]
    assert ex.backend.events[0][2] == (21, 21) and ex.backend.events[1][2] == (41, 21)


def test_cursor_position_in_screenshot_space(ex):
    ex.backend.pos = (401, 201)
    assert ex.run("cursor_position", {}) == "X=200, Y=100"


def test_out_of_bounds_raises(ex):
    with pytest.raises(ValueError):
        ex.run("left_click", {"coordinate": [5000, 5]})


def test_stop_interrupts(ex):
    ex.stop_event.set()
    with pytest.raises(Stopped):
        ex.run("type", {"text": "hello"})


def test_wait_is_interruptible(ex):
    threading.Timer(0.1, ex.stop_event.set).start()
    with pytest.raises(Stopped):
        ex.run("wait", {"duration": 30})


def test_unknown_action(ex):
    with pytest.raises(NotImplementedError):
        ex.run("teleport", {})


def test_pause_holds_actions_until_released(ex):
    ex.paused.set()
    threading.Timer(0.15, ex.paused.clear).start()
    t0 = __import__("time").monotonic()
    ex.run("key", {"text": "a"})
    assert __import__("time").monotonic() - t0 >= 0.1
    assert ("press", "a") in ex.backend.events


def test_stop_while_paused(ex):
    ex.paused.set()
    threading.Timer(0.1, ex.stop_event.set).start()
    with pytest.raises(Stopped):
        ex.run("key", {"text": "a"})
