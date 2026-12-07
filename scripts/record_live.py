"""Record a REAL terminal session: open a console, paste real commands via
clipboard, capture the actual screen pixels with ffmpeg gdigrab.

Usage:
    python scripts/record_live.py --test   # short smoke test (~10s)
    python scripts/record_live.py          # full demo (~90s)

Why clipboard instead of keystrokes: the system Chinese IME swallows spaces
and pops a candidate window when typing character by character. Pasting via
clipboard keeps commands exact and bypasses the IME entirely.

The API key is set in the console's startup line (not echoed to screen) and
never appears in any pasted command, so it cannot leak into the video.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import pyautogui
import win32clipboard
import win32con
import win32gui

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.05

ROOT = Path(__file__).resolve().parents[1]
WIN_TITLE = "EDA_DIFF_LIVE_DEMO_7F3A"
KEY = os.environ.get("EDA_DIFF_LLM_KEY", "")

WINDOW_GEOM = (80, 60, 2400, 1480)  # crop region of physical screen

EXPLAIN = (
    "python -c \"from eda_diff.server import call_tool; "
    "print(call_tool('explain_change', {'change': "
    "{'kind': 'component_removed', 'target': 'C3', 'severity': 'high', "
    "'detail': {'value': '100nF'}}})['content'][0]['text'])\""
)

STEPS_FULL = [
    ("python scripts/_rec_title.py 1", 2.5),
    ("python -m eda_diff.cli inspect tests/fixtures/real/case2_old", 4.0),
    ("python scripts/_rec_title.py 2", 2.0),
    ("python -m eda_diff.cli inspect tests/fixtures/real/case2_new", 4.0),
    ("python scripts/_rec_title.py 3", 2.0),
    ("python -m eda_diff.cli risk tests/fixtures/real/case2_old tests/fixtures/real/case2_new --format markdown", 7.0),
    ("python scripts/_rec_title.py 4", 2.0),
    ("python -m eda_diff.cli mcp --help", 3.0),
    ("python scripts/_rec_title.py 5", 2.0),
    (EXPLAIN, 6.0),
    ("python scripts/_rec_title.py 6", 2.0),
    ("set EDA_DIFF_LLM_KEY=", 0.8),
    (EXPLAIN, 5.0),
    ("python scripts/_rec_title.py 7", 2.0),
    ("python -m unittest discover -s tests -q", 9.0),
]

STEPS_TEST = [
    ("python scripts/_rec_title.py 1", 2.0),
    ("python -m eda_diff.cli inspect tests/fixtures/real/case2_old", 3.0),
]


def all_windows() -> list[int]:
    found: list[int] = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and WIN_TITLE in win32gui.GetWindowText(hwnd):
            found.append(hwnd)

    win32gui.EnumWindows(cb, None)
    return found


def close_stale_windows() -> None:
    """Close any leftover recording console from an earlier run."""
    for hwnd in all_windows():
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    if all_windows():
        time.sleep(1.0)


def wait_window(timeout: int = 15) -> int:
    end = time.time() + timeout
    while time.time() < end:
        wins = all_windows()
        if wins:
            return wins[0]
        time.sleep(0.3)
    raise RuntimeError("console window not found")


def paste_line(text: str) -> None:
    """Put command on clipboard and paste into console (IME-proof, no typos)."""
    win32clipboard.OpenClipboard()
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    win32clipboard.CloseClipboard()
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.15)
    pyautogui.press("enter")


def force_english_ime(hwnd: int) -> None:
    """Ask the console window to switch to en-US input so no candidate popup."""
    user32 = ctypes.windll.user32
    hkl = user32.LoadKeyboardLayoutW("00000409", 1)  # en-US
    user32.PostMessageW(hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0, hkl)


def main() -> None:
    test = "--test" in sys.argv
    steps = STEPS_TEST if test else STEPS_FULL
    out = ROOT / "docs" / ("demo_real_test.mp4" if test else "demo_real.mp4")

    close_stale_windows()

    # Startup line sets key + env silently (cmd /k does not echo its command).
    cmdline = (
        f'cmd /k "title {WIN_TITLE} & chcp 65001>nul & '
        f'cd /d {ROOT} & set PYTHONPATH=src & '
        f'set EDA_DIFF_LLM_KEY={KEY} & '
        f'python scripts/_rec_setfont.py & cls"'
    )
    subprocess.Popen(cmdline, creationflags=subprocess.CREATE_NEW_CONSOLE)
    hwnd = wait_window()
    print(f"[window] found hwnd={hwnd}")

    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    l, t, r, b = WINDOW_GEOM
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, l, t, r - l, b - t, 0)
    win32gui.SetForegroundWindow(hwnd)
    force_english_ime(hwnd)
    time.sleep(1.5)

    ff = subprocess.Popen(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "gdigrab", "-framerate", "20", "-i", "desktop",
            "-vf", f"crop={r - l}:{b - t}:{l}:{t},scale=1600:-2",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-pix_fmt", "yuv420p", str(out),
        ],
        stdin=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    print("[capture] started ->", out)

    try:
        for cmd, pause in steps:
            win32gui.SetForegroundWindow(hwnd)
            paste_line(cmd)
            time.sleep(pause)
    finally:
        time.sleep(0.5)
        try:
            ff.stdin.write(b"q\n")
            ff.stdin.flush()
            ff.wait(timeout=20)
        except Exception:
            ff.terminate()
            try:
                ff.wait(timeout=10)
            except subprocess.TimeoutExpired:
                ff.kill()

    print(f"[done] {out}  ({out.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
