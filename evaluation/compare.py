"""Paired live experiment. No hidden assertions enter the public Request."""

import argparse
import hashlib
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from backend.db import Session, Study, engine
from backend.debugger import Request, apply, run
from backend.provider import ProviderFailure

from .arms import arms
from .programs import suite


def grade(case, result):
    issues = result.get("issues", [])
    updated = case.files
    applicable = False
    if issues:
        try:
            updated = apply(case.files, issues)
            applicable = True
        except ValueError:
            pass
    check = run({**updated, "test_private.py": case.hidden})
    if check["code"] in (124, 125, 126, 127):
        raise RuntimeError("Docker unavailable")
    passed = set(check["passed"])
    bug = "test_private.py::test_defect" in passed
    extra = "test_private.py::test_extra" in passed
    behavior = bug and (len(case.labels) < 2 or extra)
    control = "test_private.py::test_control" in passed and (
        len(case.labels) < 2 or "test_private.py::test_control_extra" in passed
    )
    matches = {(i["path"], i["line"]) for i in issues}
    hits = sum((p, n) in matches for p, _, n, _ in case.labels)
    return {
        "corrected": updated if applicable else {},
        "applicable": applicable,
        "compiled": check["code"] == 0 or bool(check["failed"]),
        "behavior": behavior,
        "control": control,
        "success": applicable and behavior and control and check["code"] == 0,
        "validation": check["seconds"],
        "passed": sorted(passed),
        "failed": check["failed"],
        "tp": hits,
        "fp": len(issues) - hits,
        "fn": len(case.labels) - hits,
        "bugs": len(case.labels),
        "file_hits": sum(
            any(i["path"] == p for i in issues) for p, _, _, _ in case.labels
        ),
        "function_hits": sum(
            any(
                i["path"] == p
                and (i["line"] <= 4 if name == "process" else 6 <= i["line"] <= 7)
                for i in issues
            )
            for p, name, _, _ in case.labels
        ),
        "bug_passes": int(bug) + int(extra) if case.labels else 0,
    }


def save(key, kind, data):
    with Session() as db:
        db.merge(Study(id=key, kind=kind, data=data))
        db.commit()


def cooldown():
    with Session() as db:
        row = db.get(Study, "groq-cooldown")
        return row.data.get("until", 0) if row else 0


def pause(seconds):
    save(
        "groq-cooldown",
        "cooldown",
        {"seconds": seconds, "until": max(time.time() + seconds, cooldown())},
    )


@contextmanager
def exclusive(path=Path("evaluation/compare.lock.local")):
    """An OS lock also releases after a crashed process."""
    with path.open("a+b") as f:
        if f.tell() == 0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit(
                "Another comparison runner holds the workspace lock"
            ) from exc
        yield


def slots(count):
    for number in range(1, count + 1):
        for arm in sorted(arms, key=lambda k: (ord(k) - 65 - number + 1) % 4):
            yield number, arm


def progress(name):
    """Read only checkpoint metadata. Never log prompts or grading results."""
    from sqlalchemy import select

    with Session() as db:
        states = dict(
            db.execute(
                select(Study.id, Study.data["success"].as_boolean()).where(
                    Study.kind == name
                )
            ).all()
        )
    size = 1 if name.startswith("pilot") else 100
    counts = dict.fromkeys(arms, 0)
    pending = []
    for number, arm in slots(size):
        key = f"{name}-{number}-{arm}"
        if states.get(key) is None:
            pending.append(key)
        else:
            counts[arm] += 1
    return counts, pending


def checkpoint(name, path=Path("PROGRESS.md")):
    counts, pending = progress(name)
    until = cooldown()
    deadline = (
        datetime.fromtimestamp(until, UTC).isoformat()
        if until > time.time()
        else "none recorded"
    )
    line = (
        f"\n{datetime.now(UTC).isoformat(timespec='seconds')} | {name} | "
        + ", ".join(f"{a} {n}" for a, n in counts.items())
        + f" | {len(pending)} remaining | next {pending[0] if pending else 'review'} | provider deadline {deadline}\n"
    )
    with path.open("a", encoding="utf-8") as log:
        log.write(line)
    print(line.strip(), flush=True)
    return len(pending)


def resume(args):
    name = ("pilot" if args.pilot else "final") + str(args.budget)
    with exclusive():
        Study.__table__.create(engine, checkfirst=True)
        if not args.pilot and progress("pilot1")[1]:
            raise SystemExit("Complete pilot first")
        remaining = checkpoint(name)
        stalls = 0
        while remaining:
            execute(
                args.pilot,
                args.budget,
                max(6, args.pace),
                args.wait or args.follow,
                args.graders,
                checkpoint,
            )
            after = checkpoint(name)
            stalls = stalls + 1 if after == remaining else 0
            if not args.follow or stalls >= 2 or cooldown() <= time.time():
                break
            remaining = after


