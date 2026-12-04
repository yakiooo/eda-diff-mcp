"""Command-line entry point for eda-diff-mcp."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional

from .diff_engine import diff_projects
from .parser import parse_project
from .report import render_json, render_markdown
from .risk import analyze


def _emit(text: str) -> None:
    try:
        sys.stdout.write(text + "\n")
    except UnicodeEncodeError:  # pragma: no cover - Windows legacy consoles
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eda-diff",
        description="Structured change review for EasyEDA Pro .eprj3 projects",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Summarize one project")
    p_inspect.add_argument("project")

    for name, help_text in (("diff", "Diff two projects"), ("risk", "Diff and detect risks")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("old")
        p.add_argument("new")
        p.add_argument("--format", choices=("json", "markdown"), default="markdown")

    sub.add_parser("mcp", help="Run the MCP server over stdio")
    sub.add_parser("provider", help="Show optional LLM provider status (no secrets)")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "inspect":
        snapshot = parse_project(args.project)
        _emit(json.dumps(snapshot.summary(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "mcp":
        from .server import main as server_main

        server_main()
        return 0

    if args.command == "provider":
        from .llm import provider_info

        _emit(json.dumps(provider_info(), ensure_ascii=False, indent=2))
        return 0

    diff = diff_projects(parse_project(args.old), parse_project(args.new))
    if args.command == "diff":
        _emit(render_json(diff) if args.format == "json" else _markdown_diff(diff))
        return 0

    analysis = analyze(diff)
    _emit(render_json(analysis) if args.format == "json" else render_markdown(analysis))
    return 0


def _markdown_diff(diff: dict) -> str:
    from .report import render_markdown

    return render_markdown(
        {
            "risk_level": "N/A",
            "finding_count": 0,
            "findings": [],
            "diff": diff,
        }
    )


if __name__ == "__main__":
    raise SystemExit(main())
