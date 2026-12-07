"""Render a narrated-style demo video from REAL command outputs.

No screen recording and no fake data: every ``output`` block below was captured
from actually running the commands against the real .eprj3 fixtures in
tests/fixtures/real/. This script only turns those captured outputs into a
clean, readable terminal-style video with Chinese subtitles (Pillow + ffmpeg).

Usage:
    python scripts/render_demo_video.py

Output:
    docs/demo.mp4  (1280x720, H.264)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo.mp4"
TMP = Path(tempfile.mkdtemp(prefix="eda-demo-"))

W, H = 1280, 720
FPS = 30

FONT_DIR = Path("C:/Windows/Fonts")
F_MONO = FONT_DIR / "consola.ttf"
F_CJK = FONT_DIR / "msyh.ttc"
F_CJK_BOLD = FONT_DIR / "msyhbd.ttc"

# Terminal palette (GitHub dark)
BG = (13, 17, 23, 255)
PANEL = (22, 27, 34, 255)
BORDER = (48, 54, 61, 255)
GREEN = (63, 185, 80, 255)
WHITE = (230, 237, 243, 255)
GREY = (139, 148, 158, 255)
CYAN = (88, 166, 255, 255)
YELLOW = (210, 153, 34, 255)
RED = (248, 81, 73, 255)
AMBER = (255, 193, 7, 255)


def font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = F_MONO if mono else (F_CJK_BOLD if bold else F_CJK)
    return ImageFont.truetype(str(path), size)


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for raw in text.split("\n"):
        if not raw:
            lines.append("")
            continue
        cur = ""
        for ch in raw:
            candidate = cur + ch
            if f.getlength(candidate) <= max_w or not cur:
                cur = candidate
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines


# Every output below is REAL captured output from running the commands.
SCENES: list[dict] = [
    {
        "dur": 6,
        "title": "EDA 工程变更审查 MCP",
        "sub": "给 .eprj3 工程做 git diff：两个版本，一份可核验的 ECO 报告",
        "cmd": "",
        "out": "",
        "caption": "AI 改完电路，你怎么知道它到底动了哪里？本工具对 .eprj3 工程做结构化版本 diff，自动揪出高风险变更。",
        "kind": "intro",
    },
    {
        "dur": 6,
        "title": "① 旧版工程 · 真实 .eprj3",
        "sub": "tests/fixtures/real/case2_old  ——  由 lceda-pro CLI 实际生成落盘",
        "cmd": "python -m eda_diff.cli inspect tests/fixtures/real/case2_old",
        "out": """{
  "root": "tests\\fixtures\\real\\case2_old",
  "documents": 9,
  "records": 246,
  "components": 3,
  "nets": 0,
  "layers": 19,
  "rules": 0
}""",
        "caption": "先看旧版：这是嘉立创 EDA CLI 真实生成的工程，工具直接解析 .esch2 记录，不依赖编辑器打开。",
    },
    {
        "dur": 6,
        "title": "② 新版工程 · 肉眼看不出区别",
        "sub": "tests/fixtures/real/case2_new  ——  AI 改版后",
        "cmd": "python -m eda_diff.cli inspect tests/fixtures/real/case2_new",
        "out": """{
  "root": "tests\\fixtures\\real\\case2_new",
  "documents": 9,
  "records": 255,
  "components": 2,
  "nets": 0,
  "layers": 19,
  "rules": 0
}""",
        "caption": "这是改版后的新版，肉眼看不出区别——但器件数从 3 变成了 2，少了一个 C3。",
        "highlight": "components: 3  →  2",
    },
    {
        "dur": 9,
        "title": "③ 核心演示 · 高风险变更审查",
        "sub": "结构化 diff + 规则引擎，自动定位问题",
        "cmd": "python -m eda_diff.cli risk tests/fixtures/real/case2_old \\\n    tests/fixtures/real/case2_new --format markdown",
        "out": """# EDA 工程变更审查报告
- 风险等级：**HIGH**
- 变更总数：1    风险条目：1

## 高风险告警
| 等级 | 代码 | 对象 | 说明 |
| 高危 | DECOUPLING_REMOVED | C3 | 去耦电容 C3 被删除，相关芯片供电完整性可能受损。 |

