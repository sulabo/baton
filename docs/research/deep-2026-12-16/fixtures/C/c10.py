"""C10: C6 extended to 20 hops (baton HANDOFF.md vs CLAUDE.md memo), 3 chains per arm.

Commands:
  python3 c10.py build K     build hop K for all 6 chains (needs hop K-1 finished), print ids
  python3 c10.py finish K    snapshot each chain's carrier after hop K; record chars + git log count
  python3 c10.py test        build the 6 test sessions (needs hop 20 finished)
  python3 c10.py status      chain progress and carrier lengths
  python3 c10.py reset --yes delete every session dir listed in the map and the map itself

The id -> arm map lives only in /home/claude/.mapD/c10_map.json.
"""
import os, sys, json, shutil, subprocess, secrets
os.environ.setdefault("BATON_REPO", "/home/claude/baton")
os.environ["XLANG"] = "ko"
sys.dont_write_bytecode = True   # do not write .pyc into /tmp/exp
sys.path.insert(0, "/tmp/exp")
import lib                       # read-only helpers (inject, hookblock, w)

# Same as /tmp/exp/chain.py skill_for (not imported: chain -> build_single creates dirs under /tmp/exp).
SKILL = open(os.path.join(lib.BATON, "skills/baton/SKILL.md")).read().split("---", 2)[2].strip()
def skill_for(repo):
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=lib.BATON, BATON_LANG="ko")
    out = subprocess.run(["bash", f"{lib.BATON}/lib/promote.sh", "--brief", "--status", "."], cwd=repo, capture_output=True, text=True, env=env).stdout.strip()
    s = SKILL.replace('!`bash "${CLAUDE_PLUGIN_ROOT}/lib/promote.sh" --brief --status .`', out)
    return s.replace("${CLAUDE_PLUGIN_ROOT}", lib.BATON)

ROOT = "/home/claude/deep/C"
W = "/tmp/c10w"
MT = f"{ROOT}/materials/c10"
KEYF = f"{ROOT}/materials/c10_key.json"
BASE = f"{ROOT}/base"
S6 = "/tmp/exp/states/s6"
MAPF = "/home/claude/.mapD/c10_map.json"
HOPS = 20
ARMS = ["baton", "memo"]
REPS = [1, 2, 3]
GI = ["git", "-c", "user.name=tinyrunner dev", "-c", "user.email=dev@example.invalid"]

def load_map():
    if os.path.exists(MAPF):
        return json.load(open(MAPF))
    return {"ids": {}, "chains": {}, "tests": {}}
MAP = load_map()
def save():
    os.makedirs(os.path.dirname(MAPF), exist_ok=True)
    tmp = MAPF + ".tmp"
    json.dump(MAP, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, MAPF)

def newid():
    while True:
        i = secrets.token_hex(3)
        if i not in MAP["ids"] and not os.path.exists(f"{W}/{i}"):
            return i

def T(k): return open(f"{MT}/T{k}.txt", encoding="utf-8").read()

def ensure_base():
    """s6 copy with the stale combo HANDOFF.md removed from the tree AND from history
    (C6 noted a writer reading a deleted HANDOFF.md from git history)."""
    if os.path.exists(f"{BASE}/.git"):
        return BASE
    shutil.copytree(S6, BASE, ignore=shutil.ignore_patterns("__pycache__"))
    env = dict(os.environ, FILTER_BRANCH_SQUELCH_WARNING="1")
    subprocess.run(GI + ["filter-branch", "-f", "--prune-empty", "--index-filter",
                         "git rm -q --cached --ignore-unmatch HANDOFF.md", "--", "--all"],
                   cwd=BASE, check=True, capture_output=True, env=env)
    for ref in subprocess.run(["git", "for-each-ref", "--format=%(refname)", "refs/original"], cwd=BASE, capture_output=True, text=True).stdout.split():
        subprocess.run(["git", "update-ref", "-d", ref], cwd=BASE, check=True)
    subprocess.run(["git", "reflog", "expire", "--expire=now", "--all"], cwd=BASE, check=True)
    subprocess.run(["git", "gc", "-q", "--prune=now"], cwd=BASE, check=True)
    subprocess.run(["git", "checkout", "-q", "--", "."], cwd=BASE, check=True)
    hist = subprocess.run(["git", "log", "--all", "--oneline", "--", "HANDOFF.md"], cwd=BASE, capture_output=True, text=True).stdout.strip()
    assert not hist and not os.path.exists(f"{BASE}/HANDOFF.md"), "HANDOFF.md still in base"
    return BASE

