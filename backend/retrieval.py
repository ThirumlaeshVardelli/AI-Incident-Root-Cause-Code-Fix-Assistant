import ast
import base64
import itertools
import json
import math
import os
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from langchain_openai import OpenAIEmbeddings

cases = json.loads(Path("evaluation/cases.json").read_text())


def clean(text):
    return re.sub(
        r"(?i)(?:bearer\s+|(?:password|secret|api[_-]?key|token)['\"]?\s*[:=]\s*|gh[porsu]_|github_pat_|gsk_|sk-)[^\s,]+",
        "[redacted]",
        text,
    )


def snapshot(data):
    if not data["url"]:
        root = Path("sample_repositories") / data["service"]
        if data["service"] not in [c["service"] for c in cases]:
            raise ValueError("Unknown sample")
        return {
            "files": {
                p.name: p.read_text()
                for p in root.iterdir()
                if p.suffix in (".py", ".md")
            },
            "commits": [],
        }
    with tempfile.TemporaryDirectory() as folder:
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP")
        }
        env.update(
            GIT_TERMINAL_PROMPT="0",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="http.followRedirects",
            GIT_CONFIG_VALUE_0="false",
        )
        if token := os.getenv("GITHUB_TOKEN"):
            env.update(
                GIT_CONFIG_COUNT="2",
                GIT_CONFIG_KEY_1="http.https://github.com/.extraheader",
                GIT_CONFIG_VALUE_1="Authorization: Basic "
                + base64.b64encode(("x-access-token:" + token).encode()).decode(),
            )

        def git(*args):
            return subprocess.run(
                ["git", *args],
                cwd=folder,
                env=env,
                timeout=45,
                capture_output=True,
                check=True,
            ).stdout

        git(
            "clone",
            "--bare",
            "--single-branch",
            "--no-tags",
            "--depth=5",
            "--branch",
            data["branch"],
            "--",
            data["url"],
            ".",
        )
        if (
            sum(p.stat().st_size for p in Path(folder).rglob("*") if p.is_file())
            > 30_000_000
        ):
            raise ValueError("Repository too large")
        files = {}
        for item in git("ls-tree", "-rlz", "HEAD").decode(errors="replace").split("\0"):
            if not item.startswith("100"):
                continue
            info, path = item.split("\t", 1)
            _, _, oid, size = info.split()
            if int(size) > 64000 or not re.fullmatch(
                r"[\w/-][\w./-]*\.(py|ts|tsx|js|jsx|java|cpp|cc|hpp|c|h|sql|go|md|toml|yaml|json)",
                path,
                re.ASCII,
            ):
                continue
            if any(x.startswith(".") or not x for x in path.split("/")) or re.search(
                r"(?i)secret|credential|password|private|token|node_modules|vendor|dist/|build/|lock\.|\.min\.|venv|__pycache__|generated|auth\.json",
                path,
            ):
                continue
            raw = git("cat-file", "blob", oid)
            try:
                source = raw.decode()
            except UnicodeError:
                continue
            if "\0" in source or clean(source) != source or "PRIVATE KEY" in source:
                continue
            files[path] = source
            if len(files) > 150 or sum(map(len, files.values())) > 500000:
                raise ValueError("Index limit exceeded")
        if not files:
            raise ValueError("No eligible files")
        return {
            "files": files,
            "commits": git("log", "--format=%h %cs").decode().splitlines(),
        }


def chunks(files):
    result = []
    for path, source in files.items():
        lines = source.splitlines()
        boundaries = {1: "module"}
        if path.endswith(".py"):
            try:
                for node in ast.parse(source).body:
                    if isinstance(
                        node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                    ):
                        boundaries[node.lineno] = node.name
                        if isinstance(node, ast.ClassDef):
                            for member in node.body:
                                if isinstance(
                                    member, (ast.FunctionDef, ast.AsyncFunctionDef)
                                ):
                                    boundaries[member.lineno] = (
                                        f"{node.name}.{member.name}"
                                    )
                    elif isinstance(node, (ast.Import, ast.ImportFrom)):
                        boundaries[node.lineno] = "import"
            except (SyntaxError, RecursionError):
                pass
        starts = sorted(boundaries) + [len(lines) + 1]
        for a, b in itertools.pairwise(starts):
            for start in range(a, b, 60):
                end = min(start + 59, b - 1)
                excerpt = "\n".join(lines[start - 1 : end])[:4000]
                result.append(
                    {
                        "path": path,
                        "start": start,
                        "end": start + excerpt.count("\n"),
                        "symbol": boundaries[a],
                        "text": excerpt,
                    }
                )
                if len(result) > 800:
                    raise ValueError("Too many chunks")
    return result


