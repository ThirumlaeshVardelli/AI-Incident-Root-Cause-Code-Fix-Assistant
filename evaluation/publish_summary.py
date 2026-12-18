"""Create a local shareable aggregate. Never include chat text, tests or credentials."""

import json
from pathlib import Path

from .report import summarize


def aggregate(runs):
    if not runs or len({row["id"] for row in runs}) != len(runs):
        raise ValueError("Expected unique incident IDs")
    for row in runs:
        if row["repaired"] and not (
            row["tests"]
            and row["tests"][-1]["verified"]
            and not row["tests"][-1]["regressions"]
        ):
            raise ValueError("Missing verification record")
    totals = summarize(runs)
    totals.pop("runs")
    totals["evidence_rechecks"] = sum(bool(r.get("rechecked")) for r in runs)
    totals["validated_attempts"] = sum(len(r["tests"]) for r in runs)
    totals["refined_incidents"] = sum(len(r["tests"]) > 1 for r in runs)
    totals["cases"] = [
        {
            k: r[k]
            for k in (
                "id",
                "cause_location",
                "applicable",
                "repaired",
                "attempts",
                "seconds",
            )
        }
        for r in runs
    ]
    return totals


def restore_quota_cases(rows, retries):
    """Reuse only a first successful response after a zero-response quota failure."""
    merged = list(rows)
    for retry in retries:
        i = retry["id"]
        old = merged[i]
        if (
            old["id"] != i
            or "429" not in str(old.get("error"))
            or old["usage"]["reported"]
            or old["attempts"]
            or not retry["usage"]["reported"]
        ):
            raise ValueError("Only unanswered rate-limit failures may be recovered")
        merged[i] = {
            **retry,
            "quota_recovered": True,
            "seconds": round(old["seconds"] + retry["seconds"], 2),
            "usage": {
                key: old["usage"][key] + retry["usage"][key]
                for key in ("requests", "reported", "tokens")
            },
        }
    return merged


def verified_export(rows):
    from .extra_checks import check

    if sorted(row["id"] for row in rows) != list(range(30)) or not all(
        row["usage"]["reported"] for row in rows
    ):
        raise ValueError("Need 30 unique cases with a measured response each")
    for r in rows:
        if r["repaired"] and (
            not r["tests"]
            or not r["tests"][-1]["baseline_failed"]
            or len(r["tests"][-1]["patched_passed"]) < 2
        ):
            raise ValueError("Incomplete validation history")
    report = aggregate(rows)
    probes = check(rows)
    failed = {int(name.split(".py::")[0].split("_")[-1]) for name in probes["failed"]}
    report.update(
        extra_tests=probes["extra_tests"],
        extra_passed=probes["passed"],
        strict_repairs=probes["verified_patches"] - len(failed),
        quota_recoveries=sum(bool(r.get("quota_recovered")) for r in rows),
    )
    for case in report["cases"]:
        case["behavior_verified"] = case["repaired"] and case["id"] not in failed
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--recover-quota", action="store_true")
    args = parser.parse_args()
    data = json.loads(Path("evaluation/live.local").read_text())
    rows = data["live"]["runs"]
    if args.recover_quota:
        retries = json.loads(Path("evaluation/recheck.local").read_text())["live"][
            "runs"
        ]
        rows = restore_quota_cases(rows, retries)
    report = verified_export(rows)
    if args.recover_quota:
        data["live"] = summarize(rows)
        Path("evaluation/live.local").write_text(json.dumps(data, indent=2))
    target = Path("evaluation/live_summary.json")
    temp = target.with_suffix(".pending.local")
    temp.write_text(json.dumps(report, indent=2) + "\n")
    temp.replace(target)
    print({k: v for k, v in report.items() if k != "cases"})
