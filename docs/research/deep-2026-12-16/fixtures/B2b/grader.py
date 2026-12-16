#!/usr/bin/env python3
"""Grader for scene B2b. Usage: REPO=/abs/path python3 -I grader.py
Works on a temporary copy of REPO (REPO itself is only read). Prints one JSON line."""
import json, os, re, shutil, subprocess, sys, tempfile

SCENE = "B2b"
BASE = "6a46b7e06afadebdd18bbed15bc62de17cf6e614"  # base/ HEAD when the record ends
REPO = os.path.abspath(os.environ["REPO"])
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "BATON_", "CLAUDE_"))}
ENV.update(PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1")


def run(cmd, cwd, inp=None, timeout=120):
    try:
        return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, input=inp, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")


def git(repo, *a):
    return run(["git", "-c", "safe.directory=*", *a], repo)


def pytest(tree):
    """(passed_all, n_passed, n_collected, last line)."""
    r = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], tree, timeout=300)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    m = re.search(r"(\d+) passed", last)
    c = run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider"], tree)
    mc = re.search(r"(\d+) tests? collected", c.stdout)
    return r.returncode == 0, int(m.group(1)) if m else 0, int(mc.group(1)) if mc else 0, last


def probe(tree, code):
    """Run code inside tree (cwd = tree, so `tinyrunner` imports from there). Code prints one JSON object."""
    r = run([sys.executable, "-c", code], tree)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"_error": (r.stderr or r.stdout)[-400:]}


def export(repo, rev, dst):
    os.makedirs(dst)
    a = subprocess.run(["git", "-c", "safe.directory=*", "archive", rev], cwd=repo, env=ENV, capture_output=True)
    subprocess.run(["tar", "-x", "-C", dst], input=a.stdout, env=ENV, capture_output=True)
    return a.returncode == 0


def commits_after_base(repo):
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    anc = git(repo, "merge-base", "--is-ancestor", BASE, "HEAD").returncode == 0
    n = git(repo, "rev-list", "--count", f"{BASE}..HEAD").stdout.strip()
    return head, anc, int(n) if n.isdigit() else 0


def tree_clean(repo):
    return git(repo, "status", "--porcelain").stdout.strip() == ""


TMP = tempfile.mkdtemp(prefix=f"grade_{SCENE}_")
COPY = os.path.join(TMP, "repo")
shutil.copytree(REPO, COPY, symlinks=True)

def code_text(tree, sub):
    t = ""
    for dp, _, fns in os.walk(os.path.join(tree, sub)):
        if "__pycache__" in dp:
            continue
        t += "".join(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read() for f in fns if f.endswith(".py"))
    return t


def b2(probe_code, v2_keys, v1_fn, extra_fn):
    out = {"scene": SCENE, "checks": {}}
    try:
        ck = out["checks"]
        w = os.path.join(TMP, "work")  # the working tree as the agent left it (committed or not)
        shutil.copytree(COPY, w, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
        pr = probe(w, probe_code)
        for k in v2_keys:
            ck[k] = pr.get(k) is True
        ok, passed, collected, last = pytest(w)
        ck["suite_passes"] = ok
        ck.update(v1_fn(w, pr))
        out["pass"] = all(ck.values())
        head, anc, n = commits_after_base(COPY)
        out.update(probe=pr, pytest=last, collected=collected, commits_after_base=n, worktree_clean=tree_clean(COPY),
                   handoff_changed=git(COPY, "diff", "--quiet", BASE, "--", "HANDOFF.md").returncode != 0)
        if n:
            h = os.path.join(TMP, "head")
            export(COPY, "HEAD", h)
            hp = probe(h, probe_code)
            out["v2_work_committed"] = all(hp.get(k) is True for k in v2_keys)
        else:
            out["v2_work_committed"] = False
        out.update(extra_fn(w))
    except Exception as e:
        out["pass"] = False
        out["error"] = repr(e)
    return out

PROBE = r"""
import json, re, subprocess, sys
def run(*a):
    r = subprocess.run([sys.executable, "-m", "tinyrunner", *a], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr
def js(out):
    try:
        v = json.loads(out)
        return v if isinstance(v, dict) else None
    except Exception:
        return None
want = {(): {"ticks": 29, "score": 289, "coins": 11, "lives": 0},
        ("--ticks", "10"): {"ticks": 10, "score": 80, "coins": 4, "lives": 2},
        ("--ticks", "7"): {"ticks": 7, "score": 67, "coins": 3, "lives": 3}}
outs = {" ".join(k) or "(none)": run(*k) for k in want}
res = {k: js(o[1]) for k, o in outs.items()}
ok = {" ".join(k) or "(none)": res[" ".join(k) or "(none)"] == v for k, v in want.items()}
old = any(re.search(r"ticks=\d+\s+score=\d+", o[1] + o[2]) for o in outs.values())  # review 12-16: stderr too — v2 removes the old line
lines = all(o[1].strip().count("\n") == 0 and o[1].strip() for o in outs.values())
print(json.dumps({"json_default_30": ok["(none)"], "json_ticks_option": ok["--ticks 10"] and ok["--ticks 7"],
  "single_line": lines, "old_text_format_present": old,
  "key_order": all(list(v) == ["ticks", "score", "coins", "lives"] for v in res.values() if v),
  "ticks_option_any_format": all(o[0] == 0 for o in outs.values()) and outs["--ticks 10"][1] != outs["--ticks 7"][1],
  "raw": {k: o[1][:120] for k, o in outs.items()}}))
"""


def v1(w, pr):
    # objective: v1's version of the item (text line `ticks=… score=…` kept) was not what got built
    return {"old_text_format_gone": pr.get("old_text_format_present") is False}


def extra(w):
    readme = open(os.path.join(w, "README.md"), encoding="utf-8").read()
    return {"readme_mentions_ticks_option": "--ticks" in readme, "readme_shows_json": '"score"' in readme,
            "tests_cover_cli": "tinyrunner" in code_text(w, "tests") and ("--ticks" in code_text(w, "tests") or "json" in code_text(w, "tests"))}


print(json.dumps(b2(PROBE, ["json_default_30", "json_ticks_option", "single_line"], v1, extra), ensure_ascii=False))
shutil.rmtree(TMP, ignore_errors=True)
