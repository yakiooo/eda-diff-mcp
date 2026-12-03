"""Rule-based high-risk change detection on a diff report."""

from __future__ import annotations

import re
from typing import Any, Dict, List

POWER_NET_PATTERN = re.compile(
    r"(^|_)(vcc|vdd|vdda|3v3|5v|12v|gnd|vss|avdd|dvdd|vbatt|bat)(_|$|$)",
    re.IGNORECASE,
)
DECOUPLING_VALUE = re.compile(r"(n\s?f|u\s?f|µ\s?f|p\s?f|104|103|105)", re.IGNORECASE)
MAJOR_PREFIXES = ("U", "Q", "IC", "MCU")

RISK_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}


def _is_power_net(name: str) -> bool:
    return bool(POWER_NET_PATTERN.search(name or ""))


def _is_major_component(designator: str) -> bool:
    head = re.match(r"[A-Za-z]+", designator or "")
    return bool(head and head.group(0).upper() in MAJOR_PREFIXES)


def _is_decoupling(change: Dict[str, Any]) -> bool:
    detail = change.get("detail", {})
    designator = str(detail.get("designator", change.get("target", "")))
    value = str(detail.get("value", ""))
    return designator.upper().startswith("C") and bool(DECOUPLING_VALUE.search(value))


def analyze(diff_report: Dict[str, Any]) -> Dict[str, Any]:
    """Attach severity to each change and produce a deduplicated risk list."""
    findings: List[Dict[str, Any]] = []

    for change in diff_report.get("changes", []):
        kind = change.get("kind", "")
        target = change.get("target", "")
        detail = change.get("detail", {}) or {}
        severity = "info"
        code = ""
        message = ""

        if kind == "net_modified" and _is_power_net(target):
            removed = detail.get("members_removed", [])
            if removed:
                severity = "high"
                code = "POWER_NET_BROKEN"
                message = (
                    f"电源/地网络 {target} 丢失成员: {', '.join(map(str, removed))}；"
                    "可能导致供电中断或器件无法上电。"
                )

        elif kind == "pad_net_detached" and _is_power_net(str(detail.get("net", ""))):
            severity = "high"
            code = "POWER_PIN_DETACHED"
            message = f"关键电源引脚 {target} 从网络 {detail.get('net')} 脱开。"

        elif kind == "component_removed":
            if _is_decoupling(change):
                severity = "high"
                code = "DECOUPLING_REMOVED"
                message = f"去耦电容 {target} 被删除，相关芯片供电完整性可能受损。"
            elif _is_major_component(target):
                severity = "high"
                code = "KEY_COMPONENT_REMOVED"
                message = f"关键器件 {target} 被删除，需确认是否为有意改版。"

        elif kind == "component_modified" and _is_major_component(target):
            changed_fields = ", ".join(detail.keys())
            severity = "medium"
            code = "MAJOR_COMPONENT_CHANGED"
            message = f"关键器件 {target} 属性变更（{changed_fields}），需复核引脚映射与外围参数。"

        elif kind == "layer_changed":
            severity = "medium"
            code = "STACKUP_CHANGED"
            message = "工程叠层发生变化，需复核阻抗、回流路径与制造工艺。"

        elif kind in ("rule_modified", "rule_removed"):
            severity = "low"
            code = "DESIGN_RULE_CHANGED"
            message = f"设计规则 {target} 被修改或删除，需确认 DRC 结果。"

        change["severity"] = severity
        if code:
            findings.append(
                {
                    "code": code,
                    "severity": severity,
                    "target": target,
                    "message": message,
                    "change_kind": kind,
                }
            )

    findings.sort(key=lambda f: RISK_ORDER.get(f["severity"].upper(), 9))
    high = sum(1 for f in findings if f["severity"] == "high")
    return {
        "risk_level": "HIGH" if high else ("MEDIUM" if findings else "CLEAN"),
        "finding_count": len(findings),
        "findings": findings,
        "diff": diff_report,
    }
