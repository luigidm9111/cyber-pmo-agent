"""Optional OpenAI-compatible AI summary layer (disabled by default via --no-ai)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .models import DigestReport


def summarize_digest_with_ai(
    report: DigestReport,
    *,
    api_base: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout_s: int = 20,
) -> tuple[str | None, str | None]:
    """Generate an optional executive summary from deterministic findings.

    Returns (summary_text, error_message). Never alters deterministic scores/flags.
    """
    base = (api_base or os.environ.get("LLM_API_BASE", "")).strip().rstrip("/")
    key = (api_key or os.environ.get("LLM_API_KEY", "")).strip()
    mdl = (model or os.environ.get("LLM_MODEL", "gpt-4o-mini")).strip()

    if not base or not key:
        return None, "LLM_API_BASE or LLM_API_KEY not configured"

    top_items: list[dict[str, Any]] = []
    for f in report.findings[:10]:
        if not f.flags:
            continue
        top_items.append(
            {
                "key": f.key,
                "summary": f.summary,
                "severity": f.severity,
                "assignee": f.assignee,
                "flags": f.flags,
                "reasons": f.reasons,
            }
        )

    prompt = (
        "Summarize the following deterministic PMO backlog findings in 3-5 concise bullet points "
        "for a security/engineering lead. Do not invent facts or change severities.\n\n"
        + json.dumps(
            {
                "reference_date": report.reference_date,
                "overdue": report.overdue_count,
                "due_soon": report.due_soon_count,
                "blocked": report.blocked_count,
                "stale": report.stale_count,
                "top_findings": top_items,
            },
            ensure_ascii=False,
        )
    )

    body = json.dumps(
        {
            "model": mdl,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "You are a concise PMO status assistant."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        return content, None
    except (urllib.error.URLError, KeyError, IndexError, ValueError, TimeoutError) as exc:
        return None, str(exc)
