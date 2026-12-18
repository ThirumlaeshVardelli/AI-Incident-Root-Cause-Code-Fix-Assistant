import json
import random
import statistics
from collections import Counter
from pathlib import Path


def ratio(n, d):
    return n / d if d else None


def summarize(rows):
    defective = [r for r in rows if r["bugs"]]
    n = len(defective)
    wins = sum(r["success"] for r in defective)
    bugs = sum(r["bugs"] for r in defective)
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    tokens = sum(r["usage"]["tokens"] for r in rows)
    requests = sum(r["usage"]["requests"] for r in rows)
    assessed = [
        r
        for r in defective
        if r["applicable"]
        and (r["control"] or any("::test_control" in t for t in r["failed"]))
    ]
    control_failures = sum(
        any("::test_control" in t for t in r["failed"]) for r in assessed
    )
    return {
        "control_failure_rate": ratio(control_failures, len(assessed)),
        "control_assessed": len(assessed),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, bugs),
        "f1": ratio(2 * tp, bugs + tp + fp),
        "exact_location": ratio(tp, bugs),
        "file": ratio(sum(r["file_hits"] for r in defective), bugs),
        "function": ratio(sum(r["function_hits"] for r in defective), bugs),
        "applicable": ratio(sum(r["applicable"] for r in defective), n),
        "compiled": ratio(sum(r["compiled"] and r["applicable"] for r in defective), n),
        "hidden": ratio(sum(r["bug_passes"] for r in defective), bugs),
        "verified": ratio(wins, n),
        "controls": ratio(sum(r["control"] and r["applicable"] for r in defective), n),
        "failure": ratio(n - wins, n),
        "false_positive": ratio(
            sum(bool(r["issues"]) for r in rows if not r["bugs"]), len(rows) - n
        ),
        "abstention": sum(r["status"] == "insufficient" for r in rows) / len(rows),
        "provider_failures": sum(r["status"] == "Provider failure" for r in rows),
        "regression_free_repair": ratio(wins, n),
        "observed_control_failures": sum(
            any("::test_control" in t for t in r["failed"])
            for r in defective
            if r["applicable"]
        ),
        "interruption_seconds": sum(r.get("interruption_seconds", 0) for r in rows),
        "mean_seconds": statistics.mean(r["latency"] for r in rows),
        "median_seconds": statistics.median(r["latency"] for r in rows),
        "validation_seconds": statistics.mean(r["validation"] for r in rows),
        "pre_request_wait_seconds": sum(r.get("pre_request_wait", 0) for r in rows),
        "wait_seconds": sum(r["usage"]["wait"] for r in rows),
        "requests": requests,
        "requests_per_repair": ratio(requests, wins),
        "tokens": tokens,
        "input": sum(r["usage"]["input"] for r in rows),
        "output": sum(r["usage"]["output"] for r in rows),
        "tokens_per_repair": ratio(tokens, wins),
        "categories": {
            k: dict(
                Counter(
                    "repaired" if r["success"] else "missed"
                    for r in defective
                    if r["category"] == k
                )
            )
            for k in sorted({r["category"] for r in defective})
        },
    }


def comparison(rows, size, review_dir=Path("evaluation")):
    groups = {a: [r for r in rows if r["arm"] == a] for a in "ABCD"}
    progress = {a: len(rs) for a, rs in groups.items()}
    out = {"size": size, "progress": progress, "complete": False}
    if (
        len(rows) != 4 * size
        or any(
            {r["id"] for r in rs} != set(range(1, size + 1)) for rs in groups.values()
        )
        or len({(r["digest"], r["model"], r["budget"]) for r in rows}) != 1
    ):
        return out
    metrics = {a: summarize(rs) for a, rs in groups.items()}
    run = ("pilot" if size == 1 else "final") + str(rows[0]["budget"])
    source = review_dir / ("review_" + run + ".json")
    totals = {}
    if source.is_file():
        from .review_causes import reviewed

        try:
            totals = reviewed(rows, size == 1, json.loads(source.read_text()))
        except (ValueError, KeyError):
            totals = {}
    for a, rs in groups.items():
        metrics[a]["root_cause"] = (
            ratio(totals[a], sum(r["bugs"] for r in rs)) if a in totals else None
        )
    wins = {
        a: {r["id"]: int(r["success"]) for r in rs if r["bugs"]}
        for a, rs in groups.items()
    }
    pairs = [(v, wins["D"][k]) for k, v in wins["A"].items()]
    paired_ids = {k: [] for k in ("neither", "D only", "A only", "both")}
    for number, value in wins["A"].items():
        paired_ids[list(paired_ids)[2 * value + wins["D"][number]]].append(number)
    source_meta = review_dir / f"assessment_provenance_{run}.json"
    if totals and source_meta.is_file():
        out["assessment"] = json.loads(source_meta.read_text(encoding="utf-8"))
    out["paired_ids"] = paired_ids
    out["differences"] = {}
    for key, baseline in metrics["A"].items():
        if key == "categories":
            continue
        current = metrics["D"][key]
        change = (
            current - baseline if baseline is not None and current is not None else None
        )
        out["differences"][key] = {
            "absolute": change,
            "relative_percent": ratio(100 * change, baseline)
            if change is not None
            else None,
        }
    delta = [b - a for a, b in pairs]
    rng = random.Random(42)
    boot = sorted(
        sum(rng.choices(delta, k=len(delta))) / len(delta) for _ in range(3000)
    )
    out.update(
        complete=True,
        metrics=metrics,
        rows=rows,
        paired=dict(
            Counter(
                ["neither", "D only", "A only", "both"][2 * a + b] for a, b in pairs
            )
        ),
        points=100 * statistics.mean(delta),
        relative=ratio(100 * statistics.mean(delta), metrics["A"]["verified"]),
        interval=[100 * boot[75], 100 * boot[2924]] if size > 1 else None,
    )
    return out
