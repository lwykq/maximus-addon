"""The see-through window on top of the others. Per-pixel transparency is a Windows feature that is used directly here."""

from __future__ import annotations

import ctypes
from ctypes import wintypes as w

import webview

SIZES = {"alone": (112, 112), "talking": (340, 230)}
MARGIN = 14
GWL_EXSTYLE, TOOLWINDOW, APPWINDOW = -20, 0x80, 0x40000

u = ctypes.WinDLL("user32")
u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
u.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
u.GetDpiForWindow.argtypes = [w.HWND]
u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype = [w.HWND, w.DWORD], w.HMONITOR


class _Monitor(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("full", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


class _Accent(ctypes.Structure):
    _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]


class _Attribute(ctypes.Structure):
    _fields_ = [("attribute", ctypes.c_int), ("data", ctypes.POINTER(_Accent)), ("size", ctypes.c_size_t)]


u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(_Monitor)]
_Hook = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
u.SetWindowsHookExW.argtypes, u.SetWindowsHookExW.restype = [ctypes.c_int, _Hook, w.HINSTANCE, w.DWORD], w.HHOOK
u.CallNextHookEx.argtypes, u.CallNextHookEx.restype = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM], ctypes.c_ssize_t


@_Hook
def _refuse(what: int, a: int, b: int) -> int:
    return 1 if what in (5, 9) else u.CallNextHookEx(None, what, a, b)     # 5: come to the front, 9: take the keyboard


def stay_behind() -> None:
    """Somebody may be typing or playing when he shows up. The window library puts a new window in front for a moment, and that
    would take the keyboard away, so Windows is told to refuse it. Clicks still work."""
    from webview.platforms.winforms import BrowserView
    form = BrowserView.BrowserForm
    begin = form.__init__

    def quietly(self, *args, **more) -> None:
        u.SetWindowsHookExW(5, _refuse, None, ctypes.windll.kernel32.GetCurrentThreadId())    # only for his own thread
        begin(self, *args, **more)
    form.__init__ = quietly
    form.on_shown = lambda self, *_: self.shown.set()


class Glass:
    def __init__(self, page: str, clicks: object):
        stay_behind()
        width, height = SIZES["alone"]
        self.hwnd = 0
        self.window = webview.create_window("Maximus", html=page, js_api=clicks, width=width, height=height, frameless=True, easy_drag=False,
                                            on_top=True, transparent=True, shadow=False, min_size=(60, 40), focus=False)

    def prepare(self) -> None:
        """Once the window exists: make it truly see-through, keep it out of the taskbar, and put it in the corner."""
        if not self.window.events.loaded.wait(20):
            raise RuntimeError("his window didn't load")
        from System import Action
        from System.Drawing import Color
        form = self.window.native
        self.hwnd = form.Handle.ToInt64()

        def see_through() -> None:
            form.BackColor = Color.Black
            accent = _Accent(2, 2, 0, 0)
            u.SetWindowCompositionAttribute(w.HWND(self.hwnd), ctypes.byref(_Attribute(19, ctypes.pointer(accent), ctypes.sizeof(accent))))
        form.Invoke(Action(see_through))
        u.ShowWindow(self.hwnd, 0)
        style = u.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(self.hwnd, GWL_EXSTYLE, (style | TOOLWINDOW) & ~APPWINDOW)
        left, top, right, bottom = self.room()
        self.put(right - MARGIN - 1, bottom - MARGIN - 1, right - MARGIN, bottom - MARGIN, "alone")
        self.show()

    def show(self) -> None:
        u.ShowWindow(self.hwnd, 4)        # without taking the keyboard away from anybody

    def rect(self) -> tuple[int, int, int, int]:
        r = w.RECT()
        u.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def room(self) -> tuple[int, int, int, int]:
        """The screen he is on, without the taskbar."""
        info = _Monitor(size=ctypes.sizeof(_Monitor))
        u.GetMonitorInfoW(u.MonitorFromWindow(self.hwnd, 2), ctypes.byref(info))
        return info.work.left, info.work.top, info.work.right, info.work.bottom

    def put(self, x0: int, y0: int, x1: int, y1: int, size: str) -> dict:
        """From where he is to another size. He grows away from the nearest corner, so he seems to stay in his place."""
        k = (u.GetDpiForWindow(self.hwnd) or 96) / 96
        width, height = [round(v * k) for v in SIZES[size]]
        left, top, right, bottom = self.room()
        x = x1 - width if x0 + x1 > left + right else x0
        y = y1 - height if y0 + y1 > top + bottom else y0
        x, y = min(max(x, left), right - width), min(max(y, top), bottom - height)
        u.SetWindowPos(self.hwnd, -1, x, y, width, height, 0x0010)
        return {"left": 2 * x + width <= left + right, "top": 2 * y + height <= top + bottom}
