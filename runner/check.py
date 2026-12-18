import pathlib
import sys

import pytest

for path in pathlib.Path().rglob("*.py"):
    compile(path.read_bytes(), str(path), "exec")
sys.path.insert(0, "/work")
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "--tb=short", "-rA"]))
