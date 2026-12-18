from backend import workflow
from backend.db import Incident, Session
from backend.schemas import Cause, Input


def test_live_repair_budget(monkeypatch):
    sample = Input(title="missing", service="profile", live=True)
    with Session() as db:
        row = Incident(data=sample.model_dump())
        db.add(row)
        db.commit()
        key = row.id
    monkeypatch.setattr(
        workflow,
        "search",
        lambda files, q, live: __import__(
            "backend.retrieval", fromlist=["search"]
        ).search(files, "display_name"),
    )
    monkeypatch.setenv("LLM_MODEL", "mock")

    def infer(schema, prompt, context):
        if schema is Cause:
            return {
                "explanation": "missing value",
                "sufficient": True,
                "line": 2,
                "affected": ["service.py"],
                "functions": ["display_name"],
            }
        return {"path": "service.py", "old": "value.strip()", "new": "str(value)"}

    monkeypatch.setattr(workflow, "infer", infer)
    monkeypatch.setattr(workflow, "validate", lambda *args: {"verified": False})
    workflow.investigate(key, True)
    with Session() as db:
        row = db.get(Incident, key)
        assert row.status == "Failed"
        assert len(row.history) == 3
        assert row.stages[-1] == "Report"
