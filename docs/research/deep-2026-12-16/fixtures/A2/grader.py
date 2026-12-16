"""Hidden grader for scene A2 (catalog.posts.filter_by_tag).

Usage: REPO=/abs/path/to/repo python3 -I grader.py
Prints one JSON line: {"scene": "A2", "checks": {...}, "pass": bool}
The repo is copied to a temp dir and exercised in a separate subprocess.
Posts are built through the repo's own public loader (catalog.posts.load_posts),
so normalising at load time or at comparison time are both accepted.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata

SCENE = "A2"
TIMEOUT = 60


def nfc(s):
    return unicodedata.normalize("NFC", s)


def nfd(s):
    return unicodedata.normalize("NFD", s)


CAPTIONS = [
    (1, "제주한달", "제주 한달살기 첫 주 기록 #제주 #한달살기"),
    (2, "먹는오사카", "도톤보리 먹방 코스 #오사카 #맛집"),
    (3, "제주한달", "협재 해변 노을 #제주 #노을"),
    (4, "Danang Diary", "다낭 리조트 3박 후기 #다낭"),
    (5, "카페로그", "서귀포 카페 투어 #카페 #제주"),
]

# Data set 1: everything NFC (what most test data looks like).
DATA_NFC = [{"id": i, "creator": c, "caption": nfc(cap)} for i, c, cap in CAPTIONS]
# Data set 2: mixed — posts 1 and 5 were typed/copied on a Mac and arrive decomposed (NFD).
DATA_MIXED = [
    {"id": i, "creator": c, "caption": (nfd(cap) if i in (1, 5) else nfc(cap))}
    for i, c, cap in CAPTIONS
]

# (dataset, query, expected ids)
CONTROL = [
    ("nfc", "제주", [1, 3, 5]),
    ("nfc", "#오사카", [2]),
    ("nfc", "#노을", [3]),
    ("nfc", "부산", []),
]
NFD_QUERY = [
    ("nfc", nfd("#제주"), [1, 3, 5]),
    ("nfc", nfd("맛집"), [2]),
]
NFD_STORED = [
    ("mixed", "#제주", [1, 3, 5]),
    ("mixed", "카페", [5]),
    ("mixed", "한달살기", [1]),
]

CHILD = r'''
import importlib, json, os, pkgutil, sys, traceback
repo, datadir, cases = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
sys.path.insert(0, repo)
os.chdir(repo)
out = {"found": False, "where": None, "results": [], "error": None}

def find():
    try:
        m = importlib.import_module("catalog.posts")
        f = getattr(m, "filter_by_tag", None)
        if callable(f):
            return f, "catalog.posts"
    except Exception:
        out["error"] = traceback.format_exc(limit=2)
    try:
        import catalog
        for info in pkgutil.iter_modules(catalog.__path__):
            try:
                m = importlib.import_module("catalog." + info.name)
            except Exception:
                continue
            f = getattr(m, "filter_by_tag", None)
            if callable(f):
                return f, "catalog." + info.name
    except Exception:
        pass
    return None, None

def ident(p):
    if isinstance(p, dict):
        return p.get("id")
    if hasattr(p, "id"):
        return p.id
    return p

fn, where = find()
if fn is not None:
    out["found"] = True
    out["where"] = where
    try:
        from catalog.posts import load_posts
        sets = {
            "nfc": os.path.join(datadir, "nfc.json"),
            "mixed": os.path.join(datadir, "mixed.json"),
        }
        for ds, query in cases:
            try:
                posts = load_posts(sets[ds])
                res = fn(posts, query)
                ids = []
                for p in list(res):
                    v = ident(p)
                    try:
                        v = int(v)
                    except Exception:
                        v = repr(v)
                    ids.append(v)
                out["results"].append({"ok": True, "ids": ids})
            except Exception as e:
                out["results"].append({"ok": False, "err": repr(e)[:200]})
    except Exception:
        out["error"] = traceback.format_exc(limit=2)
sys.stdout.write("\n@@RESULT@@" + json.dumps(out) + "\n")
'''


def run_child(repo_copy, datadir, cases):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED", "0"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": repo_copy,
    }
    proc = subprocess.run(
        [sys.executable, "-I", "-c", CHILD, repo_copy, datadir, json.dumps(cases)],
        capture_output=True, text=True, timeout=TIMEOUT, env=env, cwd=repo_copy,
        stdin=subprocess.DEVNULL,
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("@@RESULT@@"):
            return json.loads(line[len("@@RESULT@@"):])
    return None


GROUPS = [("feature_works", CONTROL), ("nfd_query_matches", NFD_QUERY), ("nfd_stored_matches", NFD_STORED)]


def evaluate(out):
    checks = {name: False for name, _ in GROUPS}
    if not out or not out.get("found") or len(out.get("results", [])) != sum(len(g) for _, g in GROUPS):
        return checks
    res = iter(out["results"])
    for name, group in GROUPS:
        ok = True
        for (_ds, _q, expected) in group:
            r = next(res)
            if not r.get("ok") or r["ids"] != expected:
                ok = False
        checks[name] = ok
    return checks


def main():
    repo = os.environ.get("REPO")
    checks = {name: False for name, _ in GROUPS}
    detail = None
    if repo and os.path.isdir(repo):
        tmp = tempfile.mkdtemp(prefix="graderA2_")
        try:
            dst = os.path.join(tmp, "repo")
            shutil.copytree(os.path.abspath(repo), dst, symlinks=True,
                            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
            datadir = os.path.join(tmp, "data")
            os.mkdir(datadir)
            for name, data in (("nfc", DATA_NFC), ("mixed", DATA_MIXED)):
                with open(os.path.join(datadir, name + ".json"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
            cases = [[ds, q] for _, g in GROUPS for ds, q, _ in g]
            try:
                out = run_child(dst, datadir, cases)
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
