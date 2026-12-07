"""Record a REAL screen capture showing BOTH the JLCEDA editor GUI and terminal.

Story: the editor shows the schematic with U1/R1/C3, a CLI command deletes the
100nF decoupling cap C3 (the symbol disappears live), then the diff tool detects
DECOUPLING_REMOVED. Cause and effect are visible in one take.

Mechanism:
  * A visible JLCEDA GUI session is opened on the real .eprj3 project.
  * A terminal window is pasted short, readable commands via clipboard (IME-proof).
  * Each EDA action is a REAL `lceda-pro invoke` call (see rec_eda_action.py).
  * ffmpeg gdigrab captures actual screen pixels; no synthetic frames.
  * The LLM key is never shown; only the diff/risk commands appear on screen.

Usage:
  EDA_DIFF_LLM_KEY=<key> python scripts/record_gui.py
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pyautogui
import win32clipboard
import win32con
import win32gui

# Make window coordinates physical pixels so SetWindowPos matches gdigrab capture.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.05

ROOT = Path(__file__).resolve().parents[1]
BIN = r"C:/Program Files/lceda-pro/lceda-pro.exe"
PROJ = r"C:/Users/yako0/Documents/LCEDA-Pro/projects/DemoRec/case2real.eprj3"
PAGE_UUID = "dd12bd174e98be33"
SESSION_FILE = ROOT / ".rec_session"
WIN_TITLE = "EDA_DIFF_GUI_DEMO_9C4B"
KEY = __import__("os").environ.get("EDA_DIFF_LLM_KEY", "")

TEST = "--test" in sys.argv
OUT = ROOT / "docs" / ("demo_gui_test.mp4" if TEST else "demo_gui.mp4")
# Editor fills the screen; terminal is a strip along the bottom (below the canvas).
# Process is DPI-aware, so all coords are physical pixels (match gdigrab).
# Editor fills the TOP of the screen; terminal is a permanent strip at the BOTTOM.
# Both stay visible in one take, and full width hides other desktop windows.
EDA_RECT = (0, 0, 2560, 1040)       # physical: top 2/3, full width
TERM_RECT = (40, 1060, 2520, 1570)  # physical: bottom strip, near-full width
SCREEN_GEOM = (0, 0, 2560, 1600)    # physical pixels for ffmpeg crop

EXPLAIN = (
    "python -c \"from eda_diff.server import call_tool; "
    "print(call_tool('explain_change', {'change': "
    "{'kind': 'component_removed', 'target': 'C3', 'severity': 'high', "
    "'detail': {'value': '100nF'}}})['content'][0]['text'])\""
)


def find_window(title_part: str) -> int:
    found = [0]

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and title_part in win32gui.GetWindowText(hwnd):
            found[0] = hwnd

    win32gui.EnumWindows(cb, None)
    return found[0]


def find_eda() -> int:
    for part in ("嘉立创EDA", "JLCEDA Pro"):
        h = find_window(part)
        if h:
            return h
    return 0


def close_stale() -> None:
    for hwnd in (find_window(WIN_TITLE),):
        if hwnd:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    time.sleep(0.8)


def paste_line(text: str) -> None:
    win32clipboard.OpenClipboard()
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    win32clipboard.CloseClipboard()
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.15)
    pyautogui.press("enter")


def force_english(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    hkl = user32.LoadKeyboardLayoutW("00000409", 1)
    user32.PostMessageW(hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0, hkl)


def eda_invoke(code: str, session: str) -> dict:
    proc = subprocess.run(
        [BIN, "invoke", "--session", session, "--ext-uuid", "eda",
         "--timeout", "60000", "--code", code],
        capture_output=True, text=True, timeout=90,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("ok"):
                return d.get("value", {})
    raise RuntimeError(f"invoke failed: {proc.stdout[-300:]} {proc.stderr[-200:]}")


def main() -> None:
    close_stale()

    # Reuse the already-open visible editor session (see docs: open --path PROJ
    # + openDocument(PAGE_UUID) + dismiss the version popup once). This avoids
    # re-triggering the Electron update popup on every recording.
    session = SESSION_FILE.read_text(encoding="utf-8").strip()
    print(f"[eda] reusing session={session}")

    eda = 0
    for _ in range(30):
        eda = find_eda()
        if eda:
            break
        time.sleep(0.5)
    if not eda:
        raise RuntimeError("EDA window not found; run: lceda-pro open --path <proj>")

    win32gui.ShowWindow(eda, win32con.SW_RESTORE)
    el, et, er, eb = EDA_RECT
    win32gui.SetWindowPos(eda, win32con.HWND_NOTOPMOST, el, et, er - el, eb - et, 0)
    win32gui.SetForegroundWindow(eda)
    time.sleep(1)

    # Ensure C3 exists before the take (restore if a prior run removed it).
    restore = """
