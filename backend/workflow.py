import difflib
import json
import logging
import os
import time

from langgraph.graph import END, START, StateGraph

from .db import Incident, Session
from .provider import ProviderFailure, infer
from .retrieval import cases, search, snapshot
from .schemas import Cause, Edit
from .validation import validate

DIAGNOSIS_PROMPT = (
    "Explain how a specific statement causes the reported failure. Set sufficient=true only when the "
    "source and incident support a diagnosis. Copy the primary path verbatim to affected[0] and the exact "
    "symbol to functions[0], without parentheses or file prefix. Use the integer line key for the faulty "
    "statement, not its declaration. Missing refers only to additional evidence needed. Confidence is 0 to 1."
)


def supported(diagnosis, evidence):
    return diagnosis.get("sufficient") and any(
        d["path"] in diagnosis["affected"][:1]
        and d["symbol"] in diagnosis["functions"][:1]
        and d["start"] <= diagnosis["line"] <= d["end"]
        for d in evidence
    )


def investigate(key: int, execute: bool, validation_files=None):
    start = time.monotonic()
    with Session() as db:
        row = db.get(Incident, key)
        data = row.data
        live = data["live"]
        case = (
            None
            if live
            else next((c for c in cases if c["service"] == data["service"]), None)
        )

        usage = {"requests": 0, "tokens": 0, "reported": 0}

        def save(stage, status):
            row.status = status
            row.stages = [*row.stages, stage]
            row.seconds = round(time.monotonic() - start, 2)
            db.commit()
            logging.getLogger(__name__).info(json.dumps({"id": key, "stage": stage}))

        def analyze(s):
            save("Analyze", "Investigating")
            return {
                "usage": usage,
                "mode": "Live AI / " + os.environ["LLM_MODEL"]
                if live
                else "Deterministic demo",
                "summary": data["title"],
                "query": " ".join(
                    dict.fromkeys(
                        data[k].strip()
                        for k in (
                            "title",
                            "description",
                            "error",
                            "trace",
                            "observed",
                            "expected",
                            "logs",
                        )
                        if data[k].strip()
                    )
                )[:8000],
                "service": data["service"],
                "language": data["language"],
            }

        def retrieve(s):
            if not row.repo:
                row.repo = snapshot(data)
            s["evidence"] = search(row.repo["files"], s["query"], live)[:5]
            row.result = dict(s)
            save("Retrieve", "Investigating")
            if live and not any(
                d["path"].endswith(".py") and d["score"] > 0 for d in s["evidence"]
            ):
                raise ProviderFailure("Insufficient source evidence")
            return s

        def cause(s):
            if live:
                diagnosis = infer(Cause, DIAGNOSIS_PROMPT, s)
                if not supported(diagnosis, s["evidence"]):
                    save("Recheck evidence", "Investigating")
                    ranked = search(
                        row.repo["files"], s["query"], True, mode="semantic"
                    )
                    expanded = list(s["evidence"])
                    seen = {(d["path"], d["start"]) for d in expanded}
                    for d in ranked:
                        if (d["path"], d["start"]) not in seen and d["path"].endswith(
                            ".py"
                        ):
                            expanded.append(d)
                        if len(expanded) >= 8:
                            break
                    s["evidence"] = expanded
                    row.result = dict(s)
                    db.commit()
                    diagnosis = infer(
                        Cause,
                        DIAGNOSIS_PROMPT
                        + " Reassess independently. Trace the failing input through each relevant statement. Missing implementation checks are distinct from missing diagnostic evidence. If the code cannot explain the failure, return sufficient=false.",
                        s,
                    )
                if not supported(diagnosis, s["evidence"]):
                    row.result = dict(row.result, missing=diagnosis.get("missing", []))
                    db.commit()
                    raise ProviderFailure(
                        "Insufficient source evidence"
                        if not diagnosis.get("sufficient")
                        else "Unsupported source citation"
                    )
                s["cause"] = diagnosis
            elif case and not data["url"]:
                s["cause"] = {
                    "explanation": case["cause"],
                    "affected": ["service.py"],
                    "functions": [case["name"]],
                    "alternatives": ["Caller input differs from sample contract"],
                    "missing": ["Production trace"],
                    "confidence": None,
                }
            else:
                raise ValueError("Live provider required")
            row.result = dict(s)
            save("Diagnose", "Root cause identified")
            return s

        def patch(s):
            s["attempt"] = s.get("attempt", 0) + 1
            if live:
                save(f"Generate {s['attempt']}/3", "Investigating")
            edit = (
                infer(
                    Edit,
                    "Return one minimal replacement inside the diagnosed symbol. Copy old exactly from source without line numbers, preserving spaces. Use enough text to be unique. Keep the implementation general and preserve existing behavior outside the reported bug.",
                    s,
                )
                if live
                else {
                    "path": "service.py",
                    "old": case["old"],
                    "new": case["fix"],
                    "reason": case["cause"],
                    "expected": case["expected"],
                    "risks": "Coverage limited to the sample contract",
                }
            )
            p = edit["path"]
            if (
                not p.endswith(".py")
                or "test" in p.lower()
                or (live and p not in s["cause"]["affected"][:1])
                or p not in [d["path"] for d in s["evidence"]]
            ):
                raise ProviderFailure(
                    "Proposed file is outside the supported source evidence"
                )
            original = row.repo["files"][p]
            if original.count(edit["old"]) != 1 or edit["old"] == edit["new"]:
                raise ProviderFailure(
                    "Proposed replacement did not match one unique source span"
                )
            if live and not any(
                d["path"] == p and edit["old"] in d["text"] for d in s["evidence"]
            ):
                raise ProviderFailure("Proposed edit was outside the retrieved lines")
            updated = original.replace(edit["old"], edit["new"])
            diff = "".join(
                difflib.unified_diff(
                    original.splitlines(True),
                    updated.splitlines(True),
                    "a/" + p,
                    "b/" + p,
                )
            )
            s["patch"] = dict(edit, original=original, updated=updated, diff=diff)
            row.result = dict(s)
            save("Patch", "Fix generated")
            return s

        def test(s):
            if execute:
                save("Validate", "Validation in progress")
                result = validate(
                    {**row.repo["files"], **(validation_files or {})}, s["patch"]
                )
                row.history = [
                    *row.history,
                    dict(
                        result, patch=s["patch"], mode=s["mode"], attempt=s["attempt"]
                    ),
                ]
                db.commit()
                s["validation"] = result
            return s

        def review(s):
            passed = s.get("validation", {}).get("verified")
            s["next"] = (
                "Review coverage and side effects before merging"
                if passed
                else "Inspect failures and revise patch"
                if execute
                else "Run baseline and patched tests"
            )
            if s.get("validation", {}).get("blocked"):
                s["next"] = s["validation"]["blocked"]
            save("Review", row.status)
            return s

        def report(s):
            row.result = dict(s)
            save(
                "Report",
                ("Resolved" if s["validation"]["verified"] else "Failed")
                if execute
                else "Fix generated",
            )
            return s

        try:
            graph = StateGraph(dict)
            for name, fn in zip(
                ["analyze", "retrieve", "cause", "patch", "test", "review", "report"],
                [analyze, retrieve, cause, patch, test, review, report],
            ):
                graph.add_node(name, fn)
            graph.add_edge(START, "analyze")
            graph.add_edge("analyze", "retrieve")
            graph.add_edge("retrieve", "cause")
            graph.add_edge("cause", "patch")
            graph.add_edge("patch", "test")
            graph.add_edge("test", "review")

            def route(s):
                return (
                    "patch"
                    if live
                    and execute
                    and not s["validation"]["verified"]
                    and not s["validation"].get("blocked")
                    and row.stages.count("Patch") < 3
                    else "report"
                )

            graph.add_conditional_edges("review", route)
            graph.add_edge("report", END)
            graph.compile().invoke({})
        except Exception as exc:  # noqa: BLE001 - isolate provider failures
            db.rollback()
            reason = (
                str(exc) if isinstance(exc, ProviderFailure) else type(exc).__name__
            )
            row.result = dict(
                row.result,
                error=reason,
                usage=usage,
                next="Check evidence, model configuration and test output",
            )
            save(
                "Stopped at "
                + (row.stages[-1] if row.stages else "start")
                + " ("
                + type(exc).__name__
                + ")",
                "Failed",
            )
