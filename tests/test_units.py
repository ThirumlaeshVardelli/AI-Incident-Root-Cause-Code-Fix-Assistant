from types import SimpleNamespace

import pytest

from backend import retrieval, validation


def test_ast_boundaries():
    docs = retrieval.chunks(
        {"foo.py": "import os\nclass A:\n    pass\ndef first():\n    return 1"}
    )
    assert [(d["symbol"], d["start"], d["end"]) for d in docs] == [
        ("import", 1, 1),
        ("A", 2, 3),
        ("first", 4, 5),
    ]


def test_hybrid(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL", "fixture")
    monkeypatch.setenv("LLM_KEY", "")
    monkeypatch.setenv("LLM_URL", "https://example.invalid/v1")
    monkeypatch.delenv("EMBED_URL", raising=False)
    monkeypatch.setattr(
        retrieval,
        "OpenAIEmbeddings",
        lambda **kw: SimpleNamespace(
            embed_documents=lambda docs: [[1, 0], [0, 1], [1, 0]]
        ),
    )
    assert retrieval.search({"a.md": "x", "b.md": "y"}, "z", True)[0]["path"] == "b.md"


def test_regression(monkeypatch):
    results = iter(
        [
            {"code": 1, "failed": ["bug"], "passed": ["existing"]},
            {"code": 0, "passed": ["bug"]},
        ]
    )
    monkeypatch.setattr(validation, "run", lambda files: next(results))
    outcome = validation.validate(
        {"a": "x"}, {"path": "a", "original": "x", "updated": "y"}
    )
    assert not outcome["verified"]
    assert outcome["regressions"] == ["existing"]


def test_traversal():
    with pytest.raises(ValueError):
        validation.run({"../outside": "data"})


def test_redact():
    assert "sensitive" not in retrieval.clean("password=sensitive")


def test_stale():
    with pytest.raises(ValueError):
        validation.validate({"a": "x"}, {"path": "a", "original": "z", "updated": "y"})