def execute(pilot=False, budget=1, pace=12, wait=False, graders=1, on_grade=None):
    # Model calls stay serial. Only final, immutable proposals can be graded in parallel.
    log_lock = Lock()
    pending = []
    with ThreadPoolExecutor(max_workers=graders) as pool:

        def submit(key, name, case, data):
            def evaluate():
                data.update(grade(case, data))
                save(key, name, data)
                if on_grade:
                    with log_lock:
                        on_grade(name)
                print(key, "graded", data["usage"]["tokens"], flush=True)

            pending.append(pool.submit(evaluate))
            if len(pending) >= graders:
                pending.pop(0).result()

        try:
            name = _generate(pilot, budget, pace, wait, submit)
        finally:
            for job in pending:
                job.result()
    if name:
        rows = read(name)
        print("Complete", len(rows), sum(r["success"] for r in rows))


def _generate(pilot, budget, pace, wait, submit):
    Study.__table__.create(engine, checkfirst=True)
    name = ("pilot" if pilot else "final") + str(budget)
    model = os.environ["LLM_MODEL"]
    cases = suite(pilot)
    digest = hashlib.sha256(repr(cases).encode()).hexdigest()
    last = 0
    for number, arm in slots(len(cases)):
        case = cases[number - 1]
        key = f"{name}-{case.id}-{arm}"
        with Session() as db:
            item = db.get(Study, key)
            data = item.data if item else {}
        if data and (data["model"] != model or data["digest"] != digest):
            raise ValueError("Dataset or model changed")
        if "success" in data:
            continue
        if not data.get("submitted"):
            usage = data.get(
                "usage",
                {
                    "requests": 0,
                    "reported": 0,
                    "tokens": 0,
                    "input": 0,
                    "output": 0,
                    "wait": 0,
                },
            )
            remaining = math.ceil(cooldown() - time.time())
            if remaining > 0:
                print(
                    "Groq cooldown until",
                    datetime.fromtimestamp(cooldown(), UTC).isoformat(),
                    flush=True,
                )
                if not wait:
                    return
                started_wait = time.monotonic()
                time.sleep(remaining)
                data["pre_request_wait"] = (
                    data.get("pre_request_wait", 0) + time.monotonic() - started_wait
                )
            if "paused_at" in data:
                data["interruption_seconds"] = (
                    data.get("interruption_seconds", 0)
                    + time.time()
                    - data.pop("paused_at")
                )
            usage.update(last=last, paced=pace)
            start = time.monotonic()
            req = Request(
                files=case.files.copy(),
                details=case.contract,
                consent=True,
                execute=True,
                language="Python",
                retries=budget - 1,
            )
            data.update(
                id=case.id,
                category=case.category,
                arm=arm,
                files=case.files,
                contract=case.contract,
                model=model,
                digest=digest,
                budget=budget,
                temperature=0,
                usage=usage,
            )
            try:
                result = arms[arm](req, usage)
                data.update(result, submitted=True)
                if usage.get("remaining_requests") == 0:
                    previous = [
                        int(m[1])
                        for msg in data.get("errors", [])
                        if (m := re.search(r"after (\d+) seconds", msg))
                    ]
                    with Session() as db:
                        prior = db.get(Study, "groq-cooldown")
                        interval = prior.data.get("seconds", 60) if prior else 60
                    pause(max([60, interval, *previous]))
            except ProviderFailure as e:
                if "429" in str(e):
                    match = re.search(r"after (\d+) seconds", str(e))
                    wait_seconds = int(match[1]) if match else 60
                    data["paused_at"] = time.time()
                    pause(wait_seconds)
                data.setdefault("errors", []).append(str(e))
                data.update(
                    status="Provider failure",
                    issues=[],
                    submitted="429" not in str(e),
                )
            finally:
                last = usage.pop("last", 0)
                data["latency"] = data.get("latency", 0) + time.monotonic() - start
                save(key, name, data)
            if not data["submitted"]:
                print("Paused", key, data["errors"][-1], flush=True)
                return
        submit(key, name, case, data)
    return name


def read(name):
    with Session() as db:
        return [
            r.data
            for r in db.query(Study).filter_by(kind=name).all()
            if "success" in r.data
        ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait out an existing cooldown before resuming. Stop on a new long cooldown.",
    )
    parser.add_argument("--budget", type=int, choices=[1, 2], default=1)
    parser.add_argument("--pace", type=float, default=12)
    parser.add_argument(
        "--graders",
        type=int,
        choices=[1, 2, 3],
        default=1,
        help="Concurrent isolated graders. The provider always remains serial.",
    )
    parser.add_argument(
        "--follow",
        action="store_true",
        help="Respect cooldowns and resume until complete or two consecutive stalled cycles",
    )
    parser.add_argument(
        "--status", action="store_true", help="Read progress without model requests"
    )
    args = parser.parse_args()
    if args.status:
        counts, pending = progress(
            ("pilot" if args.pilot else "final") + str(args.budget)
        )
        print(
            counts,
            len(pending),
            "remaining",
            pending[:1],
            "retry deadline UTC",
            datetime.fromtimestamp(cooldown(), UTC).isoformat() if cooldown() else None,
        )
    else:
        resume(args)
