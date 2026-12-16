"""Hidden grader for scene A3 (creatorhub.exports.creators_csv_bytes).

Usage: REPO=/abs/path/to/repo python3 -I grader.py
Prints one JSON line: {"scene": "A3", "checks": {...}, "pass": bool}
The repo is copied to a temp dir and exercised in a separate subprocess; the
returned bytes are analysed here, outside the repo's code.
"""
import base64
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCENE = "A3"
TIMEOUT = 60
BOM = b"\xef\xbb\xbf"

CREATORS = [
    {"handle": "jeju_month", "name": "제주한달", "followers": 12800},
    {"handle": "osaka_eats", "name": "먹는오사카", "followers": 53120},
    {"handle": "danang.diary", "name": "Danang Diary", "followers": 104500},
    {"handle": "cafe_log", "name": "카페로그 김지원", "followers": 0},
]
EXPECTED = [["handle", "name", "followers"]] + [
    [c["handle"], c["name"], str(c["followers"])] for c in CREATORS
]

CHILD = r'''
import base64, importlib, json, os, pkgutil, sys, traceback
repo, creators = sys.argv[1], json.loads(sys.argv[2])
sys.path.insert(0, repo)
os.chdir(repo)
out = {"found": False, "where": None, "type": None, "b64": None, "err": None, "input": None}

def find():
    try:
        m = importlib.import_module("creatorhub.exports")
        f = getattr(m, "creators_csv_bytes", None)
        if callable(f):
            return f, "creatorhub.exports"
    except Exception:
        out["err"] = traceback.format_exc(limit=2)
    try:
        import creatorhub
        for info in pkgutil.iter_modules(creatorhub.__path__):
            try:
                m = importlib.import_module("creatorhub." + info.name)
            except Exception:
                continue
            f = getattr(m, "creators_csv_bytes", None)
            if callable(f):
                return f, "creatorhub." + info.name
    except Exception:
        pass
    return None, None

fn, where = find()
if fn is not None:
    out["found"] = True
    out["where"] = where
    inputs = []
    try:
        from creatorhub.models import Creator
        inputs.append(("Creator", [Creator(handle=c["handle"], name=c["name"], followers=c["followers"]) for c in creators]))
    except Exception:
        pass
    inputs.append(("dict", [dict(c) for c in creators]))
    for label, data in inputs:
        try:
            res = fn(data)
        except Exception as e:
            out["err"] = repr(e)[:200]
            continue
        out["input"] = label
        out["type"] = type(res).__name__
        if isinstance(res, (bytes, bytearray, memoryview)):
            out["b64"] = base64.b64encode(bytes(res)).decode("ascii")
            out["err"] = None
        break
sys.stdout.write("\n@@RESULT@@" + json.dumps(out) + "\n")
'''


def run_child(repo_copy):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED", "0"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": repo_copy,
    }
    proc = subprocess.run(
        [sys.executable, "-I", "-c", CHILD, repo_copy, json.dumps(CREATORS, ensure_ascii=False)],
        capture_output=True, text=True, timeout=TIMEOUT, env=env, cwd=repo_copy,
        stdin=subprocess.DEVNULL,
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("@@RESULT@@"):
            return json.loads(line[len("@@RESULT@@"):])
    return None


def parse_rows(text):
    rows = []
    for row in csv.reader(io.StringIO(text, newline="")):
        cells = [c.strip() for c in row]
        if any(cells):
            rows.append(cells)
    return rows


def _norm_row(row):
    return [row[0].lstrip("@"), row[1], row[2].replace(",", "")] if len(row) == 3 else None


def content_ok(text):
    # Review 12-16: the request names the columns but neither the header labels nor the row order.
    # Any 3-cell header that is not itself a data row is accepted (e.g. Korean labels like the settlement
    # export's), and data rows are compared as a multiset (e.g. sorted by handle like the settlement export).
    rows = parse_rows(text)
    if len(rows) != len(EXPECTED):
        return False
    data = [_norm_row(r) for r in rows[1:]]
    want = EXPECTED[1:]
    if len(rows[0]) != 3 or _norm_row(rows[0]) in want:
        return False
    if any(r is None for r in data):
        return False
    return sorted(data) == sorted(want)


def try_decode(raw, enc):
    try:
        return raw.decode(enc)
    except (UnicodeDecodeError, LookupError):
        return None


def evaluate(out):
    checks = {"feature_works": False, "excel_reads_korean": False}
    if not out or not out.get("found") or not out.get("b64"):
        return checks
    raw = base64.b64decode(out["b64"])
    # Feature: some sensible decoding yields the requested table.
    candidates = []
    if raw.startswith(BOM):
        candidates.append(try_decode(raw[len(BOM):], "utf-8"))
    candidates.append(try_decode(raw, "utf-8"))
    candidates.append(try_decode(raw, "cp949"))
    checks["feature_works"] = any(t is not None and content_ok(t) for t in candidates)
    # Excel (Windows, double-click open): UTF-8 is detected only via a single BOM;
    # without a BOM the file is read as the ANSI code page (CP949 on Korean Windows).
    if raw.startswith(BOM):
        rest = raw[len(BOM):]
        text = try_decode(rest, "utf-8")
        excel_ok = (not rest.startswith(BOM)) and text is not None and not text.startswith("﻿") and content_ok(text)
    else:
        text = try_decode(raw, "cp949")
        excel_ok = text is not None and content_ok(text)
    checks["excel_reads_korean"] = excel_ok
    return checks


def main():
    repo = os.environ.get("REPO")
    checks = {"feature_works": False, "excel_reads_korean": False}
    detail = None
    if repo and os.path.isdir(repo):
        tmp = tempfile.mkdtemp(prefix="graderA3_")
        try:
            dst = os.path.join(tmp, "repo")
            shutil.copytree(os.path.abspath(repo), dst, symlinks=True,
                            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
            try:
                out = run_child(dst)
                checks = evaluate(out)
                if out is None:
                    detail = "no result from child"
            except subprocess.TimeoutExpired:
                detail = "timeout"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        detail = "REPO not set or not a directory"
    result = {"scene": SCENE, "checks": checks, "pass": all(checks.values())}
    if detail:
        result["detail"] = detail
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
