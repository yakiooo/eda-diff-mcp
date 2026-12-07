"""Demo helper: issue a REAL lceda-pro CLI command against the live GUI editor.

Used by scripts/record_gui.py so the on-screen command is short and readable,
while the underlying operation is a genuine `lceda-pro invoke` call.

Usage:
    python scripts/rec_eda_action.py list       # list components in live editor
    python scripts/rec_eda_action.py delete-c3  # remove the 100nF decoupling cap
    python scripts/rec_eda_action.py save       # save schematic to disk

The session id is read from .rec_session (written by record_gui.py).
No API keys or secrets are used here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = r"C:/Program Files/lceda-pro/lceda-pro.exe"
SESSION_FILE = ROOT / ".rec_session"

LIST = """
const cs = await eda.sch_PrimitiveComponent.getAll();
return cs.map(c => ({id: c.getState_PrimitiveId(),
                     d: c.getState_Designator(),
                     v: c.getState_OtherProperty()?.Value}));
"""

DELETE_C3 = """
const cs = await eda.sch_PrimitiveComponent.getAll();
const t = cs.find(c => c.getState_Designator() === 'C3');
if (!t) return {deleted: false, reason: 'C3 not found'};
const info = {id: t.getState_PrimitiveId(), value: t.getState_OtherProperty()?.Value};
await eda.sch_PrimitiveComponent.delete(info.id);
return {deleted: true, target: info};
"""

SAVE = """
await eda.sch_Document.save();
return {saved: true};
"""


def invoke(code: str) -> dict:
    session = SESSION_FILE.read_text(encoding="utf-8").strip()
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
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if data.get("ok"):
                return data.get("value", {})
    raise RuntimeError(f"invoke failed: {proc.stdout[-400:]} {proc.stderr[-200:]}")


def main() -> int:
    op = sys.argv[1] if len(sys.argv) > 1 else "list"

    if op == "list":
        comps = [c for c in invoke(LIST) if c.get("d")]
        print(f"[嘉立创 EDA 实时] 当前原理图器件：{len(comps)} 个")
        for c in comps:
            print(f"  {c['d']:<6} {c.get('v') or ''}")
        return 0

    if op == "delete-c3":
        res = invoke(DELETE_C3)
        if res.get("deleted"):
            t = res["target"]
            print(f"[嘉立创 EDA 操作] 删除去耦电容 C3 ({t.get('value')}) —— 界面实时更新")
        else:
            print(f"[嘉立创 EDA 操作] 未找到 C3：{res.get('reason')}")
        return 0

    if op == "save":
        invoke(SAVE)
        print("[嘉立创 EDA 保存] 原理图已落盘到 .eprj3")
        return 0

    print(f"unknown op: {op}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
