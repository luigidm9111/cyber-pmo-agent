"""Deterministic deadline, staleness, blocker, and anti-duplicate delta engine."""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

from .models import (
    DigestReport,
    Issue,
    IssueFinding,
    ReminderDraft,
    WriteProposal,
)

CLOSED_STATUSES = {"done", "canceled", "cancelled", "closed", "resolved"}
BLOCKED_STATUSES = {"waiting", "blocked", "on hold", "hold"}
PRIORITY_WEIGHTS = {"critical": 4, "highest": 4, "high": 3, "medium": 2, "low": 1, "lowest": 1}
SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def parse_date(value: str) -> date | None:
    """Parse ISO dates (YYYY-MM-DD or ISO-8601 timestamps) or DD/MM/YYYY."""
    text = (value or "").strip()
    if not text:
        return None
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def make_fingerprint(key: str, prefix: str = "cyber-pmo-ref") -> str:
    return f"{prefix}: {key}"


def has_fingerprint(issue: Issue, prefix: str = "cyber-pmo-ref") -> bool:
    marker = make_fingerprint(issue.key, prefix=prefix).lower()
    if marker in (issue.description or "").lower():
        return True
    for comment in issue.comments:
        if marker in (comment.body or "").lower():
            return True
    return False


def _score_to_severity(score: int, priority: str) -> str:
    if score >= 80 or (score >= 60 and priority.lower() in {"critical", "highest"}):
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def analyze_issue(
    issue: Issue,
    ref_date: date,
    warning_days: int = 3,
    stale_days: int = 14,
    fingerprint_prefix: str = "cyber-pmo-ref",
) -> IssueFinding:
    """Evaluate deadlines, staleness, blockers, and completeness for one issue."""
    status_norm = issue.status.strip().lower()
    is_closed = status_norm in CLOSED_STATUSES

    due_dt = parse_date(issue.due_date)
    upd_dt = parse_date(issue.updated)
    days_to_due = (due_dt - ref_date).days if due_dt else None
    days_since_update = (ref_date - upd_dt).days if upd_dt else None

    flags: list[str] = []
    reasons: list[str] = []
    score = 0

    if not is_closed:
        if days_to_due is not None:
            if days_to_due < 0:
                flags.append("overdue")
                overdue_by = abs(days_to_due)
                reasons.append(f"Overdue by {overdue_by} day(s) (due {issue.due_date})")
                score += 50 + min(overdue_by * 2, 20)
            elif days_to_due <= warning_days:
                flags.append("due_soon")
                reasons.append(f"Due in {days_to_due} day(s) ({issue.due_date})")
                score += 30
        else:
            flags.append("missing_due_date")
            reasons.append("No due date assigned")
            score += 15

        if days_since_update is not None and days_since_update >= stale_days:
            flags.append("stale")
            reasons.append(f"No update for {days_since_update} day(s)")
            score += 20

        is_blocked = bool(issue.blocked_by) or bool(issue.waiting_for.strip()) or status_norm in BLOCKED_STATUSES
        if is_blocked:
            flags.append("blocked")
            detail_parts = []
            if issue.blocked_by:
                detail_parts.append("blocked by " + ", ".join(issue.blocked_by))
            if issue.waiting_for.strip():
                detail_parts.append("waiting for: " + issue.waiting_for.strip())
            if not detail_parts:
                detail_parts.append(f"status={issue.status}")
            reasons.append("Blocked (" + "; ".join(detail_parts) + ")")
            score += 25

        if not issue.description.strip():
            flags.append("missing_description")
            reasons.append("Empty issue description")
            score += 15

        if not issue.assignee.strip() or issue.assignee.strip().lower() == "unassigned":
            flags.append("unassigned")
            reasons.append("No assignee")
            score += 15

        score += PRIORITY_WEIGHTS.get(issue.priority.strip().lower(), 2) * 3

    severity = _score_to_severity(score, issue.priority) if flags else "low"
    fp_present = has_fingerprint(issue, prefix=fingerprint_prefix)

    return IssueFinding(
        key=issue.key,
        summary=issue.summary,
        status=issue.status,
        priority=issue.priority,
        assignee=issue.assignee,
        due_date=issue.due_date,
        updated=issue.updated,
        days_to_due=days_to_due,
        days_since_update=days_since_update,
        flags=flags,
        severity=severity,
        risk_score=score,
        waiting_for=issue.waiting_for,
        blocked_by=list(issue.blocked_by),
        progress_pct=issue.progress_pct,
        fingerprint_present=fp_present,
        reasons=reasons,
    )


