"""Generate minimal but format-faithful .eprj3 fixtures for the three test cases.

The generated files follow the official record format:
    {"type":"...","ticket":N,"id":"<16 hex>"}||{payload}|
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

FIXTURES = Path(__file__).parent / "fixtures"


def rid() -> str:
    return uuid4().hex[:16]


class Doc:
    def __init__(self, doc_type: str) -> None:
        self.uuid = rid()
        self.lines: list[str] = []
        self.ticket = 0
        self.add("DOCHEAD", {"docType": doc_type, "uuid": self.uuid})

    def add(self, kind: str, payload: dict) -> str:
        self.ticket += 1
        ident = rid()
        shell = {"type": kind, "ticket": self.ticket, "id": ident}
        self.lines.append(json.dumps(shell, separators=(",", ":")) + "||" + json.dumps(payload, separators=(",", ":")) + "|")
        return ident

    def component(self, designator: str, value: str, supplier: str = "", part_id: str = "") -> None:
        cid = self.add("COMPONENT", {"partId": part_id or f"{supplier}.1", "x": 400, "y": 610})
        for key, val in (
            ("Designator", designator),
            ("Value", value),
            ("Supplier Part", supplier),
        ):
            if val:
                self.add("ATTR", {"key": key, "value": val, "parentId": cid})

    def net(self, name: str, members: list[str]) -> None:
        self.add("NET", {"name": name, "members": members})

    def layer(self, name: str) -> None:
        self.add("LAYER", {"name": name})

    def rule(self, name: str, value: str) -> None:
        self.add("RULE", {"name": name, "value": value})


def write_project(name: str, build) -> None:
    root = FIXTURES / name
    sch_dir = root / "sch" / "Schematic1"
    pcb_dir = root / "pcb"
    sch_dir.mkdir(parents=True, exist_ok=True)
    pcb_dir.mkdir(parents=True, exist_ok=True)

    sch = Doc("SCH_PAGE")
    pcb = Doc("PCB")
    build(sch, pcb)

    (sch_dir / "P1.esch2").write_text("\n".join(sch.lines) + "\n", encoding="utf-8")
    (pcb_dir / "PCB1.epcb2").write_text("\n".join(pcb.lines) + "\n", encoding="utf-8")
    (root / f"{name}.eprj3").write_text(
        json.dumps({"name": name, "format": "EPRJ3", "version": 3}, ensure_ascii=False),
        encoding="utf-8",
    )


def base_common(sch: Doc, pcb: Doc, components: list[tuple[str, str, str]]) -> None:
    for designator, value, supplier in components:
        sch.component(designator, value, supplier)
    for net_name in ("VCC", "GND", "LED_ANODE", "LED_CATHODE"):
        sch.net(net_name, [])


def _case1(name: str, changed: bool) -> None:
    def build(sch: Doc, pcb: Doc) -> None:
        components = [
            ("R1", "2.2kOhm" if changed else "1kOhm", "C25804" if changed else "C21190"),
            ("U1", "CH32V203C8T6", "C2977051"),
            ("C1", "100nF", "C14663"),
            ("D1", "LED_RED", "C2286"),
            ("J1", "USB_C", "C165077"),
            ("R2", "10kOhm", "C25804"),
            ("C2", "1uF", "C19702"),
            ("L1", "10uH", "C99000"),
        ]
        if changed:
            components.append(("TP1", "TestPoint", ""))
        base_common(sch, pcb, components)
        pcb.layer("L1")
        pcb.layer("L2")
        pcb.rule("trace_width", "0.25mm")

    write_project(name, build)


def _case2(name: str, broken: bool) -> None:
    def build(sch: Doc, pcb: Doc) -> None:
        components = [
            ("U1", "CH32V203C8T6", "C2977051"),
            ("R1", "1kOhm", "C21190"),
            ("J1", "USB_C", "C165077"),
        ]
        if not broken:
            components.append(("C3", "100nF", "C14663"))
        base_common(sch, pcb, components)
        sch.net("3V3", ["C3.1"] if broken else ["U1.VDD", "C3.1"])
        for layer in ("L1", "In1_GND", "In2_3V3", "L4"):
            pcb.layer(layer)
        pcb.rule("trace_width", "0.25mm")

    write_project(name, build)


def _case3(name: str, migrated: bool) -> None:
    def build(sch: Doc, pcb: Doc) -> None:
        components: list[tuple[str, str, str]] = [
            ("U1", "CH32V203C6T6" if migrated else "CH32V203C8T6", "C2977051")
        ]
        components.extend((f"R{i}", "1kOhm", "C21190") for i in range(1, 42))
        if migrated:
            # Remove 6, add 25: 42 - 6 + 25 = 61 components total.
            components = [c for c in components if c[0] not in {f"R{i}" for i in range(1, 7)}]
            components.extend((f"TP{i}", "TestPoint", "") for i in range(1, 26))
        base_common(sch, pcb, components)
        count = 24 if migrated else 18
        for i in range(1, count + 1):
            sch.net(f"NET_{i}", [])
        layers = ("L1", "In1_GND", "In2_5V", "L4") if migrated else ("L1", "L2")
        for layer in layers:
            pcb.layer(layer)
        pcb.rule("trace_width", "0.20mm" if migrated else "0.25mm")

    write_project(name, build)


def main() -> None:
    _case1("case1_old", False)
    _case1("case1_new", True)
    _case2("case2_old", False)
    _case2("case2_new", True)
    _case3("case3_old", False)
    _case3("case3_new", True)
    print(f"Generated 6 fixture projects in {FIXTURES}")


if __name__ == "__main__":
    main()
