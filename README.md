# Tracepoint | AI Incident Root-Cause & Code-Fix Assistant

A single-user workbench for incident investigation and source debugging. It connects evidence to source lines, proposes scoped changes and compares disposable test runs. An operator can record a review decision without writing to GitHub.

An error trace rarely explains what behavior the application promised. This project brings the reported behavior, relevant source, proposed change and test evidence together so an engineer can challenge the diagnosis.

![Overview with stored sample incidents](docs/screenshots/overview.png)

## Two ways to investigate

**AI Code Debugger** accepts pasted code, UTF-8 files, supported sources from a ZIP or an authorized GitHub repository. Start with local checks. Enable external AI review only after removing sensitive information. Python tests require separate execution consent and an offline Docker image. The other six languages support source review only.

**New investigation** keeps the incident workflow for logs, evidence, source search, patch review and validation. Existing incidents and historical measurements remain separate from debugger sessions.

[Debugger workflow, language limits and API](docs/debugger.md) | [Security review](docs/review.md) | [Comparative methodology](docs/comparison.md)

| Local debugger | Review and export |
|---|---|
| ![Syntax finding from an uploaded Python file](docs/screenshots/debugger.png) | ![Recorded pilot replay after a failed development edit](docs/screenshots/debug-repair.png) |

## LLM vs Tracepoint

