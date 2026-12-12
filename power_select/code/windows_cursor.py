"""Display the Cross C asset through Windows' native cursor compositor."""

import sys
from pathlib import Path

if sys.platform == "win32":
    import ctypes as ct
    from ctypes import wintypes as wt

    user32 = ct.WinDLL("user32", use_last_error=True)
    comctl32 = ct.WinDLL("comctl32", use_last_error=True)
    subclass_proc = ct.WINFUNCTYPE(
        ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, ct.c_size_t, ct.c_size_t
    )
    user32.GetActiveWindow.restype = wt.HWND
    user32.LoadImageW.argtypes = (
        wt.HINSTANCE,
        wt.LPCWSTR,
        wt.UINT,
        ct.c_int,
        ct.c_int,
        wt.UINT,
    )
    user32.LoadImageW.restype = wt.HANDLE
    user32.SetCursor.argtypes = (wt.HANDLE,)
    user32.SetCursor.restype = wt.HANDLE
    user32.DestroyCursor.argtypes = (wt.HANDLE,)
    comctl32.SetWindowSubclass.argtypes = (
        wt.HWND,
        subclass_proc,
        ct.c_size_t,
        ct.c_size_t,
    )
    comctl32.RemoveWindowSubclass.argtypes = (wt.HWND, subclass_proc, ct.c_size_t)
    comctl32.DefSubclassProc.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    comctl32.DefSubclassProc.restype = ct.c_ssize_t


WM_SETCURSOR = 0x0020
WM_NCDESTROY = 0x0082
HTCLIENT = 1
IMAGE_CURSOR = 2
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
ASSET_DIRECTORY = Path(__file__).resolve().parents[1] / "icons"
CURSOR_ASSETS = {
    "cross": ("cursor_crossc.cur", 0),
    "brush_center": ("cursor_crossc.cur", 22),
    "brush_preview": ("cursor_crossc_brush.cur", 32),
}
active_windows = {}
cursor_handles = {}


def _window_proc(hwnd, message, wparam, lparam, subclass_id, ref_data):
    if message == WM_NCDESTROY:
        hide(hwnd)
    elif (
        message == WM_SETCURSOR
        and lparam & 0xFFFF == HTCLIENT
        and hwnd in active_windows
    ):
        user32.SetCursor(active_windows[hwnd])
        return 1
    return comctl32.DefSubclassProc(hwnd, message, wparam, lparam)


if sys.platform == "win32":
    callback = subclass_proc(_window_proc)


def show(shape):
    if sys.platform != "win32":
        return None
    hwnd = user32.GetActiveWindow()
    if not hwnd:
        return None
    handle = cursor_handles.get(shape)
    if handle is None:
        filename, size = CURSOR_ASSETS[shape]
        flags = LR_LOADFROMFILE if size else LR_LOADFROMFILE | LR_DEFAULTSIZE
        handle = user32.LoadImageW(
            None,
            str(ASSET_DIRECTORY / filename),
            IMAGE_CURSOR,
            size,
            size,
            flags,
        )
        if not handle:
            return None
        cursor_handles[shape] = handle
    if hwnd not in active_windows:
        if not comctl32.SetWindowSubclass(hwnd, callback, 1, 0):
            return None
    active_windows[hwnd] = handle
    user32.SetCursor(handle)
    return hwnd


def hide(hwnd):
    if hwnd in active_windows:
        active_windows.pop(hwnd)
        comctl32.RemoveWindowSubclass(hwnd, callback, 1)


def release():
    for hwnd in tuple(active_windows):
        hide(hwnd)
    for handle in cursor_handles.values():
        user32.DestroyCursor(handle)
    cursor_handles.clear()
