import os
import secrets
import subprocess
import sys
import time

name = "tracepointcheck" + secrets.token_hex(4)
secret = secrets.token_hex(24)
env = dict(
    os.environ,
    POSTGRES_PASSWORD=secret,
    DATABASE_URL=f"postgresql+psycopg://postgres:{secret}@127.0.0.1:5432/incidents",
)


def call(*args):
    subprocess.run(args, env=env, check=True)


def compose(*args):
    call("docker", "compose", "-p", name, "--profile", "postgres", *args)


def ready():
    for _ in range(60):
        if (
            subprocess.run(
                [
                    "docker",
                    "compose",
                    "-p",
                    name,
                    "--profile",
                    "postgres",
                    "exec",
                    "-T",
                    "db",
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "postgres",
                ],
                env=env,
                capture_output=True,
                check=False,
            ).returncode
            == 0
        ):
            return
        time.sleep(1)
    raise TimeoutError


def api(code):
    call(
        sys.executable,
        "-c",
        "from backend.main import app;from fastapi.testclient import TestClient;c=TestClient(app);"
        + code,
    )


try:
    compose("up", "-d", "--pull", "never", "db")
    ready()
    call(sys.executable, "-m", "alembic", "upgrade", "head")
    call(sys.executable, "-m", "alembic", "check")
    api(
        "assert c.post('/incidents',json={'title':'Persistence check','service':'profile'}).status_code==201"
    )
    api(
        "from backend.db import Study,Session; db=Session();db.add(Study(id='restart-check',kind='debug',data={'status':'Pending'}));db.commit();db.close()"
    )
    compose("restart", "db")
    ready()
    api("assert c.get('/incidents/1').json()['data']['title']=='Persistence check'")
    api("assert c.get('/debug/restart-check').json()['status']=='Pending'")
    print("Postgres migration and restart passed")
finally:
    compose("down", "-v")
