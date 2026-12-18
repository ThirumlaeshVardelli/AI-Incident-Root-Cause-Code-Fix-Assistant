"""Exercise both local HTTP services with an isolated test database."""

import os

import httpx

assert "Tracepoint" in httpx.get(os.environ["SMOKE_UI"], timeout=30).text
with httpx.Client(base_url=os.environ["SMOKE_API"], timeout=60) as client:
    assert client.get("/smoke-identity").json() == {"run": os.environ["SMOKE_RUN"]}
    assert client.get("/health").json() == {"status": "ok"}
    sample = client.get("/samples").json()[0]
    key = client.post("/incidents", json=sample).json()["id"]
    path = f"/incidents/{key}"
    assert client.post(path + "/investigate").status_code == 202
    with client.stream("GET", path + "/events") as stream:
        for line in stream.iter_lines():
            if line:
                print("SSE event received")
    row = client.get(path).json()
    assert row["status"] == "Resolved", row["stages"]
    assert client.get("/metrics").json()["validated"] >= 1
    print("HTTP smoke passed")