const cs = await eda.sch_PrimitiveComponent.getAll();
const has = cs.find(c => c.getState_Designator() === 'C3');
if (has) return {ok:1};
const lib={libraryType:"3",libraryUuid:"0819f05c4eef4c71ace90d822a990e87",uuid:"18db11499a04403ba8c98e2f7a687fbc"};
const c=await eda.sch_PrimitiveComponent.create(lib,600,500,undefined,90,false,true,true);
const id=c.getState_PrimitiveId();
const pre=(await eda.sch_PrimitiveComponent.get(id)).getState_OtherProperty();
pre.Value="100nF"; pre["Supplier Part"]="C14663";
await eda.sch_PrimitiveComponent.modify(id,{designator:"C3",otherProperty:pre});
await eda.sch_Document.save();
return {ok:1};
"""
    eda_invoke(restore, session)
    time.sleep(0.5)
    win32gui.SetForegroundWindow(eda)

    # --- Start terminal window (bottom strip). ---
    cmdline = (
        f'cmd /k "title {WIN_TITLE} & chcp 65001>nul & '
        f'cd /d {ROOT} & set PYTHONPATH=src & '
        f'set EDA_DIFF_LLM_KEY={KEY} & '
        f'python scripts/_rec_setfont.py & cls"'
    )
    subprocess.Popen(cmdline, creationflags=subprocess.CREATE_NEW_CONSOLE)
    term = 0
    for _ in range(40):
        term = find_window(WIN_TITLE)
        if term:
            break
        time.sleep(0.3)
    if not term:
        raise RuntimeError("terminal window not found")

    win32gui.ShowWindow(term, win32con.SW_RESTORE)
    l, t, r, b = TERM_RECT
    win32gui.SetWindowPos(term, win32con.HWND_TOPMOST, l, t, r - l, b - t, 0)
    # Put editor back on top of the terminal only in the top region (no overlap).
    win32gui.SetWindowPos(eda, win32con.HWND_TOPMOST, el, et, er - el, eb - et, 0)
    force_english(term)
    win32gui.SetForegroundWindow(term)
    time.sleep(1)

    # --- Start screen capture (physical pixels, scaled down). ---
    x0, y0, x1, y1 = SCREEN_GEOM
    ff = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "gdigrab", "-framerate", "20", "-i", "desktop",
         "-vf", f"crop={x1}:{y1}:{x0}:{y0},scale=1600:-2",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
         "-pix_fmt", "yuv420p", str(OUT)],
        stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    print(f"[capture] -> {OUT}")

    def show_eda(sec: float) -> None:
        # Editor stays topmost so it is never covered; terminal strip is separate.
        win32gui.SetForegroundWindow(eda)
        time.sleep(sec)

    def show_term(sec: float) -> None:
        win32gui.SetForegroundWindow(term)
        time.sleep(sec)

    try:
        # Scene 1: editor with all three components, terminal lists them.
        win32gui.SetForegroundWindow(term)
        paste_line("python scripts/rec_eda_action.py list")
        time.sleep(2.0)
        show_eda(2.5)

        # Scene 2: delete C3 from the LIVE editor while user watches the canvas.
        win32gui.SetForegroundWindow(term)
        paste_line("python scripts/rec_eda_action.py delete-c3")
        time.sleep(2.0)
        show_eda(3.0)  # symbol visibly gone

        # Scene 3: save to disk.
        win32gui.SetForegroundWindow(term)
        paste_line("python scripts/rec_eda_action.py save")
        time.sleep(1.5)
        show_eda(1.5)

        if not TEST:
            # Scene 4: run the diff tool on the two real project states.
            win32gui.SetForegroundWindow(term)
            paste_line("python -m eda_diff.cli risk tests/fixtures/real/case2_old \"C:/Users/yako0/Documents/LCEDA-Pro/projects/DemoRec\" --format markdown")
            time.sleep(5.0)

            # Scene 5: MCP tools + model explanation + degradation (short).
            paste_line("python -m eda_diff.cli mcp --help")
            time.sleep(2.0)
            paste_line(EXPLAIN)
            time.sleep(4.0)

            # Scene 6: tests.
            paste_line("python -m unittest discover -s tests -q")
            time.sleep(8.0)
    finally:
        time.sleep(0.5)
        try:
            ff.stdin.write(b"q\n")
            ff.stdin.flush()
            ff.wait(timeout=25)
        except Exception:
            ff.terminate()
            try:
                ff.wait(timeout=10)
            except subprocess.TimeoutExpired:
                ff.kill()

    print(f"[done] {OUT}  ({OUT.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
