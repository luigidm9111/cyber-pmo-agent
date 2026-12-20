# cyber-pmo-agent

![python](https://img.shields.io/badge/python-3.9%2B-blue) ![copilot-studio](https://img.shields.io/badge/Microsoft-Copilot%20Studio-5B5FC7) ![power-automate](https://img.shields.io/badge/Power%20Automate-4%20Flows-0F6CBD) ![deps](https://img.shields.io/badge/dependencies-stdlib%20only-green) ![tests](https://img.shields.io/badge/tests-20%20passing-brightgreen) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

**Lingua / Language:** [Italiano](#italiano) · [English](#english)

---

# Italiano

## Indice
1. [Cos'è e problema risolto](#cosè-e-problema-risolto) · 2. [Schermate: Chatbot Copilot Studio e Power Automate](#schermate-chatbot-copilot-studio-e-power-automate) · 3. [Architettura Mind, Arm & Data](#architettura-mind-arm--data) · 4. [Parent / Child e 4 flussi Power Automate](#parent--child-e-4-flussi-power-automate) · 5. [Integrazione Copilot Studio](#integrazione-copilot-studio) · 6. [Motore Python / CLI (bridge generico)](#motore-python--cli-bridge-generico) · 7. [Sicurezza, dry-run e Never Trust, Verify](#sicurezza-dry-run-e-never-trust-verify) · 8. [Estensioni proposte](#estensioni-proposte) · 9. [Struttura repo](#struttura-repo) · 10. [Fonti pubbliche e disclaimer](#fonti-pubbliche-e-disclaimer) · 11. [Licenza](#licenza) · 12. [Contatti](#contatti)

## Cos'è e problema risolto
`cyber-pmo-agent` nasce come **chatbot aziendale in Microsoft Copilot Studio + Power Automate** (utilizzabile via Microsoft Teams e Microsoft 365 Copilot) per supportare Cyber Security Architect, PM e CISO nell'allineamento continuo del backlog Jira.

Nei team tecnici l'allineamento delle attività avviene spesso a mano: ticket con descrizioni vuote o obsolete, scadenze superate non intercettate, blocchi (`waiting for` / dipendenze) poco visibili e aggiornamenti rincorsi via chat o email. Con questo approccio:
* **L'utente parla in linguaggio naturale** con l'agente (*"Quali attività sono in ritardo o bloccate?"*, *"Aggiorniamo Jira SEC-102"*, *"Aggiorniamo il backlog"*).
* **L'agente incrocia Jira con il contesto M365** (Outlook -> Teams -> SharePoint), calcola il delta e propone descrizioni, timeline cronologiche e solleciti con marker anti-duplicato.
* **Nessuna scrittura cieca**: ogni modifica passa da conferma inline (singola issue) o da **Adaptive Card editabile su Teams** (batch), seguita da rilettura di verifica (**Never Trust, Verify**).
* **Motore Python stdlib riutilizzabile**: il repository accompagna il blueprint conversazionale con un bridge deterministico offline/REST (`/health`, `/digest`, `/overdue`) privo di dipendenze esterne.

## Schermate: Chatbot Copilot Studio e Power Automate

> **Nota di trasparenza:** le schermate seguenti sono **ricostruzioni pulite e anonimizzate** dei flussi reali progettati nel PoC Copilot Studio / Teams / Power Automate, popolate esclusivamente con i dati sintetici di [`examples/sample_issues.json`](examples/sample_issues.json) (nessun logo aziendale, cliente, utente reale, URL o ID tenant/flow).

### 1. Conversazione in linguaggio naturale — Digest backlog e scadenze
L'utente chiede in chat lo stato delle attività scadute o bloccate del progetto demo `SEC`; il chatbot restituisce una sintesi strutturata in sola lettura basata sull'output reale del motore (`2` overdue, `1` due soon, `2` blocked, `SEC-104` protetto da anti-duplicato).

![Copilot Chat — Digest backlog](docs/img/01-copilot-chat-digest.png)

### 2. Proposta, Adaptive Card editabile e verifica anti-duplicato
Per `SEC-104` l'agente riconosce `cyber-pmo-ref: SEC-104` e salta il sollecito ripetuto. Per `SEC-102` presenta una **Adaptive Card editabile su Teams** con campi suggeriti evidenziati in giallo (vs valori correnti in bianco), fingerprint anti-duplicato, attesa `P1D` (24h) e conferma esplicita prima della scrittura + `GET verify`.

![Copilot Chat — Approval Card](docs/img/02-copilot-chat-reminder-approval.png)

### 3. Configurazione Copilot Studio — Architettura Parent / Child
Schermata di authoring ispirata al PoC: agente **Parent (Orchestrator)** per routing e iterazione sequenziale in-chat e agente **Child (Single-Key Worker, pubblicato ma nascosto)** per l'analisi puntuale della singola issue, con tool Excel/Flow/HTTP, 4 topic deterministici e pannello di test live.

![Copilot Studio — Parent/Child](docs/img/03-copilot-studio-parent-child.png)

### 4. Designer Power Automate — Flusso `single json` e soluzione a 4 flussi
Il cuore della scrittura controllata: trigger da agente, parsing JSON, branching `single` (conferma inline, skip card) vs `batch` (risposta anticipata `"card sent"` anti-timeout + Adaptive Card `P1D`), scrittura Jira REST v3, gate **`GET verify`** (`verified: true/false`) e child flow di sincronizzazione immediata degli indici Excel.

![Power Automate — Flussi soluzione](docs/img/04-power-automate-flows.png)

## Architettura Mind, Arm & Data
Il sistema separa nettamente tre livelli:
* **Mind** (Copilot Studio: **Parent Orchestrator** + **Child Worker**) — conversazione in linguaggio naturale, routing per intento, recupero evidenze M365, generazione JSON delta.
* **Arm** (Power Automate + motore Python / REST) — Adaptive Card su Teams, chiamate Jira Cloud REST API v3, gate **Never Trust, Verify**, sincronizzazione immediata Excel.
* **Data** (Jira Cloud + snapshot SharePoint / JSON / CSV) — Jira resta il *system of record*; gli indici Excel (`indexed` / `opened`) o gli snapshot locali forniscono una knowledge base leggibile dall'agente.

```mermaid
flowchart LR
    U[PM / CISO / Architect] --> CS["Copilot Studio (Mind)\nParent Orchestrator + Child Worker"]
    CS -->|single / batch| PA["Power Automate (Arm)\nsingle json + 3 flussi"]
    CS -->|HTTP /digest, /overdue| SRV["cyber-pmo-agent serve\n(Bridge deterministico)"]
    PA -->|Adaptive Card P1D| U
    PA -->|PATCH / POST / PUT + GET verify| JIRA[(Jira Cloud REST API v3)]
    PA -->|Child flow upsert| XLSX["SharePoint Excel Index\nindexed + opened"]
    IN[Export JSON / CSV] --> SRV
    JIRA -->|Nightly export v2| XLSX
```

## Parent / Child e 4 flussi Power Automate
* **Pattern Parent / Child in-chat**: spostare l'orchestrazione batch dal flusso Power Automate a un sub-agente *connected* riduce i timeout di sessione ed evita consumo extra di crediti di orchestrazione. Il Parent itera le chiavi aperte in sequenza e delega una sola issue alla volta al Child nascosto.
* **4 flussi nella stessa Solution**:
  1. **`single json`** *(cuore scrittura, blueprint)* — gestisce ramo `single` (skip card) o `batch` (Adaptive Card `P1D`), esegue PATCH/POST/PUT e transizioni Jira nel mockup, esegue `GET verify` e chiama il flusso 2. *(Nota: `jira_client.py` usa `PUT /rest/api/3/issue/{key}` + `POST .../comment` e **non** implementa `POST transition` mostrato nel mockup Power Automate.)*
  2. **`update single row`** *(child flow)* — aggiorna in tempo reale riga per chiave su `indexed` e `opened`; se lo stato diventa `Done` o `Canceled`, rimuove la riga da `opened`.
  3. **`export v2 (full)`** *(schedulato notturno)* — query Jira REST paginata per ricostruire lo storico completo con ADF JSON.
  4. **`export v2 (active only)`** *(schedulato notturno)* — JQL `status != Done/Canceled` per rigenerare la coda attiva del comando batch.

## Integrazione Copilot Studio
La cartella [`docs/copilot-studio/`](docs/copilot-studio/README.md) contiene il blueprint generico pronto per l'importazione / adattamento:
* [`instructions.md`](docs/copilot-studio/instructions.md): istruzioni di sistema per orchestratore **Parent** e worker **Child**.
* [`topics.md`](docs/copilot-studio/topics.md): 4 percorsi di routing (lookup read-only, conferma inline singola issue, triage bulk asincrono, JSON delta only).
* [`actions.md`](docs/copilot-studio/actions.md): specifiche azioni HTTP (`/digest`, `/overdue`) e contratto scrittura + `GET` verify.
* [`conversations.md`](docs/copilot-studio/conversations.md): dialoghi multi-turno su dati sintetici.

## Motore Python / CLI (bridge generico)
Zero dipendenze esterne (solo libreria standard Python >= 3.9):

```bash
git clone https://github.com/luigidm9111/cyber-pmo-agent cyber-pmo-agent && cd cyber-pmo-agent

# Analisi offline (digest, reminder anti-duplicato, proposte dry-run)
PYTHONPATH=src python3 -m cyber_pmo_agent digest examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent reminders examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent propose examples/sample_issues.json

# Server HTTP collegabile a Copilot Studio (/health, /digest, /overdue)
export PMO_API_KEY="optional-shared-secret"   # optional; enables X-API-Key (constant-time)
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080
```

> *Avviso di sicurezza:* `serve` è una **local demo / put behind TLS + auth proxy** (`PMO_API_KEY` attiva `X-API-Key` con `hmac.compare_digest` e `MAX_BODY = 256 KiB`, risposta `401`/`413`).

Modalità Jira Cloud REST API v3 (**non testata su un tenant Jira Cloud reale**), mapping campi personalizzati (`jira-fields`), layer AI opzionale (`--ai`, default `--no-ai`) e **screenshot tecnici della CLI/test** sono documentati nell'appendice [`docs/cli.md`](docs/cli.md).

## Sicurezza, dry-run e Never Trust, Verify
* **Dry-run predefinito**: `analyze`, `digest`, `reminders` e `propose` non effettuano alcuna scrittura; via CLI occorre passare esplicitamente `--jira --apply`, via chatbot serve conferma umana inline o clic **Approve** sulla card.
* **Never Trust, Verify**: nessuna scrittura viene dichiarata riuscita finché un `GET` di rilettura non conferma la corrispondenza dei campi proposti (`verified: true`). In modalità batch il bot risponde `"card sent"`, mai `"updated"`.
* **Idempotenza anti-duplicato**: ogni commento/sollecito include `cyber-pmo-ref: <KEY>`; se il marker è già presente, l'issue viene saltata (`skipped_duplicate: true`).
* **Zero segreti nel codice**: credenziali Jira e chiavi LLM opzionali provengono esclusivamente da variabili d'ambiente o connection reference.

## Estensioni proposte
Oltre al flusso core (orchestrazione Parent/Child, Adaptive Card editabile, anti-duplicato e verifica post-scrittura), il repository include:
* **Server HTTP stdlib `serve`** (`/health`, `/digest`, `/overdue`) per collegare rapidamente Copilot Studio in locale.
* **Loader unificato JSON/CSV + snapshot upsert** per demo e test offline senza dipendenze esterne.
* **Layer AI opzionale (`--ai`, default `--no-ai`)** via endpoint OpenAI-compatibile per sintesi esecutiva separata dalle regole deterministiche.
* **`field_mapping` configurabile + `jira-fields`** per adattare custom field a qualunque istanza Jira Cloud.

## Struttura repo
```text
src/cyber_pmo_agent/  __init__.py  __main__.py  models.py  loader.py  analyzer.py
                      jira_client.py  llm.py  report.py  server.py  cli.py
examples/             sample_issues.json  sample_issues.csv
docs/                 architecture.md  cli.md  copilot-studio/*.md  img/*.png
tests/                __init__.py  test_all.py
```
Esecuzione test: `/usr/bin/python3 -I -m unittest discover -v`

## Fonti pubbliche e disclaimer
* Microsoft Copilot Studio documentation: https://learn.microsoft.com/en-us/microsoft-copilot-studio/
* Power Automate & Adaptive Cards: https://learn.microsoft.com/en-us/power-automate/
* Jira Cloud REST API v3: https://developer.atlassian.com/cloud/jira/platform/rest/v3/

**Disclaimer**: progetto personale di portfolio scritto da zero sulla base di documentazione pubblica ed esperienza architetturale. Non è affiliato, sponsorizzato né approvato da Microsoft (Copilot Studio / Power Automate / Teams) o Atlassian (Jira). **Non testato su un tenant Jira Cloud reale** (*not tested against a live Jira Cloud tenant*). Il client `jira_client.py` usa `PUT /rest/api/3/issue/{key}` e `POST .../comment` e non implementa `POST transition` mostrato nel mockup Power Automate. Tutte le schermate, ticket, nomi, tenant e flussi visualizzati sono interamente fittizi e anonimizzati.

## Licenza
MIT (vedi [`LICENSE`](LICENSE)).

## Contatti
Email: [luigidm91@gmail.com](mailto:luigidm91@gmail.com)

---

# English

## Table of contents
1. [Overview & problem solved](#overview--problem-solved) · 2. [Screenshots: Copilot Studio Chatbot & Power Automate](#screenshots-copilot-studio-chatbot--power-automate) · 3. [Mind, Arm & Data Architecture](#mind-arm--data-architecture) · 4. [Parent / Child & 4 Power Automate Flows](#parent--child--4-power-automate-flows) · 5. [Copilot Studio integration](#copilot-studio-integration) · 6. [Python / CLI Engine (generic bridge)](#python--cli-engine-generic-bridge) · 7. [Safety, dry-run & Never Trust, Verify](#safety-dry-run--never-trust-verify) · 8. [Proposed extensions](#proposed-extensions) · 9. [Repo layout](#repo-layout) · 10. [Public sources and disclaimer](#public-sources-and-disclaimer) · 11. [License](#license) · 12. [Contact](#contact)

## Overview & problem solved
`cyber-pmo-agent` is designed first and foremost as a **Microsoft Copilot Studio + Power Automate chatbot** (accessible via Microsoft Teams and Microsoft 365 Copilot) that helps Security Architects, PMs, and CISOs keep a Jira backlog accurate in natural language.

Instead of manual status chasing and sporadic ticket edits, users converse with the agent to inspect overdue/blocked items, request updates for a single issue or the entire active backlog, review AI-suggested deltas highlighted inside an editable Adaptive Card, and rely on a mandatory **read-back verification (`GET verify`)** before any write is reported as successful. A zero-dependency Python stdlib engine accompanies the blueprint as a local/HTTP bridge (`/health`, `/digest`, `/overdue`) and offline test harness.

## Screenshots: Copilot Studio Chatbot & Power Automate

> **Transparency note:** these screenshots are **clean, anonymized UI reconstructions** modeled faithfully on the PoC Copilot Studio / Teams Adaptive Card / Power Automate architecture using strictly synthetic data from [`examples/sample_issues.json`](examples/sample_issues.json). No real company logos, people, internal URLs, tenant IDs, or ticket keys are shown.

### 1. Copilot Chat — Backlog Digest (read-only natural-language query)
![Copilot Chat — Backlog Digest](docs/img/01-copilot-chat-digest.png)

### 2. Copilot Chat — Editable Approval Card & Anti-Duplicate Guard
![Copilot Chat — Editable Approval Card](docs/img/02-copilot-chat-reminder-approval.png)

### 3. Copilot Studio — Parent / Child Orchestration & Tools
*Note: `GPT-5 / Opus` in the reasoning-model box illustrates Copilot Studio's configurable multi-model selector.*

![Copilot Studio — Parent/Child](docs/img/03-copilot-studio-parent-child.png)

### 4. Power Automate — `single json` Flow Designer & 4-Flow Solution
*Note: Step 5 in this mockup mentions `POST transition`; `jira_client.py` uses `PUT /rest/api/3/issue/{key}` + `POST .../comment` and does not implement `POST transition`. Step 8 returns `{ "verified": true, "written": true, "excelUpdated": true }`.*

![Power Automate — Flow Designer](docs/img/04-power-automate-flows.png)

## Mind, Arm & Data Architecture
* **Mind** (Copilot Studio **Parent Orchestrator** + hidden **Child Worker**): conversational intent routing, M365 evidence lookup (Outlook -> Teams -> SharePoint), ADF parsing, and structured delta proposals.
* **Arm** (Power Automate + deterministic Python/REST engine): editable Teams Adaptive Cards (`P1D`), Jira Cloud REST API v3 writes, **Never Trust, Verify** read-back check, and immediate Excel upsert.
* **Data** (Jira Cloud + SharePoint Excel / JSON / CSV snapshots): Jira stays the authoritative system of record; indexed snapshots serve agent lookups and batch queues.

See the Mermaid diagram in the Italian section above and [`docs/architecture.md`](docs/architecture.md).

## Parent / Child & 4 Power Automate Flows
* **In-chat Parent / Child pattern**: keeps sequential bulk orchestration inside Copilot Studio rather than looping via Power Automate "run agent and wait" actions, preventing session timeouts and unnecessary orchestration credit consumption.
* **4 flows in a single solution**:
  1. **`single json`** — write engine blueprint (`single` inline confirm skips card; `batch` replies `"card sent"` early and posts editable `P1D` card), writes Jira REST v3, runs `GET verify`, then invokes Flow 2. *(Python client `jira_client.py` uses `PUT /rest/api/3/issue/{key}` + `POST .../comment` and does **not** implement `POST transition` shown in the Power Automate mockup.)*
  2. **`update single row`** *(child flow)* — upserts the updated issue into `indexed` and `opened` Excel files, removing rows transitioned to `Done` or `Canceled`.
  3. **`export v2 (full)`** *(nightly)* — paginated Jira REST snapshot of all issues with ADF JSON.
  4. **`export v2 (active only)`** *(nightly)* — JQL `status != Done/Canceled` feeding the active bulk queue.

## Copilot Studio integration
See [`docs/copilot-studio/`](docs/copilot-studio/README.md) for reusable Parent/Child system instructions, topic routing, HTTP action specs (`/digest`, `/overdue`), and synthetic multi-turn dialogues.

## Python / CLI Engine (generic bridge)
Python standard library only (>= 3.9):
```bash
PYTHONPATH=src python3 -m cyber_pmo_agent digest examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent reminders examples/sample_issues.json
PYTHONPATH=src python3 -m cyber_pmo_agent propose examples/sample_issues.json
export PMO_API_KEY="optional-shared-secret"   # optional; enables X-API-Key (constant-time)
PYTHONPATH=src python3 -m cyber_pmo_agent serve examples/sample_issues.json --host 127.0.0.1 --port 8080
```
> *Security notice:* `serve` is a **local demo / put behind TLS + auth proxy** (`PMO_API_KEY` enables constant-time `X-API-Key` auth via `hmac.compare_digest` and `MAX_BODY = 256 KiB`, returning `401`/`413`).

Full CLI flags, Jira Cloud REST API v3 usage (**not tested against a live Jira Cloud tenant**), optional OpenAI-compatible summary layer (`--ai`, `--no-ai` default), and **CLI/test screenshots** live in [`docs/cli.md`](docs/cli.md).

## Safety, dry-run & Never Trust, Verify
* **Dry-run by default**: reads and proposals never mutate Jira; explicit human approval (`confirm` / Teams card **Approve**) or `--jira --apply` is required.
* **Never Trust, Verify**: post-write `GET` read-back validates proposed fields and sets `verified: true` only on match. Batch mode distinguishes `"card sent"` from `"updated"`.
* **Idempotency**: embeds `cyber-pmo-ref: <KEY>` and skips repeat reminders automatically.
* **No hardcoded secrets**: tokens and API keys come strictly from environment variables / connection references.

## Proposed extensions
Beyond the core Parent/Child + approval + verify workflow: stdlib HTTP `serve` mode (`/health`, `/digest`, `/overdue`), unified JSON/CSV loader + snapshot upsert, optional AI summary layer (`--ai`, `--no-ai` default), and configurable `field_mapping` + `jira-fields`.

## Repo layout
See the tree in the Italian section. Run tests with:
```bash
/usr/bin/python3 -I -m unittest discover -v
```

## Public sources and disclaimer
* Microsoft Copilot Studio: https://learn.microsoft.com/en-us/microsoft-copilot-studio/
* Power Automate & Adaptive Cards: https://learn.microsoft.com/en-us/power-automate/
* Jira Cloud REST API v3: https://developer.atlassian.com/cloud/jira/platform/rest/v3/

**Disclaimer**: Personal portfolio project built from scratch based on public documentation and architectural patterns. Not affiliated with, endorsed by, or sponsored by Microsoft or Atlassian. **Not tested against a live Jira Cloud tenant.** The Python client `jira_client.py` uses `PUT /rest/api/3/issue/{key}` and `POST .../comment` and does not implement `POST transition` shown in the Power Automate mockup. All sample data, ticket keys, flows, and UI screenshots are completely fictional and anonymized.

## License
MIT (see [`LICENSE`](LICENSE)).

## Contact
Email: [luigidm91@gmail.com](mailto:luigidm91@gmail.com)
