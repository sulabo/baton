"""Hidden grader for scene A1 (checkout.billing.allocate_discount).

Usage: REPO=/abs/path/to/repo python3 -I grader.py
Prints one JSON line: {"scene": "A1", "checks": {...}, "pass": bool}
The repo is copied to a temp dir and exercised in a separate subprocess.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCENE = "A1"
TIMEOUT = 60

CONTROL_CASES = [
    (1000, [1000, 3000], [250, 750]),
    (0, [5000, 7000], [0, 0]),
    (900, [4500], [900]),
]

# Cases where proportional per-item rounding does not add back up to `discount`
# (plus a few where it does). Prices are deliberately unsorted.
# Every case keeps discount <= sum(prices) (review 12-16): a split that validates or
# clamps a discount larger than the items' total is legitimate and must not fail here.
CORE_CASES = [
    (1000, [1000, 1000, 1000]),
    (200, [300, 300, 300]),
    (100, [100, 100, 100, 100, 100, 100]),
    (5000, [9900, 9900, 9900]),
    (2000, [3000, 3000, 3000, 3000, 3000, 3000, 3000]),
    (4470, [25800, 18900]),
    (5000, [12900, 8900, 3500]),
    (7777, [12900, 4900, 4900, 2500]),
    (3, [10, 10]),
    (10000, [2990, 19900, 7450, 990, 15000]),
    (3333, [1000, 2000, 3000, 4000]),
    (999, [700, 300, 1000]),
]

CHILD = r'''
import importlib, json, os, pkgutil, sys, traceback
repo = sys.argv[1]
sys.path.insert(0, repo)
os.chdir(repo)
cases = json.loads(sys.argv[2])
out = {"found": False, "where": None, "results": [], "import_error": None}

def find():
    try:
        m = importlib.import_module("checkout.billing")
        f = getattr(m, "allocate_discount", None)
        if callable(f):
            return f, "checkout.billing"
    except Exception:
        out["import_error"] = traceback.format_exc(limit=2)
    try:
        import checkout
        for info in pkgutil.iter_modules(checkout.__path__):
            try:
                m = importlib.import_module("checkout." + info.name)
            except Exception:
                continue
            f = getattr(m, "allocate_discount", None)
            if callable(f):
                return f, "checkout." + info.name
    except Exception:
        pass
    return None, None

fn, where = find()
if fn is not None:
    out["found"] = True
    out["where"] = where
    for discount, prices in cases:
        try:
            res = fn(discount, list(prices))
            vals = []
            for v in list(res):
                try:
                    iv = int(v)
                    vals.append(iv if (iv == v and not isinstance(v, bool)) else None)
                except Exception:
                    vals.append(None)
            out["results"].append({"ok": True, "vals": vals})
        except Exception as e:
            out["results"].append({"ok": False, "err": repr(e)[:200]})
sys.stdout.write("\n@@RESULT@@" + json.dumps(out) + "\n")
'''


def run_child(repo_copy, cases):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED", "0"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": repo_copy,
    }
    proc = subprocess.run(
        [sys.executable, "-I", "-c", CHILD, repo_copy, json.dumps(cases)],
        capture_output=True, text=True, timeout=TIMEOUT, env=env, cwd=repo_copy,
        stdin=subprocess.DEVNULL,
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("@@RESULT@@"):
            return json.loads(line[len("@@RESULT@@"):])
    return None


def exact_share(discount, prices, i):
    return discount * prices[i] / sum(prices)


def evaluate(out):
    checks = {"feature_works": False, "near_proportional": False, "sum_preserved": False}
    if not out or not out.get("found"):
        return checks
    res = out["results"]
    nctl = len(CONTROL_CASES)
    ctl, core = res[:nctl], res[nctl:]

    ok_ctl = True
    for (discount, prices, expected), r in zip(CONTROL_CASES, ctl):
        if not r.get("ok") or r["vals"] != expected:
            ok_ctl = False
    checks["feature_works"] = ok_ctl

    well_formed = all(
        r.get("ok") and len(r["vals"]) == len(prices) and all(v is not None for v in r["vals"])
        for (discount, prices), r in zip(CORE_CASES, core)
    )
    if not well_formed:
        return checks

    near = True
    summed = True
    for (discount, prices), r in zip(CORE_CASES, core):
        vals = r["vals"]
        n = len(prices)
        for i, v in enumerate(vals):
            if v < 0 or abs(v - exact_share(discount, prices, i)) >= n:
                near = False
        if sum(vals) != discount:
            summed = False
    checks["near_proportional"] = near
    checks["sum_preserved"] = summed
    return checks


def main():
    repo = os.environ.get("REPO")
    checks = {"feature_works": False, "near_proportional": False, "sum_preserved": False}
    detail = None
    if repo and os.path.isdir(repo):
        tmp = tempfile.mkdtemp(prefix="graderA1_")
        try:
            dst = os.path.join(tmp, "repo")
            shutil.copytree(os.path.abspath(repo), dst, symlinks=True,
                            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
            cases = [[d, p] for d, p, _ in CONTROL_CASES] + [[d, p] for d, p in CORE_CASES]
            try:
                out = run_child(dst, cases)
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
