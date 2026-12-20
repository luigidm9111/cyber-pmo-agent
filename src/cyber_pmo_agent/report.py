"""Render DigestReport to Markdown, JSON, and plain-text outputs."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .models import DigestReport, VerifyResult


def report_to_dict(
    report: DigestReport,
    verify_results: list[VerifyResult] | None = None,
) -> dict[str, Any]:
    data = asdict(report)
    if verify_results is not None:
        data["verify_results"] = [asdict(v) for v in verify_results]
    return data


def render_json(
    report: DigestReport,
    verify_results: list[VerifyResult] | None = None,
) -> str:
    return json.dumps(report_to_dict(report, verify_results), indent=2, ensure_ascii=False)


def render_markdown(
    report: DigestReport,
    verify_results: list[VerifyResult] | None = None,
) -> str:
    lines = [
        f"# Cyber PMO Backlog Report ({report.reference_date})",
        "",
        "## Executive Summary",
        f"- **Total issues**: {report.total_issues} (Active: {report.active_issues}, Closed: {report.closed_issues})",
        f"- **Overdue**: {report.overdue_count}",
        f"- **Due soon**: {report.due_soon_count}",
        f"- **Blocked / Waiting**: {report.blocked_count}",
        f"- **Stale**: {report.stale_count}",
        f"- **Missing description**: {report.missing_description_count}",
        "",
    ]

    if report.ai_summary:
        lines.extend(["## Optional AI Summary", report.ai_summary, ""])

    lines.extend(
        [
            "## Findings",
            "| Key | Severity | Status | Assignee | Due Date | Flags | Details |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for f in report.findings:
        if not f.flags:
            continue
        flags_str = ", ".join(f.flags)
        details = "; ".join(f.reasons)
        lines.append(
            f"| {f.key} | {f.severity} | {f.status} | {f.assignee} | {f.due_date or '-'} | {flags_str} | {details} |"
        )

    lines.extend(["", "## Reminders & Proposals (Dry-Run)"])
    if not report.reminders:
        lines.append("No reminders required.")
    else:
        for r in report.reminders:
            status_tag = "SKIPPED (fingerprint already present)" if r.skipped_duplicate else "READY"
            lines.append(f"### {r.key} -> {r.assignee} [{status_tag}]")
            lines.append("```text")
            lines.append(r.message)
            lines.append("```")

    if verify_results:
        lines.extend(["", "## Apply & Verify Results"])
        for v in verify_results:
            lines.append(
                f"- **{v.key}**: applied={v.applied}, verified={v.verified}"
                + (f", error={v.error}" if v.error else "")
            )

    return "\n".join(lines) + "\n"


def render_digest_text(report: DigestReport) -> str:
    lines = [
        f"CYBER PMO DIGEST | Date: {report.reference_date}",
        (
            f"Issues: total={report.total_issues} active={report.active_issues} "
            f"overdue={report.overdue_count} due_soon={report.due_soon_count} "
            f"blocked={report.blocked_count} stale={report.stale_count}"
        ),
        "-" * 72,
    ]
    for f in report.findings:
        if not f.flags:
            continue
        fp_note = " [dup-protected]" if f.fingerprint_present else ""
        lines.append(
            f"[{f.severity.upper():8s}] {f.key} ({f.assignee}) | {', '.join(f.flags)}{fp_note}"
        )
        for reason in f.reasons:
            lines.append(f"    * {reason}")
    if report.ai_summary:
        lines.extend(["-" * 72, "AI Summary:", report.ai_summary])
    return "\n".join(lines)


def render_reminders_text(report: DigestReport) -> str:
    if not report.reminders:
        return "No reminders needed."
    blocks = []
    for r in report.reminders:
        tag = "SKIPPED (already reminded)" if r.skipped_duplicate else "PENDING"
        blocks.append(f"=== {r.subject} [{tag}] ===\n{r.message}")
    return "\n\n".join(blocks)
