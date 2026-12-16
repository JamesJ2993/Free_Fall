"""Screen capture and coordinate mapping.

Claude sees a scaled screenshot. Every coordinate it sends back is in that
screenshot's pixel space, so we map it to real screen pixels before acting.
"""

from __future__ import annotations

import base64
import io
import math
import sys
import threading
from dataclasses import dataclass

# Image limits for Claude Opus 4.7 and later (all models with the computer toolset).
MODEL_MAX_EDGE = 2576
MODEL_MAX_TOKENS = 4784


def enable_dpi_awareness() -> None:
    """Make Windows report real pixels, so clicks land where Claude aims.

    Must run before any window is created.
    """
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def resized_size(width: int, height: int, max_edge: int, max_tokens: int) -> tuple[int, int]:
    """The largest aspect-preserving size that fits Claude's image limits."""

    def fits(w: int, h: int) -> bool:
        return (
            math.ceil(w / 28) * 28 <= max_edge
            and math.ceil(h / 28) * 28 <= max_edge
            and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens
        )

    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width  # lo always fits; hi never fits
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def screenshot_size(width: int, height: int, max_long_edge: int) -> tuple[int, int]:
    """Size of the screenshot we send: the user's cap, then the model's limits."""
    long_edge = max(width, height)
    if long_edge > max_long_edge:
        scale = max_long_edge / long_edge
        width, height = max(1, round(width * scale)), max(1, round(height * scale))
    return resized_size(width, height, MODEL_MAX_EDGE, MODEL_MAX_TOKENS)


@dataclass(frozen=True)
class Monitor:
    left: int
    top: int
    width: int
    height: int


def pick_monitor(monitors: list[dict], index: int) -> Monitor:
    """monitors is mss's list: [all-screens, screen1, screen2, ...].

    index 0 means the primary monitor (the one at 0,0).
    """
    screens = monitors[1:] or monitors
    chosen = None
    if index <= 0:
        chosen = next((m for m in screens if m["left"] == 0 and m["top"] == 0), screens[0])
    elif index <= len(screens):
        chosen = screens[index - 1]
    else:
        raise ValueError(f"Monitor {index} not found; this PC has {len(screens)}.")
    return Monitor(chosen["left"], chosen["top"], chosen["width"], chosen["height"])


class CoordinateMapper:
    """Converts between screenshot pixels and absolute screen pixels."""

    def __init__(self, monitor: Monitor, shot_w: int, shot_h: int):
        self.monitor = monitor
        self.shot_w = shot_w
        self.shot_h = shot_h
        self.sx = monitor.width / shot_w
        self.sy = monitor.height / shot_h

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        if not (0 <= x < self.shot_w and 0 <= y < self.shot_h):
            raise ValueError(
                f"Coordinate ({x}, {y}) is outside the screenshot "
                f"({self.shot_w}x{self.shot_h})."
            )
        sx = self.monitor.left + min(int(x * self.sx + self.sx / 2), self.monitor.width - 1)
        sy = self.monitor.top + min(int(y * self.sy + self.sy / 2), self.monitor.height - 1)
        return sx, sy

    def to_shot(self, sx: int, sy: int) -> tuple[int, int]:
        x = (sx - self.monitor.left) / self.sx
        y = (sy - self.monitor.top) / self.sy
        return int(x), int(y)

    def region_to_monitor(self, region: list[int]) -> tuple[int, int, int, int]:
        """A zoom region in screenshot pixels -> a box relative to the monitor."""
        if len(region) != 4:
            raise ValueError("region must be [x0, y0, x1, y1].")
        x0, y0, x1, y1 = region
        x0, x1 = sorted((max(0, x0), min(self.shot_w, x1)))
        y0, y1 = sorted((max(0, y0), min(self.shot_h, y1)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            raise ValueError("Zoom region is empty or outside the screen.")
        return (
            int(x0 * self.sx),
            int(y0 * self.sy),
            min(self.monitor.width, math.ceil(x1 * self.sx)),
            min(self.monitor.height, math.ceil(y1 * self.sy)),
        )


def encode_image(img, image_format: str) -> dict:
    """PIL image -> an image content block."""
    buf = io.BytesIO()
    if image_format == "png":
        img.save(buf, format="PNG", optimize=False)
        media_type = "image/png"
    else:
        img.convert("RGB").save(buf, format="JPEG", quality=90)
        media_type = "image/jpeg"
    data = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}


class Screen:
    """Captures one monitor and scales it for Claude."""

    def __init__(self, monitor_index: int = 0, max_long_edge: int = 1600, image_format: str = "jpeg"):
        import mss

        self._local = threading.local()
        with mss.mss() as sct:
            self.monitor = pick_monitor(sct.monitors, monitor_index)
            self.monitor_count = len(sct.monitors) - 1
        shot_w, shot_h = screenshot_size(self.monitor.width, self.monitor.height, max_long_edge)
        self.mapper = CoordinateMapper(self.monitor, shot_w, shot_h)
        self.image_format = image_format

    def _sct(self):
        # mss handles are not safe to share between threads.
        if not hasattr(self._local, "sct"):
            import mss

            self._local.sct = mss.mss()
        return self._local.sct

    def capture(self):
        from PIL import Image

        m = self.monitor
        raw = self._sct().grab({"left": m.left, "top": m.top, "width": m.width, "height": m.height})
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    def screenshot_block(self) -> dict:
        from PIL import Image

        img = self.capture()
        size = (self.mapper.shot_w, self.mapper.shot_h)
        if img.size != size:
            img = img.resize(size, Image.LANCZOS)
        return encode_image(img, self.image_format)

    def zoom_block(self, region: list[int]) -> dict:
        from PIL import Image

        box = self.mapper.region_to_monitor(region)
        crop = self.capture().crop(box)
        # Scale the crop to fit within our usual screenshot size, keeping its shape.
        cw, ch = crop.size
        scale = min(self.mapper.shot_w / cw, self.mapper.shot_h / ch)
        size = (max(1, int(cw * scale)), max(1, int(ch * scale)))
        size = resized_size(size[0], size[1], MODEL_MAX_EDGE, MODEL_MAX_TOKENS)
        if size != crop.size:
            crop = crop.resize(size, Image.LANCZOS)
        return encode_image(crop, "png")
