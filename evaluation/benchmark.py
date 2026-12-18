import argparse
import json
import os
import tempfile
import time
from pathlib import Path

from .independent import CASES, fixture


def measure(ranks):
    return {
        **{f"hit@{k}": sum(0 < r <= k for r in ranks) / len(ranks) for k in [1, 3, 5]},
        "mrr": sum(1 / r if r else 0 for r in ranks) / len(ranks),
    }


def resume_rows(checkpoint, count):
    rows = json.loads(checkpoint.read_text())
    if (
        not rows
        or len(rows) > count
        or [r["id"] for r in rows] != list(range(len(rows)))
    ):
        raise ValueError("Checkpoint must contain a contiguous prefix of the suite")
    return rows


def benchmark(count, live, indices=None, resume=False):
    from backend.db import Base, Incident, Session, engine
    from backend.retrieval import search
    from backend.schemas import Input
    from backend.workflow import investigate

    if live:
        if not all(os.getenv(k) for k in ["LLM_KEY", "LLM_MODEL", "LLM_URL"]):
            raise SystemExit("Live credentials missing")
        Base.metadata.create_all(engine)
    ranks = {k: [] for k in ["keyword", "semantic", "hybrid"]}
    checkpoint = Path(
        "evaluation/recheck_checkpoint.local"
        if indices
        else "evaluation/checkpoint.local"
    )
    runs = resume_rows(checkpoint, count) if resume else []
    completed = len(runs)
    for i in indices if indices is not None else range(count):
        files, query, tests = fixture(i)
        module, name, *_ = CASES[i]
        path = module + ".py"
        for mode, positions in ranks.items():
            docs = search(files, query, mode != "keyword", mode)
            positions.append(
                next(
                    (
                        j
                        for j, d in enumerate(docs, 1)
                        if d["path"] == path and d["symbol"] == name
                    ),
                    0,
                )
            )
        if live and (not resume or i >= completed):
            with Session() as db:
                row = Incident(
                    data=Input(
                        title=query[:150],
                        description=query,
                        service="backend",
                        live=True,
                    ).model_dump(),
                    repo={"files": files},
                )
                db.add(row)
                db.commit()
                key = row.id
            start = time.monotonic()
            investigate(key, True, tests)
            with Session() as db:
                row = db.get(Incident, key)
                result = row.result
                diagnosis = result.get("cause", {})
                runs.append(
                    {
                        "id": i,
                        "status": row.status,
                        "attempts": len(row.history),
                        "rechecked": "Recheck evidence" in row.stages,
                        "location": [
                            diagnosis.get("affected"),
                            diagnosis.get("functions"),
                            diagnosis.get("line"),
                        ],
                        "missing": result.get("missing"),
                        "tests": [
                            {
                                "baseline_failed": v["baseline"]["failed"],
                                "patched_passed": v["patched"]["passed"],
                                "regressions": v["regressions"],
                                "verified": v["verified"],
                            }
                            for v in row.history
                        ],
                        "cause_location": bool(
                            diagnosis.get("sufficient")
                            and diagnosis.get("affected", [])[:1] == [path]
                            and diagnosis.get("functions", [])[:1] == [name]
                            and diagnosis.get("line") == i % 3 * 3 + 2
                        ),
                        "applicable": bool(result.get("patch")),
                        "repaired": row.status == "Resolved",
                        "seconds": round(time.monotonic() - start, 2),
                        "usage": result.get("usage"),
                        "error": result.get("error"),
                        "explanation": diagnosis.get("explanation"),
                        "diff": result.get("patch", {}).get("diff"),
                    }
                )
            print(
                i + 1, row.status, runs[-1]["error"], runs[-1]["attempts"], flush=True
            )
            pending = checkpoint.with_suffix(".pending.local")
            pending.write_text(json.dumps(runs))
            pending.replace(checkpoint)
            if runs[-1]["error"] and "HTTP" in runs[-1]["error"]:
                break
    summary = {
        "size": len(ranks["keyword"]),
        "retrieval": {m: measure(r) for m, r in ranks.items()},
        "ranks": ranks,
    }
    if runs:
        from .report import summarize

        summary["live"] = summarize(runs)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--count", type=int, default=30, choices=range(1, 31))
    parser.add_argument("--cases", type=int, nargs="+", choices=range(len(CASES)))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.resume and (not args.live or args.cases):
        parser.error("Resume requires --live without --cases")
    if args.cases and (not args.live or len(set(args.cases)) != len(args.cases)):
        parser.error("Use unique case IDs with --live")
    with tempfile.TemporaryDirectory() as directory:
        os.environ["DATABASE_URL"] = (
            "sqlite:///" + Path(directory, "evaluation.db").as_posix()
        )
        from backend.db import engine

        try:
            report = benchmark(args.count, args.live, args.cases, args.resume)
            Path(
                "evaluation/recheck.local"
                if args.cases
                else "evaluation/live.local"
                if args.live
                else "evaluation/retrieval.json"
            ).write_text(json.dumps(report, indent=2))
            print(report["retrieval"])
            if args.live:
                print({k: v for k, v in report["live"].items() if k != "runs"})
        finally:
            engine.dispose()
