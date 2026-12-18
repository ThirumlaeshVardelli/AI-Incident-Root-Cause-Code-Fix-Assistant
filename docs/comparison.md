# Comparative evaluation

## Research status

Consult the local database for live counts. Only a complete graded study supports a comparative report. The historical [incident result](results.md) uses a different dataset and cannot serve as a standalone LLM baseline here.


## Measured development pilot

One disjoint Python program required subtracting four from an input. Its code added four. The four live Groq responses each identified the arithmetic error at the correct file and line. All four submissions passed the hidden defect and control assertions. The coding assistant separately read each explanation against the contract after generation. This was a post-run review with knowledge of the outputs. It was not independent human grading.

| Arm | Verified | Input tokens | Output tokens | Total | Investigation s | Pacing s | Grading s |
|---|---:|---:|---:|---:|---:|---:|---:|
| A standalone | 1/1 | 614 | 323 | 937 | 2.25 | 0 | 5.33 |
| B retrieval | 1/1 | 747 | 335 | 1082 | 6.42 | 1.05 | 0.75 |
| C retrieval and static checks | 1/1 | 753 | 337 | 1090 | 10.94 | 9.09 | 0.73 |
| D Tracepoint | 1/1 | 753 | 355 | 1108 | 12.77 | 9.39 | 0.77 |

Each arm made one request. Precision, recall and F1 were 1.0 in this one example, with 1/1 root explanations accepted per arm. Compilation, applicability, control preservation and verified program repair were each 1/1. There was no clean pilot to estimate false positives. Both A and D succeeded. The observed change was zero percentage points and zero percent relative. D used 171 additional reported tokens. The serial order, pacing and first container startup confound latency. This sample cannot support generalization, component attribution or statistical significance. [Recorded submissions](../evaluation/comparison_pilot1.json) and [explanation grades](../evaluation/review_pilot1.json) are separate artifacts.

## Design

The frozen set in evaluation/programs.py has 100 short Python programs, including 10 syntax, 15 runtime, 20 logic, 10 type or null, 10 boundary, 10 exception, 15 multi-file and 10 clean programs. Five multi-file programs have an additional defect. The 90 defective programs contain 95 fault labels. The original-program audit ran 100 disposable containers. Every expected syntax failure, failing defect check and clean control outcome was observed.

Each adapter sees only a fresh copy of the public files and contract. All programs fit the complete-source threshold. B adds up to six ranked excerpts. C also receives Python diagnostics. D routes through LangGraph, checks citations and runs public development tests before independent grading. In the single-attempt setting it cannot revise. The optional two-call setting gives A through C a self-review without tool feedback. D can spend its second attempt only after rejection or failed development tests. Most development tests check the API surface only. Hidden checks are deliberately stronger.

The configured model is openai/gpt-oss-120b, temperature zero and up to 1,400 generated tokens per request. Structured transport retries can add requests. Arms rotate order per program. Each generated submission is committed before grading. The evaluator reapplies edits to a clean copy and adds private assertions only inside the grading snapshot. No grading log is sent back to an adapter. The same runner and patch rules apply to every arm. Invalid edits receive no repair credit. Grading is behavioral. It does not compare strings against a reference fix.

## Denominators and interpretation

* One match per distinct (file, absolute line) label. Duplicate and unmatched issues count as false positives. Missing locations are false negatives. Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is 2TP / (2TP + FP + FN). File and function coverage are separate, with function ranges defined by the fixture layout.
* Exact location recall and explanation correctness are separate. A correct explanation identifies the operation or branch causing the failed behavior, links it to the contract and avoids unsupported execution claims. Review records are shuffled and omit arm names. A missing citation fails. A changed explanation invalidates its review. Unreviewed scores remain unavailable.
* Hidden behavior is counted over the 95 defect assertions. Applicable edits, successful compilation of edits, complete verified repairs and failures use 90 defective programs. A verified repair must be applicable and pass every development, hidden defect and hidden control test. A failure to run controls is distinct from a demonstrated regression. False positives on clean programs use the ten clean programs. Abstentions use all 100.
* Requests, usage and latency include unsuccessful attempts. Provider errors are retained. An unanswered quota rejection pauses the run and resumes the same slot. Time inside request pacing and short retry sleeps is recorded. Time stopped between invocations is separate. The first manual cooldown preceded that instrumentation. No dollar estimate is supplied without verified provider pricing.
* The dashboard reports 100 times the paired mean of D minus A success indicators and the relative change divided by A's success rate. Undefined denominators display N/A. A seeded 3,000-draw paired percentile bootstrap covers defective programs only. The programs share templates, making population-level interpretation unreliable.
* The set is synthetic and compact. Inputs are explicit contracts, often with simple one-line defects. Retrieval adds duplicated evidence for small files. No conclusion about large projects, repeated-run variability, independent human root-cause grading or general production accuracy is justified. Hidden assertions are separated by data flow, not a security boundary against malicious Python running inside the grader.

## Reproduction

Use the installation steps in the [README](../README.md), the same local model assets and the configured Groq environment. Start from the repository root. Use a separate database for a fresh replicate. Keep other live jobs paused while this serial runner is active.

```powershell
.\.venv\Scripts\python.exe -m evaluation.check_programs
.\.venv\Scripts\python.exe -m evaluation.compare --pilot
.\.venv\Scripts\python.exe -m evaluation.compare --pace 12 --wait
```

