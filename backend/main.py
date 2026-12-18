import json
import logging
import os
import time
from collections import Counter
from threading import Lock
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .approvals import Approval, approve, digest
from .db import Base, Incident, Session, engine
from .debug_api import router as debug_router
from .retrieval import cases, chunks, clean, evaluate, search, snapshot
from .schemas import Input
from .validation import limits, validate
from .workflow import investigate

logging.basicConfig(level=logging.INFO, format="%(message)s")
Base.metadata.create_all(engine)
app = FastAPI(title="Incident Lab")
origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
lock = Lock()


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST" and request.headers.get("origin") not in [
        None,
        *origins,
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ]:
        return JSONResponse({"detail": "Origin denied"}, 403)
    if (
        request.method == "POST"
        and request.url.path.startswith("/debug")
        and (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > 1600000
        )
    ):
        return JSONResponse({"detail": "Upload too large"}, 413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {"detail": "Check incident fields, repository URL and input lengths"}, 422
    )


def get(db, key):
    row = db.get(Incident, key)
    if not row:
        raise HTTPException(404, "Incident missing")
    return row


def brief(r):
    return {
        "id": r.id,
        "title": r.data["title"],
        "service": r.data["service"],
        "severity": r.data["severity"],
        "created": r.created,
        "status": r.status,
        "seconds": r.seconds,
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/settings")
def settings():
    return dict(
        live=all(os.getenv(k) for k in ["LLM_KEY", "LLM_MODEL", "LLM_URL"]),
        model=os.getenv("LLM_MODEL"),
        embedding=os.getenv("EMBED_MODEL") or "Local MiniLM (requires weights)",
        private_github=bool(os.getenv("GITHUB_TOKEN")),
        network="Disabled in tests",
        **limits(),
    )


@app.get("/samples")
def samples():
    return [
        {
            "service": c["service"],
            "title": c["title"],
            "description": c["query"],
            "expected": c["expected"],
        }
        for c in cases
    ]


@app.post("/incidents", status_code=201)
def create(data: Input):
    with Session() as db:
        values = data.model_dump()
        for k in [
            "service",
            "language",
            "title",
            "description",
            "logs",
            "trace",
            "error",
            "observed",
            "expected",
        ]:
            if "\0" in values[k]:
                raise HTTPException(422, "Binary input")
            values[k] = clean(values[k])
        r = Incident(data=values)
        db.add(r)
        db.commit()
        return brief(r)


@app.get("/incidents")
def listing(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    with Session() as db:
        return [
            brief(r)
            for r in db.query(Incident)
            .order_by(Incident.id.desc())
            .offset(offset)
            .limit(limit)
        ]


@app.get("/incidents/{key}")
def detail(key: int):
    with Session() as db:
        return get(db, key)


@app.post("/incidents/{key}/index")
def index(key: int):
    with lock, Session() as db:
        r = get(db, key)
        try:
            if not r.repo:
                r.repo = snapshot(r.data)
            count = len(chunks(r.repo["files"]))
            db.commit()
            return dict(count=count, **r.repo)
        except Exception:  # noqa: BLE001 - redact external error details
            raise HTTPException(
                422, "Import failed. Check branch, file limits and GitHub access."
            )


@app.get("/incidents/{key}/search")
def retrieve(key: int, q: str = Query(min_length=1, max_length=500)):
    with Session() as db:
        r = get(db, key)
        if not r.repo:
            raise HTTPException(409, "Index first")
        try:
            return search(r.repo["files"], clean(q), r.data["live"])[:8]
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(
                422, "Check embedding configuration and local weights"
            ) from exc


@app.get("/incidents/{key}/events")
def events(key: int):
    def stream():
        while True:
            with Session() as db:
                r = get(db, key)
                yield (
                    "data: "
                    + json.dumps(
                        {
                            "status": r.status,
                            "stages": r.stages,
                            "seconds": r.seconds,
                            "result": {
                                k: v
                                for k, v in r.result.items()
                                if k
                                in (
                                    "mode",
                                    "usage",
                                    "cause",
                                    "evidence",
                                    "next",
                                    "error",
                                    "missing",
                                )
                            },
                        }
                    )
                    + "\n\n"
                )
                if (
                    r.status
                    not in [
                        "Investigating",
                        "Validation in progress",
                        "Root cause identified",
                        "Fix generated",
                    ]
                    or not lock.locked()
                ):
                    break
            time.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/incidents/{key}/{section}")
def section(key: int, section: Literal["cause", "patch", "history"]):
    with Session() as db:
        r = get(db, key)
        return r.history if section == "history" else r.result.get(section)


@app.post("/incidents/{key}/decision")
def decide(key: int, decision: Literal["Approved", "Rejected"]):
    with lock, Session() as db:
        r = get(db, key)
        if not r.result.get("patch"):
            raise HTTPException(409, "Generate a patch first")
        r.decision = decision
        r.result = dict(r.result, approvals={})
        db.commit()
        return decision


def job(key, execute, only):
    try:
        if not only:
            return investigate(key, execute)
        with Session() as db:
            r = get(db, key)
            v = validate(r.repo["files"], r.result["patch"])
            r.history = [
                *r.history,
                dict(v, patch=r.result["patch"], mode=r.result["mode"]),
            ]
            r.result = dict(
                r.result,
                validation=v,
                approvals={},
                next=v.get("blocked")
                or ("Review test coverage" if v["verified"] else "Inspect failures"),
            )
            r.status = "Resolved" if v["verified"] else "Failed"
            r.stages = [*r.stages, "Validate", "Review"]
            db.commit()
    except Exception:  # noqa: BLE001 - redact external error details
        with Session() as db:
            r = get(db, key)
            r.status = "Failed"
            r.stages = [*r.stages, "Controller error"]
            db.commit()
    finally:
        lock.release()


@app.post("/incidents/{key}/investigate", status_code=202)
@app.post("/incidents/{key}/validate", status_code=202)
def launch(
    key: int,
    request: Request,
    tasks: BackgroundTasks,
    execute: bool = True,
    authorize_external: bool = False,
):
    only = request.url.path.endswith("/validate")
    if not lock.acquire(False):
        raise HTTPException(409, "An investigation is running")
    try:
        with Session() as db:
            r = get(db, key)
            if r.data["url"] and (only or execute) and not authorize_external:
                raise HTTPException(403, "External execution requires consent")
            if only and not r.result.get("patch"):
                raise HTTPException(409, "No patch")
            if not only:
                if r.data["live"] and not settings()["live"]:
                    raise HTTPException(409, "Configure LLM provider")
                if not r.data["live"] and (
                    r.data["url"]
                    or r.data["service"] not in [c["service"] for c in cases]
                ):
                    raise HTTPException(409, "Select a demo service or use live mode")
                r.result = {}
                r.stages = []
                r.decision = "Pending"
            r.status = "Validation in progress" if only else "Investigating"
            db.commit()
        tasks.add_task(job, key, execute, only)
        return {"queued": key}
    except Exception:
        lock.release()
        raise


@app.get("/evaluation")
def evaluation():
    return evaluate()


@app.get("/metrics")
def metrics():
    with Session() as db:
        rows = db.query(Incident).all()
        completed = [
            r for r in rows if r.status in ("Failed", "Resolved", "Fix generated")
        ]
        runs = [v for r in rows for v in r.history]
        verified = sum(v["verified"] for v in runs)
        active = sum(r.status == "Open" for r in rows)
        resolved = sum(r.status == "Resolved" for r in rows)
        return {
            "total": len(rows),
            "open": active,
            "resolved": resolved,
            "validated": verified,
            "attempts": len(runs),
            "rate": round(100 * verified / len(runs), 1) if runs else None,
            "success": round(100 * resolved / len(completed), 1) if completed else None,
            "seconds": round(sum(r.seconds for r in completed) / len(completed), 1)
            if completed
            else None,
            "severity": Counter(r.data["severity"] for r in rows),
            "trend": sorted(Counter(r.created[:10] for r in rows).items()),
            "providers": {
                m: {
                    "attempts": sum(v["mode"] == m for v in runs),
                    "verified": sum(v["mode"] == m and v["verified"] for v in runs),
                }
                for m in {v["mode"] for v in runs}
            },
        }


@app.get("/incidents/{key}/approval-scope")
def scope(key: int):
    with Session() as db:
        row = get(db, key)
        if not row.result.get("patch"):
            raise HTTPException(409, "No patch")
        return {"digest": digest(row), "approvals": row.result.get("approvals", {})}


@app.post("/incidents/{key}/approvals")
def authorize(key: int, request: Approval):
    with lock, Session() as db:
        result = approve(get(db, key), request)
        db.commit()
        return result


@app.get("/benchmark")
def benchmark():
    from pathlib import Path

    return json.loads(Path("evaluation/retrieval.json").read_text())["retrieval"]


@app.get("/benchmark/live")
def live_benchmark():
    """Aggregate snapshot only. Never serve raw local provider output."""
    from pathlib import Path

    path = Path("evaluation/live_summary.json")
    if not path.is_file():
        return None
    report = json.loads(path.read_text())
    cases = report.get("cases", [])
    if "strict_repairs" not in report or report.get("extra_tests") != 2 * sum(
        bool(r.get("repaired")) for r in cases
    ):
        return None
    if (
        report.get("incidents") != 30
        or len(cases) != 30
        or {r.get("id") for r in cases} != set(range(30))
    ):
        return None
    checks = ("cause_location", "applicable", "repaired", "behavior_verified")
    if any(type(case.get(field)) is not bool for case in cases for field in checks):
        return None
    if any(
        report.get(field) != sum(case[field] for case in cases) / 30
        for field in checks[:3]
    ):
        return None
    if report["strict_repairs"] != sum(case["behavior_verified"] for case in cases):
        return None
    if any(case["behavior_verified"] and not case["repaired"] for case in cases):
        return None
    if not 0 <= report.get("extra_passed", -1) <= report["extra_tests"]:
        return None
    return {k: v for k, v in report.items() if isinstance(v, (int, float)) or v is None}


app.include_router(debug_router)


@app.get("/comparison")
def comparison_results(run: Literal["pilot1", "final1", "final2"] = "final1"):
    from pathlib import Path

    from evaluation.compare import cooldown, read
    from evaluation.metrics import comparison

    rows = read(run)
    if run == "final1" and len(rows) >= 400:
        from evaluation.audit import audit

        try:
            audit(rows)
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(409, "Comparison integrity check failed") from exc
    archived = False
    if not rows and run == "pilot1":
        path = Path("evaluation/comparison_pilot1.json")
        if path.is_file():
            rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
            archived = True
    return {
        **comparison(rows, 1 if run == "pilot1" else 100),
        "archived": archived,
        "retry_after": cooldown(),
    }
