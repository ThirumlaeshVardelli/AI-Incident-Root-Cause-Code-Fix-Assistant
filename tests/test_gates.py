from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.approvals import Approval, approve, digest


def test_gates():
    row = SimpleNamespace(
        data={"url": "https://github.com/example/project", "branch": "main"},
        result={"patch": {"diff": "change"}},
        status="Resolved",
        decision="Approved",
    )

    def request(action, target="fix", confirm=True):
        return Approval(
            action=action, target=target, digest=digest(row), confirm=confirm
        )

    for action in ["branch", "commit", "pull_request"]:
        with pytest.raises(HTTPException):
            approve(row, request(action, confirm=False))
    with pytest.raises(HTTPException):
        approve(row, request("commit"))
    assert not approve(row, request("branch"))["executed"]
    with pytest.raises(HTTPException):
        approve(row, request("commit", "other"))
    approve(row, request("commit"))
    approve(row, request("pull_request"))
    old = request("branch")
    row.result["patch"]["diff"] = "new"
    with pytest.raises(HTTPException):
        approve(row, old)