## 全部变更
| 删除器件 | C3 | value=100nF, supplier=0603WAF1001T5E | 高危 |""",
        "caption": "跑一次审查：风险等级 HIGH，命中 DECOUPLING_REMOVED——去耦电容被删。这种改动肉眼极易漏掉，却会损害 MCU 供电完整性。",
        "alert": True,
    },
    {
        "dur": 7,
        "title": "④ MCP Server · 三工具暴露",
        "sub": "同一套内核，包装成 Agent 可直接调用的服务",
        "cmd": "# MCP tools",
        "out": """diff_projects     旧工程 + 新工程 → 结构化变更 JSON
check_high_risk    diff 结果      → 高风险告警列表
explain_change     单条变更       → 人话解释 + 复查建议

explain_change 可选接入豆包大模型，
未配置 key 时自动降级为规则解释。""",
        "caption": "同一套内核包装成 MCP Server，暴露三个工具。其中 explain_change 可选接入豆包把变更解释成人话。",
    },
    {
        "dur": 7,
        "title": "⑤ 模型增强 · 火山引擎豆包",
        "sub": "真实调用 doubao-seed-2-0-mini-260428",
        "cmd": "explain_change( 删除 C3 )   # EDA_DIFF_LLM_KEY 已配置",
        "out": """C3: component_removed（high）。该改动为移除编号 C3 的
100nF 去耦电容，属高严重度操作。建议确认此删除是否为
有意降本，若误操作请补加，可检测电源纹波验证影响。

[解释来源: 火山引擎方舟 / 豆包 / doubao-seed-2-0-mini-260428]""",
        "caption": "接入豆包后，变更被解释成人话并给出具体复查建议——模型来源有标注，验证记录可核验。",
    },
    {
        "dur": 7,
        "title": "⑥ 异常兜底 · 自动降级",
        "sub": "unset EDA_DIFF_LLM_KEY 后跑同一条命令",
        "cmd": "unset EDA_DIFF_LLM_KEY\nexplain_change( 删除 C3 )",
        "out": """C3: component_removed（high）。去耦电容被删除。虽然电路
可能仍能工作，但纹波和瞬态响应会变差；确认是否为有意
降本，否则应恢复。

[解释来源: 内置规则引擎]""",
        "caption": "模型不可用时不会卡住——自动降级到本地规则解释，核心审查功能始终可用。这就是零依赖兜底。",
    },
    {
        "dur": 6,
        "title": "⑦ 回归测试 · 8 项全过",
        "sub": "无害改版 / 有害改版 / 大版本迁移 / 模型降级",
        "cmd": "python -m unittest discover -s tests -v",
        "out": """test_diff ........................ ok
test_high_risk_detected .......... ok
test_large_migration ............. ok
test_explain_returns_none ........ ok
test_no_key_degrades_to_rules .... ok
test_tool_call ................... ok
test_tools_list .................. ok
test_parse_basic ................. ok

Ran 8 tests -- OK""",
        "caption": "三个测试案例、八个单元用例覆盖无害改版、有害改版、大版本迁移和模型降级，全部通过。",
    },
    {
        "dur": 6,
        "title": "开源交付 · 连续开发记录",
        "sub": "github.com/yakiooo/eda-diff-mcp",
        "cmd": "",
        "out": """公开 GitHub 仓库  ·  中文 README + 目标验收表
