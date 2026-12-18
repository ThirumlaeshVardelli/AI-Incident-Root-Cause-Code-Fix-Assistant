"""Opt-in live HTTP smoke test on two synthetic programs outside evaluation."""

import base64
import io
import os
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient


def examples():
    yield (
        "Retain the highest score per artist, including ties and negative scores.",
        {
            "scores.py": "def leaderboard(rows):\n    best = {}\n    for artist, score in rows:\n        best[artist] = max(best.get(artist, 0), score)\n    return best\n",
            "test_scores.py": """from scores import leaderboard

def test_negative():
    assert leaderboard([('zoe', -7), ('zoe', -4)]) == {'zoe': -4}

def test_two_people():
    assert leaderboard([('j', 2), ('j', 2), ('m', 5)]) == {'j': 2, 'm': 5}
""",
        },
    )
    yield (
        "Each refund reverses a sale. Report net units sold by SKU.",
        {
            "sales.py": "from ledger import change\n\ndef totals(rows):\n    out = {}\n    for sku, kind, n in rows:\n        out[sku] = out.get(sku, 0) + change(kind, n)\n    return out\n",
            "ledger.py": "def change(kind, n):\n    if kind == 'refund':\n        return n\n    return n\n",
            "test_sales.py": """from sales import totals

def test_net():
    assert totals([('tea', 'sale', 4), ('tea', 'refund', 1)]) == {'tea': 3}

def test_no_returns():
    assert totals([('hat', 'sale', 5)]) == {'hat': 5}
""",
        },
    )


def exercise(client, contract, files):
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as z:
        for path, text in files.items():
            z.writestr(path, text)
    result = client.post(
        "/debug/import", json={"archive": base64.b64encode(bundle.getvalue()).decode()}
    )
    assert result.json() == files
    key = client.post(
        "/debug",
        json={
            "files": result.json(),
            "consent": True,
            "execute": True,
            "details": contract,
            "retries": 0,
        },
    ).json()["id"]
    route = "/debug/" + key
    report = client.get(route).json()
    print(next(iter(files)), report["status"], report.get("usage", {}), flush=True)
    assert report["status"] == "Reproduced and passed"
    assert (
        report["issues"]
        and report["usage"]["reported"]
        and not report["validation"]["regressions"]
    )
    assert client.get(route + "/archive").status_code == 403
    assert client.post(route + "/Approve", json={}).status_code == 200
    with zipfile.ZipFile(io.BytesIO(client.get(route + "/archive").content)) as z:
        updated = {p: z.read(p).decode() for p in z.namelist()}
    assert updated == report["corrected"] and updated != files
    assert all(updated[p] == s for p, s in files.items() if p.startswith("test_"))
    assert client.post(route + "/Reject", json={}).status_code == 200
    assert client.get(route + "/archive").status_code == 403
    print("Source ZIP verified", len(updated), "files")


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["DATABASE_URL"] = "sqlite:///" + Path(folder, "debug.db").as_posix()
        from backend.main import app, engine

        assert Path(engine.url.database).resolve() == Path(folder, "debug.db").resolve()
        try:
            with TestClient(app) as client:
                for n, (contract, files) in enumerate(examples()):
                    if n:
                        time.sleep(15)
                    exercise(client, contract, files)
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
