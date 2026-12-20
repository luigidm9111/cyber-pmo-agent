# cyber-pmo-agent

![python](https://img.shields.io/badge/python-3.9%2B-blue) ![deps](https://img.shields.io/badge/dependencies-stdlib%20only-green) ![tests](https://img.shields.io/badge/tests-18%20passing-brightgreen) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

**Lingua / Language:** [Italiano](#italiano) · [English](#english)

---

# Italiano

## Indice
1. [Problema risolto](#problema-risolto) · 2. [A chi serve](#a-chi-serve) · 3. [Architettura](#architettura) · 4. [Installazione](#installazione) · 5. [Uso](#uso) · 6. [Esempi e screenshot](#esempi-e-screenshot) · 7. [Integrazione Copilot Studio](#integrazione-copilot-studio) · 8. [Estensioni proposte](#estensioni-proposte) · 9. [Sicurezza, dry-run e verifica](#sicurezza-dry-run-e-verifica) · 10. [Cosa dimostra](#cosa-dimostra) · 11. [Struttura repo](#struttura-repo) · 12. [Fonti pubbliche e disclaimer](#fonti-pubbliche-e-disclaimer) · 13. [Licenza](#licenza) · 14. [Contatti](#contatti)

## Problema risolto
Nei team di sicurezza e PMO tecnico l'allineamento delle issue su Jira avviene spesso a mano: ticket senza descrizione aggiornata, scadenze superate o imminenti non segnalate, blocchi (`waiting for` / dipendenze) poco visibili e aggiornamenti di stato richiesti inseguendo le persone via chat o email. `cyber-pmo-agent` automatizza in modo deterministico il controllo di scadenze, ritardi, blocchi e inattività su snapshot JSON/CSV o tramite Jira Cloud REST API v3, produce digest e solleciti pronti con protezione anti-duplicato e separa la proposta (**dry-run** di default) dalla scrittura effettiva verificata tramite rilettura (**Never Trust, Verify**).

## A chi serve
* **Cyber / Technical PMO e Team Lead**: per generare digest periodici e bozze di sollecito senza interventi ripetitivi.
* **Security Architect e CISO**: per ottenere visibilità immediata su attività scadute, bloccate o prossime alla scadenza.
* **Sviluppatori di agenti Copilot Studio**: per collegare un agente conversazionale (pattern **Parent / Child**) a un motore deterministico e auditabile via HTTP.

## Architettura
Il progetto segue la separazione **Mind, Arm & Data**: un agente conversazionale orchestra le richieste (**Mind**), il motore Python deterministico calcola delta, scadenze, digest ed esegue scritture verificate (**Arm**), mentre gli snapshot JSON/CSV o le API Jira Cloud forniscono i dati (**Data**).

```mermaid
flowchart LR
    U[PM / CISO / Architect] --> CS[Copilot Studio Agent\nParent + Child Worker]
    CS -->|HTTP GET/POST /digest, /overdue| SRV[cyber-pmo-agent serve]
    IN[Export JSON / CSV] --> ENG[Motore deterministico\nscadenze, blocchi, stallo]
    JIRA[(Jira Cloud REST API v3)] -->|POST /rest/api/3/search/jql| ENG
    ENG --> SRV
    ENG --> REP[Digest / Solleciti / Markdown]
    ENG -. opzionale, solo sintesi .-> LLM[Layer AI OpenAI-compatibile\n--no-ai default]
    ENG -->|dry-run| PROP[Proposta + Fingerprint]
    PROP -->|--apply su --jira| WRITE[PUT issue / POST comment]
    WRITE --> JIRA
    JIRA -->|GET read-back verify| WRITE
```

## Installazione
Solo libreria standard Python (>= 3.9): nessun pacchetto esterno e nessun virtualenv richiesti.

```bash
git clone <url-del-repo> cyber-pmo-agent && cd cyber-pmo-agent
export PYTHONPATH=src
python3 -m cyber_pmo_agent digest examples/sample_issues.json
```

## Uso

### Comandi su export locale (JSON / CSV, 100% offline)
```bash
# Digest sintetico per PM / CISO
PYTHONPATH=src python3 -m cyber_pmo_agent digest examples/sample_issues.json

# Bozze di sollecito (salta automaticamente i ticket con fingerprint gia' presente)
PYTHONPATH=src python3 -m cyber_pmo_agent reminders examples/sample_issues.json

# Report completo in Markdown o JSON (--no-ai attivo di default)
PYTHONPATH=src python3 -m cyber_pmo_agent analyze examples/sample_issues.json --format md --output report.md
PYTHONPATH=src python3 -m cyber_pmo_agent analyze examples/sample_issues.csv --reference-date 2026-10-15 --format json

# Anteprima proposte di aggiornamento (dry-run, nessuna scrittura)
PYTHONPATH=src python3 -m cyber_pmo_agent propose examples/sample_issues.json
```

### Modalità Jira Cloud REST API v3
Richiede solo variabili d'ambiente (Basic Auth con email + API token Atlassian):
```bash
export JIRA_BASE_URL="https://your-domain.atlassian.net"
export JIRA_EMAIL="bot@example.invalid"
export JIRA_API_TOKEN="<token>"

# Ispeziona campi standard e custom (GET /rest/api/3/field)
PYTHONPATH=src python3 -m cyber_pmo_agent jira-fields

# Analisi live via POST /rest/api/3/search/jql (sola lettura)
PYTHONPATH=src python3 -m cyber_pmo_agent analyze --jira --jql "project = SEC AND statusCategory != Done"

# Dry-run delle proposte su Jira (nessuna scrittura senza --apply)
PYTHONPATH=src python3 -m cyber_pmo_agent propose --jira --jql "project = SEC"

# Applicazione esplicita con rilettura di verifica (GET verify)
PYTHONPATH=src python3 -m cyber_pmo_agent propose --jira --jql "project = SEC" --apply
```

### Server HTTP per Copilot Studio (`serve`)
```bash
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080
# Endpoint disponibili: GET /health, GET|POST /digest, GET|POST /overdue
```

### Layer AI opzionale (`--no-ai` default)
Di default il motore è completamente deterministico (`--no-ai`). Passando `--ai` e configurando `LLM_API_BASE`, `LLM_API_KEY` (e opzionalmente `LLM_MODEL`), viene aggiunta una sintesi esecutiva generata da un endpoint OpenAI-compatibile senza mai alterare severità, date o esiti.

## Esempi e screenshot
Output reale dei comandi eseguiti sui dati sintetici di esempio (`examples/sample_issues.json`):

Digest backlog:

![digest](docs/img/01-digest.png)

Solleciti con protezione anti-duplicato (`cyber-pmo-ref: SEC-104`):

![reminders](docs/img/02-reminders.png)

Risposta JSON dell'endpoint `/overdue` in modalità `serve`:

![server-overdue](docs/img/03-server-overdue.png)

Report Markdown renderizzato:

![report-rendered](docs/img/04-report-rendered.png)

Suite di test (`unittest`):

![tests](docs/img/05-tests.png)

## Integrazione Copilot Studio
La cartella [`docs/copilot-studio/`](docs/copilot-studio/README.md) raccoglie il blueprint generico per collegare Microsoft Copilot Studio al motore:
* [`instructions.md`](docs/copilot-studio/instructions.md): istruzioni di sistema per orchestratore **Parent** e worker **Child** per singola issue.
* [`topics.md`](docs/copilot-studio/topics.md): routing dei topic conversazionali (query read-only, conferma inline su singola issue, triage bulk asincrono).
* [`actions.md`](docs/copilot-studio/actions.md): azioni HTTP su `/digest` e `/overdue` e schema write + `GET` verify.
* [`conversations.md`](docs/copilot-studio/conversations.md): esempi di dialogo su dati sintetici.

## Estensioni proposte
Oltre al flusso core (orchestrazione Parent/Child per scadenze su Jira, protezione anti-duplicato, dry-run/conferma e verifica post-scrittura), questo repository include le seguenti **estensioni proposte** di portata contenuta per renderlo subito eseguibile e integrabile in locale:
* **Server HTTP stdlib `serve`** (`/digest`, `/overdue`, `/health`) per esporre il motore a Copilot Studio senza infrastruttura esterna.
* **Loader unificato JSON/CSV + snapshot upsert** per eseguire demo e regression test offline senza dipendenze binarie.
* **Layer AI opzionale (`--ai`, default `--no-ai`)** via API OpenAI-compatibile per sintesi esecutiva separata dalle regole deterministiche.
* **`field_mapping` configurabile** + comando `jira-fields` per adattare i campi personalizzati (`progress_pct`, `waiting_for`, `due_date`) a qualsiasi istanza Jira Cloud.

## Sicurezza, dry-run e verifica
* **Dry-run predefinito**: `analyze`, `digest`, `reminders` e `propose` non effettuano alcuna scrittura; le modifiche su Jira avvengono solo passando esplicitamente `--apply` insieme a `--jira`.
* **Never Trust, Verify**: dopo ogni `PUT /rest/api/3/issue/{key}` o `POST .../comment`, il client rilegge la issue e i commenti tramite `GET` e restituisce `verified: true` solo se tutti i valori attesi coincidono.
* **Idempotenza**: ogni sollecito include il marker `cyber-pmo-ref: <KEY>`; se già presente nei commenti o nella descrizione, il ticket viene marcato `skipped_duplicate: true`.
* **Zero segreti nel codice**: token Jira e chiavi LLM vengono letti esclusivamente da variabili d'ambiente.

## Cosa dimostra
Progettazione di agenti multi-step (Parent/Child), integrazione deterministica con Jira Cloud REST API v3 (incluso parsing/generazione ADF), pattern di sicurezza operativa (dry-run, anti-duplicato, verify-after-write), esposizione HTTP stdlib per Copilot Studio e test unitari offline con mock completi.

## Struttura repo
```text
src/cyber_pmo_agent/  __init__.py  __main__.py  models.py  loader.py  analyzer.py
                      jira_client.py  llm.py  report.py  server.py  cli.py
examples/             sample_issues.json  sample_issues.csv
docs/                 architecture.md  copilot-studio/*.md  img/*.png
tests/                test_all.py
```
Esecuzione test: `/usr/bin/python3 -I -m unittest discover -s tests -v`

## Fonti pubbliche e disclaimer
* Jira Cloud REST API v3 (Issue search, Fields, Issues, Comments, Basic Auth): https://developer.atlassian.com/cloud/jira/platform/rest/v3/
* Microsoft Copilot Studio documentation: https://learn.microsoft.com/en-us/microsoft-copilot-studio/

**Disclaimer**: progetto personale di portfolio scritto da zero sulla base di documentazione pubblica. Non è affiliato, sponsorizzato né approvato da Atlassian (Jira) o Microsoft (Copilot Studio / Power Automate / Teams). Tutti i dati presenti negli esempi e negli screenshot sono interamente fittizi.

## Licenza
MIT (vedi [`LICENSE`](LICENSE)).

## Contatti
Per maggiori informazioni scrivere via mail.

---

# English

## Table of contents
1. [Problem solved](#problem-solved) · 2. [Who is it for](#who-is-it-for) · 3. [Architecture](#architecture-1) · 4. [Installation](#installation-1) · 5. [Usage](#usage-1) · 6. [Examples and screenshots](#examples-and-screenshots) · 7. [Copilot Studio integration](#copilot-studio-integration) · 8. [Proposed extensions](#proposed-extensions) · 9. [Safety, dry-run, and verification](#safety-dry-run-and-verification) · 10. [What it demonstrates](#what-it-demonstrates) · 11. [Repo layout](#repo-layout) · 12. [Public sources and disclaimer](#public-sources-and-disclaimer) · 13. [License](#license) · 14. [Contact](#contact)

## Problem solved
In security and technical PMO teams, Jira hygiene is often manual: descriptions go stale, overdue or upcoming deadlines slip unnoticed, blockers (`waiting for` / dependencies) stay buried, and status updates require chasing owners across chat and email. `cyber-pmo-agent` deterministically evaluates deadlines, staleness, blockers, and missing fields from JSON/CSV snapshots or Jira Cloud REST API v3, drafts digests and duplicate-protected reminders, and keeps proposals strictly **dry-run** by default until `--apply` triggers a verified write (**Never Trust, Verify**).

## Who is it for
* **Cyber / Technical PMOs and Team Leads**: repeatable backlog digests and reminder drafts without manual chasing.
* **Security Architects and CISOs**: instant visibility into overdue, blocked, and stale items.
* **Copilot Studio Builders**: a clean HTTP bridge and Parent/Child instruction blueprint backed by deterministic logic.

## Architecture
The system separates **Mind** (conversational orchestration), **Arm** (deterministic rules, HTTP endpoints, and verified Jira writes), and **Data** (JSON/CSV snapshots and Jira Cloud REST API v3). See the Mermaid diagram in the Italian section above and [`docs/architecture.md`](docs/architecture.md).

## Installation
Python standard library only (>= 3.9); no third-party packages or virtualenv needed:
```bash
git clone <repo-url> cyber-pmo-agent && cd cyber-pmo-agent
export PYTHONPATH=src
python3 -m cyber_pmo_agent digest examples/sample_issues.json
```

## Usage
```bash
# Offline JSON/CSV analysis (--no-ai is the default)
PYTHONPATH=src python3 -m cyber_pmo_agent digest examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent reminders examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent analyze examples/sample_issues.json --format md --output report.md
PYTHONPATH=src python3 -m cyber_pmo_agent propose examples/sample_issues.json

# HTTP bridge for Copilot Studio (/health, /digest, /overdue)
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080

# Live Jira Cloud REST API v3 (env vars: JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN)
PYTHONPATH=src python3 -m cyber_pmo_agent jira-fields
PYTHONPATH=src python3 -m cyber_pmo_agent analyze --jira --jql "project = SEC AND statusCategory != Done"
PYTHONPATH=src python3 -m cyber_pmo_agent propose --jira --jql "project = SEC" --apply
```
Optional AI summary layer: pass `--ai` with `LLM_API_BASE`, `LLM_API_KEY`, and optional `LLM_MODEL` to add an executive summary without altering deterministic findings.

## Examples and screenshots
Real command outputs against synthetic sample issues (`examples/sample_issues.json`) are shown in [`docs/img/`](docs/img/) (`01-digest.png`, `02-reminders.png`, `03-server-overdue.png`, `04-report-rendered.png`, `05-tests.png`).

![report-rendered](docs/img/04-report-rendered.png)

## Copilot Studio integration
See [`docs/copilot-studio/`](docs/copilot-studio/README.md) for Parent/Child system instructions, topic routing, `/digest` and `/overdue` connector actions, and synthetic multi-turn conversation examples.

## Proposed extensions
Beyond the core workflow (Parent/Child orchestration for Jira deadlines, duplicate protection, dry-run/confirmation, and post-write verification), this repository includes the following small **proposed extensions**:
* **Stdlib HTTP `serve` mode** (`/digest`, `/overdue`, `/health`) callable directly by Copilot Studio.
* **Unified JSON/CSV loader & snapshot upsert** for zero-dependency offline execution and testing.
* **Optional AI summary layer (`--ai`, `--no-ai` default)** over OpenAI-compatible endpoints.
* **Configurable `field_mapping` + `jira-fields`** to adapt custom fields across Jira Cloud instances.

## Safety, dry-run, and verification
* **Dry-run by default**: no writes occur unless both `--jira` and `--apply` are explicitly passed.
* **Never Trust, Verify**: after writes, the Jira client re-reads the issue and comments via `GET` and returns `verified: true` only when every proposed change matches.
* **Idempotency**: embeds `cyber-pmo-ref: <KEY>` and skips duplicate reminders automatically.
* **No hardcoded secrets**: credentials and API tokens come strictly from environment variables.

## What it demonstrates
Multi-agent Parent/Child orchestration design, Jira Cloud REST API v3 integration (JQL enhanced search with `nextPageToken`, ADF v1 parsing/building, field inspection), operational safety patterns (dry-run, idempotency, verify-after-write), stdlib HTTP serving for Copilot Studio, and offline mocked unit tests.

## Repo layout
See the tree in the Italian section. Run tests with:
```bash
/usr/bin/python3 -I -m unittest discover -s tests -v
```

## Public sources and disclaimer
* Jira Cloud REST API v3: https://developer.atlassian.com/cloud/jira/platform/rest/v3/
* Microsoft Copilot Studio: https://learn.microsoft.com/en-us/microsoft-copilot-studio/

**Disclaimer**: Personal portfolio project written from scratch from public documentation. Not affiliated with, endorsed by, or sponsored by Atlassian or Microsoft. All sample issues and screenshots use completely fictional data.

## License
MIT (see [`LICENSE`](LICENSE)).

## Contact
For further information, please reach out by email.
