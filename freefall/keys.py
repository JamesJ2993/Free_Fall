"""Key-name parsing. Pure Python so it can be tested anywhere.

Claude names keys the xdotool way ("Return", "ctrl+s", "alt+Tab",
"Page_Down", "super"). We normalise those names here, and actions.py turns
them into real key presses.
"""

from __future__ import annotations

# Lower-case alias -> canonical special-key name (pynput's Key attribute names).
SPECIAL_KEYS = {
    "return": "enter", "enter": "enter", "kp_enter": "enter",
    "tab": "tab",
    "escape": "esc", "esc": "esc",
    "space": "space",
    "backspace": "backspace", "back_space": "backspace",
    "delete": "delete", "del": "delete", "kp_delete": "delete",
    "insert": "insert", "ins": "insert",
    "home": "home", "end": "end",
    "page_up": "page_up", "pageup": "page_up", "prior": "page_up", "pgup": "page_up",
    "page_down": "page_down", "pagedown": "page_down", "next": "page_down", "pgdn": "page_down",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "ctrl": "ctrl", "control": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl_r", "control_l": "ctrl", "control_r": "ctrl_r",
    "alt": "alt", "alt_l": "alt", "alt_r": "alt_r", "option": "alt",
    "shift": "shift", "shift_l": "shift", "shift_r": "shift_r",
    "super": "cmd", "super_l": "cmd", "super_r": "cmd_r", "win": "cmd", "windows": "cmd",
    "cmd": "cmd", "command": "cmd", "meta": "cmd",
    "caps_lock": "caps_lock", "capslock": "caps_lock",
    "num_lock": "num_lock", "scroll_lock": "scroll_lock",
    "print": "print_screen", "print_screen": "print_screen", "printscreen": "print_screen", "prtsc": "print_screen",
    "pause": "pause", "break": "pause",
    "menu": "menu", "apps": "menu",
    "xf86audioraisevolume": "media_volume_up", "volume_up": "media_volume_up",
    "xf86audiolowervolume": "media_volume_down", "volume_down": "media_volume_down",
    "xf86audiomute": "media_volume_mute", "volume_mute": "media_volume_mute",
    "xf86audioplay": "media_play_pause", "xf86audiopause": "media_play_pause", "play_pause": "media_play_pause",
    "xf86audionext": "media_next", "xf86audioprev": "media_previous",
}
for _n in range(1, 21):
    SPECIAL_KEYS[f"f{_n}"] = f"f{_n}"

# Named keys that are really characters.
CHAR_KEYS = {
    "minus": "-", "plus": "+", "equal": "=", "equals": "=",
    "comma": ",", "period": ".", "dot": ".", "slash": "/", "backslash": "\\",
    "semicolon": ";", "apostrophe": "'", "quote": "'", "grave": "`", "backtick": "`",
    "bracketleft": "[", "bracketright": "]", "asterisk": "*", "underscore": "_",
    "exclam": "!", "at": "@", "numbersign": "#", "dollar": "$", "percent": "%",
    "ampersand": "&", "parenleft": "(", "parenright": ")", "question": "?",
    "colon": ":", "less": "<", "greater": ">", "bar": "|", "tilde": "~",
}
for _d in range(10):
    CHAR_KEYS[f"kp_{_d}"] = str(_d)

MODIFIERS = {"ctrl", "ctrl_r", "alt", "alt_r", "shift", "shift_r", "cmd", "cmd_r"}


def split_combo(text: str) -> list[str]:
    """'ctrl+shift+Escape' -> ['ctrl', 'shift', 'Escape']; 'ctrl++' -> ['ctrl', '+']."""
    text = text.strip()
    if not text:
        raise ValueError("Empty key name.")
    if text == "+":
        return ["+"]
    trailing_plus = text.endswith("++")
    if trailing_plus:
        text = text[:-2]
    parts = [p.strip() for p in text.split("+") if p.strip()]
    if trailing_plus:
        parts.append("+")
    if not parts:
        raise ValueError(f"Can't read key combination {text!r}.")
    return parts


def normalize_key(name: str) -> tuple[str, str]:
    """Return ('special', pynput_name) or ('char', character)."""
    if len(name) == 1:
        return ("char", name)
    low = name.lower()
    if low in SPECIAL_KEYS:
        return ("special", SPECIAL_KEYS[low])
    if low in CHAR_KEYS:
        return ("char", CHAR_KEYS[low])
    raise ValueError(f"Unknown key name {name!r}.")


def parse_combo(text: str) -> list[tuple[str, str]]:
    keys = [normalize_key(p) for p in split_combo(text)]
    # Single letters typed with modifiers should be lower case, or Windows
    # sends shift+letter instead of e.g. ctrl+s.
    if len(keys) > 1:
        keys = [(k, v.lower()) if k == "char" else (k, v) for k, v in keys]
    return keys


def parse_modifiers(text: str | None) -> list[str]:
    """Modifier keys held during a click or scroll, e.g. 'ctrl+shift'."""
    if not text:
        return []
    mods = []
    for kind, name in parse_combo(text):
        if kind != "special" or name not in MODIFIERS:
            raise ValueError(f"{text!r} is not a modifier combination (use shift, ctrl, alt, super).")
        mods.append(name)
    return mods


def hotkey_names(text: str) -> frozenset[str]:
    """Push-to-talk combo -> set of canonical names, e.g. {'ctrl', 'alt', 'space'}."""
    names = set()
    for kind, name in parse_combo(text):
        if kind == "special":
            names.add(name.removesuffix("_r"))
        else:
            names.add(name.lower())
    return frozenset(names)
