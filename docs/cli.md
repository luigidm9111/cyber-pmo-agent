# Appendice tecnica — Motore Python / CLI e bridge HTTP (`docs/cli.md`)

> Technical appendix (IT/EN): CLI commands, stdlib HTTP server, and offline test suite outputs supporting the Copilot Studio + Power Automate chatbot architecture.

`cyber-pmo-agent` include un motore deterministico in **sola libreria standard Python (>= 3.9)** utilizzabile sia offline su snapshot JSON/CSV sia live su Jira Cloud REST API v3, e come bridge HTTP (`/health`, `/digest`, `/overdue`) interrogabile da Copilot Studio.

## Comandi principali

### Offline su snapshot locale (`JSON` / `CSV`)
```bash
# Digest sintetico per PM / CISO
PYTHONPATH=src python3 -m cyber_pmo_agent digest examples/sample_issues.json

# Bozze di sollecito con protezione anti-duplicato (cyber-pmo-ref: <KEY>)
PYTHONPATH=src python3 -m cyber_pmo_agent reminders examples/sample_issues.json

# Report completo in Markdown o JSON (--no-ai attivo di default)
PYTHONPATH=src python3 -m cyber_pmo_agent analyze examples/sample_issues.json --format md --output report.md
PYTHONPATH=src python3 -m cyber_pmo_agent analyze examples/sample_issues.csv --reference-date 2026-10-15 --format json

# Anteprima proposte di aggiornamento (dry-run, nessuna scrittura)
PYTHONPATH=src python3 -m cyber_pmo_agent propose examples/sample_issues.json
```

### Modalità Jira Cloud REST API v3
Variabili d'ambiente richieste (Basic Auth con email + API token Atlassian):
```bash
export JIRA_BASE_URL="https://your-domain.atlassian.net"
export JIRA_EMAIL="bot@example.invalid"
export JIRA_API_TOKEN="<token>"

PYTHONPATH=src python3 -m cyber_pmo_agent jira-fields
PYTHONPATH=src python3 -m cyber_pmo_agent analyze --jira --jql "project = SEC AND statusCategory != Done"
PYTHONPATH=src python3 -m cyber_pmo_agent propose --jira --jql "project = SEC"           # dry-run
PYTHONPATH=src python3 -m cyber_pmo_agent propose --jira --jql "project = SEC" --apply   # write + GET verify
```

### Server HTTP per Copilot Studio (`serve`)
```bash
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080
# Endpoint disponibili: GET /health, GET|POST /digest, GET|POST /overdue
```

### Layer AI opzionale (`--no-ai` default)
Passando `--ai` e configurando `LLM_API_BASE`, `LLM_API_KEY` (e opzionalmente `LLM_MODEL`), il motore aggiunge una sintesi esecutiva tramite endpoint OpenAI-compatibile senza mai alterare severità, date o esiti deterministici.

## Screenshot tecnici della CLI e dei test

Digest backlog (`digest`):

![digest](img/01-digest.png)

Solleciti con protezione anti-duplicato (`cyber-pmo-ref: SEC-104`):

![reminders](img/02-reminders.png)

Risposta JSON dell'endpoint `/overdue` in modalità `serve`:

![server-overdue](img/03-server-overdue.png)

Report Markdown renderizzato (`analyze --format md`):

![report-rendered](img/04-report-rendered.png)

Suite di test unitari offline (`unittest`):

![tests](img/05-tests.png)
