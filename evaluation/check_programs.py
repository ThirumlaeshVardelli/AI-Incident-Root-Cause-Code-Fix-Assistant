"""Audit the original programs in disposable containers without invoking the model."""

from backend.validation import run

from .programs import suite


def audit():
    errors = []
    for case in suite():
        trial = run({**case.files, "test_private.py": case.hidden})
        if case.category == "syntax":
            expected = trial["code"] == 1 and "SyntaxError" in trial["log"]
        elif not case.labels:
            expected = trial["code"] == 0 and len(trial["passed"]) >= 3
        else:
            expected = (
                trial["code"] == 1
                and "test_private.py::test_defect" in trial["failed"]
                and (
                    len(case.labels) == 1
                    or "test_private.py::test_extra" in trial["failed"]
                )
            )
        if not expected:
            errors.append(case.id)
    print("Original programs with unexpected outcomes", errors)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    audit()
