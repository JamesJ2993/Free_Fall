"""Settings: a TOML file the user can edit, with safe defaults."""

from __future__ import annotations

import copy
import os
import sys
import tomllib
from pathlib import Path

DEFAULT_CONFIG_TEXT = """\
# Freefall settings. Edit this file, then restart Freefall.

[claude]
model = "claude-opus-5-5"
# How hard Claude thinks before acting: low | medium | high | xhigh | max.
# Lower is faster and cheaper; higher is more careful.
effort = "medium"
# true = faster responses at twice the token price.
fast_mode = false
# If Claude declines a request for safety reasons, let the API retry it on
# another Claude model automatically.
refusal_fallback = true
# Show Claude's short progress notes on screen while it works.
show_progress_notes = true
# Give up on a single task after this many back-and-forth steps.
max_steps_per_task = 60

[screen]
# 0 = your primary monitor. 1, 2, 3 = a specific monitor (experimental).
monitor = 0
# Screenshots sent to Claude are scaled so the long edge fits this size.
# Lower = cheaper and faster, higher = sharper (max useful value 2576).
max_long_edge = 1600
# "jpeg" uploads faster; "png" keeps small text sharpest.
image_format = "jpeg"
# Seconds to wait after an action so the screen can update.
settle_seconds = 0.4
# Seconds the mouse takes to glide to a target (0 = jump instantly).
mouse_glide_seconds = 0.12

[voice]
# Hold this key combination while you talk; release it when you're done.
push_to_talk = "ctrl+alt+space"
# Speech-to-text model that runs on your PC:
# tiny.en | base.en | small.en | medium.en   (bigger = more accurate, slower)
whisper_model = "base.en"
# Read Claude's replies out loud.
speak_replies = true
# Part of a Windows voice name, e.g. "Zira" or "David". Empty = default voice.
voice_name = ""
# -10 (slow) to 10 (fast).
speech_rate = 1

[safety]
# Ask you before sending, deleting, buying, submitting or changing settings.
confirm_risky_actions = true
# Moving the mouse yourself stops Claude straight away.
mouse_takeover = true
# How far (in pixels) you must move the mouse to take over.
takeover_pixels = 40
# Claude won't act while the active window's title contains any of these,
# e.g. ["KeePass", "Bank", "1Password"].
blocked_apps = []
"""

_DEFAULTS = tomllib.loads(DEFAULT_CONFIG_TEXT)


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "Freefall"


def config_path() -> Path:
    return config_dir() / "config.toml"


def _merge(defaults: dict, overrides: dict) -> dict:
    merged = copy.deepcopy(defaults)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: Path | None = None) -> dict:
    """Load settings, writing the default file on first run."""
    path = path or config_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_CONFIG_TEXT, encoding="utf-8")
        return copy.deepcopy(_DEFAULTS)
    with path.open("rb") as f:
        user = tomllib.load(f)
    return _merge(_DEFAULTS, user)


def defaults() -> dict:
    return copy.deepcopy(_DEFAULTS)
