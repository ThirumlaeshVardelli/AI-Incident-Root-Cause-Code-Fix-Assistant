# Tracepoint live evaluation

## Complete revised run

Groq served the configured openai/gpt-oss-120b model. Each of the 30 incident IDs has a returned structured response. The pipeline saw incident descriptions and source snippets. Reference edits and independent probe inputs stayed outside the graph. See the [sanitized dashboard summary](../evaluation/live_summary.json), [initial run](../evaluation/first_summary.json) and [retrieval ranks](../evaluation/retrieval.json).

| Outcome | Initial run | Revised run |
|---|---:|---:|
| Exact primary path, symbol and absolute line | 14/30 | 29/30 |
| Applicable patch | 14/30 | 28/30 |
| Reproduced failure and passed incident and control tests | 14/30 | 28/30 |
| Passed additional behavioral probes | 14/30 | 27/30 |
| Mean elapsed seconds | 11.38 | 37.17 |
| Median elapsed seconds | 10.47 | 16.875 |
| HTTP requests, including retries | 68 | 84 |
| Responses reporting usage | 44 | 62 |
| Reported chat tokens | 45,589 | 68,583 |

The revised run paused at case ID 19 after Groq returned HTTP 429. The first 20 attempts included 18 passing patches, one abstention and one unanswered request. After quota replenished, the final ten IDs ran with at least 13 seconds between chat calls. Nine passed and one edit could not be applied. The only replay was ID 19, which had received no model response and no patch. Its first actual answer passed. Results include the unsuccessful request count and time and exclude the overnight pause. Without quota recovery the original contracts passed for 27/30. Timing includes local retrieval, throttling and Docker, so these numbers should not be used as a model speed comparison.

Three cases used the extra semantic evidence pass. No generated patch needed a second test attempt in this batch. Repair retries are exercised with mocked chat and real Docker in tests/test_combined.py. The separate live Edge profile walkthrough used 2,031 reported tokens and took 8.47 seconds of investigation time. It is excluded from both runs.

## Failure analysis

IDs below are zero-based, matching the JSON summary.

| ID | Outcome | Diagnosis and next action |
|---|---|---|
| 5 | Incomplete authorization rule | The model fixed the reported suspended-account case by denying deleted and suspended users. The extra pending-account check failed because unrecognized states still pass. Reject the edit. The fixture requires an explicit active-only rule. Keep pending, deleted, suspended and active examples in review. |
| 9 | Insufficient evidence | The weekend function ranked second in hybrid retrieval. The second diagnosis still declined to identify the defect. The issue is consistent with an unstated weekday numbering convention. Document the zero-based convention and test Friday, Saturday and Sunday. The model supplied no specific missing field, so its exact reason is unknown. |
| 25 | Unapplied change | The model correctly located files.py, basename, line 5. Its proposed replacement did not pass the unique-change guard. The file contains multiple statements beginning with return x. The discarded model payload was not retained, so a collision is plausible but unconfirmed. Require a unique multiline selection including the function declaration. No tests were credited for this edit. |

The first run had 16 unsupported diagnoses. In 14 cases the target was already among the first five retrieval results. The revised workflow makes the evidence requirement explicit and may request an independent second diagnosis with up to three extra snippets before stopping.

## Method and limitations

Each verified proposal passed a failing-then-passing incident test and an existing control in disposable offline containers. The exporter reapplied each accepted unified diff against the exact fixture source, checked additional expectations against the reference implementation, then tested the generated implementation in Docker. Of 56 additional inputs, 55 passed. One failed probe disqualifies the entire case, leaving 27/30 verified repairs. The original run passed 28/28 additional inputs on its 14 generated proposals.

The additional probes were designed after the first run and are separate from generation. They include edge cases such as mixed-case file suffixes, pending accounts and century years. They do not constitute a fully blinded experiment. These synthetic cases share modules, the initial results informed later changes, and some incidents include stack frames. Exact fault localization measures citation correctness. It does not grade every explanatory statement. No general production success rate is implied.

## Reproduction

Use the commands in [the live guide](live.md). A fresh 30-case evaluation requires provider quota and may incur charges. Private per-run records use ignored .local files. A normal export runs the extra Docker checks and refuses incomplete coverage. For an interrupted run use --resume. For a quota-only rejection with no reported answer, rerun only its zero-based ID using --cases, then run the exporter with --recover-quota. The merger refuses to replace an answered case. Preserve a copy of the original local report before recovery.
