"""Command-line interface for Cyber PMO Agent."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from .analyzer import analyze_backlog
from .jira_client import JiraCloudClient
from .llm import summarize_digest_with_ai
from .loader import load_issues, upsert_snapshot_json
from .models import VerifyResult
from .report import render_digest_text, render_json, render_markdown, render_reminders_text
from .server import create_server


def _add_common_source_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", nargs="?", help="Path to JSON or CSV issue export")
    parser.add_argument("--jira", action="store_true", help="Read live issues from Jira Cloud REST v3")
    parser.add_argument(
        "--jql",
        default="statusCategory != Done ORDER BY duedate ASC",
        help="JQL query when using --jira",
    )
    parser.add_argument("--reference-date", dest="reference_date", help="Override YYYY-MM-DD reference date")
    parser.add_argument("--warning-days", type=int, default=3, help="Due-soon warning window in days")
    parser.add_argument("--stale-days", type=int, default=14, help="Days without updates before marking stale")
    parser.add_argument("--project", help="Filter by project key")
    parser.add_argument("--status", help="Filter by issue status")
    parser.add_argument(
        "--no-ai",
        dest="use_ai",
        action="store_false",
        default=False,
        help="Disable optional LLM summary (default)",
    )
    parser.add_argument(
        "--ai",
        dest="use_ai",
        action="store_true",
        help="Enable optional OpenAI-compatible AI summary",
    )


def _load_report(args: argparse.Namespace):
    if getattr(args, "jira", False):
        client = JiraCloudClient()
        issues = client.fetch_issues(args.jql)
        file_ref = None
    else:
        if not args.source:
            raise SystemExit("Provide an input JSON/CSV path or pass --jira.")
        issues, file_ref = load_issues(args.source)
        client = None

    report = analyze_backlog(
        issues,
        reference_date=args.reference_date or file_ref,
        warning_days=args.warning_days,
        stale_days=args.stale_days,
        project=args.project,
        status=args.status,
    )

    if getattr(args, "use_ai", False):
        summary, err = summarize_digest_with_ai(report)
        if summary:
            report.ai_summary = summary
        elif err:
            print(f"[warn] AI summary skipped: {err}", file=sys.stderr)

    return report, issues, client


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cyber-pmo-agent",
        description="Deterministic Cyber PMO deadline, blocker, and Jira backlog assistant.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Run full backlog analysis (Markdown, JSON, or text)")
    _add_common_source_args(p_analyze)
    p_analyze.add_argument("--format", choices=["md", "json", "text"], default="md")
    p_analyze.add_argument("--output", help="Optional output file path")

    p_digest = sub.add_parser("digest", help="Print a concise executive PMO digest")
    _add_common_source_args(p_digest)

    p_rem = sub.add_parser("reminders", help="Generate plain-text reminders with anti-duplicate check")
    _add_common_source_args(p_rem)

    p_prop = sub.add_parser("propose", help="Preview dry-run proposals; --apply writes to Jira and verifies")
    _add_common_source_args(p_prop)
    p_prop.add_argument(
        "--apply",
        action="store_true",
        help="Execute writes on Jira Cloud (requires --jira) and verify via GET read-back",
    )
    p_prop.add_argument(
        "--snapshot",
        help="Optional local JSON snapshot to upsert after verified writes",
    )

    sub.add_parser("jira-fields", help="List Jira Cloud fields via GET /rest/api/3/field")

    p_serve = sub.add_parser("serve", help="Start HTTP server (/health, /digest, /overdue) for Copilot Studio")
    p_serve.add_argument("source", help="Path to JSON or CSV issue export")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "jira-fields":
        client = JiraCloudClient()
        print(json.dumps(client.get_fields(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "serve":
        api_key = os.environ.get("PMO_API_KEY") or None
        srv = create_server(args.source, host=args.host, port=args.port, api_key=api_key)
        auth_state = "enabled (X-API-Key via PMO_API_KEY)" if api_key else "disabled (local demo only)"
        print(f"Serving cyber-pmo-agent on http://{args.host}:{args.port} (source={args.source}, auth={auth_state})")
        if not api_key and args.host not in {"127.0.0.1", "localhost", "::1"}:
            print("[warn] Non-loopback bind without PMO_API_KEY: put behind TLS + auth proxy.", file=sys.stderr)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    report, issues, client = _load_report(args)
    verify_results: list[VerifyResult] = []

    if args.command == "analyze":
        if args.format == "json":
            rendered = render_json(report)
        elif args.format == "text":
            rendered = render_digest_text(report)
        else:
            rendered = render_markdown(report)
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(rendered, end="" if rendered.endswith("\n") else "\n")
        return 0

    if args.command == "digest":
        print(render_digest_text(report))
        return 0

    if args.command == "reminders":
        print(render_reminders_text(report))
        return 0

    if args.command == "propose":
        if args.apply:
            if client is None:
                raise SystemExit("--apply requires --jira so writes go to Jira Cloud and can be verified.")
            issue_map = {i.key: i for i in issues}
            for prop in report.proposals:
                res = client.apply_proposal(prop, apply=True)
                verify_results.append(res)
                if res.verified and args.snapshot and prop.key in issue_map:
                    upsert_snapshot_json(args.snapshot, issue_map[prop.key])
        else:
            for prop in report.proposals:
                verify_results.append(VerifyResult(key=prop.key, applied=False, verified=False))

        print(render_json(report, verify_results=verify_results))
        return 0

    return 0
