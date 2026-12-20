"""Load synthetic JSON/CSV exports or normalized Jira Cloud REST responses."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .models import Comment, Issue, adf_to_text

DEFAULT_FIELD_MAPPING = {
    "due_date": "duedate",
    "progress_pct": "progress_pct",
    "waiting_for": "waiting_for",
}


def _parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    text = str(value).strip()
    if not text:
        return []
    sep = ";" if ";" in text else ","
    return [part.strip() for part in text.split(sep) if part.strip()]


def _normalize_comments(raw_comments: Any) -> list[Comment]:
    if not raw_comments:
        return []
    if isinstance(raw_comments, dict) and "comments" in raw_comments:
        raw_comments = raw_comments["comments"]
    if not isinstance(raw_comments, list):
        return []
    out: list[Comment] = []
    for item in raw_comments:
        if not isinstance(item, dict):
            continue
        author_obj = item.get("author", "")
        if isinstance(author_obj, dict):
            author = str(author_obj.get("displayName") or author_obj.get("emailAddress") or "Unknown")
        else:
            author = str(author_obj or "Unknown")
        created = str(item.get("created", "") or "")
        body = adf_to_text(item.get("body", "")).strip()
        out.append(Comment(author=author, created=created, body=body))
    return out


def normalize_jira_rest_issue(
    raw: dict[str, Any],
    field_mapping: dict[str, str] | None = None,
) -> Issue:
    """Normalize a Jira Cloud REST API v3 issue object into an Issue model."""
    mapping = {**DEFAULT_FIELD_MAPPING, **(field_mapping or {})}
    fields = raw.get("fields") or {}

    status_obj = fields.get("status")
    status = status_obj.get("name", "To Do") if isinstance(status_obj, dict) else str(status_obj or "To Do")

    priority_obj = fields.get("priority")
    priority = priority_obj.get("name", "Medium") if isinstance(priority_obj, dict) else str(priority_obj or "Medium")

    assignee_obj = fields.get("assignee")
    if isinstance(assignee_obj, dict):
        assignee = str(assignee_obj.get("displayName") or assignee_obj.get("accountId") or "Unassigned")
    else:
        assignee = str(assignee_obj or "Unassigned")

    reporter_obj = fields.get("reporter")
    if isinstance(reporter_obj, dict):
        reporter = str(reporter_obj.get("displayName") or "")
    else:
        reporter = str(reporter_obj or "")

    project_obj = fields.get("project")
    if isinstance(project_obj, dict):
        project = str(project_obj.get("key") or project_obj.get("name") or "")
    else:
        project = str(project_obj or (str(raw.get("key", "")).split("-")[0] if "-" in str(raw.get("key", "")) else ""))

    blocked_by: list[str] = []
    for link in fields.get("issuelinks") or []:
        if not isinstance(link, dict):
            continue
        inward = link.get("inwardIssue")
        if isinstance(inward, dict) and inward.get("key"):
            link_type = ((link.get("type") or {}).get("inward") or "").lower()
            if "block" in link_type or "depend" in link_type:
                blocked_by.append(str(inward["key"]))

    due_field = mapping["due_date"]
    pct_field = mapping["progress_pct"]
    wait_field = mapping["waiting_for"]

    waiting_val = fields.get(wait_field, "")
    if isinstance(waiting_val, dict):
        waiting_str = str(waiting_val.get("value") or waiting_val.get("name") or "")
    else:
        waiting_str = adf_to_text(waiting_val).strip()

    return Issue(
        key=str(raw.get("key", "")),
        summary=str(fields.get("summary", "") or ""),
        project=project,
        status=status,
        priority=priority,
        assignee=assignee,
        reporter=reporter,
        due_date=str(fields.get(due_field) or ""),
        updated=str(fields.get("updated") or ""),
        progress_pct=_parse_float(fields.get(pct_field)),
        waiting_for=waiting_str,
        blocked_by=blocked_by,
        labels=_parse_list(fields.get("labels")),
        description=adf_to_text(fields.get("description")).strip(),
        comments=_normalize_comments(fields.get("comment")),
    )


def normalize_synthetic_issue(raw: dict[str, Any]) -> Issue:
    """Normalize a synthetic export record into an Issue model."""
    if "fields" in raw and isinstance(raw["fields"], dict):
        return normalize_jira_rest_issue(raw)

    comments = _normalize_comments(raw.get("comments"))
    if not comments and raw.get("last_comment"):
        comments = [
            Comment(
                author=str(raw.get("last_comment_author") or "Unknown"),
                created=str(raw.get("updated") or ""),
                body=str(raw.get("last_comment") or "").strip(),
            )
        ]

    return Issue(
        key=str(raw.get("key", "")).strip(),
        summary=str(raw.get("summary", "")).strip(),
        project=str(raw.get("project", "")).strip(),
        status=str(raw.get("status", "To Do")).strip() or "To Do",
        priority=str(raw.get("priority", "Medium")).strip() or "Medium",
        assignee=str(raw.get("assignee", "Unassigned")).strip() or "Unassigned",
        reporter=str(raw.get("reporter", "")).strip(),
        due_date=str(raw.get("due_date", "") or "").strip(),
        updated=str(raw.get("updated", "") or "").strip(),
        progress_pct=_parse_float(raw.get("progress_pct")),
        waiting_for=str(raw.get("waiting_for", "") or "").strip(),
        blocked_by=_parse_list(raw.get("blocked_by")),
        labels=_parse_list(raw.get("labels")),
        description=adf_to_text(raw.get("description")).strip(),
        comments=comments,
    )


def load_issues(path: str | Path) -> tuple[list[Issue], str | None]:
    """Load issues from a JSON or CSV file. Returns (issues, reference_date)."""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            return [normalize_synthetic_issue(item) for item in payload], None
        if isinstance(payload, dict):
            ref_date = payload.get("reference_date")
            raw_issues = payload.get("issues") or []
            return [normalize_synthetic_issue(item) for item in raw_issues], (
                str(ref_date) if ref_date else None
            )
        raise ValueError(f"Unsupported JSON structure in {file_path}")

    if suffix == ".csv":
        issues: list[Issue] = []
        with file_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                issues.append(normalize_synthetic_issue(dict(row)))
        return issues, None

    raise ValueError(f"Unsupported file format: {file_path.suffix} (expected .json or .csv)")


def upsert_snapshot_json(path: str | Path, issue: Issue) -> None:
    """Upsert an issue into a local JSON snapshot after a verified write."""
    file_path = Path(path)
    if file_path.exists():
        data = json.loads(file_path.read_text(encoding="utf-8"))
    else:
        data = {"issues": []}
    if isinstance(data, list):
        data = {"issues": data}
    issues = data.setdefault("issues", [])
    serialized = {
        "key": issue.key,
        "summary": issue.summary,
        "project": issue.project,
        "status": issue.status,
        "priority": issue.priority,
        "assignee": issue.assignee,
        "reporter": issue.reporter,
        "due_date": issue.due_date,
        "updated": issue.updated,
        "progress_pct": issue.progress_pct,
        "waiting_for": issue.waiting_for,
        "blocked_by": issue.blocked_by,
        "labels": issue.labels,
        "description": issue.description,
        "comments": [
            {"author": c.author, "created": c.created, "body": c.body} for c in issue.comments
        ],
    }
    for idx, existing in enumerate(issues):
        if isinstance(existing, dict) and existing.get("key") == issue.key:
            issues[idx] = serialized
            break
    else:
        issues.append(serialized)
    file_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
