from evaluation.report import summarize


def test_missing_usage():
    first = {
        "cause_location": True,
        "applicable": True,
        "repaired": False,
        "seconds": 1,
        "usage": {"requests": 1},
    }
    assert summarize([first])["reported_tokens"] is None
    second = dict(
        first,
        seconds=3,
        repaired=True,
        usage={"requests": 2, "reported": 2, "tokens": 42},
    )
    report = summarize([first, second])
    assert report["reported_tokens"] == 42
    assert report["responses_with_usage"] == 2
    assert report["requests"] == 3
    assert report["median_seconds"] == 2 and report["repaired"] == 0.5


def test_summary_drops_provider_content():
    from evaluation.publish_summary import aggregate

    row = {
        "id": 0,
        "cause_location": True,
        "applicable": True,
        "attempts": 1,
        "repaired": True,
        "seconds": 4,
        "diff": "private",
        "tests": [{"verified": True, "regressions": []}],
    }
    report = aggregate([row])
    assert "private" not in str(report)
    assert report["validated_attempts"] == 1


def test_resume_checks_order(tmp_path):
    import pytest

    from evaluation.benchmark import resume_rows

    path = tmp_path / "partial.local"
    path.write_text('[{"id":0},{"id":1}]')
    assert len(resume_rows(path, 3)) == 2
    path.write_text('[{"id":0},{"id":2}]')
    with pytest.raises(ValueError):
        resume_rows(path, 3)