def tokens(s):
    return Counter(re.findall("[a-z0-9]+", s.lower()))


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b) or 1)


def embedding_endpoint():
    chat = os.environ["LLM_URL"].rstrip("/")
    url = (os.getenv("EMBED_URL") or chat).rstrip("/")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Trusted HTTPS embedding endpoint required")
    key = os.getenv("EMBED_KEY")
    if not key and url != chat:
        raise ValueError("Separate embedding endpoint requires EMBED_KEY")
    return url, key or os.environ["LLM_KEY"]


def search(files, query, remote=False, mode="hybrid"):
    docs = chunks(files)
    if not docs:
        return []
    q = tokens(query)
    corpus = [tokens(d["path"] + " " + d["text"]) for d in docs]
    df = Counter(t for words in corpus for t in words)
    n = len(docs)
    avg = sum(w.total() for w in corpus) / n or 1
    bm = [
        sum(
            math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            * w[t]
            * 2.2
            / (w[t] + 1.2 * (0.25 + 0.75 * w.total() / avg))
            for t in q
            if t in w
        )
        for w in corpus
    ]
    semantic = []
    if mode != "keyword" and (remote or mode == "semantic"):
        texts = [query] + [d["path"] + " " + d["text"] for d in docs]
        if os.getenv("EMBED_MODEL"):
            endpoint, credential = embedding_endpoint()
            provider = OpenAIEmbeddings(
                model=os.environ["EMBED_MODEL"],
                api_key=credential,
                base_url=endpoint,
                check_embedding_ctx_length=False,
                timeout=25,
                max_retries=1,
            )
            vectors = provider.embed_documents(texts)
        else:
            from .semantic import encode

            vectors = [encode(t) for t in texts]
        if len(vectors) != n + 1 or any(
            len(v) != len(vectors[0]) or not math.hypot(*v) for v in vectors
        ):
            raise ValueError("Invalid vectors")
        semantic = [cosine(vectors[0], v) for v in vectors[1:]]
    fused = [0.0] * n
    for scores in (bm, semantic):
        for rank, i in enumerate(
            sorted(range(len(scores)), key=scores.__getitem__, reverse=True), 1
        ):
            if scores[i] > 0:
                fused[i] += 1 / (10 + rank)
    for i, d in enumerate(docs):
        symbol = d["symbol"].lower()
        match = symbol not in {"module", "import"} and re.search(
            r"\b" + re.escape(symbol) + r"\b", query.lower()
        )
        lines = re.findall(
            re.escape(d["path"].split("/")[-1]) + r"""["']?(?:, line |:)(\d+)""", query
        )
        trace = any(d["start"] <= int(x) <= d["end"] for x in lines if len(x) < 9)
        hybrid = (
            fused[i] + 0.2 * trace + 0.12 * bool(match) + 0.04 * (d["path"] in query)
        )
        d.update(
            score=round(
                bm[i]
                if mode == "keyword"
                else semantic[i]
                if mode == "semantic"
                else hybrid,
                5,
            ),
            bm25=round(bm[i], 4),
            semantic=round(semantic[i], 4) if semantic else None,
            trace=trace,
        )
    return sorted(docs, key=lambda d: -d["score"])


def evaluate():
    ranks = []
    for case in cases:
        docs = search(snapshot(dict(case, url=""))["files"], case["query"])
        ranks.append(
            next(
                (
                    i
                    for i, d in enumerate(docs, 1)
                    if d["path"] == case["target"] and d["symbol"] == case["name"]
                ),
                0,
            )
        )
    n = len(ranks)
    return {
        "queries": n,
        "precision_at_1": ranks.count(1) / n,
        "recall_at_1": ranks.count(1) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
        "ranks": ranks,
    }
