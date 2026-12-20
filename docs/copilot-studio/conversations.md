# Example Conversations (Synthetic Data)

## 1. Executive Overdue Check (Read-Only)
**User**: What security tasks are overdue or blocked today?  
**Agent** *(calls `GET /overdue?days=3`)*:  
> As of **2026-10-15**, there are **2 overdue** issues and **1 due within 3 days**:
> - **SEC-101** (*Critical*, Alice) — Overdue by 7 days (due 2026-10-08); blocked by `SEC-098` and waiting for IdP metadata.
> - **SEC-104** (*High*, Unassigned) — Overdue by 5 days (due 2026-10-10); missing description and assignee. *(Reminder already sent: `cyber-pmo-ref: SEC-104`)*
> - **SEC-102** (*High*, Bob) — Due in 2 days (2026-10-17); empty description.

## 2. Single-Issue Confirmation Flow (Dry-Run -> Confirm)
**User**: Prepare a reminder for SEC-102.  
**Agent**:  
> Draft comment for **SEC-102** (Bob):  
> `PMO check on SEC-102 (Rotate legacy API keys for telemetry collector): Due in 2 day(s) (2026-10-17); Empty issue description.`  
> `cyber-pmo-ref: SEC-102`  
>  
> Reply **confirm** to post to Jira, or **cancel** to keep dry-run only.

**User**: confirm  
**Agent**:  
> Posted comment to **SEC-102** and verified via `GET /rest/api/3/issue/SEC-102/comment` (`verified: true`).
