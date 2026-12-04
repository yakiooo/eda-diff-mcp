"""Static parser for EasyEDA Pro folder projects (.eprj3).

Design format (from official CLI-for-AI document, section 9):
  .eprj3 is a folder containing .esch2 / .epcb2 / .epan2 files.
  Each file is a sequence of records, one per line:

      {"type":"...","ticket":N,"id":"<16 hex>"}||{payload}|

  Files are split into documents by DOCHEAD records.
This module reads those records directly, without requiring the editor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

RECORD_SUFFIXES = (".esch2", ".epcb2", ".epan2")


@dataclass
class Component:
    """A component instance from a schematic or PCB document."""

    id: str
    designator: str = ""
    value: str = ""
    supplier_part: str = ""
    part_id: str = ""
    x: Optional[float] = None
    y: Optional[float] = None
    source: str = ""

    def fingerprint(self) -> Dict[str, Any]:
        return {
            "designator": self.designator,
            "value": self.value,
            "supplier_part": self.supplier_part,
            "part_id": self.part_id,
            "x": self.x,
            "y": self.y,
        }


@dataclass
class Document:
    doc_type: str
    uuid: str
    records: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class ProjectSnapshot:
    """Normalized, diffable view of one .eprj3 project."""

    root: Path
    components: Dict[str, Component] = field(default_factory=dict)
    nets: Dict[str, Set[str]] = field(default_factory=dict)
    layers: List[str] = field(default_factory=list)
    rules: Dict[str, Any] = field(default_factory=dict)
    documents: List[Document] = field(default_factory=list)
    record_count: int = 0

    def summary(self) -> Dict[str, Any]:
        return {
            "root": str(self.root),
            "documents": len(self.documents),
            "records": self.record_count,
            "components": len(self.components),
            "nets": len(self.nets),
            "layers": len(self.layers),
            "rules": len(self.rules),
        }


def _first(mapping: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return default


def parse_record(line: str) -> Optional[Dict[str, Any]]:
    """Parse a single record line. Returns None for blank/malformed lines."""
    line = line.rstrip("\r\n")
    if not line.strip():
        return None
    if "||" not in line:
        return None
    shell_text, payload_text = line.split("||", 1)
    payload_text = payload_text.rstrip()
    if payload_text.endswith("|"):
        payload_text = payload_text[:-1]
    try:
        shell = json.loads(shell_text)
        payload = json.loads(payload_text) if payload_text.strip() else {}
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(shell, dict):
        return None
    if isinstance(payload, dict) and isinstance(payload.get("body"), dict):
        payload = payload["body"]
    return {
        "type": shell.get("type", ""),
        "ticket": shell.get("ticket"),
        "id": shell.get("id", ""),
        "payload": payload if isinstance(payload, dict) else {},
    }


def read_records(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return records
    for line in text.splitlines():
        rec = parse_record(line)
        if rec is not None:
            records.append(rec)
    return records


def split_documents(records: Iterable[Dict[str, Any]]) -> List[Document]:
    docs: List[Document] = []
    current: Optional[Document] = None
    for rec in records:
        if rec["type"] == "DOCHEAD":
            payload = rec["payload"]
            current = Document(
                doc_type=str(_first(payload, "docType", "doc_type", default="") or ""),
                uuid=str(_first(payload, "uuid", "id", default=rec["id"]) or rec["id"]),
            )
            docs.append(current)
        elif current is not None:
            current.records.append(rec)
        else:
            # Records before the first DOCHEAD: keep in a synthetic document.
            if not docs:
                current = Document(doc_type="UNKNOWN", uuid="__head__")
                docs.append(current)
            current.records.append(rec)
    return docs


def _component_from(rec: Dict[str, Any], source: str) -> Component:
    payload = rec["payload"]
    return Component(
        id=str(rec["id"]),
        part_id=str(_first(payload, "partId", "part_id", default="") or ""),
        x=_first(payload, "x", default=None),
        y=_first(payload, "y", default=None),
        source=source,
    )


def _apply_attr(comp: Component, rec: Dict[str, Any]) -> None:
    payload = rec["payload"]
    key = str(_first(payload, "key", default="") or "")
    value = _first(payload, "value", default="")
    if not key or value is None:
        return
    text = str(value)
    if key == "Designator":
        comp.designator = text
    elif key in ("Value", "Name"):
        if not comp.value or key == "Value":
            comp.value = text
    elif key in ("Supplier Part", "SupplierPart", "LCSC", "Manufacturer Part"):
        if not comp.supplier_part:
            comp.supplier_part = text


def _net_name(payload: Dict[str, Any]) -> str:
    return str(
        _first(payload, "name", "netName", "net", "netId", default="") or ""
    )


def _member_name(payload: Dict[str, Any]) -> str:
    designator = _first(payload, "designator", "ref", default="")
    pin = _first(payload, "pin", "pad", "pinNumber", default="")
    if designator and pin:
        return f"{designator}.{pin}"
    return str(designator or pin or _first(payload, "id", default="") or "")


def parse_project(root: str | Path) -> ProjectSnapshot:
    """Parse a .eprj3 project directory into a normalized snapshot."""
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f"Project path not found: {root_path}")
    if root_path.is_file():
        root_path = root_path.parent

    snapshot = ProjectSnapshot(root=root_path)
    files = sorted(
        p for p in root_path.rglob("*") if p.suffix.lower() in RECORD_SUFFIXES
    )

    for path in files:
        records = read_records(path)
        snapshot.record_count += len(records)
        for doc in split_documents(records):
            snapshot.documents.append(doc)
            is_board = path.suffix.lower() == ".epcb2"
            source = "pcb" if is_board else "sch"

            local_components: Dict[str, Component] = {}
            doc_type = doc.doc_type.upper()

            for rec in doc.records:
                rtype = rec["type"].upper()
                payload = rec["payload"]

                if rtype == "COMPONENT":
                    comp = _component_from(rec, source)
                    local_components[comp.id] = comp

                elif rtype == "ATTR":
                    parent = str(_first(payload, "parentId", "parent_id", default="") or "")
                    if parent in local_components:
                        _apply_attr(local_components[parent], rec)

                elif rtype in ("NET", "PAD_NET"):
                    name = _net_name(payload)
                    if name:
                        members = snapshot.nets.setdefault(name, set())
                        member = _member_name(payload)
                        if member:
                            members.add(member)
                        nested = _first(payload, "members", "pins", default=None)
                        if isinstance(nested, list):
                            for item in nested:
                                if isinstance(item, dict):
                                    m = _member_name(item)
                                else:
                                    m = str(item)
                                if m:
                                    members.add(m)

                elif rtype == "LAYER":
                    name = _net_name(payload) or str(_first(payload, "layerName", default="") or "")
                    if name and name not in snapshot.layers:
                        snapshot.layers.append(name)

                elif rtype == "RULE":
                    key = str(_first(payload, "name", "key", "id", default="") or rec["id"])
                    snapshot.rules[key] = payload

            # Commit components once all ATTR records of this document are applied.
            # Skip placeholders (title-block frames, delete tombstones): they carry
            # no designator, value, or supplier part — a real component has at least one.
            for comp in local_components.values():
                if not (comp.designator or comp.value or comp.supplier_part):
                    continue
                key = f"{source}:{doc.uuid}:{comp.id}"
                snapshot.components.setdefault(key, comp)

    return snapshot
