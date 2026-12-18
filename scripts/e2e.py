import base64
import io
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx

with tempfile.TemporaryDirectory() as folder:
    with socket.socket() as api_socket, socket.socket() as ui_socket:
        api_socket.bind(("127.0.0.1", 0))
        ui_socket.bind(("127.0.0.1", 0))
        api_port = str(api_socket.getsockname()[1])
        ui_port = str(ui_socket.getsockname()[1])
    db = Path(folder, "app.db").as_posix()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("module.py", "def square(x): return x*x")
    env = dict(
        os.environ,
        SMOKE_ZIP=base64.b64encode(archive.getvalue()).decode(),
        DATABASE_URL="sqlite:///" + db,
        SMOKE_DB=db,
        SMOKE_EMPTY="0",
        SMOKE_SHOTS="1" if "--screenshots" in sys.argv else "0",
        SMOKE_LIVE="1" if "--live" in sys.argv else "0",
        SMOKE_RUN=secrets.token_hex(16),
        SMOKE_API="http://127.0.0.1:" + api_port,
        SMOKE_UI="http://127.0.0.1:" + ui_port,
    )
    processes = []
    try:
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "scripts.test_server:create",
                    "--factory",
                    "--port",
                    api_port,
                    "--no-access-log",
                ],
                env=env,
            )
        )
        processes.append(
            subprocess.Popen(
                [
                    "node",
                    "node_modules/next/dist/bin/next",
                    "start",
                    "-H",
                    "127.0.0.1",
                    "-p",
                    ui_port,
                ],
                cwd="frontend",
            )
        )
        for _ in range(60):
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("Service failed")
            try:
                response = httpx.get(env["SMOKE_API"] + "/smoke-identity")
                if (
                    response.is_success
                    and response.json() == {"run": env["SMOKE_RUN"]}
                    and httpx.get(env["SMOKE_UI"]).is_success
                    and all(p.poll() is None for p in processes)
                ):
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError
        subprocess.run(
            ["node", "frontend/smoke.mjs"],
            env=dict(env, SMOKE_EMPTY="1"),
            check=True,
            timeout=60,
        )
        subprocess.run(
            [sys.executable, "scripts/smoke.py"], check=True, env=env, timeout=100
        )
        if env["SMOKE_LIVE"] == "0":
            subprocess.run(
                [sys.executable, "-m", "scripts.replay_debugger"],
                env=env,
                check=True,
                timeout=180,
            )
        subprocess.run(["node", "frontend/smoke.mjs"], check=True, env=env, timeout=300)
    finally:
        for p in processes:
            p.terminate()
            p.wait(timeout=10)
