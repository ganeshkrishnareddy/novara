<div align="center">
  <img src="site/assets/img/novara-logo.svg" alt="NOVARA" width="240" />
  <h1>NOVARA</h1>
  <p><strong>Self-hosted business operating system — one shared customer record, one event spine, and governed local operations.</strong></p>
  <p>
    <a href="https://ganeshkrishnareddy.github.io/novara/">Project Site</a> ·
    <a href="https://github.com/ganeshkrishnareddy/novara/releases/tag/v0.1.0-desktop-ci-preview">Desktop CI Preview</a> ·
    <a href="https://github.com/ganeshkrishnareddy/novara/actions/workflows/desktop-build.yml">Build Workflow</a>
  </p>
</div>

---

## Overview

**NOVARA** is a self-hostable business operating system built as one connected application. Instead of stitching together separate tools for CRM, sales, marketing, support, projects, and documents, NOVARA runs them as capability modules on a single shared customer identity, workspace/RBAC model, and append-only event spine.

- **Who it is for:** Teams and builders who want full control over their operational data, self-hosted deployment, and a unified customer timeline without SaaS lock-in.
- **Why it is different:** One `Contact` identity, server-side workspace isolation, an append-only event log, and human-in-the-loop approval gates for outreach and local agent runs.
- **How to try it:** Run `.\scripts\start-local.ps1` (Windows) or `sh scripts/start-local.sh` (macOS/Linux) with Python 3.11+ and a modern browser. No hosted account, Docker, Redis, or external API keys are required.
- **What is verified:** Local backend test suites, local browser walkthroughs, end-to-end connected intake workflows, and a local Windows x64 desktop preview. See [Verification & Release Status](#verification--release-status) for exact boundaries.

---

## Editions: Web vs. Desktop

NOVARA is structured around two deployment models sharing the same core application:

| | Web Edition (Self-Hosted) | Desktop Edition (Local App) |
| --- | --- | --- |
| **Runtime** | Customer-managed FastAPI server + browser SPA (`apps/web/`) | Electron shell (`desktop/`) bundling the Python backend + web client |
| **Database** | SQLite by default; PostgreSQL optional via `NOVARA_DATABASE_URL` *(live PostgreSQL unverified)* | Local SQLite database managed on the user's machine |
| **Storage & Backups** | Customer-controlled server storage, backups, and TLS/reverse-proxy | Local filesystem storage lifecycle managed by the desktop app |
| **Distribution** | Local Python scripts (`scripts/start-local.*`) or preparatory Docker config *(unverified)* | Native CI matrix (Windows x64, Linux x64, macOS x64/arm64); Windows x64 tested locally, **installers unsigned** |

---

## Architecture

```text
                 Workspace + Server-Side RBAC (7 roles)
                                  │
     Contact · Company · Lead · Task · Document · Experiment
                                  │
                                  ▼
                     Append-Only Event Spine
                                  │
       Notifications · Audit Log · Customer Timeline · Local Jobs
                                  │
                                  ▼
          Draft ──► Human Approval ──► Local Trace / Audit Event
                   (external providers boundary-stubbed)
```

Every authenticated endpoint resolves identity on the server, verifies workspace membership, and scopes queries by `workspace_id`. Capability modules own their tables and event types without modifying shared core files. See [MODULE_CONTRACT.md](docs/architecture/MODULE_CONTRACT.md) and [CONTRACTS.md](docs/architecture/CONTRACTS.md).

---

## Core Capability Modules

All capability modules live under `apps/api/novara_core/modules/` and expose REST endpoints via FastAPI (`/docs` for OpenAPI):

- **Foundation & Governance:** First-run bootstrap, registration, revocable sessions, refresh rotation, password reset, workspace invitations, 7 workspace roles, and cross-workspace denial.
- **CRM & Lead Intelligence:** Unified `Contact` and `Company` records, notes, lead lifecycle, tasks, and a unified customer timeline.
- **Sales, Marketing & Support:** Pipeline tracking, audience/campaign management with consent/suppression/DNC checks, support tickets, and saved replies.
- **Projects, Documents & Search:** Project intake, work-item grouping, document metadata & data-room records, and local search.
- **Analytics, Automation & Agent Center:** Experimentation/analytics streams, local workflow triggers, and a governed AI agent center with approval-gated runs.
- **Integrations:** Capability catalog and non-sensitive settings UI; external providers are deliberately boundary-stubbed and blocked until real credentials/adapters are configured.

---

## Quick Start (Local Web Edition)

Requires **Python 3.11+** (3.12 recommended) and a modern browser.

```powershell
# Windows PowerShell
.\scripts\start-local.ps1
```

```sh
# macOS / Linux
sh scripts/start-local.sh
```

1. Open <http://localhost:8000> and complete first-run setup.
2. Interactive API docs are available at <http://localhost:8000/docs>.
3. Data is stored locally in `novara_dev.sqlite3` at the repository root.

To run the backend test suite:

```sh
python -m pip install -e "./apps/api[dev]"
python -m pytest apps/api/tests -q
```

See [INSTALL.md](docs/INSTALL.md) for manual setup, optional PostgreSQL configuration, and troubleshooting.

---

## Verification & Release Status

**Stage:** Active development — **not a production release candidate**.

- **Verified locally:**
  - Backend pytest suites, Alembic SQLite migration round-trips, and security/negative regression checks.
  - Local browser walkthroughs covering core CRM, operations, AI Agent Center, and Integrations screens.
  - Connected end-to-end intake workflow (website form → contact → lead → task → notification → outreach draft → human approval → audit trail).
  - Windows x64 Electron desktop installer built and install-tested locally.
- **Unverified / Known Boundaries:**
  - **PostgreSQL & Docker:** Configuration and Alembic compilation exist, but live PostgreSQL servers and container builds have not been verified.
  - **Desktop Installers:** Windows and macOS/Linux installers are **unsigned**; Linux and macOS CI builds have not yet been verified on runners.
  - **External Integrations:** Email, SMS, WhatsApp, push, payment, OAuth/SSO, and hosted AI providers are boundary-stubbed; no external messages are sent.
  - **Security:** Smoke-level negative checks passed, but login rate limiting, email ownership verification, formal penetration testing, and live PostgreSQL RLS remain open.

See [PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [TEST_RESULTS.md](docs/TEST_RESULTS.md), and [KNOWN_LIMITATIONS.md](docs/QA/KNOWN_LIMITATIONS.md) for full details.

---

## Security & Privacy

Report vulnerabilities privately via [SECURITY_REPORT.md](docs/SECURITY_REPORT.md). Implemented controls include server-side identity resolution, workspace isolation, salted bcrypt password hashing (with SHA-256 pre-hash), revocable sessions, refresh token rotation, and an append-only audit log. Do not expose this build to untrusted networks until open security gaps (rate limiting, TLS/reverse proxy, and live DB hardening) are addressed.

---

## Repository Layout

| Path | Contents |
| --- | --- |
| `apps/api/` | FastAPI application, capability modules, SQLAlchemy models, Alembic migrations, and pytest suite |
| `apps/web/` | Vanilla JavaScript light-theme web client |
| `desktop/` | Electron shell, native build payloads, and desktop documentation |
| `site/` | Public marketing portal for GitHub Pages |
| `scripts/` | Local start, QA, and maintenance scripts |
| `docs/` | Architecture, status, QA evidence, licensing, and release documentation |

---

## Documentation & Links

- [Project Site](https://ganeshkrishnareddy.github.io/novara/) — product overview, workflows, and FAQ
- [Install Guide](docs/INSTALL.md) — local setup, optional PostgreSQL, and Docker notes
- [Project Status](docs/PROJECT_STATUS.md) — phase-by-phase implementation state
- [Test Results](docs/TEST_RESULTS.md) — recorded test commands and outcomes
- [Known Limitations](docs/QA/KNOWN_LIMITATIONS.md) — QA scope and open boundaries
- [Deployment Runbook](docs/DEPLOYMENT_RUNBOOK.md) — self-hosting and operational notes
- [Licence & Attribution](THIRD_PARTY_NOTICES.md) — third-party notices and licence compliance (`docs/research/LICENSE_COMPLIANCE.md`); repository licence is pending owner decision.
