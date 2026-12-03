"""Human-readable report renderers."""

from __future__ import annotations

import json
from typing import Any, Dict

SEVERITY_LABEL = {
    "high": "高危",
    "medium": "中危",
    "low": "低危",
    "info": "提示",
}

KIND_LABEL = {
    "component_added": "新增器件",
    "component_removed": "删除器件",
    "component_modified": "修改器件",
    "net_added": "新增网络",
    "net_removed": "删除网络",
    "net_modified": "网络成员变化",
    "pad_net_detached": "引脚脱离网络",
    "layer_changed": "叠层变化",
    "rule_added": "新增规则",
    "rule_removed": "删除规则",
    "rule_modified": "修改规则",
}


def render_json(analysis: Dict[str, Any]) -> str:
    return json.dumps(analysis, ensure_ascii=False, indent=2)


def _format_detail(kind: str, detail: Dict[str, Any]) -> str:
    if kind == "component_modified":
        parts = []
        for key, value in detail.items():
            parts.append(f"{key}: {value.get('before')} → {value.get('after')}")
        return "；".join(parts)
    if kind in ("net_modified",):
        added = detail.get("members_added", [])
        removed = detail.get("members_removed", [])
        return f"新增 {added or '无'}；移除 {removed or '无'}"
    if kind == "layer_changed":
        return f"{detail.get('before')} → {detail.get('after')}"
    if isinstance(detail, dict):
        return "，".join(f"{k}={v}" for k, v in detail.items() if v not in (None, "", [], {}))
    return ""


def render_markdown(analysis: Dict[str, Any]) -> str:
    diff = analysis["diff"]
    findings = analysis.get("findings", [])
    lines: list[str] = []

    lines.append("# EDA 工程变更审查报告")
    lines.append("")
    lines.append(f"- 风险等级：**{analysis.get('risk_level')}**")
    lines.append(f"- 变更总数：{diff.get('total_changes', 0)}")
    lines.append(f"- 风险条目：{analysis.get('finding_count', 0)}")
    lines.append("")

    lines.append("## 工程概览")
    lines.append("")
    lines.append("| 项目 | 旧版 | 新版 |")
    lines.append("|---|---:|---:|")
    for label, key in (
        ("器件", "components"),
        ("网络", "nets"),
        ("层", "layers"),
        ("规则", "rules"),
        ("记录", "records"),
    ):
        lines.append(f"| {label} | {diff['old'].get(key)} | {diff['new'].get(key)} |")
    lines.append("")

    if findings:
        lines.append("## 高风险告警")
        lines.append("")
        lines.append("| 等级 | 代码 | 对象 | 说明 |")
        lines.append("|---|---|---|---|")
        for finding in findings:
            label = SEVERITY_LABEL.get(finding["severity"], finding["severity"])
            lines.append(
                f"| {label} | `{finding['code']}` | {finding['target']} | {finding['message']} |"
            )
        lines.append("")
    else:
        lines.append("## 高风险告警")
        lines.append("")
        lines.append("未发现高风险变更。")
        lines.append("")

    lines.append("## 全部变更")
    lines.append("")
    lines.append("| 类型 | 对象 | 详情 | 级别 |")
    lines.append("|---|---|---|---|")
    for change in diff.get("changes", []):
        kind = change.get("kind", "")
        label = KIND_LABEL.get(kind, kind)
        detail = _format_detail(kind, change.get("detail", {}) or {})
        severity = SEVERITY_LABEL.get(change.get("severity", "info"), "提示")
        lines.append(f"| {label} | {change.get('target')} | {detail} | {severity} |")
    lines.append("")

    return "\n".join(lines)
