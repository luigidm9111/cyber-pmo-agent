"""Jira Cloud REST API v3 stdlib client with Never-Trust-Verify read-back."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .loader import DEFAULT_FIELD_MAPPING, normalize_jira_rest_issue
from .models import Issue, VerifyResult, WriteProposal, adf_to_text, text_to_adf


class JiraApiError(RuntimeError):
    """Raised when a Jira Cloud REST API request fails."""


class JiraCloudClient:
    """Minimal stdlib client for Jira Cloud REST API v3 (Basic auth via API token)."""

    def __init__(
        self,
        base_url: str | None = None,
        email: str | None = None,
        api_token: str | None = None,
        timeout_s: int = 20,
    ) -> None:
        self.base_url = (base_url or os.environ.get("JIRA_BASE_URL", "")).strip().rstrip("/")
        self.email = (email or os.environ.get("JIRA_EMAIL", "")).strip()
        self.api_token = (api_token or os.environ.get("JIRA_API_TOKEN", "")).strip()
        self.timeout_s = timeout_s

        if not self.base_url or not self.email or not self.api_token:
            raise ValueError(
                "Missing Jira configuration: set JIRA_BASE_URL, JIRA_EMAIL, and JIRA_API_TOKEN."
            )

    def _auth_header(self) -> str:
        raw = f"{self.email}:{self.api_token}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "Authorization": self._auth_header(),
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw_body = resp.read().decode("utf-8")
                return json.loads(raw_body) if raw_body else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise JiraApiError(f"HTTP {exc.code} on {method} {path}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise JiraApiError(f"Connection error on {method} {path}: {exc}") from exc

    def get_fields(self) -> list[dict[str, Any]]:
        """GET /rest/api/3/field - list system and custom fields."""
        result = self._request("GET", "/rest/api/3/field")
        return result if isinstance(result, list) else []

    def search_jql(
        self,
        jql: str,
        *,
        fields: list[str] | None = None,
        max_results: int = 50,
        next_page_token: str | None = None,
    ) -> dict[str, Any]:
        """POST /rest/api/3/search/jql - enhanced JQL search with token pagination."""
        body: dict[str, Any] = {
            "jql": jql,
            "maxResults": max_results,
            "fields": fields
            or [
                "summary",
                "status",
                "priority",
                "assignee",
                "reporter",
                "duedate",
                "updated",
                "labels",
                "description",
                "comment",
                "issuelinks",
                "project",
            ],
        }
        if next_page_token:
            body["nextPageToken"] = next_page_token
        result = self._request("POST", "/rest/api/3/search/jql", payload=body)
        return result if isinstance(result, dict) else {}

    def fetch_issues(
        self,
        jql: str,
        *,
        fields: list[str] | None = None,
        field_mapping: dict[str, str] | None = None,
        max_results: int = 50,
        max_pages: int = 10,
    ) -> list[Issue]:
        """Paginate POST /rest/api/3/search/jql and normalize into Issue objects."""
        collected: list[Issue] = []
        token: str | None = None
        for _ in range(max_pages):
            page = self.search_jql(
                jql,
                fields=fields,
                max_results=max_results,
                next_page_token=token,
            )
            for raw_issue in page.get("issues") or []:
                collected.append(normalize_jira_rest_issue(raw_issue, field_mapping=field_mapping))
            if page.get("isLast", True) or not page.get("nextPageToken"):
                break
            token = str(page["nextPageToken"])
        return collected

    def get_issue(self, issue_key: str, *, fields: list[str] | None = None) -> dict[str, Any]:
        """GET /rest/api/3/issue/{issueIdOrKey}."""
        query = ""
        if fields:
            query = "?" + urllib.parse.urlencode({"fields": ",".join(fields)})
        key_enc = urllib.parse.quote(issue_key, safe="")
        res = self._request("GET", f"/rest/api/3/issue/{key_enc}{query}")
        return res if isinstance(res, dict) else {}

    def get_comments(self, issue_key: str) -> list[dict[str, Any]]:
        """GET /rest/api/3/issue/{issueIdOrKey}/comment."""
        key_enc = urllib.parse.quote(issue_key, safe="")
        res = self._request("GET", f"/rest/api/3/issue/{key_enc}/comment")
        if isinstance(res, dict):
            comments = res.get("comments") or []
            return comments if isinstance(comments, list) else []
        return []

    def add_comment(self, issue_key: str, text: str) -> dict[str, Any]:
        """POST /rest/api/3/issue/{issueIdOrKey}/comment with ADF v1 body."""
        key_enc = urllib.parse.quote(issue_key, safe="")
        payload = {"body": text_to_adf(text)}
        res = self._request("POST", f"/rest/api/3/issue/{key_enc}/comment", payload=payload)
        return res if isinstance(res, dict) else {}

    def update_issue_fields(self, issue_key: str, fields: dict[str, Any]) -> None:
        """PUT /rest/api/3/issue/{issueIdOrKey} to update writable fields."""
        key_enc = urllib.parse.quote(issue_key, safe="")
        self._request("PUT", f"/rest/api/3/issue/{key_enc}", payload={"fields": fields})

    def apply_proposal(
        self,
        proposal: WriteProposal,
        *,
        apply: bool = False,
        field_mapping: dict[str, str] | None = None,
    ) -> VerifyResult:
        """Apply a WriteProposal ONLY when apply=True, then verify via GET read-back."""
        if not apply or not proposal.action_required or proposal.skipped_duplicate:
            return VerifyResult(key=proposal.key, applied=False, verified=False)

        mapping = {**DEFAULT_FIELD_MAPPING, **(field_mapping or {})}
        expected_fields: dict[str, Any] = {}

        try:
            if "duedate" in proposal.fields_patch:
                expected_fields[mapping["due_date"]] = proposal.fields_patch["duedate"]
            if expected_fields:
                self.update_issue_fields(proposal.key, expected_fields)

            if proposal.comment_text:
                self.add_comment(proposal.key, proposal.comment_text)

            # Never Trust, Verify: re-read issue and comments from Jira
            mismatches: dict[str, dict[str, Any]] = {}
            read_back = self.get_issue(proposal.key)
            rb_fields = read_back.get("fields") or {}
            for field_name, expected_val in expected_fields.items():
                actual_val = rb_fields.get(field_name)
                if actual_val != expected_val:
                    mismatches[field_name] = {"expected": expected_val, "actual": actual_val}

            if proposal.comment_text:
                comments = self.get_comments(proposal.key)
                found_fp = any(
                    proposal.fingerprint.lower() in adf_to_text(c.get("body")).lower()
                    for c in comments
                )
                if not found_fp:
                    mismatches["comment"] = {
                        "expected": f"contains {proposal.fingerprint}",
                        "actual": "fingerprint not found in comments",
                    }

            return VerifyResult(
                key=proposal.key,
                applied=True,
                verified=len(mismatches) == 0,
                mismatches=mismatches,
            )
        except JiraApiError as exc:
            return VerifyResult(
                key=proposal.key,
                applied=False,
                verified=False,
                error=str(exc),
            )
