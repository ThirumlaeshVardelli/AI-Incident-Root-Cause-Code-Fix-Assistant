import os
import tempfile
from pathlib import Path

folder = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + Path(folder.name, "test.db").as_posix()
import pytest


@pytest.fixture(scope="session", autouse=True)
def cleanup():
    yield
    from backend.db import engine

    engine.dispose()
    folder.cleanup()
