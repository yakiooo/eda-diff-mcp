"""Acceptance tests for the three documented cases plus the MCP surface."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from eda_diff.diff_engine import diff_projects
from eda_diff.parser import parse_project
from eda_diff.risk import analyze
from eda_diff.server import handle

FIXTURES = Path(__file__).parent / "fixtures"


def pair(case: str):
    old = parse_project(FIXTURES / f"{case}_old")
    new = parse_project(FIXTURES / f"{case}_new")
    return old, new


def analyze_case(case: str):
    old, new = pair(case)
    diff = diff_projects(old, new)
    return diff, analyze(diff)


class ParserTests(unittest.TestCase):
    def test_parse_basic(self):
        old, _ = pair("case1")
        summary = old.summary()
        self.assertEqual(summary["components"], 8)
        self.assertEqual(summary["nets"], 4)
        self.assertEqual(summary["layers"], 2)


class Case1Tests(unittest.TestCase):
    def test_diff(self):
        diff, analysis = analyze_case("case1")
        kinds = {c["kind"]: c for c in diff["changes"]}
        self.assertIn("component_added", kinds)
        self.assertEqual(kinds["component_added"]["target"], "TP1")
        self.assertIn("component_modified", kinds)
        self.assertEqual(kinds["component_modified"]["target"], "R1")
        self.assertEqual(analysis["risk_level"], "CLEAN")
        self.assertEqual(analysis["finding_count"], 0)


class Case2Tests(unittest.TestCase):
    def test_high_risk_detected(self):
        diff, analysis = analyze_case("case2")
        codes = {f["code"] for f in analysis["findings"]}
        self.assertIn("POWER_NET_BROKEN", codes)
        self.assertIn("POWER_PIN_DETACHED", codes)
        self.assertIn("DECOUPLING_REMOVED", codes)
        self.assertEqual(analysis["risk_level"], "HIGH")
        self.assertGreaterEqual(analysis["finding_count"], 3)


class Case3Tests(unittest.TestCase):
    def test_large_migration(self):
        diff, analysis = analyze_case("case3")
        self.assertEqual(diff["old"]["components"], 42)
        self.assertEqual(diff["new"]["components"], 61)
        codes = {f["code"] for f in analysis["findings"]}
        self.assertIn("STACKUP_CHANGED", codes)
        self.assertIn("MAJOR_COMPONENT_CHANGED", codes)
        self.assertEqual(analysis["risk_level"], "MEDIUM")


class MCPTests(unittest.TestCase):
    def test_tools_list(self):
        response = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in response["result"]["tools"]]
        self.assertEqual(names, ["diff_projects", "check_high_risk", "explain_change"])

    def test_tool_call(self):
        response = handle(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "check_high_risk",
                    "arguments": {
                        "old_path": str(FIXTURES / "case2_old"),
                        "new_path": str(FIXTURES / "case2_new"),
                    },
                },
            }
        )
        text = response["result"]["content"][0]["text"]
        payload = json.loads(text)
        self.assertEqual(payload["risk_level"], "HIGH")


if __name__ == "__main__":
    unittest.main()
