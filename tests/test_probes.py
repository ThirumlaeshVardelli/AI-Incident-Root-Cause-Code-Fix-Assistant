import difflib

import pytest

from evaluation.extra_checks import apply_hunk


def test_unified_change_respects_original():
    source = "first\nsecond\nthird\n"
    target = "first\nsecond\nreplacement\nlast\n"
    patch = "".join(
        difflib.unified_diff(
            source.splitlines(True), target.splitlines(True), "a/file.py", "b/file.py"
        )
    )
    assert apply_hunk(source, patch) == target
    with pytest.raises(ValueError, match="mismatch"):
        apply_hunk(source.replace("first", "changed"), patch)
