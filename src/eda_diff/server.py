"""Minimal, dependency-free MCP server (JSON-RPC 2.0 over stdio).

Exposes three tools:
  diff_projects, check_high_risk, explain_change
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict

from . import __version__
from .diff_engine import diff_projects
from . import llm
from .parser import parse_project
from .risk import analyze

TOOLS = [
    {
        "name": "diff_projects",
        "description": "对比两个嘉立创EDA .eprj3 工程，输出器件/网络/叠层/规则的结构化变更清单。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_path": {"type": "string", "description": "旧版 .eprj3 工程目录"},
                "new_path": {"type": "string", "description": "新版 .eprj3 工程目录"},
            },
            "required": ["old_path", "new_path"],
        },
    },
    {
        "name": "check_high_risk",
        "description": "对两个工程做 diff 并检测高风险变更（电源网络断裂、去耦删除等）。可传入已算好的 diff 结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_path": {"type": "string"},
                "new_path": {"type": "string"},
                "diff": {"type": "object", "description": "可选：已有 diff 结果，传入则跳过重新计算"},
            },
        },
    },
    {
        "name": "explain_change",
        "description": "把一条变更解释成面向硬件工程师的自然语言与复查建议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "change": {"type": "object", "description": "diff 中的一条 change 对象"},
            },
            "required": ["change"],
        },
    },
]

EXPLANATIONS = {
    "POWER_NET_BROKEN": "供电网络被改断。先看原理图上该网络的电阻是否为 0/开路，再用 DRC 和万用表确认电源脚是否真的有电压。",
    "POWER_PIN_DETACHED": "芯片电源脚脱离了原网络。检查该引脚的网络标签是否写错，以及 PCB 上是否还有铜箔连接。",
    "DECOUPLING_REMOVED": "去耦电容被删除。虽然电路可能仍能工作，但纹波和瞬态响应会变差；确认是否为有意降本，否则应恢复。",
    "KEY_COMPONENT_REMOVED": "主控或关键器件被删除。核对 BOM 和原理图，确认这是版本替换而不是误删。",
    "MAJOR_COMPONENT_CHANGED": "主控型号变化。重点核对引脚兼容性和外围阻容参数，重新跑 ERC/DRC。",
    "STACKUP_CHANGED": "叠层变化。阻抗、回流路径和制造成本都会变，需要重新计算阻抗并确认板厂工艺能力。",
    "DESIGN_RULE_CHANGED": "设计规则被改。检查线宽/间距/过孔规则是否满足新板子的制造要求。",
}


def _compute(old_path: str, new_path: str) -> Dict[str, Any]:
    old = parse_project(old_path)
    new = parse_project(new_path)
    return diff_projects(old, new)


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "diff_projects":
        report = _compute(arguments["old_path"], arguments["new_path"])
        return {"content": [{"type": "text", "text": json.dumps(report, ensure_ascii=False)}]}

    if name == "check_high_risk":
        diff = arguments.get("diff")
        if not diff:
            diff = _compute(arguments["old_path"], arguments["new_path"])
        result = analyze(diff)
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}

    if name == "explain_change":
        change = arguments["change"]
        severity = change.get("severity", "info")
        kind = change.get("kind", "")
        target = change.get("target", "")
        code = ""
        if kind == "net_modified" and str(target).lower() in ("vcc", "3v3", "5v", "gnd"):
            code = "POWER_NET_BROKEN"
        elif kind == "component_removed" and str(target).upper().startswith("C"):
            code = "DECOUPLING_REMOVED"
        elif kind == "component_modified" and str(target).upper().startswith("U"):
            code = "MAJOR_COMPONENT_CHANGED"
        elif kind == "layer_changed":
            code = "STACKUP_CHANGED"
        advice = EXPLANATIONS.get(code, "对照立项目标确认该变更是否为预期改动，必要时恢复旧版并重新生成。")
        # Optional LLM enhancement; falls back to the rule-based advice whenever
        # no key is configured or the provider is unreachable.
        enhanced = llm.explain(change, advice)
        explanation = enhanced or advice
        source = "llm" if enhanced else "rules"
        text = f"{target}: {kind}（{severity}）。{explanation}"
        if source == "llm":
            text += f"\n[解释来源: {llm.provider_info()['provider']} / {llm.provider_info()['model']}]"
        return {"content": [{"type": "text", "text": text}]}

    raise ValueError(f"Unknown tool: {name}")


def handle(request: Dict[str, Any]) -> Dict[str, Any]:
    method = request.get("method")
    req_id = request.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "eda-diff-mcp", "version": __version__},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params", {})
        try:
            result = call_tool(params.get("name", ""), params.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": "Method not found"},
    }


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request)
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