def build_reminder(
    issue: Issue,
    finding: IssueFinding,
    fingerprint_prefix: str = "cyber-pmo-ref",
) -> ReminderDraft | None:
    """Create a plain-text reminder/sollecito for actionable issues."""
    if not finding.flags:
        return None
    actionable = set(finding.flags) & {"overdue", "due_soon", "stale", "blocked", "missing_description", "unassigned"}
    if not actionable:
        return None

    fp = make_fingerprint(issue.key, prefix=fingerprint_prefix)
    assignee = issue.assignee or "Unassigned"
    subject = f"[{finding.severity.upper()}] {issue.key}: {issue.summary}"
    lines = [
        f"Hi {assignee},",
        f"PMO check on {issue.key} ({issue.summary}) [Status: {issue.status}, Priority: {issue.priority}]:",
    ]
    for reason in finding.reasons:
        lines.append(f"- {reason}")
    lines.append("Please update status, next milestone, or blocker details.")
    lines.append(fp)

    return ReminderDraft(
        key=issue.key,
        assignee=assignee,
        severity=finding.severity,
        fingerprint=fp,
        skipped_duplicate=finding.fingerprint_present,
        subject=subject,
        message="\n".join(lines),
    )


def build_proposal(
    issue: Issue,
    finding: IssueFinding,
    reminder: ReminderDraft | None,
    fingerprint_prefix: str = "cyber-pmo-ref",
) -> WriteProposal:
    """Build a dry-run write proposal (Jira comment / missing description note)."""
    fp = make_fingerprint(issue.key, prefix=fingerprint_prefix)
    if not finding.reasons:
        return WriteProposal(
            key=issue.key,
            fingerprint=fp,
            action_required=False,
            skipped_duplicate=False,
        )

    if finding.fingerprint_present:
        return WriteProposal(
            key=issue.key,
            fingerprint=fp,
            action_required=False,
            skipped_duplicate=True,
            reasons=list(finding.reasons),
        )

    fields_patch: dict[str, object] = {}
    if "missing_description" in finding.flags:
        fields_patch["description_note"] = (
            f"Pending details for {issue.key}: scope, owner confirmation, and target milestone ({fp})."
        )

    comment_text = reminder.message if reminder else None
    return WriteProposal(
        key=issue.key,
        fingerprint=fp,
        action_required=bool(comment_text or fields_patch),
        skipped_duplicate=False,
        comment_text=comment_text,
        fields_patch=fields_patch,
        reasons=list(finding.reasons),
    )


def analyze_backlog(
    issues: Iterable[Issue],
    reference_date: str | date | None = None,
    warning_days: int = 3,
    stale_days: int = 14,
    fingerprint_prefix: str = "cyber-pmo-ref",
    project: str | None = None,
    status: str | None = None,
) -> DigestReport:
    """Analyze a backlog of issues and produce a structured DigestReport."""
    if isinstance(reference_date, date):
        ref_dt = reference_date
    elif isinstance(reference_date, str) and reference_date.strip():
        parsed = parse_date(reference_date)
        if parsed is None:
            raise ValueError(f"Invalid reference_date: {reference_date}")
        ref_dt = parsed
    else:
        ref_dt = date.today()

    filtered: list[Issue] = []
    for item in issues:
        if project and item.project.lower() != project.strip().lower():
            continue
        if status and item.status.lower() != status.strip().lower():
            continue
        filtered.append(item)

    findings: list[IssueFinding] = []
    reminders: list[ReminderDraft] = []
    proposals: list[WriteProposal] = []
    closed_count = 0

    for item in filtered:
        if item.status.strip().lower() in CLOSED_STATUSES:
            closed_count += 1
        finding = analyze_issue(
            item,
            ref_date=ref_dt,
            warning_days=warning_days,
            stale_days=stale_days,
            fingerprint_prefix=fingerprint_prefix,
        )
        findings.append(finding)
        reminder = build_reminder(item, finding, fingerprint_prefix=fingerprint_prefix)
        if reminder is not None:
            reminders.append(reminder)
        proposals.append(build_proposal(item, finding, reminder, fingerprint_prefix=fingerprint_prefix))

    findings.sort(key=lambda f: (-f.risk_score, f.key))
    reminders.sort(key=lambda r: (-SEVERITY_ORDER.get(r.severity, 0), r.key))

    return DigestReport(
        reference_date=ref_dt.isoformat(),
        total_issues=len(filtered),
        active_issues=len(filtered) - closed_count,
        closed_issues=closed_count,
        overdue_count=sum(1 for f in findings if "overdue" in f.flags),
        due_soon_count=sum(1 for f in findings if "due_soon" in f.flags),
        blocked_count=sum(1 for f in findings if "blocked" in f.flags),
        stale_count=sum(1 for f in findings if "stale" in f.flags),
        missing_description_count=sum(1 for f in findings if "missing_description" in f.flags),
        findings=findings,
        reminders=reminders,
        proposals=proposals,
    )
