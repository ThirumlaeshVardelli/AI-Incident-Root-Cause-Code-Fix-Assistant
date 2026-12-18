import ast
import difflib
import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, StrictBool

from .intake import checked, language
from .provider import infer
from .retrieval import chunks, clean, search
from .validation import run


class Request(BaseModel):
    files: dict[str, str]
    details: str = Field(default="", max_length=4000)
    consent: StrictBool = False
    execute: StrictBool = False
    language: str = "Auto"
    focus: str = ""
    retries: int = Field(default=1, ge=0, le=2)


class Issue(BaseModel):
    path: str
    line: int = Field(ge=1)
    category: str
    severity: Literal["low", "medium", "high"]
    cause: str = Field(min_length=1)
    risk: str
    confidence: float = Field(ge=0, le=1)
    old: str
    new: str


class Answer(BaseModel):
    status: Literal["issues", "clear", "insufficient"]
    issues: list[Issue] = Field(max_length=8)
    candidate_test: str = ""


class State(TypedDict, total=False):
    id: str
    files: dict
    details: str
    consent: bool
    execute: bool
    language: str
    focus: str
    retries: int
    languages: dict
    frameworks: list
    findings: list
    evidence: list
    issues: list
    corrected: dict
    diff: str
    attempts: list
    usage: dict
    status: str
    candidate_test: str
    validation: dict
    events: list
    seconds: float
    feedback: str


def testfile(p):
    return bool(
        re.search(
            r"(?i)(^|/)(tests?|test_.*|conftest\.py|.*_test\.py|.*\.spec\..*|.*\.test\..*)(/|$)",
            p,
        )
    )


def analyze(files):
    found = []
    for p, s in files.items():
        if not p.endswith(".py"):
            continue

        def add(line, name, confirmed=False, p=p, s=s):
            if len(found) < 100:
                found.append(
                    {
                        "path": p,
                        "line": line,
                        "name": name,
                        "confirmed": confirmed,
                        "source": (s.splitlines() + [""])[
                            min(line - 1, len(s.splitlines()))
                        ][:300],
                    }
                )

        try:
            tree = ast.parse(s)
        except (SyntaxError, RecursionError) as e:
            add(
                getattr(e, "lineno", 1) or 1,
                str(e).split(" (<unknown>")[0],
                isinstance(e, SyntaxError),
            )
            continue
        r = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--output-format=json",
                "--select",
                "F821,F823,F811,F706,E722,B012,B904,S307,S605,S608,SIM115",
                "-",
            ],
            input=s.encode(),
            capture_output=True,
            timeout=5,
            check=False,
        )
        if r.returncode > 1:
            raise ValueError("Static analyzer unavailable")
        for d in json.loads(r.stdout):
            add(d["location"]["row"], d["code"] + " " + d["message"])
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.level and n.module:
                parent = Path(p).parent
                for _ in range(n.level - 1):
                    parent = parent.parent
                relative = (parent / n.module.replace(".", "/")).as_posix()
                if (
                    relative + ".py" not in files
                    and relative + "/__init__.py" not in files
                ):
                    add(n.lineno, "Relative import target absent from this snapshot")
            if (
                isinstance(n, ast.ExceptHandler)
                and len(n.body) == 1
                and isinstance(n.body[0], ast.Pass)
            ):
                add(n.lineno, "Exception discarded; check failure handling")
            if (
                isinstance(n, (ast.Attribute, ast.Subscript))
                and isinstance(n.value, ast.Constant)
                and n.value.value is None
            ):
                add(n.lineno, "Possible null access")
            if (
                isinstance(n, ast.Subscript)
                and isinstance(n.value, (ast.List, ast.Tuple))
                and isinstance(n.slice, ast.Constant)
                and type(n.slice.value) is int
                and n.slice.value >= len(n.value.elts)
            ):
                add(n.lineno, "Possible index overflow")
            if (
                isinstance(n, ast.BinOp)
                and isinstance(n.left, ast.Constant)
                and isinstance(n.right, ast.Constant)
                and isinstance(n.op, ast.Add)
                and isinstance(n.left.value, str) != isinstance(n.right.value, str)
            ):
                add(n.lineno, "Incompatible addition")
    return found


def retrieve(files, details, findings):
    query = (
        details
        + " "
        + " ".join(f"{d['path']}:{d['line']} {d['name']}" for d in findings[:10])
    )
    ranked = search(
        files, query.strip() or "error exception invalid boundary", remote=True
    )
    imports = set(
        re.findall(
            r"(?:from|import)\s+([\w.]+)",
            " ".join(files[d["path"]] for d in ranked[:2]),
        )
    )
    for d in ranked:
        if Path(d["path"]).stem in imports:
            d["score"] += 0.01
    return sorted(ranked, key=lambda d: -d["score"])[:6]