The held-out study covers 100 Python programs and four configurations. The [local supervisor](docs/comparison.md#automatic-recovery-and-review) resumes interrupted work, starts masked explanation assessment after all 400 graded submissions and withholds the final export while ambiguous cases remain. A separate single-program development pilot passed all four arms. It cannot establish an improvement. The dashboard shows progress until every program has four graded outcomes. Select the development pilot to inspect measured corrections, hidden test outcomes and token counts.

[Open the measured pilot screenshot](docs/screenshots/comparison.png) | [Reproduce the experiment](docs/comparison.md#reproduction)

### Local study operations

Run these commands from the project root. The status check reads checkpoints without provider calls.

```powershell
.\.venv\Scripts\python.exe -m evaluation.compare --status
Get-ScheduledTask -TaskName 'Tracepoint-Final1*' | Select-Object TaskName, State
Get-Content evaluation\supervisor.log -Tail 10
.\.venv\Scripts\python.exe -m evaluation.audit
Get-Content PROGRESS.md -Tail 10
```

The current Windows workstation already has both tasks. The dashboard automatically reads completed measurements from the database. Final local reports and a separate offline verification receipt are generated after grading. The [audit instructions](docs/comparison.md#audit-and-verification) explain the denominators and checks. Keep the user signed in and Docker Desktop available. No Codex session is necessary. Review the [project completion record](docs/completion.md) for validation, publication checks and outstanding work.

## Historical incident results

The completed Groq run covered **30 synthetic incidents**. It located 29 faults by path, function and line, generated 28 applicable patches, and verified **27/30 repairs (90%)** after independent behavioral regression checks. The dashboard counts an abstention, an unapplied edit and a patch that missed the pending-account policy as unsuccessful. These figures include one recovered quota rejection. All 30 cases received a model response.

| Metric | Measured value |
|---|---:|
| Original incident and control tests passed | 28/30 |
| Extra behavioral probes passed | 55/56 |
| Median time, including request pacing | 16.875 s |
| Reported chat tokens | 68,583 |
| BM25 / semantic / hybrid Hit@1 | 20.0% / 80.0% / 66.7% |

The same small codebase variants informed prompt improvements. The results describe these fixtures only. [Failure analysis and protocol](docs/results.md) distinguishes an earlier baseline, the revised suite and the deterministic demo.

## Live mode and evaluation

See [the live investigation guide](docs/live.md) for Groq configuration, provider limits, separate evaluation commands, approval gates and PostgreSQL checks. The [30-case report](evaluation/retrieval.json) measures BM25, MiniLM and hybrid retrieval. See the [live repair evaluation](docs/results.md) and [aggregate Groq results](evaluation/live_summary.json).

The Groq connectivity check is `.\.venv\Scripts\python.exe -m scripts.verify_groq`. It requires an enabled model and API credential. The live report includes mean and median latency and the number of responses reporting token counts. A missing token total stays unknown. The local browser demonstration needs no provider key.

## Quick start on Windows

Use PowerShell at the repository root. Tested with Python 3.12.10, Node 22.16, npm 10.9.2, Git 2.49 and Docker Desktop in Linux container mode. Make sure Docker is running. These commands recreate dependencies on a fresh checkout.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe scripts/embeddings.py  # Required for local semantic retrieval
docker build -t incident-tests:local runner
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Start the API from the root in one terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal at the same root, run the UI.

```powershell
npm.cmd --prefix frontend run dev
```

For a production build on loopback, run `npm.cmd --prefix frontend run build` followed by `npm.cmd --prefix frontend start` instead. Use one Uvicorn worker. Visit [Tracepoint](http://127.0.0.1:3000), [health](http://127.0.0.1:8000/health) and [OpenAPI](http://127.0.0.1:8000/docs).

## Walkthrough

1. Open **New investigation** and select the profile example. Keep Live AI off. Review the expected output and choose **Investigate**.
2. Watch the workflow stages. Expand the evidence for service.py. The sample calls strip on a missing value. The contract expects an empty string.
3. Open **Review patch**. Compare both versions in Monaco, expand the unified diff and record a decision. Approval is local metadata.
4. Open **Validation** and compare baseline and patched tabs. The original test fails with AttributeError and the corrected version passes. Resolved indicates that the test criterion was met. It says nothing about deployment.
5. Open **Repository** to search indexed files and **Analytics** to compare provider counts. Repeat for orders, gateway, billing, parser and storage. Dashboard data starts empty because automated tests use isolated databases.

Demo selects a fixed diagnosis and edit by service. Editing the title does not change the sample defect. There is no charge or provider dependency for this mode.

## Screenshots

These captures use a disposable SQLite database and synthetic incidents. The Analytics benchmark is a separate saved Groq evaluation. Local incident counts and validation runs depend on the database.

| Evidence and diagnosis | Side-by-side patch |
|---|---|
| ![Investigation stages and retrieved lines](docs/screenshots/investigation.png) | ![Monaco code comparison](docs/screenshots/diff.png) |

[Open the complete Analytics screenshot](docs/screenshots/analytics.png).

## Design

```mermaid
flowchart LR
 UI[Next.js and React] -->|REST and SSE| API[FastAPI]
 API --> DB[(SQLite or PostgreSQL)]
 API --> G[LangGraph]
 G --> R[AST, BM25, MiniLM and rank fusion]
 R --> S[Sample or filtered GitHub snapshot]
 R -. optional .-> E[Embedding API]
 G -. optional .-> M[OpenAI-compatible model]
 G --> C[Trusted controller]
 C -->|tar over stdin| D[Disposable Docker pytest]
```

```mermaid
flowchart TD
 Analyze --> Retrieve --> Diagnose
 Diagnose -->|Grounded citation| Patch --> Validate --> Review
 Diagnose -->|Insufficient evidence, once| Expand[Semantic recheck] --> Diagnose
 Diagnose -->|Still unsupported| Stop[Report missing evidence]
 Review -->|Live failure and fewer than three proposals| Patch
 Review --> Report
```

FastAPI accepts Pydantic inputs. SQLAlchemy stores incident metadata, immutable imported snapshot, latest report, review decision and validation history. A process lock serializes investigations. LangGraph nodes publish stages to the database and the browser follows an event stream. The OpenAI-compatible HTTP client requests JSON matching Pydantic schemas. It receives evidence as untrusted text and has no tools. The server checks path membership and requires a single exact old substring before constructing the diff.

The frontend uses TypeScript, Tailwind, Radix Tabs, Lucide, Recharts and locally served Monaco assets. See [interview notes](docs/interview.md).

| Directory | Responsibility |
|---|---|
| backend | API, persistence, schemas, retrieval, graph, execution controller |
| frontend/app | Nine dashboard views and styles |
| sample_repositories, evaluation | Six standalone Python fixtures and labeled cases |
| migrations, runner | Alembic schema and minimal offline test image |
| tests, scripts | Unit tests, Docker integration and end-to-end checks |
| .github/workflows | CI checks on push and pull request |

## Configuration

The default uses SQLite and requires no environment file. If needed, copy .env.example to .env once. Set values privately and restart the backend. Keep credentials outside synced folders where possible. Process environment variables take precedence.

| Variable | Purpose |
|---|---|
| DATABASE_URL | SQLAlchemy URL. Default sqlite:///incidents.db |
| LLM_URL | Trusted HTTPS base URL for an OpenAI-compatible API, including its version path |
| LLM_KEY | Server-side provider credential |
| LLM_MODEL | Available chat model supporting JSON mode |
| EMBED_MODEL | Optional hosted embedding model. Leave blank for local MiniLM. Set EMBED_KEY separately when EMBED_URL differs from LLM_URL |
| GITHUB_TOKEN | Optional read-only fine-grained access to authorized repositories |
| RUN_CPU, RUN_MB, RUN_TIMEOUT | Per-container defaults of 1 CPU, 512 MiB and 30 seconds |
| POSTGRES_PASSWORD | Required when starting the optional Compose database |

For OpenAI or Groq, use the compatible API base URL and a JSON-capable model from your provider account. Set all three LLM variables, restart, verify Settings and check **Live AI** for a new incident. This can incur charges. The query and selected snippets leave the machine. Embeddings send the filtered corpus. Never send private code or logs without permission.

For GitHub, enter an exact HTTPS github.com owner/repository URL and branch, then **Save**. Open **Repository** and click **Import and index**. Review files before running. Live mode is required for diagnosis outside bundled fixtures. Declining external execution allows patch generation without tests. The API requires explicit authorize_external=true for external execution. Test containers always run offline. A new incident is required to refresh the snapshot.

For PostgreSQL set POSTGRES_PASSWORD in .env and DATABASE_URL to a postgresql+psycopg URL for database incidents on 127.0.0.1 port 5432 with user postgres and the URL-encoded password. Run `docker compose --profile postgres up -d db` and apply Alembic before starting the API. The runner can also be built with `docker compose --profile build build runner`. The trusted API stays on the host. PostgreSQL is optional.

## API map

| Method | Route |
|---|---|
| GET | /health, /settings, /samples, /metrics, /evaluation, /benchmark, /benchmark/live |
| POST | /incidents |
| GET | /incidents?offset=0&limit=50, /incidents/{id} |
| POST | /incidents/{id}/index, /incidents/{id}/investigate?execute=false |
| GET | /incidents/{id}/search?q=name, /incidents/{id}/events |
| GET | /incidents/{id}/cause, /incidents/{id}/patch, /incidents/{id}/history |
| POST | /incidents/{id}/validate, /incidents/{id}/decision?decision=Approved |

Investigation includes diagnosis and patch generation. Execution defaults to true. A 202 response means work was accepted. Follow events or fetch the latest incident. The browser reads UTF-8 .log and .txt files up to 32 KB into a bounded JSON field. Use --no-access-log to keep search terms out of HTTP logs.

## Verification

Run from the project root with Docker Desktop active. The browser suite uses Edge, a temporary SQLite database and separate loopback ports. Add `--screenshots` to scripts/e2e.py to refresh documentation with synthetic records. The optional `--live` mode sends a bundled example to the configured model.

See [security review](docs/review.md) for threat boundaries and package checks. npm ci generates local Monaco assets through esbuild. Keep npm lifecycle scripts enabled. The local model download is required for the semantic tests and live mode with MiniLM. To use Groq, set LLM_URL to https://api.groq.com/openai/v1, LLM_MODEL to a JSON-capable model in your account and LLM_KEY privately. Do not copy a template over a populated .env.


```powershell
.\.venv\Scripts\ruff.exe check backend tests migrations runner scripts
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run typecheck
.\.venv\Scripts\python.exe scripts\e2e.py
```

The browser harness checks an isolated SQLite database and unique run identity before creating incidents. Run pytest at the root so pytest.ini selects the harness. Each sample intentionally contains a failing baseline.

## Measured local results

Six labeled queries each target one function in a separate tiny repository. Keyword retrieval returned ranks [1, 1, 1, 1, 1, 1]. Precision@1, recall@1 and mean reciprocal rank each measured 1.00. Each query contains the symbol. This is a lookup sanity check with no held-out evaluation.

All six deterministic proposals reproduced a failing baseline and passed their patched tests in Docker (6/6, 100%). Each sample has one contract test. The 30-case independent retrieval results are separate. The live evaluation uses 30 different synthetic incident variants and is reported separately. Validation rate counts verified attempts divided by all stored attempts including repeats. Investigation success counts currently resolved incidents divided by those in resolved, failed or fix-generated status. Durations reflect the latest investigation, excluding later standalone validation. The chart groups UTC dates with activity.

## Trust boundary and limitations

Keep this application local and single-user. There is no login or per-repository authorization. The database holds source, logs and diffs in plaintext. Redaction and filename filters are best effort. Do not put real secrets in the workspace or incident fields. Git clones use HTTPS GitHub only, redirects disabled, no checkout and five commits. The 30 MB clone limit is checked after download. Index limits are 150 files, 64 KB per file, 500,000 characters and 800 chunks. Keyword search works offline. Local vectors are cached in memory. Hosted vectors are computed per request. The explorer lists the latest 200 records.

The controller passes a file archive to a non-root disposable container with no host mounts, no network, dropped capabilities, no new privileges, a read-only root, two 32 MiB tmpfs mounts and a 64-process limit. The controller bounds retained output. Pytest output and repository tests are untrusted and can be misleading. Only Python with the standard library and pytest is supported for validation. The test image does not install repository dependencies. Code review remains essential. Docker shares a kernel and is insufficient as the sole boundary for hostile multi-tenant execution.

Before public deployment add authentication, tenant-scoped authorization, encrypted storage, retention controls, request limits, audited egress and durable jobs. Move cloning, parsing and execution to disposable isolated workers with disk quotas and stronger VM boundaries. Future work includes independent trusted tests, persistent embedding caches, larger blind benchmarks, dependency-specific images and deployment verification.

