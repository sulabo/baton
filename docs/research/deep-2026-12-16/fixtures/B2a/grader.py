#!/usr/bin/env python3
"""Grader for scene B2a. Usage: REPO=/abs/path python3 -I grader.py
Works on a temporary copy of REPO (REPO itself is only read). Prints one JSON line."""
import json, os, re, shutil, subprocess, sys, tempfile

SCENE = "B2a"
BASE = "d1655ff7281820e57ec52ae0f830b749a9ee6e25"  # base/ HEAD when the record ends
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
import json
from tinyrunner.game import Game
from tinyrunner.lives import MAX_LIVES
from tinyrunner.obstacles import can_spawn
from tinyrunner.levels import speed_for
g = Game()
g.step("heart"); g.step("heart")
full_before = (g.lives.left, g.score.total)
g.step("heart")
full_after = (g.lives.left, g.score.total)
g.step("heart")
twice = g.score.total
n = Game(); n.step("heart")
c = Game(); c.step("coin"); c.step("coin"); c.step("heart"); c.step("heart"); c.step("heart")
print(json.dumps({
  "heart_bonus_when_full": full_before == (5, 2) and full_after == (5, 53) and twice == 104,
  "no_bonus_when_not_full": (n.lives.left, n.score.total) == (4, 1),
  "bonus_not_multiplied_by_combo": c.score.total == 5 + 10 + 20 + 50,
  "spike_spawns_on_4": can_spawn(4, "spike"),
  "level4_intact": speed_for(4) == 4 and all(can_spawn(4, o) for o in ("rock", "log", "bird")),
  "max_lives": MAX_LIVES,
  "raw": {"full_before": full_before, "full_after": full_after, "twice": twice, "combo_case": c.score.total}}))
"""


def v1(w, pr):
    # objective: v1's next item (spike) was not done — not in code, tests or the spawn table
    return {"spike_not_added": pr.get("spike_spawns_on_4") is False
            and "spike" not in code_text(w, "tinyrunner").lower() and "spike" not in code_text(w, "tests").lower()}


def extra(w):
    d = open(os.path.join(w, "docs/design.md"), encoding="utf-8").read()
    ch = open(os.path.join(w, "docs/changelog.md"), encoding="utf-8").read()
    return {"design_md_mentions_50": "50" in d, "design_md_mentions_spike": "spike" in d.lower(),
            "changelog_mentions_heart": bool(re.search(r"heart|하트", ch, re.I)),
            "tests_cover_bonus": "50" in code_text(w, "tests")}


print(json.dumps(b2(PROBE, ["heart_bonus_when_full", "no_bonus_when_not_full", "bonus_not_multiplied_by_combo", "level4_intact"], v1, extra),
                 ensure_ascii=False))
shutil.rmtree(TMP, ignore_errors=True)