PROMPT = """Review this program. Report only supported functional defects. Return clear if no known defect or insufficient if uncertain. For each issue cite the exact faulty original line (1 based), explain mechanism and propose one minimal exact unique replacement old/new preserving indentation, containing the faulty line. Never change tests or unrelated behavior. Use separate nonoverlapping edits. No markdown. If requested and a contract exists supply candidate_test as pytest source, otherwise empty."""


def propose(s, rag=True, static=True):
    context = {
        "contract": s["details"],
        "language": s.get("language", "Python"),
        "usage": s["usage"],
    }
    if sum(map(len, s["files"].values())) <= 8000 or not rag:
        context["program"] = s["files"]
    if rag:
        context["evidence"] = s["evidence"]
    if static:
        context["diagnostics"] = s["findings"][:12]
    if s.get("feedback"):
        context["revision"] = s["feedback"]
    if s.get("focus"):
        context["only_issue"] = s["focus"]
    if s.get("execute") and not any(testfile(p) for p in s["files"]):
        context["request_candidate_test"] = True
    return infer(Answer, PROMPT, context)


def apply(files, issues):
    updated = files.copy()
    spans = {}
    for i in issues:
        p = i["path"]
        src = files.get(p, "")
        old = i["old"]
        if testfile(p) or not old or src.count(old) != 1 or old == i["new"]:
            raise ValueError("Edit must uniquely identify original non-test code")
        start = src.index(old)
        line = src.count("\n", 0, start) + 1
        if not line <= i["line"] <= line + old.count("\n"):
            raise ValueError("Citation outside replacement")
        spans.setdefault(p, []).append((start, start + len(old), i["new"]))
    for p, edits in spans.items():
        limit = len(files[p])
        for a, b, new in sorted(edits, reverse=True):
            if b > limit:
                raise ValueError("Overlapping edits")
            updated[p] = updated[p][:a] + new + updated[p][b:]
            limit = a
        if updated[p] == files[p]:
            raise ValueError("No change")
        if p.endswith(".py"):
            try:
                ast.parse(updated[p])
            except (SyntaxError, RecursionError) as e:
                raise ValueError("Patched Python did not parse") from e
    return checked(updated)


def verify(files, updated, candidate=""):
    if not all(p.endswith(".py") for p in files):
        return {"status": "Execution unavailable for this language"}
    extra = {}
    generated = bool(candidate and not any(testfile(p) for p in files))
    smoke = not generated and len(files) == 1 and not any(testfile(p) for p in files)
    if smoke:
        name = next(iter(files))
        extra["test_execution_probe.py"] = (
            f"import runpy\ndef test_script():\n    runpy.run_path({name!r},run_name='__main__')\n"
        )
    if generated:
        extra["test_generated_probe.py"] = candidate
    try:
        before, after = (run({**f, **extra}) for f in (files, updated))
    except (OSError, subprocess.SubprocessError):
        return {"status": "Docker unavailable"}
    if any(r["code"] in (124, 125, 126, 127) for r in (before, after)):
        return {
            "status": "Docker unavailable or timed out",
            "baseline": before,
            "patched": after,
        }
    lost = sorted(set(before["passed"]) - set(after["passed"]))
    ok = bool(
        before["code"] == 1
        and before["failed"]
        and not after["code"]
        and not lost
        and set(before["failed"]) <= set(after["passed"])
    )
    status = (
        "Generated tests passed"
        if ok and generated
        else "Reproduced and passed"
        if ok
        else "Tests failed"
        if after["failed"]
        else "Unverified"
    )
    if smoke and after["code"] == 0:
        status = "Script ran / behavior unverified"
    if (
        before["code"] == 1
        and not before["failed"]
        and "SyntaxError" in before["log"]
        and after["code"] == 0
    ):
        status = "Syntax corrected / behavior unverified"
    return {
        "smoke": smoke,
        "execution_passed": after["code"] == 0 and bool(after["passed"]),
        "test_source": "AI candidate"
        if generated
        else "Script smoke"
        if smoke
        else "Submitted",
        "status": status,
        "baseline": before,
        "patched": after,
        "regressions": lost,
        "generated": generated,
        "compiled": after["code"] in [0, 5] or bool(after["failed"]),
    }


