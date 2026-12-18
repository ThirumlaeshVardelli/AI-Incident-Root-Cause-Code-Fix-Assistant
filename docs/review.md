# Security and quality review

Tracepoint is a loopback-only workstation tool. Keep FastAPI and Next.js bound to 127.0.0.1. Anyone with access to the API can read stored snapshots, submit incidents and incur provider charges. Origin checks, local review decisions and explicit execution prompts do not authenticate callers.

## Changes and checks

- Git imports accept GitHub HTTPS repository paths. Bare clones disable redirects, checkout and credential prompts. Branch inputs reject parent components, hidden components and invalid ref suffixes. The clone size check runs after download, so disk quotas are still needed for hostile inputs.
- The embedding client refuses to reuse the chat key at another endpoint. Independent providers need an explicit EMBED_KEY. Chat and embedding URLs reject non-HTTPS, URL credentials, queries and fragments. Configure trusted URLs only. Filters now cover Groq key prefixes in addition to common token patterns. Review all data before sending it off-device.
- Branch reapproval clears downstream decisions. Revalidation clears action grants. The application records local metadata and has no remote branch, commit or pull request writer.
- Docker runs use stdin archives in disposable, unprivileged, offline containers. The runner receives no host filesystem mount, socket or model credential. Test output is bounded. Repository fixtures and generated Python are untrusted, and tests can lie. Use disposable VM workers and independently controlled tests before accepting hostile submissions.
- The old Monaco distribution embedded DOMPurify 3.4.17. The editor build now resolves the sanitizer to 3.5.1 and checks the actual bundle input list. The clean build and npm audit were checked separately. Recheck the override and the editor bundle when upgrading Monaco.
- The top-level langchain package was unused and removed from the project requirements. LangGraph and the LangChain OpenAI embedding integration remain. Direct imports of NumPy, Pydantic and Starlette are explicit. Separate test and dependency audit environments keep audit tooling out of the runtime.
- A complete dashboard export requires 30 unique case IDs, model usage, baseline failures, passing controls and independent probe results. Partial runs stay local. Only a previous quota rejection with no returned usage or attempted patch may be replaced through the recovery path. Earlier request counts and elapsed time remain in the totals.

## Remaining risks

SQLite and PostgreSQL hold source and incident data in plaintext. The dashboard displays untrusted text through React and read-only Monaco. Do not put credentials in incident fields, repository files or screenshots. Redaction is best effort. Keep secrets out of OneDrive sync and source control. Restrict private repository tokens to the minimum read scope.

There is no multi-user isolation, durable queue, or deployment verification. Use one API worker because the job lock is in-process. ESLint 9 reports an end-of-support warning. Dependency scans cover known package advisories at check time and cannot establish that an application is secure.


## Debugger and evaluation boundary

The debugger accepts JSON up to 1.6 MB with a declared length. Archives are read in memory. Only UTF-8 source files enter snapshots. The ZIP handler rejects absolute paths, parent segments, unsupported compression, encrypted entries, symbolic links and non-regular members. It caps member count at 300, declared uncompressed bytes at two million, expansion at 150 times compressed size and accepted source at 100 files, 64 KB each and 400 KB total. Oversized, path-colliding and credential-like files are refused. Hidden metadata and non-source assets can be omitted from exports.

Python AST parsing and isolated Ruff diagnostics inspect text on the host. User applications, generated tests, hidden assertions and imported tests execute only through the restricted runner. A user-controlled pytest suite can tamper with its own environment or output. Treat validation as evidence for reviewed code. Do not use this as a hardened public execution service. The Docker image runs with no networking, no host mounts or Docker socket, a read-only root filesystem, bounded temporary storage, a non-root identity, no Linux capabilities and CPU, memory, PID and time limits.

Consent is scoped to the submitted request. Project contents, incident text and diagnostic output are untrusted data. The provider cannot issue shell commands or approve repository changes. The debugger can propose replacements only in existing eligible files and rejects overlapping edits and recognized test targets. Test identification uses naming conventions. Review changes to configuration, fixtures and security-sensitive logic manually. Browser approval gates the convenience exports. Proposed content is already visible during review. Reading a session requires its ID, which is not authentication. Protect the local DB and any exported reports.

Run one benchmark writer. Checkpoints use a unique study, program and arm key. The evaluator adds the private tests after submission to a fresh copy and does not return those results for refinement. The synthetic contracts, short checks and common templates limit generalization. Benchmark fixtures are accessible to a developer with filesystem access. This experiment is not a confidential third-party contest.
