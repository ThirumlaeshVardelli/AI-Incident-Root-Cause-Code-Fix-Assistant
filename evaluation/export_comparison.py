"""Export only complete synthetic studies. Original submissions stay in the local DB."""

import argparse
import json
from pathlib import Path

from backend.retrieval import clean

from .compare import read
from .metrics import comparison


def export(run):
    rows = read(run)
    report = comparison(rows, 1 if run == "pilot1" else 100)
    if not report["complete"]:
        raise ValueError("Incomplete comparison")
    if run.startswith("final") and any(
        m["root_cause"] is None for m in report["metrics"].values()
    ):
        raise ValueError("Explanation review incomplete")
    for r in rows:
        r.pop("development", None)
        if not r["usage"]["reported"] and not r.get("errors"):
            raise ValueError("Usage missing")
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if clean(text) != text or "PRIVATE KEY" in text:
        raise ValueError("Review for credentials")
    target = Path("evaluation") / f"comparison_{run}.json"
    with target.open("x", encoding="utf-8") as f:
        f.write(text + "\n")
    print("Exported", len(rows), "graded submissions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", choices=["pilot1", "final1", "final2"])
    export(parser.parse_args().run)
