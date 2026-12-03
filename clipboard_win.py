"""把 PIL 图片复制到 Windows 剪贴板（CF_DIB），方便直接粘贴到网页后台、微信等。"""
import ctypes
import io
import sys
from ctypes import wintypes

CF_DIB = 8
GMEM_MOVEABLE = 0x0002


def copy_image(img):
    if sys.platform != "win32":
        raise RuntimeError("仅支持 Windows")
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "BMP")
    data = buf.getvalue()[14:]  # 去掉 BMP 文件头，剩下就是 DIB

    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.OpenClipboard.argtypes = [wintypes.HWND]

    if not u32.OpenClipboard(None):
        raise RuntimeError("剪贴板被占用，请稍后再试")
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        if not u32.SetClipboardData(CF_DIB, h):
            raise RuntimeError("写入剪贴板失败")
    finally:
        u32.CloseClipboard()
