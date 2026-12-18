"""Aggregate observations without converting missing token usage to zero."""

from statistics import median


def summarize(runs):
    if not runs:
        raise ValueError("No observations")
    n = len(runs)
    usage = [r.get("usage") or {} for r in runs]
    reported = sum(u.get("reported", 0) for u in usage)
    return {
        "incidents": n,
        **{
            key: sum(r[key] for r in runs) / n
            for key in ("cause_location", "applicable", "repaired", "seconds")
        },
        "median_seconds": median(r["seconds"] for r in runs),
        "requests": sum(u.get("requests", 0) for u in usage),
        "responses_with_usage": reported,
        "reported_tokens": sum(u.get("tokens", 0) for u in usage) if reported else None,
        "runs": runs,
    }
