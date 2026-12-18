import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_policy():
    assert client.get("/health").is_success
    assert client.get("/evaluation").json()["queries"] == 6
    body = {"title": "issue", "service": "x", "url": "http://localhost/"}
    assert client.post("/incidents", json=body).status_code == 422
    body["url"] = "https://github.com/example/sample"
    key = client.post("/incidents", json=body).json()["id"]
    assert client.post(f"/incidents/{key}/investigate").status_code == 403


@pytest.mark.parametrize("sample", client.get("/samples").json())
def test_demo(sample):
    key = client.post("/incidents", json=sample).json()["id"]
    path = f"/incidents/{key}"
    assert client.post(path + "/index").json()["count"] >= 3
    assert (
        client.get(path + "/search", params={"q": sample["description"]}).json()[0][
            "path"
        ]
        == "service.py"
    )
    assert client.post(path + "/investigate").status_code == 202
    row = client.get(path).json()
    assert row["status"] == "Resolved", row["stages"]
    assert row["history"][0]["baseline"]["failed"]
    assert row["result"]["patch"]["diff"]
    assert client.post(path + "/decision?decision=Approved").is_success
    assert client.get("/metrics").json()["validated"] > 0
