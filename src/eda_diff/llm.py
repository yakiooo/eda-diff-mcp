"""Optional LLM enhancement for natural-language change explanations.

Uses the OpenAI-compatible chat/completions API (tested with Volcengine Ark
/ Doubao). Zero third-party dependencies — standard-library urllib only.

Configuration (all optional; without them the caller falls back to rules):
    EDA_DIFF_LLM_KEY      API key
    EDA_DIFF_LLM_BASE     API base URL (default: Volcengine Ark v3)
    EDA_DIFF_LLM_MODEL    model id (default: doubao-seed-2-0-mini-260428)

The key is read from the environment only and never written to disk or logs.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

DEFAULT_BASE = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seed-2-0-mini-260428"
TIMEOUT_SECONDS = 30


def is_configured() -> bool:
    """True when an API key is present in the environment."""
    return bool(os.environ.get("EDA_DIFF_LLM_KEY"))


def provider_info() -> Dict[str, str]:
    """Describe the configured provider (safe: no key included)."""
    return {
        "provider": "火山引擎方舟 / 豆包" if "volces.com" in _base() else "OpenAI-compatible",
        "model": os.environ.get("EDA_DIFF_LLM_MODEL", DEFAULT_MODEL),
        "base": _base(),
        "configured": str(is_configured()).lower(),
    }


def _base() -> str:
    return os.environ.get("EDA_DIFF_LLM_BASE", DEFAULT_BASE).rstrip("/")


def explain(
    change: Dict[str, Any],
    rule_advice: str,
    *,
    timeout: int = TIMEOUT_SECONDS,
) -> Optional[str]:
    """Return an LLM-phrased explanation, or None if unavailable/failed.

    Callers must handle None by falling back to ``rule_advice``. This keeps the
    core diff engine fully functional with no network and no API key.
    """
    key = os.environ.get("EDA_DIFF_LLM_KEY")
    if not key:
        return None

    model = os.environ.get("EDA_DIFF_LLM_MODEL", DEFAULT_MODEL)
    compact = {
        "kind": change.get("kind"),
        "target": change.get("target"),
        "severity": change.get("severity"),
        "detail": change.get("detail"),
    }
    prompt = (
        "你是硬件电路审查助手。下面是一条嘉立创EDA工程变更记录（JSON）：\n"
        + json.dumps(compact, ensure_ascii=False)
        + "\n请用一句简洁的中文说明这条改动的工程含义，并给出一条具体的复查建议。"
        + "不要复述 JSON，不要超过 80 字。规则引擎的参考意见是：" + rule_advice
    )
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 200,
        },
        ensure_ascii=False,
    ).encode("utf-8")

    req = urllib.request.Request(
        _base() + "/chat/completions",
        data=payload,
        method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "eda-diff-mcp-llm",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"]
        return (text or "").strip() or None
    except (urllib.error.URLError, KeyError, IndexError, ValueError, OSError):
        # Network failure, quota exhaustion, or unexpected schema — degrade silently.
        return None
