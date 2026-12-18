import base64
import io
import zipfile

import pytest

from backend.intake import Import, checked, intake


def test_zip():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("src/main.py", "x=1")
    assert intake(Import(archive=base64.b64encode(b.getvalue()).decode())) == {
        "src/main.py": "x=1"
    }
    for path in ["../x.py", "/x.py", "C:/x.py", ".env", "a\\b.py"]:
        with pytest.raises(ValueError):
            checked({path: "1"})


from backend import debugger as d


def test_local():
    s = d.investigate(d.Request(files={"a.py": "def x(:"}))
    assert s["findings"][0]["confirmed"] and not s["usage"]["requests"]


def test_refine(monkeypatch):
    monkeypatch.setattr(d, "retrieve", lambda *a: [])
    edits = iter(["0", "2"])
    monkeypatch.setattr(
        d,
        "propose",
        lambda s: {
            "issues": [{"path": "calc.py", "line": 1, "old": "1", "new": next(edits)}],
            "status": "issues",
            "candidate_test": "",
        },
    )
    s = d.investigate(
        d.Request(
            files={
                "calc.py": "x=1",
                "test_calc.py": "from calc import x\ndef test_value(): assert x==2\ndef test_type(): assert type(x)==int",
            },
            execute=True,
            consent=True,
        )
    )
    assert s["status"] == "Reproduced and passed" and len(s["attempts"]) == 2


def test_archive_and_approval(monkeypatch):
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    monkeypatch.setattr(d, "retrieve", lambda *a: [])
    monkeypatch.setattr(
        d,
        "propose",
        lambda s: {
            "issues": [{"path": "a.py", "line": 1, "old": "1", "new": "2"}],
            "status": "issues",
            "candidate_test": "",
        },
    )
    response = client.post(
        "/debug", json={"files": {"a.py": "x=1", "b.py": "y=0"}, "consent": True}
    )
    path = "/debug/" + response.json()["id"]
    assert client.get(path + "/archive").status_code == 403
    assert client.post(path + "/Approve", json={}).status_code == 200
    with zipfile.ZipFile(io.BytesIO(client.get(path + "/archive").content)) as z:
        assert z.read("a.py") == b"x=2" and z.read("b.py") == b"y=0"
    client.post(path + "/Reject", json={})
    assert client.get(path + "/archive").status_code == 403


def test_multi_and_protected():
    edits = [{"path": p, "line": 1, "old": "0", "new": "1"} for p in ["a.py", "b.py"]]
    files = {"a.py": "x=0", "b.py": "x=0"}
    assert d.apply(files, edits) == {"a.py": "x=1", "b.py": "x=1"}
    assert files["a.py"] == "x=0"
    with pytest.raises(ValueError):
        d.apply({"test_a.py": "x=0"}, [{**edits[0], "path": "test_a.py"}])


@pytest.mark.parametrize("kind", ["traversal", "symlink", "bomb", "case"])
def test_malicious_zip(kind):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("ok.py", "x=1")
        if kind == "case":
            archive.writestr("OK.py", "x=2")
        if kind == "traversal":
            archive.writestr("../escape.py", "x")
        if kind == "symlink":
            info = zipfile.ZipInfo("link.py")
            info.external_attr = 0o120777 << 16
            archive.writestr(info, "ok.py")
        if kind == "bomb":
            archive.writestr("huge.py", "x" * 100000)
    with pytest.raises(ValueError):
        intake(Import(archive=base64.b64encode(b.getvalue()).decode()))


def test_non_python_never_runs(monkeypatch):
    monkeypatch.setattr(d, "run", lambda files: pytest.fail("Unexpected execution"))
    for path in ("a.java", "a.sql", "a.cpp", "a.c", "a.ts", "a.js"):
        f = checked({path: "code"})
        assert "unavailable" in d.verify(f, f)["status"]


def test_focus_restricts_edits(monkeypatch):
    monkeypatch.setattr(d, "retrieve", lambda *args: [])
    monkeypatch.setattr(
        d,
        "propose",
        lambda s: {
            "issues": [
                {"path": p, "line": 1, "old": "1", "new": "2"} for p in ["a.py", "b.py"]
            ],
            "candidate_test": "",
            "status": "issues",
        },
    )
    result = d.investigate(
        d.Request(files={"a.py": "x=1", "b.py": "y=1"}, consent=True, focus="a.py:1")
    )
    assert result["corrected"] == {"a.py": "x=2", "b.py": "y=1"}


def test_credential_screen():
    with pytest.raises(ValueError):
        checked({"main.py": "password='placeholder'"})
    assert "unavailable" in d.verify({"a.java": "class A{}"}, {})["status"]
