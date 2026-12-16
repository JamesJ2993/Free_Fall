"""The control panel and the on-screen overlay (Tkinter, no extra installs).

* Control panel: a small always-on-top window with status, a text box for
  typed commands, Stop, New chat, and Approve/Deny when Claude asks first.
* Overlay: a transparent, click-through layer over the monitor that circles
  where Claude is about to click and shows captions. It's hidden from
  screenshots, so Claude never sees its own drawings.

Tk must run on the main thread; other threads call the public methods, which
queue the work for the Tk thread.
"""

from __future__ import annotations

import queue
import tkinter as tk
from tkinter import ttk

from . import winutil

KEY_COLOR = "#ff00fe"  # painted pixels of this colour become see-through
ACCENT = "#d97757"
PANEL_W = 380


class Ui:
    def __init__(self, monitor, on_submit, on_stop, on_new_chat, on_confirm, hotkey_label: str):
        self.monitor = monitor
        self.on_submit = on_submit
        self.on_stop = on_stop
        self.on_new_chat = on_new_chat
        self.on_confirm = on_confirm
        self._q: queue.Queue = queue.Queue()
        self._last_external_hwnd = 0
        self._caption_job = None

        self.root = tk.Tk()
        self.root.title("Freefall")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        # Scale the panel for high-DPI displays (the app is DPI-aware).
        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.panel_w = int(PANEL_W * self.scale)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self._build_panel(hotkey_label)
        self._build_overlay()
        self.root.after(30, self._drain)
        self.root.after(500, self._track_foreground)

    # --- construction ------------------------------------------------------
    def _h(self, px: int) -> int:
        return int(px * self.scale)

    def _build_panel(self, hotkey_label: str) -> None:
        r = self.root
        m = self.monitor
        r.geometry(f"{self.panel_w}x{self._h(250)}+{m.left + m.width - self.panel_w - 24}+{m.top + 24}")
        frame = ttk.Frame(r, padding=10)
        frame.pack(fill="both", expand=True)

        self.status = tk.StringVar(value="Starting…")
        self.heard = tk.StringVar(value=f"Hold {hotkey_label} and talk, or type below.")
        ttk.Label(frame, text="Freefall", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, textvariable=self.status, wraplength=self.panel_w - 30).pack(anchor="w", pady=(2, 2))
        ttk.Label(frame, textvariable=self.heard, wraplength=self.panel_w - 30, foreground="#666").pack(anchor="w")

        self.confirm_frame = ttk.Frame(frame)
        self.confirm_text = tk.StringVar()
        ttk.Label(self.confirm_frame, textvariable=self.confirm_text, wraplength=self.panel_w - 30,
                  foreground=ACCENT).pack(anchor="w")
        btns = ttk.Frame(self.confirm_frame)
        btns.pack(anchor="w", pady=4)
        ttk.Button(btns, text="Approve", command=lambda: self._confirm(True)).pack(side="left")
        ttk.Button(btns, text="Deny", command=lambda: self._confirm(False)).pack(side="left", padx=6)

        entry_row = ttk.Frame(frame)
        entry_row.pack(side="bottom", fill="x", pady=(8, 0))
        self.entry = ttk.Entry(entry_row)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self._submit())
        ttk.Button(entry_row, text="Send", command=self._submit).pack(side="left", padx=(6, 0))

        ctl = ttk.Frame(frame)
        ctl.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(ctl, text="■ Stop  (Esc Esc)", command=lambda: self.on_stop("Stopped.")).pack(side="left")
        ttk.Button(ctl, text="New chat", command=self.on_new_chat).pack(side="left", padx=6)

    def _build_overlay(self) -> None:
        m = self.monitor
        ov = tk.Toplevel(self.root)
        ov.overrideredirect(True)
        ov.geometry(f"{m.width}x{m.height}+{m.left}+{m.top}")
        ov.configure(bg=KEY_COLOR)
        ov.attributes("-topmost", True)
        try:
            ov.attributes("-transparentcolor", KEY_COLOR)
        except tk.TclError:  # not Windows: keep the overlay out of the way
            ov.withdraw()
        self.canvas = tk.Canvas(ov, bg=KEY_COLOR, highlightthickness=0, width=m.width, height=m.height)
        self.canvas.pack(fill="both", expand=True)
        self.overlay = ov
        hwnd = winutil.toplevel_hwnd(ov)
        winutil.make_click_through(hwnd)
        winutil.exclude_from_capture(hwnd)

    # --- thread-safe API ---------------------------------------------------
    def post(self, fn, *args) -> None:
        self._q.put((fn, args))

    def set_status(self, text: str) -> None:
        self.post(self.status.set, text)

    def set_heard(self, text: str) -> None:
        self.post(self.heard.set, text)

    def caption(self, text: str, seconds: float = 6.0) -> None:
        self.post(self._caption, text, seconds)

    def show_target(self, x: int, y: int) -> None:
        self.post(self._ring, x - self.monitor.left, y - self.monitor.top)

    def ask_confirm(self, description: str) -> None:
        self.post(self._show_confirm, description)

    def clear_confirm(self) -> None:
        self.post(self._hide_confirm)

    def quit(self) -> None:
        self.root.quit()

    def mainloop(self) -> None:
        self.root.mainloop()

    # --- Tk-thread internals -----------------------------------------------
    def _drain(self) -> None:
        try:
            while True:
                fn, args = self._q.get_nowait()
                try:
                    fn(*args)
                except Exception:  # keep the UI alive whatever happens
                    pass
        except queue.Empty:
            pass
        self.root.after(30, self._drain)

    def _track_foreground(self) -> None:
        """Remember the last window that wasn't ours, to hand focus back."""
        hwnd = winutil.foreground_hwnd()
        if hwnd and hwnd != winutil.toplevel_hwnd(self.root):
            self._last_external_hwnd = hwnd
        self.root.after(500, self._track_foreground)

    def _submit(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        # Give the keyboard back to the app you were using, so Claude's typing
        # doesn't land in this text box.
        winutil.set_foreground(self._last_external_hwnd)
        self.on_submit(text)

    def _hide_confirm(self) -> None:
        self.confirm_frame.pack_forget()
        self.root.geometry(f"{self.panel_w}x{self._h(250)}")

    def _confirm(self, approved: bool) -> None:
        self._hide_confirm()
        winutil.set_foreground(self._last_external_hwnd)
        self.on_confirm(approved)

    def _show_confirm(self, description: str) -> None:
        self.confirm_text.set(f"Claude wants to: {description}\nSay “yes” / “no”, or click:")
        self.confirm_frame.pack(anchor="w", fill="x", pady=(6, 0))
        self.root.geometry(f"{self.panel_w}x{self._h(330)}")

    def _ring(self, x: int, y: int) -> None:
        c = self.canvas
        items = [
            c.create_oval(x - 22, y - 22, x + 22, y + 22, outline=ACCENT, width=4),
            c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=ACCENT, outline=ACCENT),
        ]
        self.root.after(900, lambda: [c.delete(i) for i in items])

    def _caption(self, text: str, seconds: float) -> None:
        c = self.canvas
        c.delete("caption")
        if self._caption_job:
            self.root.after_cancel(self._caption_job)
        if len(text) > 220:
            text = text[:217] + "…"
        w, h = self.monitor.width, self.monitor.height
        t = c.create_text(w // 2, h - 90, text=text, fill="white", font=("Segoe UI", 15),
                          width=min(900, w - 80), tags="caption")
        x0, y0, x1, y1 = c.bbox(t)
        bg = c.create_rectangle(x0 - 16, y0 - 10, x1 + 16, y1 + 10, fill="#262624", outline=ACCENT,
                                width=2, tags="caption")
        c.tag_raise(t, bg)
        self._caption_job = self.root.after(int(seconds * 1000), lambda: c.delete("caption"))
