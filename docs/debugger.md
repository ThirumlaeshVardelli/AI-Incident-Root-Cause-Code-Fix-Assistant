# AI Code Debugger architecture

The incident workflow remains in backend/workflow.py. A separate typed graph in backend/debugger.py shares the existing provider, semantic encoder, lexical and stack-frame ranking, AST chunker and disposable runner.

```mermaid
flowchart LR
  Input[Monaco / files / ZIP / GitHub] --> Intake[Bounded source snapshot]
  Intake --> Detect[Languages and frameworks]
  Detect --> Static[Python AST and Ruff]
  Static -->|Local only| Report
  Static -->|Provider authorized| Retrieve[Hybrid context]
  Retrieve --> Model[Diagnosis and proposed edits]
  Model -->|No evidence| Report
  Model --> Cite[Check paths and source lines]
  Cite --> Patch[Apply exact changes to a copy]
  Patch --> Tests[Optional offline Docker tests]
  Tests --> Review
  Review -->|Failure with remaining attempts| Model
  Review --> Report
  Report --> Approval[Review and export]
```

## Using a session

1. Choose **AI Code Debugger**. Paste a snippet, select one or several UTF-8 files, choose a ZIP or import an authorized GitHub HTTPS repository. ZIPs preserve supported source paths and may strip one shared project root for test discovery. Use a ZIP for nested directories. Explorer selection changes the active editor. The pasted-program language guess uses common syntax at submission time. Select a language manually when ambiguous.
2. Describe the expected behavior and include observed output, errors, trace, logs or metrics if available. Remove secrets. Include existing Python tests as test_*.py or *_test.py. Use explicit provider consent for AI diagnosis. Execution is a separate option. Local analysis with both switches off sends no source to an AI service.
3. Click **Debug Code**. The dashboard polls the saved LangGraph events. Python parse failures are confirmed. Ruff diagnostics and possible null access, bad indexing, incompatible addition, missing relative imports and swallowed exceptions require review. An absence of diagnostics does not establish correctness.
4. AI review uses numbered evidence and preserves the complete original program for small inputs. For larger programs only selected chunks and diagnostic excerpts go to the model. File, symbol and source coordinates are checked against the snapshot. A citation establishes location, not the truth of an explanation. Model confidence is uncalibrated.
5. **Fix Individual Issue** restricts new proposals to the selected path and line. **Fix All** requests a fresh set of compatible edits. Each proposal must replace unique original text at its cited location. The system rejects overlapping edits, edits to recognized tests, credential-like output and malformed patched Python. Review original and proposed Monaco panes plus the unified diff. Diffs normalize line endings for display.
6. Python validation compiles sources and runs pytest in two new containers. A reproduced failure must pass after the edit and previously passing tests must still pass. A generated probe or a one-file script smoke check has a distinct label. Neither is an independent behavioral proof. Tests can time out or fail for missing dependencies. A successful compile alone does not verify behavior.
7. A rejected edit or failing test can trigger one retry by default, capped at two via the API. A missing or unavailable validator never causes host execution. Store the displayed session ID to reopen a finished review. **Revalidate Fix** clears approval. Approval enables file, source ZIP, clipboard and diff exports. A report contains original and proposed code and must be treated as sensitive.
8. **LLM vs Tracepoint** tracks a distinct evaluation. See [protocol and results](comparison.md).

## API and storage

| Endpoint | Purpose |
|---|---|
| POST /debug/import | Supply archive as base64 or an authorized GitHub URL and branch |
| POST /debug | Submit files keyed by relative path, optional details, language, focus, consent, execute and retries |
| GET /debug/{id} | Read events, result or failure |
| POST /debug/{id}/Approve, Reject or Revalidate | Record a session action |
| GET /debug/{id}/archive | Download approved supported sources only |
| GET /comparison?run=final1 | Read progress or a complete comparison. Other run names are pilot1 and final2 |

Migration 002 adds a studies table with a typed key and JSON payload for sessions, immutable source versions, decisions and evaluation checkpoints. Both SQLite and PostgreSQL use the same schema. Run Alembic before starting the API. Run a single API worker and one serial benchmark process. Web jobs run in-process. A restart can interrupt an active web job. Completed reports and comparison checkpoints persist.

## Supported scope

Python has AST analysis, Ruff, patch parsing and restricted Docker validation. Java, JavaScript, TypeScript, C, C++ and SQL have editing and provider-assisted source review only. Framework identification is heuristic. A mixed-language snapshot disables execution. Projects needing third-party packages, network services, interactive input or custom build steps may require a separately reviewed runner. The built-in source limits intentionally exclude large repositories and assets. An export reconstructs accepted sources, not a complete original project archive.
