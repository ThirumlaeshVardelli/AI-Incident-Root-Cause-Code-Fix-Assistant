# Live investigations and independent checks

## Provider setup

Run from the repository root. Install requirements.lock with the Python 3.12 virtual environment, build the runner image using the README and run the following once to fetch and verify the CPU embedding model.

```powershell
.\.venv\Scripts\python.exe scripts/embeddings.py
```

The quantized MiniLM ONNX weights occupy about 23 MB. The script checks both SHA-256 digests. A changed upstream file fails verification. The CPU runtime uses two threads, maximum 256 tokenizer tokens and a bounded in-process cache. A missing model fails live retrieval. Demo mode stays offline. For hosted embeddings configure EMBED_MODEL, EMBED_URL and EMBED_KEY. With the embedding URL and key omitted, the chat endpoint and credential are reused. Leave all three blank for local MiniLM.

Keep secrets in your process environment or a private root .env excluded by Git. On a OneDrive path consider using process variables to avoid syncing secrets. Set LLM_URL to https://api.groq.com/openai/v1, LLM_MODEL to an available JSON-capable model in your account and LLM_KEY to your provider credential. Never include a key in the URL. Restart FastAPI. Settings checks presence only. Select Live AI before saving a new incident. Provider calls can incur charges. Only submit logs, source and test output you may send to that provider.

Chat requests use JSON mode, strict Pydantic validation, an eight-second connection timeout and a 40-second read timeout. A maximum of three HTTP attempts handles transient errors and malformed output. A model diagnosis must cite a retrieved symbol, file and line. Insufficient support stops generation. Patches use one unique replacement in one Python source file. The graph permits three proposals total with Docker feedback. Each attempt starts from the original snapshot. Provider failures never trigger a demo answer. The UI exposes status, stages, attempt numbers, evidence, proposed changes and reported token usage. Missing usage cannot be interpreted as zero cost.

## Groq verification

Run the following from the repository root after filling the three chat variables. This command only accepts the Groq HTTPS v1 endpoint. It checks the model list and sends one synthetic arithmetic question through the same JSON client as the graph. It prints usage without displaying the key or response body. It can incur provider charges.

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_groq
```

Use the single-case benchmark below to verify source retrieval, inference and Docker execution together. Inspect the actual status and repair outcome in evaluation/live.local before starting a larger run. Missing configuration stops before any chat request. A successful probe alone establishes neither diagnosis quality nor a verified fix.

The graph checks the primary path, symbol and absolute line against the visible excerpt. Class methods use qualified names, including asynchronous methods. Unsupported diagnoses are withheld and missing evidence is shown. A passing baseline, test collection failure or container startup error stops further repair proposals. These outcomes cannot count as verified repairs.

## Benchmark

```powershell
.\.venv\Scripts\python.exe -m evaluation.benchmark
.\.venv\Scripts\python.exe -m evaluation.benchmark --live --count 1
.\.venv\Scripts\python.exe -m evaluation.benchmark --live --count 30
```

The last two commands send synthetic data to the configured model. They use a temporary database and write local per-case results to evaluation/live.local. Check the single-case outcome before running a paid batch. The offline retrieval report is evaluation/retrieval.json. Run retrieval separately to regenerate that file.

The evaluator constructs 30 variants across ten Python modules, a dispatch layer, cache and documentation. Each variant contains one defect, 29 other business functions and two hidden contract checks. Reports describe user-visible failures and examples. Ten include a stack frame. The graph receives plain incident fields and the source snapshot. The evaluator keeps the answer labels and reference changes separate. Test failures become available for refinement only after a proposal runs. These small synthetic programs share structure. They are not evidence for performance on production code.

| Retrieval method | Hit@1 | Hit@3 | Hit@5 | MRR |
|---|---:|---:|---:|---:|
| BM25 | 0.200 | 0.500 | 0.500 | 0.368 |
| MiniLM cosine | 0.800 | 1.000 | 1.000 | 0.894 |
| Hybrid | 0.667 | 0.800 | 0.933 | 0.766 |

Each hit requires both the correct path and symbol. MRR uses the first relevant chunk, assigning zero for a miss. Hybrid uses reciprocal rank fusion with offset 10 and reranks exact symbol, path and stack frame matches. Semantic retrieval performed best on this sample. Common numbers and boilerplate can distort keyword matches. Additional held-out data is needed before selecting new weights.

Live evaluation records exact primary cause localization (path, function, line), patch applicability, regression-free test success, elapsed seconds and reported chat tokens per case. Localization is a proxy for diagnosis accuracy. Review explanations separately. A corrected reference implementation passing tests does not establish AI repair success. See [Groq results and scope](results.md).

### Additional verification commands

Run these from the root with the Python 3.12 virtual environment. The first command exports only aggregate metrics and per-case flags after all 30 cases are present. Rechecking a selected subset writes separate files. Both the subset and the live browser check use the configured provider and can incur charges.

```powershell
.\.venv\Scripts\python.exe -m evaluation.publish_summary
.\.venv\Scripts\python.exe -m evaluation.benchmark --live --cases 3 7 21 24
.\.venv\Scripts\python.exe scripts/e2e.py --live
```

The initial retrieval uses up to five hybrid-ranked snippets. If the diagnosis lacks support, the graph checks once more with up to three additional Python snippets selected by cosine similarity. Both passes require a supported primary path, symbol and line. Failed diagnoses do not reach the patch stage. Evidence rechecks are counted separately from attempts to fix a failing patch. Source text is sent with absolute line numbers. Duplicate query fields are removed before retrieval.

The isolated browser check uses the profile sample in live mode and verifies provider usage plus a Docker-tested result. It requires Edge and a production frontend build. A normal test run without the live flag uses demo mode.

## Integration verification

Run `python scripts/postgres_check.py` using the virtual environment with port 5432 available. It creates a randomly named Compose project, runs Alembic upgrade and schema check, inserts an incident through FastAPI, restarts PostgreSQL, reads the same incident in another process and removes that temporary project and volume. The regular app retains SQLite by default.

The public GitHub check imported nine eligible files at d469f2f from kennethreitz/samplemod on master. No external code was executed. Private access needs a scoped read-only GITHUB_TOKEN. External writes remain disabled. GET /incidents/{id}/approval-scope returns the review digest. POST /incidents/{id}/approvals requires action, target, digest and confirm=true. Approval order is branch, commit, pull_request. Recorded approvals require a resolved reviewed patch and do not execute an operation. This single-user ledger does not authenticate reviewers.

The runner uses Docker's shared kernel. Only use reviewed repositories. Keep this app on loopback and protect its database, logs and credentials. The mock transport test checks the integration path without provider credentials. Its synthetic token counts and responses are excluded from metrics.
For interrupted evaluations use python -m evaluation.benchmark --live --resume after provider cooldown. For a completed suite with an unanswered HTTP 429, preserve the original local report and checkpoint before running a targeted recheck such as python -m evaluation.benchmark --live --cases 19. Run python -m evaluation.publish_summary --recover-quota to validate the merged results in Docker and publish the sanitized aggregate locally. Recovery updates the report separately. Do not resume a completed run from a pre-recovery checkpoint.