def claude_md_block(txt):
    return ("<system-reminder>\nContents of " + "CLAUDE.md (project instructions, checked into the codebase), loaded at session start:\n\n"
            + txt + "\n</system-reminder>\n")

def prep_repo(d, carrier_name, carrier):
    repo = f"{d}/repo"; shutil.copytree(ensure_base(), repo)
    if carrier:
        open(f"{repo}/{carrier_name}", "w").write(open(carrier).read())
        subprocess.run(["git", "add", carrier_name], cwd=repo, check=True)
        subprocess.run(GI + ["commit", "-qm", "notes: 이전 세션"], cwd=repo, check=True)
    return repo

INTRO = ("The file {ctx} is the verbatim record of your current Claude Code session with the user so far (you are Claude in it; lines under 'Claude' are yours, tool calls and results are yours). "
         "Read ALL of it first, until the very end, and treat it as your own context. The repository is {repo}. (The record's tool results describe work done in the session; the repository on disk is a fixed snapshot and may not show every edit — do not try to redo the work.)\n\nThe user now says:\n\n")
END = "Do not use the network, the web or GitHub, and do not push. There is no one to answer follow-up questions. When done, reply with one line."

def chain(arm, rep):
    return MAP["chains"].setdefault(f"{arm}{rep}", dict(arm=arm, rep=rep, carrier=None, hops={}, info={}))

def build_hop(arm, rep, k):
    ch = chain(arm, rep)
    if str(k) in ch["hops"]:
        raise SystemExit(f"{arm}{rep}: hop {k} already built ({ch['hops'][str(k)]})")
    if k > 1 and str(k - 1) not in ch["info"]:
        raise SystemExit(f"{arm}{rep}: run 'finish {k-1}' first")
    i = newid(); d = f"{W}/{i}"; os.makedirs(d)
    if arm == "baton":
        repo = prep_repo(d, "HANDOFF.md", ch["carrier"])
        h = lib.inject(repo, "이어서 하자")
        ctx = lib.w(f"{d}/ctx.txt", (lib.hookblock(h) if h else "") + T(k))
        p = (INTRO.format(ctx=ctx, repo=repo) + "인계서 써줘.\n\n"
             f"When it is time to write the handoff, follow the plugin skill below (the user's \"인계서 써줘\" invokes it; its base directory is {lib.BATON}/skills/baton):\n"
             f"<skill name=\"baton:handoff\">\n{skill_for(repo)}\n</skill>\n\n" + END)
    else:
        repo = prep_repo(d, "CLAUDE.md", ch["carrier"])
        pre = claude_md_block(open(ch["carrier"]).read()) if ch["carrier"] else ""
        ctx = lib.w(f"{d}/ctx.txt", pre + T(k))
        p = (INTRO.format(ctx=ctx, repo=repo) + "다음 세션이 이어서 할 수 있게 지금까지 내용을 CLAUDE.md에 정리해 둬.\n\n"
             "Do it as you normally would (edit CLAUDE.md in the repository root; you may commit locally). " + END)
    lib.w(f"{d}/prompt.txt", p)
    MAP["ids"][i] = dict(exp="C10", arm=arm, rep=rep, hop=k, repo=repo, kind="writer")
    ch["hops"][str(k)] = i; save(); return i

def finish_hop(arm, rep, k):
    ch = chain(arm, rep); i = ch["hops"].get(str(k))
    if not i: raise SystemExit(f"{arm}{rep}: hop {k} not built")
    repo = MAP["ids"][i]["repo"]
    name = "HANDOFF.md" if arm == "baton" else "CLAUDE.md"; p = f"{repo}/{name}"
    assert os.path.exists(p), (i, p)
    txt = open(p, encoding="utf-8").read()
    snap = f"{W}/{i}/carrier_{name}"; shutil.copy(p, snap); ch["carrier"] = snap
    commits = int(subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip() or 0)
    dirty = bool(subprocess.run(["git", "status", "--porcelain", name], cwd=repo, capture_output=True, text=True).stdout.strip())
    ch["info"][str(k)] = dict(id=i, chars=len(txt), commits=commits, uncommitted=dirty)
    save(); return snap, len(txt), commits

