import base64
import io
import re
import stat
import zipfile
from pathlib import PurePosixPath

from pydantic import Field

from .retrieval import clean, snapshot
from .schemas import Input

languages = {
    "py": "Python",
    "js": "JavaScript",
    "jsx": "JavaScript",
    "ts": "TypeScript",
    "tsx": "TypeScript",
    "java": "Java",
    "cpp": "C++",
    "cc": "C++",
    "hpp": "C++",
    "c": "C",
    "h": "C",
    "sql": "SQL",
}


def language(path):
    return languages.get(path.split(".")[-1].lower()) if "." in path else None


def safe(path):
    if len(path) > 200 or any(
        not re.fullmatch(r"[A-Za-z0-9_-][\w.-]*", p, re.ASCII)
        or p.endswith(".")
        or PurePosixPath(p).stem.lower() in {"aux", "nul", "con", "prn"}
        for p in path.split("/")
    ):
        raise ValueError("Unsafe source path")


def checked(files):
    if (
        not files
        or len(files) > 100
        or sum(len(x.encode()) for x in files.values()) > 400000
        or len({p.casefold() for p in files}) != len(files)
    ):
        raise ValueError("Select 1-100 distinct source files under 400 KB total")
    for p, s in files.items():
        safe(p)
        if (
            not language(p)
            or len(s.encode()) > 64000
            or "\0" in s
            or clean(s) != s
            or "PRIVATE KEY" in s
            or re.search(
                r"(?i)\b(?:AKIA[A-Z0-9]{16}|xox[baprs]-[\w-]{10,}|(?:postgres(?:ql)?|mysql|mongodb)://[^/\s]*:[^/\s]*@)",
                s,
            )
            or re.search(r"(?i)credential|secret|password", p)
        ):
            raise ValueError(
                "Remove credentials, unsupported files or sources over 64 KB"
            )
    return files


class Import(Input):
    title: str = "Import"
    service: str = "debug"
    archive: str = Field(default="", max_length=1400000)


def intake(data):
    if data.url:
        return checked(
            {
                p: s
                for p, s in snapshot(data.model_dump())["files"].items()
                if language(p)
            }
        )
    files = {}
    with zipfile.ZipFile(
        io.BytesIO(base64.b64decode(data.archive, validate=True))
    ) as z:
        if len(z.filelist) > 300 or sum(i.file_size for i in z.filelist) > 2000000:
            raise ValueError("Oversized archive")
        for i in z.filelist:
            path = i.filename.rstrip("/")
            if (
                "\\" in path
                or ":" in path
                or any(x in ("", ".", "..") for x in path.split("/"))
            ):
                raise ValueError("Unsafe archive path")
            if (
                stat.S_IFMT(i.external_attr >> 16)
                not in (0, stat.S_IFREG, stat.S_IFDIR)
                or i.flag_bits & 1
                or i.file_size > 150 * max(1, i.compress_size)
                or i.compress_type not in (0, 8)
            ):
                raise ValueError("Unsafe archive entry")
            if any(
                part.startswith(".") or part in ("node_modules", "venv", "__pycache__")
                for part in path.split("/")
            ):
                continue
            if language(i.filename):
                if i.filename in files or i.file_size > 64000:
                    raise ValueError("Invalid archive source")
                files[i.filename] = z.read(i).decode("utf-8-sig")
    # A common top-level directory is typical of exported ZIPs.
    roots = {p.partition("/")[0] for p in files}
    if (
        len(roots) == 1
        and all("/" in p for p in files)
        and any(test_path.split("/")[-1].startswith("test_") for test_path in files)
    ):
        files = {p.partition("/")[2]: s for p, s in files.items()}
    return checked(files)
