# Copilot Studio Topics

| Topic | Example Triggers | Backend Action | Write Behaviour |
| --- | --- | --- | --- |
| **Overdue & Upcoming Deadlines** | "What is overdue?", "Show deadlines due in 3 days" | `GET /overdue` | Read-only |
| **Executive Backlog Digest** | "Give me the PMO digest", "Project SEC status" | `GET /digest` | Read-only |
| **Single-Issue Proposal** | "Prepare reminder for SEC-102" | `GET /digest` + inline confirmation | Dry-run; writes only after user confirmation |
| **Bulk Backlog Triage** | "Triage open backlog" | Parent -> Child per key | Dry-run proposals / Teams Approval Card |

## Routing Notes
- Keep read-only status queries routed directly to `/digest` or `/overdue` so executives receive sub-second deterministic answers.
- Separate **Single-Issue Inline Confirmation** (fast 1-turn confirm) from **Bulk Triage** (asynchronous approval cards with 24h timeout) to prevent chat session timeouts.
