"""Structured diff between two parsed .eprj3 snapshots."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple

from .parser import Component, ProjectSnapshot


@dataclass
class Change:
    kind: str
    target: str
    detail: Dict[str, Any] = field(default_factory=dict)
    severity: str = "info"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _component_key(comp: Component, fallback: str) -> str:
    """Prefer designator: it survives UUID/position changes across revisions."""
    return comp.designator.strip() or fallback


def _index_components(snapshot: ProjectSnapshot) -> Dict[str, Tuple[Component, str]]:
    result: Dict[str, Tuple[Component, str]] = {}
    for key, comp in snapshot.components.items():
        match_key = _component_key(comp, key)
        # If two instances share a designator, disambiguate with the full key.
        if match_key in result:
            match_key = key
        result[match_key] = (comp, key)
    return result


def _component_diff(old: Component, new: Component) -> Dict[str, Any]:
    changes: Dict[str, Any] = {}
    for attr in ("value", "supplier_part", "part_id", "x", "y"):
        before = getattr(old, attr)
        after = getattr(new, attr)
        if before != after:
            changes[attr] = {"before": before, "after": after}
    return changes


def diff_projects(old: ProjectSnapshot, new: ProjectSnapshot) -> Dict[str, Any]:
    """Compare two snapshots and return a structured change report."""
    old_components = _index_components(old)
    new_components = _index_components(new)
    changes: List[Change] = []

    for key in sorted(set(old_components) | set(new_components)):
        in_old = old_components.get(key)
        in_new = new_components.get(key)
        if in_old and not in_new:
            comp, _ = in_old
            changes.append(
                Change(
                    kind="component_removed",
                    target=key,
                    detail=comp.fingerprint(),
                )
            )
        elif in_new and not in_old:
            comp, _ = in_new
            changes.append(
                Change(
                    kind="component_added",
                    target=key,
                    detail=comp.fingerprint(),
                )
            )
        else:
            assert in_old and in_new
            fields = _component_diff(in_old[0], in_new[0])
            if fields:
                changes.append(
                    Change(kind="component_modified", target=key, detail=fields)
                )

    for net in sorted(set(old.nets) | set(new.nets)):
        before_members = old.nets.get(net, set())
        after_members = new.nets.get(net, set())
        if net not in old.nets:
            changes.append(
                Change(
                    kind="net_added",
                    target=net,
                    detail={"members": sorted(after_members)},
                )
            )
        elif net not in new.nets:
            changes.append(
                Change(
                    kind="net_removed",
                    target=net,
                    detail={"members": sorted(before_members)},
                )
            )
        elif before_members != after_members:
            changes.append(
                Change(
                    kind="net_modified",
                    target=net,
                    detail={
                        "members_added": sorted(after_members - before_members),
                        "members_removed": sorted(before_members - after_members),
                    },
                )
            )
        for member in sorted(before_members - after_members):
            if net in new.nets:
                changes.append(
                    Change(
                        kind="pad_net_detached",
                        target=member,
                        detail={"net": net},
                    )
                )

    old_layers, new_layers = set(old.layers), set(new.layers)
    if old_layers != new_layers:
        changes.append(
            Change(
                kind="layer_changed",
                target="stackup",
                detail={
                    "before": sorted(old_layers),
                    "after": sorted(new_layers),
                    "added": sorted(new_layers - old_layers),
                    "removed": sorted(old_layers - new_layers),
                },
            )
        )

    for rule in sorted(set(old.rules) | set(new.rules)):
        if rule not in old.rules:
            changes.append(Change(kind="rule_added", target=rule))
        elif rule not in new.rules:
            changes.append(Change(kind="rule_removed", target=rule))
        elif old.rules[rule] != new.rules[rule]:
            changes.append(
                Change(
                    kind="rule_modified",
                    target=rule,
                    detail={
                        "before": old.rules[rule],
                        "after": new.rules[rule],
                    },
                )
            )

    return {
        "old": old.summary(),
        "new": new.summary(),
        "total_changes": len(changes),
        "changes": [c.to_dict() for c in changes],
    }
