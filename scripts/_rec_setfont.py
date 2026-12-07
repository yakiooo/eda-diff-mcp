"""Set the current console font larger, for readable recording."""
import ctypes
from ctypes import wintypes


class COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class CONSOLE_FONT_INFOEX(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("nFont", wintypes.DWORD),
        ("dwFontSize", COORD),
        ("FontFamily", wintypes.UINT),
        ("FontWeight", wintypes.UINT),
        ("FaceName", wintypes.WCHAR * 32),
    ]


kernel32 = ctypes.windll.kernel32
h = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
font = CONSOLE_FONT_INFOEX()
font.cbSize = ctypes.sizeof(font)
font.dwFontSize.X = 0
font.dwFontSize.Y = 26
font.FontFamily = 0
font.FontWeight = 400
font.FaceName = "Consolas"
ok = kernel32.SetCurrentConsoleFontEx(h, False, ctypes.byref(font))
print("[font] size=26px, ok=", ok)
