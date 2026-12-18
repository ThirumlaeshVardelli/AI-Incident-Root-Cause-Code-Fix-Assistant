"""Post-hoc behavioral probes for synthetic cases only. Run all source in Docker."""

import json
import re
from pathlib import Path

from backend.validation import run

from .independent import CASES, fixture

# Both the input and the asserted result stay outside the investigation graph.
PROBES = [
    [(20, 18), (200, 180)],
    [(51, 0), (49, 5)],
    [(1.25, 125), (0.01, 1)],
    [("A@X", "a@x"), (" Z ", "z")],
    [("Bob", "B"), ("k", "k")],
    [("deleted", False), ("pending", False)],
    [(-1, False), (3, True)],
    [([1, 2, 8], 11), ([0, 0], 0)],
    [(1, 0), (3, 2)],
    [(6, True), (4, False)],
    [(1, 60), (24, 1440)],
    [(2000, True), (2100, False)],
    [(1, 1), (30, 3)],
    [(1, 2), (20, 21)],
    [([1, 2, 3, 4, 5], [1, 2, 3]), ([], [])],
    [([-4, -5], -9), ([], 0)],
    [(-1, False), (1, True)],
    [(" gbp", "GBP"), ("inr ", "INR")],
    [("httpx://a", False), ("https://b", True)],
    [(400, False), (500, True)],
    [(65535, True), (0, False)],
    [([1, 3, 5], 3), ([2], 2)],
    [([5, 3, 2], 5), ([9, 9], 9)],
    [([1, 2, 2, 3], 3), ([], 0)],
    [("project.zip", "zip"), ("a.b.c.d", "d")],
    [("/a/b/c", "c"), ("report", "report")],
    [("x.PnG", True), ("logo.jpg", False)],
    [([1], [1]), ([1, 2, 3], [1, 2, 3])],
    [("off", True), ("on", False)],
    [("0123456789", "0123456789"), ("short", "short")],
]


def apply_hunk(text, diff):
    lines = diff.splitlines(keepends=True)
    header = re.fullmatch(r"@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", lines[2])
    if not header or any(line[0] not in " +-" for line in lines[3:]):
        raise ValueError("Expected a single unified hunk")
    source = text.splitlines(keepends=True)
    start = int(header[1]) - 1
    old = [line[1:] for line in lines[3:] if line[0] != "+"]
    if source[start : start + len(old)] != old:
        raise ValueError("Snapshot mismatch")
    source[start : start + len(old)] = [
        line[1:] for line in lines[3:] if line[0] != "-"
    ]
    return "".join(source)


def check(rows):
    if len(PROBES) != len(CASES):
        raise ValueError("Probe count mismatch")
    control = {}
    patched = {}
    for row in rows:
        if not row["repaired"]:
            continue
        i = row["id"]
        module, name, _, old, fix, *_ = CASES[i]
        path = module + ".py"
        text = fixture(i)[0][path]
        if not row["diff"].startswith(f"--- a/{path}\n+++ b/{path}\n"):
            raise ValueError("Different target")
        key = f"probe_{i}"
        patched[key + ".py"] = apply_hunk(text, row["diff"])
        control[key + ".py"] = text.replace(
            f"def {name}(x):\n    return {old}\n", f"def {name}(x):\n    return {fix}\n"
        )
        tests = f"from {key} import {name}\n"
        for j, (arg, expected) in enumerate(PROBES[i]):
            tests += f"def test_probe_{j}(): assert {name}({arg!r}) == {expected!r}\n"
        patched["test_" + key + ".py"] = control["test_" + key + ".py"] = tests
    count = len(patched)
    if not count:
        raise ValueError("No verified patches")
    base = run(control)
    if base["code"] != 0 or len(base["passed"]) != count:
        raise ValueError("Invalid probe expectations")
    result = run(patched)
    if result["code"] not in [0, 1] or set(result["passed"] + result["failed"]) != set(
        base["passed"]
    ):
        raise ValueError("Probe collection failed")
    return {
        "verified_patches": count // 2,
        "extra_tests": count,
        "passed": len(result["passed"]),
        "failed": result["failed"],
    }


if __name__ == "__main__":
    rows = json.loads(Path("evaluation/live.local").read_text())["live"]["runs"]
    print(check(rows))
