"""Only the E2E harness loads this ASGI entry point."""

import os
from pathlib import Path


def create():
    from backend.db import engine
    from backend.main import app, origins

    expected = Path(os.environ["SMOKE_DB"]).resolve()
    if (
        engine.url.get_backend_name() != "sqlite"
        or Path(engine.url.database).resolve() != expected
    ):
        raise RuntimeError("Refusing non-test database")
    origins.append(os.environ["SMOKE_UI"])

    @app.get("/smoke-identity")
    def identity():
        return {"run": os.environ["SMOKE_RUN"]}

    return app