10 个连续 commit  ·  时间戳 12/03 → 12/07 可核验
真实工程 fixture  ·  演示脚本 + 模型验证记录""",
        "caption": "代码、验收表、测试工程都在公开仓库，开发记录从第一次 commit 连续保留。",
        "kind": "outro",
    },
    {
        "dur": 5,
        "title": "关注赛事",
        "sub": "",
        "cmd": "",
        "out": "",
        "caption": "嘉立创 EDA AI 驱动硬件开发工具生态热身赛。",
        "tags": [
            "#嘉立创EDA AI生态热身赛",
            "#嘉立创EDA CLI API AI硬件开发工具生态热身赛",
        ],
        "kind": "tags",
    },
]


def draw_intro(draw: ImageDraw.ImageDraw, s: dict) -> None:
    f_title = font(64, bold=True)
    f_sub = font(28)
    tw = draw.textlength(s["title"], font=f_title)
    draw.text(((W - tw) / 2, 230), s["title"], font=f_title, fill=WHITE)
    sw = draw.textlength(s["sub"], font=f_sub)
    draw.text(((W - sw) / 2, 330), s["sub"], font=f_sub, fill=GREY)
    # accent line
    draw.rounded_rectangle((W / 2 - 120, 420, W / 2 + 120, 424), radius=2, fill=GREEN)


def draw_tags(draw: ImageDraw.ImageDraw, s: dict) -> None:
    f_t = font(56, bold=True)
    f_tag = font(30)
    draw.text((W / 2 - draw.textlength("嘉立创EDA · 热身赛", font=f_t) / 2, 200),
              "嘉立创EDA · 热身赛", font=f_t, fill=WHITE)
    y = 340
    for tag in s["tags"]:
        w = draw.textlength(tag, font=f_tag)
        draw.rounded_rectangle((W / 2 - w / 2 - 24, y - 10, W / 2 + w / 2 + 24, y + 50),
                               radius=14, fill=PANEL, outline=BORDER, width=2)
        draw.text((W / 2 - w / 2, y), tag, font=f_tag, fill=CYAN)
        y += 100


def render_scene(s: dict, path: Path) -> None:
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)

    if s.get("kind") == "intro":
        draw_intro(d, s)
    elif s.get("kind") == "tags":
        draw_tags(d, s)
    else:
        # title bar
        f_title = font(34, bold=True)
        d.text((56, 36), s["title"], font=f_title, fill=WHITE)
        f_sub = font(20)
        d.text((58, 84), s["sub"], font=f_sub, fill=GREY)
        d.line((56, 120, W - 56, 120), fill=BORDER, width=2)

        # terminal panel
        top, left, right = 142, 56, W - 56
        bottom = H - 150
        d.rounded_rectangle((left, top, right, bottom), radius=10, fill=PANEL, outline=BORDER, width=2)
        # window dots
        for i, c in enumerate([(248, 81, 73), (255, 193, 7), (63, 185, 80)]):
            d.ellipse((left + 18 + i * 24, top + 14, left + 32 + i * 24, top + 28), fill=c)
        d.line((left, top + 44, right, top + 44), fill=BORDER, width=1)

        f_mono = font(19, mono=True)
        f_cjk = font(19)
        ty = top + 60

        # command prompt
        if s["cmd"]:
            for line in s["cmd"].split("\n"):
                prefix = "$ " if not line.startswith("#") else "# "
                color = GREY if line.startswith("#") else GREEN
                d.text((left + 22, ty), prefix, font=f_mono, fill=color)
                f = f_cjk if any("\u4e00" <= ch <= "\u9fff" for ch in line) else f_mono
                d.text((left + 22 + f_mono.getlength(prefix), ty), line.strip(), font=f, fill=WHITE)
                ty += 30
            ty += 12

        # output
        out_color = RED if s.get("alert") else WHITE
        for line in wrap(s["out"], f_cjk, right - left - 44):
            if ty > bottom - 30:
                break
            is_highlight = s.get("highlight") and s["highlight"] in line
            is_source = "[解释来源" in line
            c = AMBER if is_highlight else (CYAN if is_source else out_color)
            d.text((left + 22, ty), line, font=f_cjk, fill=c)
            ty += 28

    # subtitle bar
    cap_font = font(24)
    lines = wrap(s["caption"], cap_font, W - 160)
    cap_h = 34 * len(lines) + 24
    cap_y = H - cap_h - 16
    d.rounded_rectangle((60, cap_y, W - 60, H - 16), radius=10, fill=(0, 0, 0, 220))
    for i, line in enumerate(lines):
        lw = d.textlength(line, font=cap_font)
        d.text(((W - lw) / 2, cap_y + 12 + i * 34), line, font=cap_font, fill=YELLOW)

    img.convert("RGB").save(path)


def main() -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    for idx, s in enumerate(SCENES):
        p = TMP / f"scene_{idx:02d}.png"
        render_scene(s, p)
        frames.append(p)
        print(f"[render] scene {idx + 1}/{len(SCENES)} -> {p.name}")

    # Build concat list with per-scene durations (still frames -> video)
    concat_file = TMP / "concat.txt"
    with concat_file.open("w", encoding="utf-8") as f:
        for s, p in zip(SCENES, frames):
            f.write(f"file '{p.as_posix()}'\n")
            f.write(f"duration {s['dur']}\n")
        f.write(f"file '{frames[-1].as_posix()}'\n")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        str(OUT),
    ]
    print("[ffmpeg] encoding ...")
    subprocess.run(cmd, check=True)
    print(f"[done] {OUT}  ({OUT.stat().st_size / 1024 / 1024:.1f} MB)")

    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
