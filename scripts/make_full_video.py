"""Join both subtitled takes into one ~95s full demo.

Structure:
  1) docs/demo.mp4          - 34s real JLCEDA GUI + terminal, same-screen take
  2) 2s transition card     - explains the switch to the terminal-only take
  3) docs/demo_terminal.mp4 - 58s full terminal flow, incl. key-removal fallback

Both source videos already have burned-in Chinese subtitles. Output keeps the
1600x1130 canvas so no picture is cropped.

Usage:
    python scripts/make_full_video.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
CACHE.mkdir(exist_ok=True)
W, H = 1600, 1130
FONT = "C:/Windows/Fonts/msyhbd.ttc"
FONT_LIGHT = "C:/Windows/Fonts/msyh.ttc"


def run(args: list[str]) -> None:
    subprocess.run(args, check=True, cwd=CACHE)


def make_card() -> None:
    img = Image.new("RGB", (W, H), (10, 12, 18))
    d = ImageDraw.Draw(img)
    big = ImageFont.truetype(FONT, 62)
    small = ImageFont.truetype(FONT_LIGHT, 40)
    d.text((W / 2, H / 2 - 60), "补充演示 · 纯终端完整流程", font=big,
           fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, H / 2 + 40), "拔掉模型 key 后自动降级为本地规则解释",
           font=small, fill=(150, 200, 255), anchor="mm")
    img.save(CACHE / "transition.png")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-loop", "1", "-framerate", "20", "-t", "2",
         "-i", "transition.png",
         "-vf", f"scale={W}:{H},format=yuv420p",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-an", "transition.mp4"])


def pad_terminal() -> None:
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(ROOT / "docs" / "demo_terminal.mp4"),
         "-vf", f"scale={W}:1110,pad={W}:{H}:0:0:color=black",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-an", "term_padded.mp4"])


def join() -> None:
    (CACHE / "concat.txt").write_text(
        "file '../docs/demo.mp4'\nfile 'transition.mp4'\nfile 'term_padded.mp4'\n",
        encoding="utf-8",
    )
    out = ROOT / "docs" / "demo_full.mp4"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "concat", "-safe", "0", "-i", "concat.txt",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-an", str(out)])
    print(f"[full] {out.relative_to(ROOT)}  ({out.stat().st_size / 1048576:.2f} MB)")


if __name__ == "__main__":
    make_card()
    pad_terminal()
    join()
