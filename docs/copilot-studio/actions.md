# HTTP & Connector Actions

Start the local or internal bridge server:

```bash
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080
```

## Action 1: `GetOverdueIssues`
- **Method**: `GET` or `POST`
- **Path**: `/overdue`
- **Query / JSON Inputs**:
  - `days` (integer, default `3`): due-soon warning window in days
  - `stale_days` (integer, default `14`): days since last update
  - `project` (string, optional): project key filter
- **Response Schema**:
```json
{
  "reference_date": "2026-10-15",
  "overdue_count": 2,
  "due_soon_count": 1,
  "issues": [
    {
      "key": "SEC-101",
      "severity": "critical",
      "status": "In Progress",
      "assignee": "Alice",
      "due_date": "2026-10-08",
      "flags": ["overdue", "blocked"]
    }
  ],
  "reminders": []
}
```

## Action 2: `GetBacklogDigest`
- **Method**: `GET` or `POST`
- **Path**: `/digest`
- **Query / JSON Inputs**: `warning_days`, `stale_days`, `project`, `status`, `reference_date`
- **Response**: Full structured counts, sorted `findings`, `reminders`, dry-run `proposals`, and rendered `markdown`.

## Action 3: Write + Never-Trust-Verify Pattern (Power Automate / Jira Cloud REST v3)
1. **Guard**: Confirm user approved the proposal and `cyber-pmo-ref: <KEY>` is absent.
2. **Write**: `PUT /rest/api/3/issue/{issueIdOrKey}` and/or `POST /rest/api/3/issue/{issueIdOrKey}/comment` (ADF v1).
3. **Verify**: `GET /rest/api/3/issue/{issueIdOrKey}` + `GET /rest/api/3/issue/{issueIdOrKey}/comment`. Return `verified: true` only if all proposed values match on read-back.
