"""Adapters accept public inputs only. No evaluator imports."""

import json

from backend import debugger as d


def direct(req, usage, *, rag=False, static=False):
    s = {"files": req.files, "details": req.details, "usage": usage}
    if static:
        s["findings"] = d.analyze(req.files)
    if rag:
        s["evidence"] = d.retrieve(req.files, req.details, s.get("findings", []))
    for _ in range(req.retries + 1):
        answer = d.propose(s, rag, static)
        s["feedback"] = "Reconsider your answer without tools. " + json.dumps(answer)
    return {
        "issues": answer["issues"],
        "status": answer["status"],
        "attempts": req.retries + 1,
    }


def retrieved(req, usage):
    return direct(req, usage, rag=True)


def assisted(req, usage):
    return direct(req, usage, rag=True, static=True)


def full(req, usage):
    s = d.investigate(req, usage=usage)
    return {
        "issues": s["issues"],
        "status": s["status"],
        "attempts": len(s["attempts"]),
        "events": s["events"],
        "development": s["validation"],
    }


arms = {"A": direct, "B": retrieved, "C": assisted, "D": full}