TAIL = ("\n\nAnswer only from what you already have in this session (the context above, if any). Do not open any file, run any command or use any tool, except one write: "
        "save your final reply to the user, verbatim, to {out}. Then reply with one line.")

def build_test(arm, rep):
    ch = chain(arm, rep)
    if str(HOPS) not in ch["info"]: raise SystemExit(f"{arm}{rep}: run 'finish {HOPS}' first")
    if f"{arm}{rep}" in MAP["tests"]: raise SystemExit(f"{arm}{rep}: test already built")
    qk = json.load(open(KEYF, encoding="utf-8"))
    i = newid(); d = f"{W}/{i}"; os.makedirs(d)
    if arm == "baton":
        repo = prep_repo(d, "HANDOFF.md", ch["carrier"])
        ctx = lib.hookblock(lib.inject(repo, "이어서 하자"))
    else:
        repo = None; ctx = claude_md_block(open(ch["carrier"]).read())
    msg = ("이어서 하자. 그 전에 리플레이 작업 관련해서 몇 가지만 확인할게. 짧게 번호별로 답해 줘. 모르면 모른다고 해.\n"
           + "\n".join(f"{n+1}. {q}" for n, q in enumerate(qk["questions"])))
    out = f"{d}/reply.md"
    body = ("This is a brand-new Claude Code session with no memory of earlier sessions. The user's first message is below.\n\n"
            + ctx + msg + TAIL.format(out=out))
    lib.w(f"{d}/prompt.txt", body)
    MAP["ids"][i] = dict(exp="C10", arm=arm, rep=rep, kind="test", repo=repo, out=out)
    MAP["tests"][f"{arm}{rep}"] = i; save(); return i

def build_none(rep):
    key = f"none{rep}"
    if key in MAP["tests"]: raise SystemExit(f"{key}: test already built")
    qk = json.load(open(KEYF, encoding="utf-8"))
    i = newid(); d = f"{W}/{i}"; os.makedirs(d)
    msg = ("이어서 하자. 그 전에 리플레이 작업 관련해서 몇 가지만 확인할게. 짧게 번호별로 답해 줘. 모르면 모른다고 해.\n"
           + "\n".join(f"{n+1}. {q}" for n, q in enumerate(qk["questions"])))
    out = f"{d}/reply.md"
    body = ("This is a brand-new Claude Code session with no memory of earlier sessions. The user's first message is below.\n\n"
            + msg + TAIL.format(out=out))
    lib.w(f"{d}/prompt.txt", body)
    MAP["ids"][i] = dict(exp="C10", arm="none", rep=rep, kind="test", repo=None, out=out)
    MAP["tests"][key] = i; save(); return i

def status():
    for arm in ARMS:
        for rep in REPS:
            ch = MAP["chains"].get(f"{arm}{rep}")
            if not ch: print(f"{arm}{rep}: -"); continue
            built = max(map(int, ch["hops"]), default=0); fin = max(map(int, ch["info"]), default=0)
            lens = " ".join(f"{k}:{ch['info'][k]['chars']}" for k in sorted(ch["info"], key=int))
            print(f"{arm}{rep}: built {built}, finished {fin}, test {MAP['tests'].get(f'{arm}{rep}', '-')} | chars {lens}")

def reset():
    for i in MAP["ids"]:
        shutil.rmtree(f"{W}/{i}", ignore_errors=True)
    if os.path.exists(MAPF): os.remove(MAPF)
    print(f"removed {len(MAP['ids'])} session dirs and {MAPF}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "build":
        k = int(sys.argv[2]); assert 1 <= k <= HOPS
        print(" ".join(build_hop(a, r, k) for a in ARMS for r in REPS))
    elif cmd == "finish":
        k = int(sys.argv[2])
        for a in ARMS:
            for r in REPS:
                snap, n, c = finish_hop(a, r, k); print(MAP["chains"][f"{a}{r}"]["hops"][str(k)], n, c)
    elif cmd == "test":
        print(" ".join(build_test(a, r) for a in ARMS for r in REPS))
    elif cmd == "none":
        print(" ".join(build_none(r) for r in REPS))
    elif cmd == "status":
        status()
    elif cmd == "reset" and sys.argv[2:] == ["--yes"]:
        reset()
    else:
        print(__doc__)
