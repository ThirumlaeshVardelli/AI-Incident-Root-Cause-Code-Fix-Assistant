"""Read-only integrity checks. No inference, execution or regrading."""

import hashlib
import math

from .programs import suite

MODEL = "openai/gpt-oss-120b"


def audit(rows, *, complete=True):
    cases = suite()
    expected = {(c.id, a) for c in cases for a in "ABCD"}
    digest = hashlib.sha256(repr(cases).encode()).hexdigest()
    seen = set()
    for row in rows:
        slot = (row["id"], row["arm"])
        if slot not in expected or slot in seen:
            raise ValueError("Invalid or duplicate slot")
        seen.add(slot)
        c = cases[row["id"] - 1]

        def require(condition, field, slot=slot):
            if not condition:
                raise ValueError(f"Invalid {field} at {slot}")

        require(
            row["model"] == MODEL and row["temperature"] == 0 and row["budget"] == 1,
            "model settings",
        )
        require(
            row["digest"] == digest
            and row["contract"] == c.contract
            and row["files"] == c.files
            and row["category"] == c.category,
            "snapshot",
        )
        require(row["submitted"] is True and type(row["success"]) is bool, "submission")
        usage = row["usage"]
        require(
            all(
                type(usage[k]) is int and usage[k] >= 0
                for k in ("requests", "reported", "tokens", "input", "output")
            ),
            "usage",
        )
        require(
            usage["requests"] >= usage["reported"]
            and (usage["reported"] or row.get("errors"))
            and usage["input"] + usage["output"] == usage["tokens"],
            "accounting",
        )
        require(
            all(
                math.isfinite(x) and x >= 0
                for x in (row["latency"], row["validation"], usage["wait"])
            ),
            "timings",
        )
        require(
            row["bugs"] == len(c.labels) == row["tp"] + row["fn"]
            and len(row["issues"]) == row["tp"] + row["fp"],
            "issue counts",
        )
        require(not set(row["passed"]).intersection(row["failed"]), "test evidence")
        require(
            not row["success"]
            or (
                row["applicable"]
                and row["behavior"]
                and row["control"]
                and row["compiled"]
                and not row["failed"]
                and {"test_private.py::test_defect", "test_private.py::test_control"}
                <= set(row["passed"])
            ),
            "repair evidence",
        )
        if row["applicable"]:
            require(
                row["corrected"].keys() == c.files.keys()
                and row["corrected"]["test_dev.py"] == c.files["test_dev.py"]
                and row["corrected"] != c.files,
                "patch scope",
            )
    if complete and seen != expected:
        raise ValueError("Incomplete study")
    return len(seen)


if __name__ == "__main__":
    from .compare import read

    count = audit(read("final1"), complete=False)
    print(f"{count}/400 stored submissions passed integrity checks")
