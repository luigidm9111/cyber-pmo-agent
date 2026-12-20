# Architecture — Mind, Arm & Data

`cyber-pmo-agent` applies a separation between **reasoning/orchestration (Mind)**, **deterministic execution & verification (Arm)**, and **issue snapshots / Jira REST state (Data)**.

```mermaid
flowchart LR
    U[PM / CISO / Architect] --> CS[Copilot Studio Agent]
    CS -->|HTTP /digest, /overdue| SRV[cyber-pmo-agent serve]
    IN[JSON / CSV Snapshot] --> ENG[Deterministic Analyzer]
    JIRA[(Jira Cloud REST API v3)] -->|POST /rest/api/3/search/jql| ENG
    ENG --> SRV
    ENG --> REP[Markdown / JSON / Reminders]
    ENG -. optional summary only .-> LLM[OpenAI-compatible LLM]
    ENG -->|dry-run proposal| APPLY[Human Approval / --apply]
    APPLY -->|PUT issue / POST comment| JIRA
    JIRA -->|GET verify read-back| APPLY
```

## Core Patterns

1. **Parent / Child Orchestration (Bulk Runs)**:
   - The **Parent** agent receives conversational queries or bulk triage commands and iterates over open issue keys sequentially.
   - The **Child** worker evaluates one issue at a time, preventing session timeouts and bounding context size.
2. **Deterministic Rules First**:
   - Deadlines (`overdue`, `due_soon`), staleness (`stale`), blockers (`blocked_by`, `waiting_for`, blocked status), and missing fields are computed deterministically without LLM guesswork.
3. **Anti-Duplicate Fingerprint**:
   - Every generated reminder or comment includes `cyber-pmo-ref: <ISSUE-KEY>`. Before proposing a new reminder, the engine scans existing comments and description text and skips duplicates.
4. **Dry-Run by Default & Never Trust, Verify**:
   - Reads and reports never modify Jira. Writes require explicit `--apply` (and `--jira`), after which `apply_proposal()` re-reads the issue (`GET /rest/api/3/issue/{key}`) and comments (`GET /rest/api/3/issue/{key}/comment`) to verify the expected state before reporting `verified: true`.
