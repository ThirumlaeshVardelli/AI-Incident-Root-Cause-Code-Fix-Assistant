"""Local post-report verification. Never invokes the live provider or publishes."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("evaluation")
RECEIPT = ROOT / "final_checks.local"


def commands():
    py = sys.executable
    npm = "npm.cmd" if os.name == "nt" else "npm"
    return [
        ("ruff", [py, "-m", "ruff", "check"]),
        (
            "backend",
            [
                py,
                "-m",
                "pytest",
                "tests",
                "--disable-plugin-autoload",
                "-q",
                "--tb=short",
            ],
        ),
        *[
            (name, [npm, "--prefix", "frontend", "run", name])
            for name in ("lint", "typecheck", "build")
        ],
        ("browser", [py, "scripts/e2e.py"]),
        (
            "private files",
            [
                "git",
                "check-ignore",
                ".env",
                "incidents.db",
                "evaluation/assessment_final1.local",
                "evaluation/comparison_final1.json",
            ],
        ),
    ]


def verify():
    env = {
        **os.environ,
        "LLM_KEY": "",
        "GITHUB_TOKEN": "",
        "EMBED_MODEL": "",
        "LLM_URL": "",
        "LLM_MODEL": "",
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    result = {}
    with (ROOT / "final_checks.log").open("a", encoding="utf-8") as log:
        for name, args in commands():
            print(datetime.now(UTC).isoformat(), name, file=log, flush=True)
            try:
                proc = subprocess.run(
                    args, capture_output=True, timeout=480, env=env, check=False
                )
                log.write((proc.stdout + proc.stderr).decode(errors="replace"))
                result[name] = proc.returncode == 0
                if name == "private files":
                    result[name] = set(proc.stdout.decode().splitlines()) == set(
                        args[2:]
                    )
            except (OSError, subprocess.TimeoutExpired) as error:
                result[name] = False
                print(type(error).__name__, file=log)
            if name == "build" and not result[name]:
                break
    return result


def finish():
    if RECEIPT.exists():
        return
    result = verify()
    status = "passed" if all(result.values()) else "requires attention"
    record = {"utc": datetime.now(UTC).isoformat(), "status": status, "checks": result}
    tmp = RECEIPT.with_suffix(".pending.local")
    tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
    tmp.replace(RECEIPT)
    with Path("PROGRESS.md").open("a", encoding="utf-8") as log:
        log.write(f"\n{record['utc']} | Post-report verification {status} | {result}\n")


if __name__ == "__main__":
    raise SystemExit(0 if all(verify().values()) else 1)
