# Microsoft Copilot Studio Integration Guide

This directory documents how to connect **Microsoft Copilot Studio** (or any HTTP-capable agent orchestrator) to `cyber-pmo-agent` running in `serve` mode.

```mermaid
sequenceDiagram
    participant User as PM / CISO (Teams)
    participant Parent as Parent Orchestrator (Copilot Studio)
    participant Child as Child Worker (Single Issue)
    participant API as cyber-pmo-agent serve (/digest, /overdue)
    participant Jira as Jira Cloud REST API v3

    User->>Parent: "What is overdue right now?"
    Parent->>API: GET /overdue?warning_days=3
    API-->>Parent: JSON (overdue_count, issues, reminders)
    Parent-->>User: Concise summary + actionable reminders

    User->>Parent: "Run backlog check"
    loop For each active issue key
        Parent->>Child: Delegate single key
        Child->>API: Evaluate / inspect issue
        Child-->>User: Approval Card / Inline Preview (dry-run)
        User->>Jira: Approve -> Write + GET verify read-back
    end
```

## Files
- [`instructions.md`](instructions.md): System instructions for the Parent Orchestrator and Child Worker agents.
- [`topics.md`](topics.md): Conversational topics and routing triggers.
- [`actions.md`](actions.md): HTTP connector action specs for `/digest` and `/overdue`, plus the Jira verify step.
- [`conversations.md`](conversations.md): Example multi-turn dialogues using synthetic issues.
