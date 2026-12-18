import io
import uuid
import zipfile
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response

from .db import Session, Study
from .debugger import Request, clean, investigate, verify
from .intake import Import, checked, intake
from .provider import ProviderFailure

router = APIRouter(prefix="/debug")


@router.post("/import")
def load(data: Import):
    try:
        return intake(data)
    except Exception:  # noqa: BLE001 -- redact external errors at the API boundary
        raise HTTPException(
            422, "Check ZIP paths, size, encoding, credentials or repository access"
        ) from None


def save(key, data):
    with Session() as db:
        db.merge(Study(id=key, kind="debug", data=data))
        db.commit()


def job(key, data):
    events = []

    def update(e):
        events[:] = e
        save(key, {"events": e, "status": "Running"})

    try:
        result = investigate(data, update)
        result.update(id=key, decision="Pending")
        result["limits"] = [
            "Findings may be incomplete",
            "Confidence is uncalibrated",
            "Only executed assertions were checked",
        ]
        result["summary"] = {
            "static_confirmed": sum(f["confirmed"] for f in result["findings"]),
            "static_suspected": sum(not f["confirmed"] for f in result["findings"]),
            "ai_suspected": len(result["issues"]),
            "attempts": len(result["attempts"]),
            "changes": sum(
                content != data.files[p] for p, content in result["corrected"].items()
            ),
        }
    except ProviderFailure as e:
        result = {"status": str(e), "events": events}
    except Exception:  # noqa: BLE001 -- redact external errors at the API boundary
        result = {
            "status": "Investigation unavailable. Check model assets, provider and input limits.",
            "events": events,
        }
    save(key, result)


@router.post("")
def start(data: Request, tasks: BackgroundTasks):
    try:
        checked(data.files)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    if (
        clean(data.details + data.focus) != data.details + data.focus
        or data.language
        not in ("Auto", "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "SQL")
        or len(data.focus) > 300
    ):
        raise HTTPException(422, "Check language and remove credentials")
    key = uuid.uuid4().hex
    save(key, {"status": "Running", "events": []})
    tasks.add_task(job, key, data)
    return {"id": key}


@router.get("/{key}")
def read(key: str):
    with Session() as db:
        row = db.get(Study, key)
        if not row or row.kind != "debug":
            raise HTTPException(404, "Session missing")
        return row.data


@router.post("/{key}/{action}")
def decide(key: str, action: Literal["Approve", "Reject", "Revalidate"]):
    s = read(key)
    if not s.get("diff"):
        raise HTTPException(409, "No applicable edit")
    if action == "Revalidate":
        s["validation"] = verify(s["files"], s["corrected"], s["candidate_test"])
        s["status"] = s["validation"]["status"]
        for issue in s["issues"]:
            issue["validation_status"] = s["status"]
        s["decision"] = "Pending"
    else:
        s["decision"] = action
    s.setdefault("reviews", []).append(
        {"action": action, "utc": datetime.now(UTC).isoformat(), "status": s["status"]}
    )
    save(key, s)
    return s


@router.get("/{key}/archive")
def archive(key: str):
    s = read(key)
    if s.get("decision") != "Approve":
        raise HTTPException(403, "Approve first")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for p, source in s["corrected"].items():
            z.writestr(p, source)
    return Response(
        b.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=corrected.zip"},
    )
