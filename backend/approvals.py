"""Local review ledger. No GitHub mutation client is exposed."""

from hashlib import sha256
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field


class Approval(BaseModel):
    action: Literal["branch", "commit", "pull_request"]
    target: str = Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}$")
    digest: str
    confirm: bool = False


def digest(row):
    return sha256(
        (
            row.data["url"]
            + "\n"
            + row.data["branch"]
            + "\n"
            + row.result["patch"]["diff"]
        ).encode()
    ).hexdigest()


def approve(row, request):
    if (
        not row.data["url"]
        or row.status != "Resolved"
        or row.decision != "Approved"
        or not request.confirm
        or digest(row) != request.digest
    ):
        raise HTTPException(
            403, "Verified, reviewed patch and explicit consent required"
        )
    ledger = row.result.get("approvals", {})
    previous = {"commit": "branch", "pull_request": "commit"}.get(request.action)
    scope = [request.target, request.digest]
    if previous and ledger.get(previous) != scope:
        raise HTTPException(409, "Approve the preceding action for this target first")
    order = ["branch", "commit", "pull_request"]
    kept = {
        key: ledger[key]
        for key in order[: order.index(request.action)]
        if ledger.get(key) == scope
    }
    row.result = dict(row.result, approvals={**kept, request.action: scope})
    return {"approved": request.action, "executed": False}
