import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cyber_pmo_agent.analyzer import analyze_backlog, make_fingerprint
from cyber_pmo_agent.cli import main as cli_main
from cyber_pmo_agent.jira_client import JiraCloudClient
from cyber_pmo_agent.llm import summarize_digest_with_ai
from cyber_pmo_agent.loader import load_issues, normalize_jira_rest_issue, upsert_snapshot_json
from cyber_pmo_agent.models import Issue, WriteProposal, adf_to_text, text_to_adf
from cyber_pmo_agent.report import render_digest_text, render_markdown
from cyber_pmo_agent.server import create_server


class TestCyberPmoAgent(unittest.TestCase):
    def test_01_load_sample_json_and_csv_match(self):
        json_issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        csv_issues, csv_ref = load_issues(ROOT / "examples" / "sample_issues.csv")
        self.assertEqual(ref_date, "2026-10-15")
        self.assertIsNone(csv_ref)
        self.assertEqual(len(json_issues), 6)
        self.assertEqual([i.key for i in json_issues], [i.key for i in csv_issues])

    def test_02_adf_roundtrip_and_extraction(self):
        doc = text_to_adf("Line one\nLine two")
        self.assertEqual(doc["type"], "doc")
        self.assertEqual(doc["version"], 1)
        extracted = adf_to_text(doc)
        self.assertIn("Line one", extracted)
        self.assertIn("Line two", extracted)

    def test_03_adf_inline_card_and_hardbreak(self):
        adf = {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "Ref:"},
                        {"type": "hardBreak"},
                        {"type": "inlineCard", "attrs": {"url": "https://example.invalid/doc"}},
                    ],
                }
            ],
        }
        text = adf_to_text(adf)
        self.assertIn("Ref:", text)
        self.assertIn("https://example.invalid/doc", text)

    def test_04_overdue_due_soon_stale_blocked_and_done_skipped(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date, warning_days=3, stale_days=14)
        self.assertEqual(report.total_issues, 6)
        self.assertEqual(report.active_issues, 5)
        self.assertEqual(report.closed_issues, 1)
        self.assertEqual(report.overdue_count, 2)  # SEC-101, SEC-104
        self.assertEqual(report.due_soon_count, 1)  # SEC-102
        self.assertEqual(report.blocked_count, 2)  # SEC-101, SEC-103
        self.assertEqual(report.stale_count, 2)  # SEC-103 (25d) and SEC-104 (14d)
        by_key = {f.key: f for f in report.findings}
        self.assertEqual(by_key["SEC-106"].flags, [])

    def test_05_antiduplicate_fingerprint_skips_repeat_proposal(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date)
        by_key_prop = {p.key: p for p in report.proposals}
        self.assertTrue(by_key_prop["SEC-104"].skipped_duplicate)
        self.assertFalse(by_key_prop["SEC-104"].action_required)
        self.assertFalse(by_key_prop["SEC-101"].skipped_duplicate)
        self.assertTrue(by_key_prop["SEC-101"].action_required)

    def test_06_project_and_status_filtering(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date, status="Waiting")
        self.assertEqual(report.total_issues, 1)
        self.assertEqual(report.findings[0].key, "SEC-103")

    def test_07_normalize_jira_rest_issue_with_field_mapping(self):
        raw = {
            "key": "APP-42",
            "fields": {
                "summary": "Patch TLS cipher",
                "status": {"name": "In Progress"},
                "priority": {"name": "High"},
                "assignee": {"displayName": "Elena"},
                "duedate": "2026-10-01",
                "updated": "2026-09-10T10:00:00.000+0000",
                "customfield_9001": 55,
                "customfield_9002": "Vendor fix",
                "issuelinks": [
                    {"type": {"inward": "is blocked by"}, "inwardIssue": {"key": "APP-10"}}
                ],
                "description": text_to_adf("Update ingress TLS policy."),
                "comment": {"comments": []},
            },
        }
        issue = normalize_jira_rest_issue(
            raw,
            field_mapping={"progress_pct": "customfield_9001", "waiting_for": "customfield_9002"},
        )
        self.assertEqual(issue.key, "APP-42")
        self.assertEqual(issue.assignee, "Elena")
        self.assertEqual(issue.progress_pct, 55.0)
        self.assertEqual(issue.waiting_for, "Vendor fix")
        self.assertEqual(issue.blocked_by, ["APP-10"])

    def test_08_jira_client_requires_env_vars(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ValueError):
                JiraCloudClient()

    def test_09_jira_client_paginates_search_jql_with_next_page_token(self):
        client = JiraCloudClient("https://example.atlassian.net", "bot@example.invalid", "tok")
        page1 = {
            "issues": [{"key": "SEC-1", "fields": {"summary": "One", "status": {"name": "To Do"}}}],
            "isLast": False,
            "nextPageToken": "cursor-2",
        }
        page2 = {
            "issues": [{"key": "SEC-2", "fields": {"summary": "Two", "status": {"name": "In Progress"}}}],
            "isLast": True,
        }
        calls = []

        def fake_req(method, path, payload=None):
            calls.append((method, path, payload))
            return page2 if payload and payload.get("nextPageToken") == "cursor-2" else page1

        with patch.object(client, "_request", side_effect=fake_req):
            issues = client.fetch_issues("project = SEC")

        self.assertEqual(len(issues), 2)
        self.assertEqual([i.key for i in issues], ["SEC-1", "SEC-2"])
        self.assertEqual(calls[0][1], "/rest/api/3/search/jql")
        self.assertEqual(calls[1][2]["nextPageToken"], "cursor-2")

    def test_10_jira_client_get_fields(self):
        client = JiraCloudClient("https://example.atlassian.net", "bot@example.invalid", "tok")
        with patch.object(client, "_request", return_value=[{"id": "duedate", "name": "Due date"}]) as m:
            fields = client.get_fields()
        self.assertEqual(fields[0]["id"], "duedate")
        m.assert_called_once_with("GET", "/rest/api/3/field")

    def test_11_dry_run_never_calls_write_endpoints(self):
        client = JiraCloudClient("https://example.atlassian.net", "bot@example.invalid", "tok")
        prop = WriteProposal(
            key="SEC-101",
            fingerprint=make_fingerprint("SEC-101"),
            action_required=True,
            skipped_duplicate=False,
            comment_text="Reminder\ncyber-pmo-ref: SEC-101",
        )
        with patch.object(client, "_request") as m:
            res = client.apply_proposal(prop, apply=False)
        self.assertFalse(res.applied)
        self.assertFalse(res.verified)
        m.assert_not_called()

    def test_12_apply_and_verify_readback_success(self):
        client = JiraCloudClient("https://example.atlassian.net", "bot@example.invalid", "tok")
        fp = make_fingerprint("SEC-101")
        prop = WriteProposal(
            key="SEC-101",
            fingerprint=fp,
            action_required=True,
            skipped_duplicate=False,
            comment_text=f"Reminder\n{fp}",
            fields_patch={"duedate": "2026-10-20"},
        )

        def fake_req(method, path, payload=None):
            if method == "PUT" and path == "/rest/api/3/issue/SEC-101":
                return {}
            if method == "POST" and path == "/rest/api/3/issue/SEC-101/comment":
                return {"id": "10001"}
            if method == "GET" and path == "/rest/api/3/issue/SEC-101":
                return {"key": "SEC-101", "fields": {"duedate": "2026-10-20"}}
            if method == "GET" and path == "/rest/api/3/issue/SEC-101/comment":
                return {"comments": [{"body": text_to_adf(f"Reminder\n{fp}")}]}
            raise AssertionError(f"Unexpected call {method} {path}")

        with patch.object(client, "_request", side_effect=fake_req):
            res = client.apply_proposal(prop, apply=True)

        self.assertTrue(res.applied)
        self.assertTrue(res.verified)
        self.assertEqual(res.mismatches, {})

    def test_13_apply_detects_verify_mismatch(self):
        client = JiraCloudClient("https://example.atlassian.net", "bot@example.invalid", "tok")
        fp = make_fingerprint("SEC-101")
        prop = WriteProposal(
            key="SEC-101",
            fingerprint=fp,
            action_required=True,
            skipped_duplicate=False,
            comment_text=f"Reminder\n{fp}",
        )

        def fake_req(method, path, payload=None):
            if method == "POST":
                return {"id": "10001"}
            if method == "GET" and path.endswith("/comment"):
                return {"comments": []}  # Missing comment on read-back!
            return {"key": "SEC-101", "fields": {}}

        with patch.object(client, "_request", side_effect=fake_req):
            res = client.apply_proposal(prop, apply=True)

        self.assertTrue(res.applied)
        self.assertFalse(res.verified)
        self.assertIn("comment", res.mismatches)

    def test_14_http_server_digest_and_overdue_endpoints(self):
        srv = create_server(ROOT / "examples" / "sample_issues.json", host="127.0.0.1", port=0)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
            self.assertEqual(health["status"], "ok")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/digest?warning_days=3", timeout=5) as r:
                digest = json.loads(r.read().decode("utf-8"))
            self.assertEqual(digest["overdue_count"], 2)
            self.assertIn("markdown", digest)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/overdue",
                data=json.dumps({"days": 3}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                overdue = json.loads(r.read().decode("utf-8"))
            self.assertEqual(overdue["overdue_count"], 2)
            self.assertEqual(len(overdue["issues"]), 3)  # 2 overdue + 1 due_soon
        finally:
            srv.shutdown()
            srv.server_close()

    def test_15_llm_disabled_without_config_and_safe_on_error(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date)
        with patch.dict("os.environ", {}, clear=True):
            summary, err = summarize_digest_with_ai(report)
        self.assertIsNone(summary)
        self.assertIn("not configured", err)

    def test_16_llm_mocked_summary(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date)

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": "- SEC-101 is overdue"}}]}).encode()

        with patch("urllib.request.urlopen", return_value=FakeResp()):
            summary, err = summarize_digest_with_ai(
                report, api_base="https://llm.invalid/v1", api_key="test-key"
            )
        self.assertIsNone(err)
        self.assertEqual(summary, "- SEC-101 is overdue")

    def test_17_snapshot_upsert_and_markdown_render(self):
        issues, ref_date = load_issues(ROOT / "examples" / "sample_issues.json")
        report = analyze_backlog(issues, reference_date=ref_date)
        md = render_markdown(report)
        txt = render_digest_text(report)
        self.assertIn("# Cyber PMO Backlog Report", md)
        self.assertIn("SEC-101", txt)

        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "snapshot.json"
            upsert_snapshot_json(snap, Issue(key="SEC-999", summary="New item", status="To Do"))
            upsert_snapshot_json(snap, Issue(key="SEC-999", summary="Updated item", status="Done"))
            loaded, _ = load_issues(snap)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].summary, "Updated item")

    def test_18_cli_propose_refuses_apply_without_jira(self):
        with self.assertRaises(SystemExit):
            cli_main(["propose", str(ROOT / "examples" / "sample_issues.json"), "--apply"])



    def test_19_http_server_api_key_auth(self):
        srv = create_server(ROOT / "examples" / "sample_issues.json", host="127.0.0.1", port=0, api_key="secret-demo-key")
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                self.assertEqual(r.status, 200)
            for hdrs in ({}, {"X-API-Key": "wrong"}):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/digest", headers=hdrs)
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(ctx.exception.code, 401)
                ctx.exception.close()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/digest", headers={"X-API-Key": "secret-demo-key"})
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(json.loads(r.read().decode("utf-8"))["overdue_count"], 2)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_20_http_server_rejects_oversized_body(self):
        from cyber_pmo_agent.server import MAX_BODY
        srv = create_server(ROOT / "examples" / "sample_issues.json", host="127.0.0.1", port=0, api_key="")
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/overdue",
                data=b"{" + b"a" * (MAX_BODY + 1) + b"}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 413)
            ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()

if __name__ == "__main__":
    unittest.main()
