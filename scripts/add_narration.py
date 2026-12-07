"""Add a Chinese voice-over to the demo videos.

Narration is generated with edge-tts (zh-CN-YunxiNeural) through the proxy in
HTTPS_PROXY, split into segments aligned with the on-screen subtitles, then
mixed into the existing videos. Video streams are copied, not re-encoded.

Usage:
    python scripts/add_narration.py

Requires: pip install edge-tts; ffmpeg; HTTPS_PROXY reachable.
Original silent videos are backed up to .cache/raw/voiced_backup/.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import sys

import edge_tts

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "narration"
CACHE.mkdir(parents=True, exist_ok=True)
BACKUP = ROOT / ".cache" / "raw" / "voiced_backup"
BACKUP.mkdir(parents=True, exist_ok=True)

VOICE = "zh-CN-YunxiNeural"
RATE = "+5%"
PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
LOCAL = "--local" in sys.argv  # use built-in Microsoft Huihui when proxy blocks edge-tts
EXT = ".wav" if LOCAL else ".mp3"

# (video, start_in_full_timeline, end_in_full_timeline, text)
# gui: 0-34.15, transition: 34.15-36.15, terminal: 36.15-94.65
SEGMENTS: list[tuple[str, float, float, str]] = [
    ("gui", 0.30, 3.00, "AI 改完电路，你怎么知道它动了哪里？"),
    ("gui", 3.20, 5.80, "这是一个真实的嘉立创EDA工程，器件有 U1、R1 和 C3。"),
    ("gui", 6.00, 9.80, "现在我在编辑器里真实删除去耦电容 C3。注意上方原理图，符号当场消失。"),
    ("gui", 10.00, 12.40, "保存工程，变更落盘。"),
    ("gui", 12.60, 19.00, "拿改前和改后跑一次审查，风险等级 HIGH，命中去耦电容被移除的高危告警。"),
    ("gui", 19.20, 21.80, "同一套内核包装成 MCP 服务，提供三个工具。"),
    ("gui", 22.00, 26.40, "explain_change 接豆包模型，把变更解释成人话。"),
    ("gui", 26.60, 34.10, "八项测试全部通过，工具可以本地零依赖运行。"),
    ("transition", 34.20, 36.10, "接下来，看一遍完整的终端流程。"),
    ("terminal", 36.30, 39.20, "旧版工程直接解析，不需要打开编辑器。"),
    ("terminal", 39.40, 46.70, "新版肉眼看不出区别，但器件列表里少了 C3，这就是最容易漏掉的改动。"),
    ("terminal", 46.90, 58.70, "跑一次审查，命中高危告警，去耦电容被删。这种改动会导致 MCU 供电完整性受损。"),
    ("terminal", 58.90, 65.70, "同一套内核包装成 MCP 服务，三个工具可以直接调用。"),
    ("terminal", 65.90, 73.70, "接上豆包模型后，变更被解释成人话，评审不用读代码也能看懂。"),
    ("terminal", 73.90, 81.70, "把模型 key 拔掉，同一条命令自动降级为本地规则解释，核心功能始终可用。"),
    ("terminal", 81.90, 89.60, "最后，八项测试全部通过，覆盖无害改版、有害改版和模型降级。"),
    ("terminal", 89.80, 94.60, "项目已开源，欢迎 star。"),
]

OFFSET = 36.15  # terminal take starts here in the full video
TARGETS = [
    ("demo_full.mp4", 94.65, [s for s in SEGMENTS]),
    ("demo.mp4", 34.15, [s for s in SEGMENTS if s[0] == "gui"]),
    ("demo_terminal.mp4", 58.45, [s for s in SEGMENTS if s[0] == "terminal"]),
]


def probe(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


async def generate() -> None:
    manifest = CACHE / "manifest.json"
    for i, (_scope, _start, _end, text) in enumerate(SEGMENTS):
        dest = CACHE / f"seg_{i:02d}.mp3"
        if dest.exists() and dest.stat().st_size > 1000:
            continue
        # The local proxy intermittently resets the websocket handshake.
        for attempt in range(1, 7):
            try:
                communicate = edge_tts.Communicate(text, VOICE, rate=RATE, proxy=PROXY)
                await communicate.save(str(dest))
                if dest.stat().st_size > 1000:
                    break
                raise RuntimeError("empty audio")
            except Exception as exc:
                if attempt == 6:
                    raise
                print(f"[tts] {i:02d} attempt {attempt} failed: {type(exc).__name__}; retrying", flush=True)
                await asyncio.sleep(1.5)
        print(f"[tts] {i:02d} {dest.stat().st_size / 1024:.0f}KB", flush=True)
    manifest.write_text(
        json.dumps([{"i": i, "duration": probe(CACHE / f"seg_{i:02d}.mp3")}
                    for i in range(len(SEGMENTS))], indent=2),
        encoding="utf-8",
    )


def generate_local() -> None:
    """Offline fallback: Windows SAPI with Microsoft Huihui (zh-CN)."""
    import win32com.client

    voice = win32com.client.Dispatch("SAPI.SpVoice")
    voices = voice.GetVoices()
    for i in range(voices.Count):
        if "Chinese" in voices.Item(i).GetDescription():
            voice.Voice = voices.Item(i)
            break
    voice.Rate = 1
    for i, (_scope, _start, _end, text) in enumerate(SEGMENTS):
        dest = CACHE / f"seg_{i:02d}.wav"
        if dest.exists() and dest.stat().st_size > 1000:
            continue
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(str(dest), 3)  # SSFMCreateForWrite
        voice.AudioOutputStream = stream
        voice.Speak(text, 0)
        stream.Close()
        print(f"[sapi] {i:02d} {dest.stat().st_size / 1024:.0f}KB", flush=True)
    (CACHE / "manifest.json").write_text(
        json.dumps([{"i": i, "duration": probe(CACHE / f"seg_{i:02d}.wav")}
                    for i in range(len(SEGMENTS))], indent=2),
        encoding="utf-8",
    )


def voiceover(name: str, total: float, segs: list[tuple[str, float, float, str]]) -> None:
    durations = {d["i"]: d["duration"] for d in json.loads((CACHE / "manifest.json").read_text(encoding="utf-8"))}
    parts: list[str] = []
    inputs: list[str] = []
    for scope, start, end, _text in segs:
        i = SEGMENTS.index((scope, start, end, _text))
        target = end - start
        if name == "demo_terminal.mp4":
            start -= OFFSET
        ratio = max(0.6, min(1.8, durations[i] / target))
        inputs.extend(["-i", str(CACHE / f"seg_{i:02d}{EXT}")])
        parts.append(
            f"[{len(parts) + 1}:a]atempo={ratio:.4f},adelay={int(start * 1000)}[v{len(parts)}]"
        )
    labels = "".join(f"[v{i}]" for i in range(len(parts)))
    fade_start = max(0.0, total - 0.4)
    graph = (
        ";".join(parts)
        + ";"
        + labels + f"amix=inputs={len(parts)}:duration=longest:normalize=0,"
        + f"volume=0.8,alimiter=limit=0.94,"
        + f"afade=t=in:st=0:d=0.3,afade=t=out:st={fade_start:.2f}:d=0.4[a]"
    )
    src = ROOT / "docs" / name
    backup = BACKUP / name
    if not backup.exists():
        shutil.copy2(src, backup)
    tmp = CACHE / f"voiced_{name}"
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src), *inputs,
        "-filter_complex", graph,
        "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
        "-t", str(total), str(tmp),
    ]
    subprocess.run(cmd, check=True)
    shutil.move(tmp, src)
    print(f"[voiced] {name}  ({src.stat().st_size / 1048576:.2f} MB)", flush=True)


def main() -> None:
    if LOCAL:
        generate_local()
    else:
        asyncio.run(generate())
    for name, total, segs in TARGETS:
        voiceover(name, total, segs)


if __name__ == "__main__":
    main()
