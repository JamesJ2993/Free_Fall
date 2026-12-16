import threading
import time
from types import SimpleNamespace as NS

from freefall.config import defaults
from freefall.input_monitor import InputMonitor, key_name


def special(name):
    return NS(name=name, vk=None, char=None)


def char(c, vk=None):
    return NS(name=None, vk=vk, char=c)


def make(busy=True):
    calls = []
    ex = NS(acting=threading.Event(), last_agent_pos=(100, 100))
    mon = InputMonitor(
        defaults(), ex, lambda: busy,
        on_ptt_start=lambda: calls.append("start"),
        on_ptt_end=lambda: calls.append("end"),
        on_stop=lambda msg: calls.append("stop"),
        on_takeover=lambda msg: calls.append("takeover"),
    )
    return mon, ex, calls


def test_key_names():
    assert key_name(special("ctrl_l")) == "ctrl"
    assert key_name(special("alt_gr")) == "alt"
    assert key_name(special("space")) == "space"
    assert key_name(char("\x01", vk=0x41)) == "a"  # ctrl+A arrives as a control char
    assert key_name(char("Q")) == "q"


def test_push_to_talk_press_and_release():
    mon, _, calls = make()
    mon._on_press(special("ctrl_l"), False)
    mon._on_press(special("alt_l"), False)
    mon._on_press(special("space"), False)
    mon._on_press(special("space"), False)  # key repeat: no second start
    mon._on_release(special("space"), False)
    assert calls == ["start", "end"]


def test_double_escape_stops_even_while_acting():
    mon, ex, calls = make()
    ex.acting.set()  # Claude is typing, but these presses are the user's (injected=False)
    mon._on_press(special("esc"), False)
    mon._on_press(special("esc"), False)
    assert calls == ["stop"]


def test_injected_keys_are_ignored():
    mon, _, calls = make()
    mon._on_press(special("esc"), True)
    mon._on_press(special("esc"), True)
    assert calls == []


def test_slow_escapes_do_not_stop():
    mon, _, calls = make()
    mon._on_press(special("esc"), False)
    mon.last_esc = time.monotonic() - 2
    mon._on_press(special("esc"), False)
    assert calls == []


def test_mouse_takeover():
    mon, ex, calls = make()
    mon._on_move(110, 105, False)  # small jitter: ignored
    mon._on_move(400, 400, True)   # Claude's own move: ignored
    assert calls == []
    mon._on_move(400, 400, False)
    assert calls == ["takeover"]
    assert ex.last_agent_pos is None


def test_no_takeover_when_idle():
    mon, _, calls = make(busy=False)
    mon._on_move(900, 900, False)
    assert calls == []
