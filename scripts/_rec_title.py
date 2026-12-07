"""Print a scene title banner inside the terminal (sys.argv[1] = scene number)."""
import sys

TITLES = {
    "1": ("1/7  旧版工程 · 真实 .eprj3", "用 lceda-pro CLI 无头会话实际创建并落盘，非手工假数据"),
    "2": ("2/7  新版工程 · AI 改版后", "肉眼看不出区别，但器件数 3 → 2"),
    "3": ("3/7  核心演示 · 变更审查", "结构化 diff + 规则引擎，自动定位高风险改动"),
    "4": ("4/7  MCP Server · 三工具", "同一套内核，暴露给 Agent 直接调用"),
    "5": ("5/7  模型增强 · 豆包", "explain_change 接入火山引擎，把变更解释成人话"),
    "6": ("6/7  异常兜底 · 自动降级", "去掉 key 跑同一条命令，验证零依赖可用"),
    "7": ("7/7  回归测试", "8 个单元用例全部通过"),
}
n = sys.argv[1] if len(sys.argv) > 1 else "1"
title, sub = TITLES.get(n, ("eda-diff-mcp 演示", ""))
line = "=" * 62
print()
print(line)
print("  " + title)
print("  " + sub)
print(line)
print()
