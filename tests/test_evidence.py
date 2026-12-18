from backend import retrieval, validation, workflow
from backend.db import Incident, Session
from backend.schemas import Cause, Input


def test_qualified_async_method_and_line():
    files = {
        "backend/prices.py": "class Cart:\n    async def amount(self):\n        return 3\n"
    }
    best = retrieval.search(files, 'File "backend/prices.py", line 3')[0]
    assert (best["symbol"], best["start"], best["end"]) == ("Cart.amount", 2, 3)
    assert best["trace"]


def test_long_excerpt_never_cites_invisible_line():
    doc = retrieval.chunks({"a.py": "a='" + ("a" * 4100) + "'\nb=2"})[0]
    assert doc["end"] == 1


def test_unsupported_diagnosis_stops_before_patch(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "fixture")
    monkeypatch.setattr(
        workflow,
        "search",
        lambda files, q, live, **kw: retrieval.search(files, "display_name"),
    )

    def unsupported(schema, prompt, context):
        assert schema is Cause
        return {
            "sufficient": True,
            "line": 2,
            "functions": ["display_name"],
            "affected": ["unseen.py", "service.py"],
            "missing": ["request context"],
        }

    monkeypatch.setattr(workflow, "infer", unsupported)
    with Session() as db:
        row = Incident(
            data=Input(title="blank profile", service="profile", live=True).model_dump()
        )
        db.add(row)
        db.commit()
        key = row.id
    workflow.investigate(key, True)
    with Session() as db:
        row = db.get(Incident, key)
        assert row.status == "Failed" and not row.history
        assert "cause" not in row.result and "patch" not in row.result
        assert row.stages.count("Recheck evidence") == 1
        assert row.result["missing"] == ["request context"]
        assert row.result["evidence"]


def test_clean_baseline_blocks_further_repairs(monkeypatch):
    monkeypatch.setattr(
        validation, "run", lambda _: {"code": 0, "failed": [], "passed": ["control"]}
    )
    result = validation.validate(
        {"a": "old"}, {"path": "a", "original": "old", "updated": "new"}
    )
    assert result["blocked"].startswith("Baseline passed")
    assert not result["verified"]
