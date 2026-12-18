"""E2E setup only. Reproduce the archived pilot after deliberately failing one edit."""

import json
import os
from pathlib import Path
from unittest.mock import patch


def replay():
    from backend import debugger
    from backend.db import engine
    from backend.debug_api import save

    db = Path(os.environ["SMOKE_DB"]).resolve()
    if (
        engine.url.get_backend_name() != "sqlite"
        or Path(engine.url.database).resolve() != db
        or not os.environ.get("SMOKE_RUN")
    ):
        raise RuntimeError("Refusing non-test DB")
    archive = json.loads(
        Path("evaluation/comparison_pilot1.json").read_text(encoding="utf-8")
    )
    row = next(r for r in archive["rows"] if r["arm"] == "D")
    issue = row["issues"][0]
    changes = iter(["    return x-3", issue["new"]])

    def recorded(schema, prompt, context):
        replacement = next(changes)
        if replacement == issue["new"]:
            assert "test_example" in context["revision"]
        return schema.model_validate(
            {"status": "issues", "issues": [dict(issue, new=replacement)]}
        ).model_dump()

    with (
        patch.dict(os.environ, {"EMBED_MODEL": "", "LLM_KEY": ""}),
        patch.object(debugger, "infer", recorded),
    ):
        result = debugger.investigate(
            debugger.Request(
                files=row["files"], details=row["contract"], consent=True, execute=True
            )
        )
    assert result["status"] == "Reproduced and passed" and len(result["attempts"]) == 2
    assert result["attempts"][0]["status"] == "Tests failed"
    key = os.environ["SMOKE_RUN"]
    result.update(
        id=key, decision="Pending", status="Recorded pilot replay / two Docker attempts"
    )
    save(key, result)
    print("Recorded pilot replay and Docker refinement passed")


if __name__ == "__main__":
    replay()