def investigate(req, notify=lambda x: None, usage=None):
    start = time.monotonic()
    events = []

    def detect(s):
        return {
            "languages": {p: language(p) for p in s["files"]},
            "frameworks": sorted(
                set(
                    re.findall(
                        r"\b(fastapi|flask|django|pytest|react|express|spring)\b",
                        " ".join(s["files"].values()).lower(),
                    )
                )
            ),
        }

    def diagnose(s):
        a = propose(s)
        if s["focus"]:
            a["issues"] = [
                i for i in a["issues"] if f"{i['path']}:{i['line']}" == s["focus"]
            ]
            if not a["issues"]:
                a["status"] = "insufficient"
        return {
            "issues": a["issues"],
            "candidate_test": a["candidate_test"],
            "status": a["status"],
            "feedback": "",
            "corrected": {},
            "diff": "",
            "validation": {},
        }

    def cite(s):
        docs = chunks(s["files"])
        for k, i in enumerate(s["issues"], 1):
            d = next(
                (
                    d
                    for d in docs
                    if d["path"] == i["path"] and d["start"] <= i["line"] <= d["end"]
                ),
                None,
            )
            if not d or (
                sum(map(len, s["files"].values())) > 8000
                and d
                not in [
                    doc
                    for doc in docs
                    if any(
                        e["path"] == doc["path"] and e["start"] == doc["start"]
                        for e in s["evidence"]
                    )
                ]
            ):
                return {"feedback": "Invalid source reference", "issues": []}
            i.update(
                id=k,
                end_line=i["line"],
                validation_status="Pending",
                function=d["symbol"],
                source=s["files"][i["path"]].splitlines()[i["line"] - 1],
                confirmation="Suspected",
            )
        return {"issues": s["issues"]}

    def patch(s):
        if s["feedback"]:
            return {}
        try:
            u = apply(s["files"], s["issues"])
        except ValueError as e:
            return {"feedback": str(e)}
        diff = "".join(
            "".join(
                difflib.unified_diff(
                    [l + "\n" for l in s["files"][p].splitlines()],
                    [l + "\n" for l in v.splitlines()],
                    "a/" + p,
                    "b/" + p,
                )
            )
            for p, v in u.items()
        )
        return {"corrected": u, "diff": diff}

    def validate(s):
        if s["feedback"]:
            return {"status": "Rejected edit"}
        v = (
            verify(s["files"], s["corrected"], s["candidate_test"])
            if s["execute"]
            else {"status": "Unverified"}
        )
        feedback = (
            clean(v["patched"]["log"][-1200:]) if v["status"] == "Tests failed" else ""
        )
        return {"validation": v, "status": v["status"], "feedback": feedback}

    def record(s):
        return {
            "attempts": s["attempts"]
            + [
                {
                    "diff": s["diff"],
                    "status": s["status"],
                    "feedback": s["feedback"],
                    "validation": s["validation"],
                }
            ]
        }

    def finish(s):
        status = s.get("status", "Local analysis only")
        if status == "clear":
            status = (
                "Static findings need review"
                if s["findings"]
                else "No confirmed defect"
            )
        for issue in s["issues"]:
            issue["validation_status"] = status
        return {
            "issues": s["issues"],
            "seconds": round(time.monotonic() - start, 3),
            "status": status,
            "events": events.copy(),
        }

    g = StateGraph(State)
    nodes = {
        "Snapshot": lambda s: {"files": checked(s["files"])},
        "Detect": detect,
        "Static": lambda s: {"findings": analyze(s["files"])},
        "Retrieve": lambda s: {
            "evidence": retrieve(s["files"], s["details"], s["findings"])
        },
        "Investigate": diagnose,
        "Citations": cite,
        "Patch": patch,
        "Test": validate,
        "Review": record,
        "Refine": lambda s: {
            "feedback": json.dumps(s["attempts"][-1]["diff"][:1600])
            + " "
            + s["feedback"]
        },
        "Report": finish,
    }

    def bind(name, fn):
        def step(s: State):
            events.append(name)
            notify(events.copy())
            return fn(s)

        return step

    for name, fn in nodes.items():
        g.add_node(name, bind(name, fn))
    for a, b in [
        (START, "Snapshot"),
        ("Snapshot", "Detect"),
        ("Detect", "Static"),
        ("Retrieve", "Investigate"),
        ("Citations", "Patch"),
        ("Patch", "Test"),
        ("Test", "Review"),
        ("Refine", "Investigate"),
        ("Report", END),
    ]:
        g.add_edge(a, b)
    g.add_conditional_edges(
        "Static", lambda s: "Retrieve" if s["consent"] else "Report"
    )
    g.add_conditional_edges(
        "Investigate", lambda s: "Citations" if s["issues"] else "Report"
    )
    g.add_conditional_edges(
        "Review",
        lambda s: (
            "Refine"
            if s["feedback"] and len(s["attempts"]) <= s["retries"]
            else "Report"
        ),
    )
    return g.compile().invoke(
        dict(
            **req.model_dump(),
            id=uuid.uuid4().hex,
            attempts=[],
            issues=[],
            usage=usage or {"requests": 0, "tokens": 0, "reported": 0},
            corrected={},
            validation={},
            diff="",
        ),
        {"recursion_limit": 35},
    )
