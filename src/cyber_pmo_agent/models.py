"""Core data models and Atlassian Document Format (ADF) helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def adf_to_text(node: Any) -> str:
    """Extract plain text from Atlassian Document Format (ADF) JSON or strings."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node.strip()
    if isinstance(node, list):
        parts = [adf_to_text(item) for item in node]
        return "\n".join(p for p in parts if p)
    if not isinstance(node, dict):
        return str(node).strip()

    node_type = node.get("type", "")
    if node_type == "text":
        return str(node.get("text", ""))
    if node_type == "hardBreak":
        return "\n"
    if node_type == "inlineCard":
        attrs = node.get("attrs") or {}
        return str(attrs.get("url", ""))
    if node_type == "mention":
        attrs = node.get("attrs") or {}
        return str(attrs.get("text", "@user"))

    content = node.get("content") or []
    joined = "".join(adf_to_text(child) for child in content)
    if node_type in {"paragraph", "heading", "listItem", "blockquote"}:
        return joined.strip() + "\n"
    return joined


def text_to_adf(text: str) -> dict[str, Any]:
    """Convert plain text paragraphs into Jira REST API v3 ADF v1 JSON."""
    lines = [line for line in text.splitlines() if line.strip()] or [text.strip() or ""]
    paragraphs = []
    for line in lines:
        paragraphs.append(
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": line}],
            }
        )
    return {"type": "doc", "version": 1, "content": paragraphs}


@dataclass
class Comment:
    author: str
    created: str
    body: str


@dataclass
class Issue:
    key: str
    summary: str
    project: str = ""
    status: str = "To Do"
    priority: str = "Medium"
    assignee: str = "Unassigned"
    reporter: str = ""
    due_date: str = ""
    updated: str = ""
    progress_pct: float | None = None
    waiting_for: str = ""
    blocked_by: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    description: str = ""
    comments: list[Comment] = field(default_factory=list)


@dataclass
class IssueFinding:
    key: str
    summary: str
    status: str
    priority: str
    assignee: str
    due_date: str
    updated: str
    days_to_due: int | None
    days_since_update: int | None
    flags: list[str]
    severity: str
    risk_score: int
    waiting_for: str = ""
    blocked_by: list[str] = field(default_factory=list)
    progress_pct: float | None = None
    fingerprint_present: bool = False
    reasons: list[str] = field(default_factory=list)


@dataclass
class ReminderDraft:
    key: str
    assignee: str
    severity: str
    fingerprint: str
    skipped_duplicate: bool
    subject: str
    message: str


@dataclass
class WriteProposal:
    key: str
    fingerprint: str
    action_required: bool
    skipped_duplicate: bool
    comment_text: str | None = None
    fields_patch: dict[str, Any] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


@dataclass
class VerifyResult:
    key: str
    applied: bool
    verified: bool
    mismatches: dict[str, dict[str, Any]] = field(default_factory=dict)
    error: str | None = None


@dataclass
class DigestReport:
    reference_date: str
    total_issues: int
    active_issues: int
    closed_issues: int
    overdue_count: int
    due_soon_count: int
    blocked_count: int
    stale_count: int
    missing_description_count: int
    findings: list[IssueFinding]
    reminders: list[ReminderDraft]
    proposals: list[WriteProposal]
    ai_summary: str | None = None
