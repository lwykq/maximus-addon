"""Pictures of the screen, and which window is in front. Nothing here is written to disk."""

from __future__ import annotations

import ctypes
import io
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as w

import mss
import psutil
from PIL import Image

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = w.HWND
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
user32.IsIconic.argtypes = [w.HWND]
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]

# All on one thread that lives as long as the program. The library behind it damages memory when a thread that used it ends.
ONE = ThreadPoolExecutor(1, thread_name_prefix="screen")


def real_pixels() -> None:
    """Without this, a picture of a scaled screen comes out cut off."""
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


def screens() -> list[dict]:
    def ask() -> list[dict]:
        with mss.MSS() as s:                                      # a fresh one, so a screen you just plugged in counts
            return [{k: m[k] for k in ("left", "top", "width", "height")} for m in s.monitors[1:]]
    return ONE.submit(ask).result()


def front() -> tuple[int, str, str]:
    """(handle, title, program) of the window in front."""
    hwnd, pid, title = user32.GetForegroundWindow() or 0, w.DWORD(), ctypes.create_unicode_buffer(300)
    if not hwnd:
        return 0, "", ""
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    user32.GetWindowTextW(hwnd, title, 300)
    try:
        return hwnd, title.value, psutil.Process(pid.value).name()
    except psutil.Error:
        return hwnd, title.value, ""


def in_use(all_screens: list[dict]) -> int:
    """The screen with the window in front, counting from 1."""
    hwnd, r = front()[0], w.RECT()
    if hwnd and not user32.IsIconic(hwnd) and user32.GetWindowRect(hwnd, ctypes.byref(r)):
        x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        for n, m in enumerate(all_screens, 1):
            if 0 <= x - m["left"] < m["width"] and 0 <= y - m["top"] < m["height"]:
                return n
    return 1


def picture(screen: int, box: list[float] | None, most: int) -> bytes:
    """One screen as a JPEG of no more than `most` bytes. box = [left, top, right, bottom] in 0..1 to zoom in."""
    every = screens()
    if not 1 <= screen <= len(every):
        raise ValueError(f"There is no screen {screen}, only {len(every)}")
    area = every[screen - 1]
    if box:
        x0, y0, x1, y1 = [min(max(float(v), 0.0), 1.0) for v in box]
        if x1 - x0 < 0.02 or y1 - y0 < 0.02:
            raise ValueError("That zoom box is too small")
        area = {"left": area["left"] + round(x0 * area["width"]), "top": area["top"] + round(y0 * area["height"]),
                "width": round((x1 - x0) * area["width"]), "height": round((y1 - y0) * area["height"])}

    def grab() -> Image.Image:
        with mss.MSS() as s:
            shot = s.grab(area)
            return Image.frombytes("RGB", shot.size, bytes(shot.bgra), "raw", "BGRX")
    image = ONE.submit(grab).result()
    for longest in (1568, 1280, 1024, 800):
        image.thumbnail((longest, longest), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, "JPEG", quality=82)
        if out.tell() <= most:
            break
    return out.getvalue()
