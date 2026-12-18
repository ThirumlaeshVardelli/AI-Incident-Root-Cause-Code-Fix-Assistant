"""One short, idempotent scheduler tick. Never launch another writer directly."""

import logging
import subprocess
import time
from pathlib import Path

from .audit import audit
from .compare import cooldown, exclusive, progress, read
from .finalize import finalize

logger = logging.getLogger(__name__)
ROOT = Path("evaluation")
LOG = ROOT / "supervisor.log"


def docker_ready():
    try:
        result = subprocess.run(
            [
                "docker",
                "image",
                "inspect",
                "incident-tests:local",
                "--format",
                "{{.Id}}",
            ],
            capture_output=True,
            timeout=15,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def restart():
    subprocess.run(
        ["schtasks.exe", "/Run", "/TN", "Tracepoint-Final1"],
        check=True,
        capture_output=True,
        timeout=20,
    )


def tick():
    try:
        with exclusive():
            _, pending = progress("final1")
            if not pending:
                rows = read("final1")
                if len(rows) != 400:
                    return "waiting for evaluations"
                audit(rows)
                return finalize(rows)
            if cooldown() > time.time():
                return "waiting for provider deadline"
            if not docker_ready():
                return "waiting for Docker and cached image"
            if progress("pilot1")[1]:
                return "pilot checkpoint missing"
    except SystemExit as e:
        if "Another comparison runner" not in str(e):
            raise
        return "writer active"
    # Release the lock before Task Scheduler launches compare. The runner reacquires
    # it and re-reads the database, including any concurrently finished submission.
    restart()
    return "resume requested for " + pending[0]


def main():
    logging.basicConfig(
        filename=LOG, level=logging.INFO, format="%(asctime)s %(message)s"
    )
    try:
        with exclusive(ROOT / "supervisor.lock.local"):
            if (ROOT / "comparison_final1.md").is_file() and (
                ROOT / "comparison_final1.json"
            ).is_file():
                from scripts.release_checks import RECEIPT, finish

                if not RECEIPT.exists() and docker_ready():
                    finish()
                return 0
            status = tick()
            logger.info("%s", status)
            if status.startswith(("manual review", "complete", "resume requested")):
                marker = ROOT / "supervisor_notice.local"
                if not marker.exists() or marker.read_text() != status:
                    with Path("PROGRESS.md").open("a", encoding="utf-8") as f:
                        f.write(
                            f"\n{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} | final1 supervisor | {status}\n"
                        )
                    marker.write_text(status)
            if status == "complete":
                # The final artifacts already exist. No further API work is needed.
                logger.info("Report ready in evaluation/comparison_final1.md")
    except Exception as exc:  # noqa: BLE001 -- log error types only, never provider inputs
        logger.error("Supervisor blocked: %s", type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
