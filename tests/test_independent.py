from backend.retrieval import search
from backend.validation import run
from evaluation.independent import CASES, fixture


def test_reference_contracts():
    before = {}
    after = {}
    for i, (module, name, _, old, fix, *_) in enumerate(CASES):
        files, _, tests = fixture(i)
        path = module + ".py"
        key = f"scenario{i}"
        before[key + ".py"] = files[path]
        after[key + ".py"] = files[path].replace(
            f"def {name}(x):\n    return {old}\n", f"def {name}(x):\n    return {fix}\n"
        )
        before["gateway.py"] = after["gateway.py"] = files["gateway.py"]
        before[f"test_{key}.py"] = after[f"test_{key}.py"] = tests[
            "test_contract.py"
        ].replace(f"from {module} import", f"from {key} import")
    initial = run(before)
    repaired = run(after)
    assert len(initial["failed"]) == 30 and len(initial["passed"]) == 30, initial[
        "log"
    ][-1200:]
    assert repaired["code"] == 0 and len(repaired["passed"]) == 60, repaired["log"][
        -1200:
    ]


def test_trace_rerank():
    files = {"main.py": "def first():\n    pass\ndef second():\n    pass"}
    d = search(files, 'File "main.py", line 4')[0]
    assert d["symbol"] == "second" and d["trace"]
