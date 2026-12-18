"""Mask arm labels for offline review of complete, frozen submissions."""

import argparse
import hashlib
import json
import random
from pathlib import Path

from .programs import suite


def entries(rows, pilot):
    cases = suite(pilot)
    for row in rows:
        c = cases[row["id"] - 1]
        for path, symbol, line, contract in c.labels:
            proposals = [
                i["cause"]
                for i in row["issues"]
                if i["path"] == path and i["line"] == line
            ]
            record = {
                "program": c.files,
                "contract": c.contract,
                "path": path,
                "line": line,
                "symbol": symbol,
                "target": contract,
                "explanations": proposals,
            }
            identity = json.dumps(
                [
                    row["digest"],
                    row["model"],
                    row["budget"],
                    row["arm"],
                    row["id"],
                    record,
                ],
                sort_keys=True,
            )
            key = hashlib.sha256(identity.encode()).hexdigest()
            yield row, dict(record, key=key, correct=None if proposals else False)


def reviewed(rows, pilot, grades):
    totals = {a: 0 for a in "ABCD"}
    for row, record in entries(rows, pilot):
        value = grades.get(record["key"])
        if type(value) is not bool or (not record["explanations"] and value):
            raise ValueError("Missing or inconsistent explanation grade")
        totals[row["arm"]] += int(value)
    return totals


def prepare(rows, pilot, path):
    tasks = [r for _, r in entries(rows, pilot)]
    random.Random(712).shuffle(tasks)
    with path.open("x", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2)


if __name__ == "__main__":
    from .compare import read
    from .metrics import comparison

    parser = argparse.ArgumentParser()
    parser.add_argument("run", choices=["pilot1", "final1", "final2"])
    parser.add_argument("--submit", action="store_true")
    run = parser.parse_args()
    pilot = run.run == "pilot1"
    rows = read(run.run)
    if not comparison(rows, 1 if pilot else 100)["complete"]:
        raise SystemExit("Wait for complete results")
    path = Path("evaluation") / ("review_" + run.run + ".local")
    if not run.submit:
        prepare(rows, pilot, path)
    else:
        grades = {
            r["key"]: r["correct"] for r in json.loads(path.read_text(encoding="utf-8"))
        }
        print(reviewed(rows, pilot, grades))
        with path.with_suffix(".json").open("x") as f:
            json.dump(grades, f, indent=2)