Use --graders 1, 2 or 3 to bound simultaneous offline graders. Provider requests remain serial. The last command resumes unfinished slots after the saved provider deadline. A new long 429 pauses again. Never clear the deadline or reset checkpoints to increase throughput. The optional second experiment is python -m evaluation.compare --budget 2 --pace 12 --wait. It needs additional quota. Do not change the dataset, model, prompts or retrieval configuration mid-run.

For a separate installation without the supervisor, after completion run python -m evaluation.review_causes final1, fill the correct booleans in the generated local review using the rubric and run the same command with --submit. Run python -m evaluation.export_comparison final1 to write a new completed report. Exports refuse to overwrite a prior report. Dashboard progress comes from local database rows. An archived pilot is available for a fresh installation.

## Continuing an interrupted run

Use python -m evaluation.compare --status for a local count and next slot without calling Groq. The command python -m evaluation.compare --follow --pace 12 waits for stored cooldowns and continues the single-attempt study until complete, interrupted, or two consecutive quota cycles produce no progress. Only one CLI writer can hold the workspace lock. Stopping the process releases the lock. Submitted proposals are saved before grading and graded failures count as completed. The runner appends counts to PROGRESS.md after each grade. No scores or private source appear in those entries. A provider-reported zero remaining request balance causes a conservative wait based on the last observed refill interval. The existing --wait option still stops on a new long HTTP 429.

## Automatic recovery and review

On the configured Windows workstation, Task Scheduler runs Tracepoint-Final1 as the signed-in user through the project virtual environment. The companion Tracepoint-Final1-Supervisor runs evaluation.supervise every five minutes. It checks the workspace lock, pending slots, provider deadline, pilot checkpoint and local Docker image before requesting a restart. No second writer should be launched manually. Recovery is for stopped processes. The supervisor never kills a process that still holds the lock. A sleeping PC, logged-out session, expired credentials, missing model assets or unavailable Docker engine can delay work.

On a new Windows installation with a configured Tracepoint-Final1 task in this workspace, run .\scripts\install_supervisor.ps1 once. Use the standard virtual environment python.exe with arguments -u -m evaluation.compare --follow --pace 12 and the repository root as working directory. To suspend automatic recovery disable the supervisor before stopping the writer. The supervisor never changes benchmark inputs or grading criteria.

The evaluator saves a proposal before running hidden assertions. The supervisor waits for 400 distinct graded slots and verifies their common settings and dataset digest. It uses the existing explanation keys and shuffled review records. The judge sees synthetic public source, contract, target, symbol, location and proposal text. It receives no arm identity, model metadata, outcome, patch or private assertion. Only the post-evaluation review uses this additional provider budget. Review usage and reasons stay in evaluation/assessment_final1.local. Each invocation handles up to eight groups of four and respects provider cooldowns. Missing citations fail under the existing rubric.

Model review is automated and can share biases with the generating model. Any uncertain or malformed assessment goes into evaluation/ambiguous_final1.local. The queue omits arm labels, suggested verdicts and model rationales. A reviewer should inspect the cited source against the contract and set only each null correct field to a JSON boolean. Leave unresolved items null. Save UTF-8 JSON. A later supervisor tick checks the file without repeating finished model decisions. Manual input counts are separate. Reviewer independence is not authenticated. Do not use the separate manual export commands while the supervisor owns this study.

During review, dashboard repair charts describe a completed set of program tests. Root-cause scores remain unavailable until every decision is supplied. After all checks the supervisor creates evaluation/comparison_final1.json, evaluation/comparison_final1.md, assessment provenance and linked grade records. The report compares all arms, gives paired IDs for wins and losses and labels undefined denominators. Existing outputs are protected. If the supervisor logs a conflict, preserve the artifacts and investigate before replacing anything. After both report files exist, the next supervisor tick with Docker available runs the offline release checks once. The local receipt prevents repeated test runs.

The local log is evaluation/supervisor.log. A zero exit with writer active means the supervisor correctly left the existing runner alone. Check PROGRESS.md for checkpoint counts, manual review requests and completion. The local CLI status and dashboard are the authoritative sources for live progress.

## Audit and verification

Run python -m evaluation.audit from the project root for a read-only checkpoint audit. The full-study gate checks all 400 unique arm and program combinations, openai/gpt-oss-120b, temperature zero, the original dataset digest, immutable public inputs, accounting, test preservation and supporting evidence. This validates persisted evidence without replaying API calls or rerunning hidden tests. A model mismatch blocks review. No alternate provider is required.

The comparison table shows differences in the metric's native units. A 0.01 difference between two rates corresponds to one percentage point. The exported Markdown and JSON also give relative percentage changes where the standalone denominator is nonzero. The control failure rate counts applied patches failing at least one control among applied patches whose control results are known. A control failure may predate the edit. The strict regression-free repair endpoint requires the entire suite to pass.

The post-report checks run Ruff, the backend tests, frontend lint and type checking, a production build, Edge smoke tests with the local replay, and checks for ignored sensitive files. They set provider credentials to empty values in child processes. Inspect evaluation/final_checks.log and evaluation/final_checks.local. On failure, inspect the log and rerun python -m scripts.release_checks after correcting the issue. This manual command never generates a study completion receipt or changes a grade.
