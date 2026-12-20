"""Lightweight stdlib HTTP server for Copilot Studio / Power Automate integration."""

from __future__ import annotations

import json
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .analyzer import analyze_backlog
from .loader import load_issues
from .report import render_markdown, report_to_dict


def _int_param(params: dict[str, Any], name: str, default: int) -> int:
    val = params.get(name)
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None or val == "":
        return default
    return int(val)


def _str_param(params: dict[str, Any], name: str) -> str | None:
    val = params.get(name)
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None:
        return None
    text = str(val).strip()
    return text or None


class CyberPmoHandler(BaseHTTPRequestHandler):
    """HTTP handler exposing /health, /digest, and /overdue."""

    def __init__(self, *args: Any, source_path: str | Path, **kwargs: Any) -> None:
        self.source_path = Path(source_path)
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_params(self) -> dict[str, Any]:
        parsed = urlparse(self.path)
        params: dict[str, Any] = dict(parse_qs(parsed.query))
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 0:
            raw_body = self.rfile.read(length).decode("utf-8")
            if raw_body.strip():
                body = json.loads(raw_body)
                if isinstance(body, dict):
                    params.update(body)
        return params

    def _handle_query(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route == "/health":
            self._send_json(200, {"status": "ok", "service": "cyber-pmo-agent"})
            return

        if route not in {"/digest", "/overdue"}:
            self._send_json(404, {"error": f"Unknown endpoint: {route}"})
            return

        try:
            params = self._read_params()
            issues, file_ref = load_issues(self.source_path)
            warning_days = _int_param(params, "warning_days", _int_param(params, "days", 3))
            stale_days = _int_param(params, "stale_days", 14)
            ref_date = _str_param(params, "reference_date") or file_ref
            project = _str_param(params, "project")
            status = _str_param(params, "status")

            report = analyze_backlog(
                issues,
                reference_date=ref_date,
                warning_days=warning_days,
                stale_days=stale_days,
                project=project,
                status=status,
            )
            payload = report_to_dict(report)

            if route == "/overdue":
                overdue_findings = [
                    f for f in payload["findings"]
                    if "overdue" in f["flags"] or "due_soon" in f["flags"]
                ]
                overdue_keys = {f["key"] for f in overdue_findings}
                payload = {
                    "reference_date": payload["reference_date"],
                    "overdue_count": payload["overdue_count"],
                    "due_soon_count": payload["due_soon_count"],
                    "issues": overdue_findings,
                    "reminders": [r for r in payload["reminders"] if r["key"] in overdue_keys],
                }
            else:
                payload["markdown"] = render_markdown(report)

            self._send_json(200, payload)
        except (ValueError, json.JSONDecodeError, OSError) as exc:
            self._send_json(400, {"error": str(exc)})

    def do_GET(self) -> None:  # noqa: N802
        self._handle_query()

    def do_POST(self) -> None:  # noqa: N802
        self._handle_query()


def create_server(
    source_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> ThreadingHTTPServer:
    handler_cls = partial(CyberPmoHandler, source_path=source_path)
    return ThreadingHTTPServer((host, port), handler_cls)
