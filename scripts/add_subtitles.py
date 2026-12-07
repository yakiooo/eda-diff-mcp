"""Burn Chinese subtitles into the real screen-recording demos.

Subtitles live in a NEW black strip below the original picture, so nothing in
the JLCEDA schematic or the terminal output is covered. ASS subtitles are
rendered by ffmpeg/libass (Microsoft YaHei), then hard-encoded into H.264.

Usage:
    python scripts/add_subtitles.py              # subtitles both docs/*.mp4 in place
    python scripts/add_subtitles.py --check      # write .cache/*_sub.mp4 instead

Original recordings are backed up to .cache/raw/ before being replaced.
Regenerate the raw videos with scripts/record_gui.py / scripts/record_live.py.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
W, H, PAD = 1600, 1000, 130  # pad height; terminal video is scaled to same size

# Highlight colour: BGR &H0000D7FF& = golden yellow.
HI = r"{\c&H0000D7FF&}"   # golden yellow inline override
WHITE = r"{\c&H00FFFFFF&}"

GUI_CUES = [
    (0.30, 3.00, "AI 改完电路，你怎么知道它到底动了哪里？"),
    (3.20, 5.80, "真实嘉立创 EDA 工程，器件：U1 / R1 / C3"),
    (6.00, 9.80, "在 EDA 里真实删除去耦电容 C3 —— 上方符号当场消失"),
    (10.00, 12.40, "保存工程，让变更落盘"),
    (12.60, 19.00, f"改前 vs 改后跑审查：HIGH · {HI}DECOUPLING_REMOVED{WHITE}"),
    (19.20, 21.80, "MCP Server：diff_projects / check_high_risk / explain_change"),
    (22.00, 26.40, "豆包模型把变更解释成人话（可选增强）"),
    (26.60, 34.10, "8 项测试全过 · 豆包解释 + 本地规则兜底"
                   r"\N{\fs26}#嘉立创EDA AI生态热身赛  ·  github.com/yakiooo/eda-diff-mcp"),
]

TERM_CUES = [
    (0.30, 3.00, "AI 改完电路，你怎么知道它到底动了哪里？"),
    (3.20, 8.00, "旧版工程：直接解析 .esch2，不需要打开 EDA"),
    (8.20, 15.50, "新版肉眼几乎一样，但器件列表里少了 C3"),
    (15.70, 27.50, f"审查命中 HIGH · {HI}DECOUPLING_REMOVED{WHITE}：去耦电容被删"),
    (27.70, 34.50, "同一内核包装成 MCP Server，三个工具可直接调用"),
    (34.70, 42.50, "explain_change 接豆包，把变更解释成人话"),
    (42.70, 50.50, "拔掉 key 自动降级为规则解释，核心功能始终可用"),
    (50.70, 58.40, "8 项测试全过 · 零依赖兜底"
                   r"\N{\fs26}#嘉立创EDA AI生态热身赛  ·  github.com/yakiooo/eda-diff-mcp"),
]

VIDEOS = [
    ("demo.mp4", GUI_CUES, H),
    ("demo_terminal.mp4", TERM_CUES, 980),
]


def stamp(sec: float) -> str:
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(path: Path, cues: list[tuple[float, float, str]], total_h: int) -> None:
    # PlayRes matches the padded frame; subtitles sit in the new bottom strip.
    res_y = total_h + PAD
    body = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1600",
        f"PlayResY: {res_y}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Microsoft YaHei,43,&H00FFFFFF,&H00FFFFFF,&H00000000,"
        "&H50000000,-1,0,0,0,100,100,0,0,3,1,0,2,36,36,26,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, end, text in cues:
        body.append(f"Dialogue: 0,{stamp(start)},{stamp(end)},Default,,0,0,0,,{text}")
    path.write_text("\n".join(body) + "\n", encoding="utf-8")


def burn(name: str, cues: list[tuple[float, float, str]], src_h: int, check: bool) -> None:
    src = ROOT / "docs" / name
    if not src.exists():
        raise FileNotFoundError(src)
    CACHE.mkdir(exist_ok=True)
    ass = CACHE / f"{src.stem}.ass"
    write_ass(ass, cues, src_h)
    # ffmpeg refuses in-place editing, so always render to a temp file first.
    dst = CACHE / f"{src.stem}_sub.mp4" if check else CACHE / f"{src.stem}_final.mp4"
    if not check:
        raw_dir = CACHE / "raw"
        raw_dir.mkdir(exist_ok=True)
        backup = raw_dir / name
        if not backup.exists():
            shutil.copy2(src, backup)

    # Work from cwd=CACHE so the ASS filename has no Windows drive colon.
    vf = (f"scale={W}:{src_h}:flags=lanczos,"
          f"pad=iw:ih+{PAD}:0:0:color=black,ass={ass.name}")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src), "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-an", str(dst.resolve()),
    ]
    subprocess.run(cmd, cwd=CACHE, check=True)
    if not check:
        shutil.move(dst, src)
        dst = src
    print(f"[subtitled] {name} -> {dst.relative_to(ROOT)} ({dst.stat().st_size / 1048576:.2f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="write to .cache instead of replacing docs/")
    args = parser.parse_args()
    for name, cues, h in VIDEOS:
        burn(name, cues, h, args.check)


if __name__ == "__main__":
    main()
