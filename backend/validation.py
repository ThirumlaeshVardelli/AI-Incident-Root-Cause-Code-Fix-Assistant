import io
import os
import re
import subprocess
import tarfile
import time
import uuid

from .retrieval import clean


def limits():
    return {
        "cpu": max(0.2, min(2, float(os.getenv("RUN_CPU", "1")))),
        "memory": max(256, min(1024, int(os.getenv("RUN_MB", "512")))),
        "timeout": max(5, min(90, int(os.getenv("RUN_TIMEOUT", "30")))),
    }


def run(files):
    bundle = io.BytesIO()
    with tarfile.open(fileobj=bundle, mode="w") as archive:
        for path, source in files.items():
            if path.startswith("/") or "\\" in path or ".." in path.split("/"):
                raise ValueError("Invalid path")
            info = tarfile.TarInfo(path)
            data = source.encode()
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    name = "incident-" + uuid.uuid4().hex
    settings = limits()
    start = time.monotonic()
    command = [
        "docker",
        "run",
        "--pull=never",
        "--name",
        name,
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/work:rw,noexec,nosuid,nodev,size=32m,mode=1777",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
        "--user",
        "65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--cpus",
        str(settings["cpu"]),
        "--memory",
        str(settings["memory"]) + "m",
        "--log-driver=none",
        "incident-tests:local",
        "python",
        "-I",
        "-c",
        "import sys,tarfile,runpy; tarfile.open(fileobj=sys.stdin.buffer,mode='r|').extractall(filter='data'); runpy.run_path('/check.py')",
    ]
    try:
        from tempfile import TemporaryFile
        from threading import Thread

        with TemporaryFile() as source:
            source.write(bundle.getvalue())
            source.seek(0)
            with subprocess.Popen(
                command, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            ) as proc:
                tail = bytearray()

                def consume():
                    while data := proc.stdout.read(8192):
                        tail.extend(data)
                        del tail[:-65536]

                reader = Thread(target=consume, daemon=True)
                reader.start()
                try:
                    code = proc.wait(timeout=settings["timeout"])
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    reader.join(timeout=2)
                output = clean(tail.decode(errors="replace"))
    except subprocess.TimeoutExpired:
        output = "Container timed out"
        code = 124
    finally:
        subprocess.run(
            ["docker", "rm", "-f", name], check=False, capture_output=True, timeout=10
        )
    return {
        "code": code,
        "seconds": round(time.monotonic() - start, 2),
        "log": output,
        "passed": re.findall(r"^PASSED (.+)$", output, re.MULTILINE),
        "failed": re.findall(r"^FAILED (.+?)(?: - |$)", output, re.MULTILINE),
    }


def validate(files, patch):
    path = patch["path"]
    if files[path] != patch["original"] or patch["updated"] == files[path]:
        raise ValueError("Stale patch")
    before = run(files)
    after = run({**files, path: patch["updated"]})
    missing = sorted(
        (set(before["passed"]) | set(before["failed"])) - set(after["passed"])
    )
    blocked = None
    if before["code"] == 0:
        blocked = "Baseline passed. Add a test that reproduces the incident."
    elif before["code"] != 1 or not before["failed"]:
        blocked = "Baseline did not reproduce a test failure. Check runner and test collection."
    elif after["code"] in (124, 125, 126, 127):
        blocked = "Patched execution timed out or the container could not start."
    return {
        "blocked": blocked,
        "baseline": before,
        "patched": after,
        "regressions": sorted(set(before["passed"]) - set(after["passed"])),
        "verified": bool(
            before["code"] == 1
            and before["failed"]
            and after["code"] == 0
            and not missing
        ),
    }
