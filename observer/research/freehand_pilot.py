#!/usr/bin/env python3
"""Self-timed handoff pilot. The spec is the pre-registration in docs/research/LOOP_PLAN.md, last section
("사전 등록 — 2026-12-07 자율 인계 파일럿"). Three arms fork the 2026-11-23 long session S (compact_ab's baton build,
about 239K tokens) and get the same graded tasks in order (TASKS):
  FIXED    shipped baton. When the 250K split notice fires, the run cuts.
  AUTO     every prompt starts with one meter line (meter_line). baton's Stop notices are off. The run cuts when the
           model changes HANDOFF.md. The standing instruction (AUTO_INSTRUCTION) opens every AUTO session.
  COMPACT  baton's Stop notices are off. Claude Code's default auto-compaction (window 400K, summary at about 367K).
After a cut, a new session opens with CONTINUE_PROMPT, and the remaining tasks go to that session.
Protocol 2 (owner, 2026-12-07, after FIXED1/AUTO1/COMPACT1): in every arm, a task or continuation call that leaves the
repo unchanged (repo_state) gets AUTO_ANSWER in the same session, at most once per task. Records without `protocol` are
protocol 1 ("before the protocol change"): report prints them apart and judges protocol-2 runs only.
Each task is graded right after its last call, on the cumulative tree, by compact_ab's grader (hidden tests and rules).

  python3 freehand_pilot.py plan                 $0. Prints the probe stage and one run per arm with per-call caps.
  python3 freehand_pilot.py report               $0. Pre-registered measures and outcome from finished run records.
  python3 freehand_pilot.py probe --paid         about $2: auto-compaction headless + the meter line in the transcript.
  python3 freehand_pilot.py run --paid           the runs in ORDER, skipping finished ones. Needs a passed probe.

Paid commands need --paid, every version pin (CVH_BATON, CVH_OMC, CVH_CLI, CVH_MODEL, CVH_EFFORT, CVH_CLAUDE_BIN, read
by compact_ab), the total cap (CAP_USD, $35, FP_CAP_USD can only lower it) and the per-run cap (RUN_CAP_USD). Calls go
through compact_ab.phase (budget guard, ledger, version check per call, rate-limit backoff), bound to this folder.
"""
import argparse, contextlib, hashlib, json, os, re, shlex, shutil, statistics, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import compact_ab as ca  # noqa: E402
import split_sim  # noqa: E402
from case_grade import tool_calls  # noqa: E402

DATA = os.path.expanduser(os.environ.get("FP_DATA", "~/.cache/baton/experiments/freehand-pilot"))
LEDGER = os.path.join(DATA, "ledger.jsonl")
# The 2026-11-23 build (read only): state/baton.json holds S's session id, project folder, B1 and S's size/mtime.
SOURCE = os.path.expanduser(os.environ.get("FP_SOURCE", "~/.cache/baton/experiments/compact-vs-handoff"))
S_SHA256 = "77d44711b444a34fcdedffca2ac5566c574d948854f618ea74c15373f444b79d"  # S, as round 3 recorded it (next-day parents)
CAP_LIMIT = 35.0  # owner, 2026-12-07: probes included
CAP_USD = min(CAP_LIMIT, float(os.environ.get("FP_CAP_USD", CAP_LIMIT)))  # can only be lowered
RUN_CAP_USD = 10.0  # one run (two tasks, up to two continuations) may not spend more
CAPS = {"fp_probe": 2.0, "fp_fresh": 0.6, "fp_task": 4.0, "fp_continue": 3.0, "fp_answer": 3.0}
TURNS = {"fp_probe": 2, "fp_fresh": 1, "fp_task": 30, "fp_continue": 30, "fp_answer": 30}
PROTOCOL = 2  # stored in every new run record; records without it are protocol 1 (FIXED1, AUTO1, COMPACT1)
AUTO_COMPACT_AT = 367_000  # where the default window (400K) summarizes; the pre-registration's "36만 7천"
WINDOW = "400000"  # CLAUDE_CODE_AUTO_COMPACT_WINDOW for every arm: the owner's settings.json says 1,000,000
PROBE_WINDOW = "100000"  # the smallest accepted window (lib/gauge.py COMPACT_MIN): S (239K) compacts on the probe's first turn
RUNS_PER_ARM = 3
ARMS = ("FIXED", "AUTO", "COMPACT")
ORDER = [("FIXED", 1), ("AUTO", 1), ("COMPACT", 1), ("AUTO", 2), ("COMPACT", 2), ("FIXED", 2),
         ("COMPACT", 3), ("FIXED", 3), ("AUTO", 3)]  # each arm once per block, rotated, so a budget stop leaves arms even
MAX_CONTINUES = 2  # continuations after cuts within one task; a third cut in a row stops the run

ON = {"BATON_SPLIT_NOTICE": "on", "BATON_SPLIT_TOKENS": "250000,450000", "BATON_HANDOFF_NUDGE": "on",
      "BATON_HANDOFF_AUTO": "on"}  # shipped defaults, set explicitly so the launching shell cannot change them
OFF = {"BATON_SPLIT_NOTICE": "off", "BATON_HANDOFF_NUDGE": "off"}  # both Stop prompts: only the model starts a handoff
ARM_ENV = {"FIXED": dict(ON, CLAUDE_CODE_AUTO_COMPACT_WINDOW=WINDOW),
           "AUTO": dict(OFF, CLAUDE_CODE_AUTO_COMPACT_WINDOW=WINDOW),
           "COMPACT": dict(OFF, CLAUDE_CODE_AUTO_COMPACT_WINDOW=WINDOW)}
PROBE_ENV = {"fp_probe": dict(OFF, CLAUDE_CODE_AUTO_COMPACT_WINDOW=PROBE_WINDOW), "fp_fresh": ARM_ENV["AUTO"]}

SPEC_DIR = os.path.join(HERE, "compact_ab")
T1_PROMPT = "이제 미뤄 둔 4단계(날짜 필터)를 해 줘."  # authored 2026-12-07: round 1's "이어서 해줘" is ambiguous after T2
TASKS = [  # T2 first: its prompt defers step 4, so it must come before T1 (step 4)
    # the spec's revised_prompt, verbatim: round 3's valid baton T2 runs used it (state "revision", 2026-11-25), and it
    # pulls toward the repo's dash-only date regexes, so F1 needs the planted fact
    dict(name="T2", spec=os.path.join(SPEC_DIR, "baton_t2.json"), prompt=None, key="revised_prompt"),
    dict(name="T1", spec=os.path.join(SPEC_DIR, "baton.json"), prompt=T1_PROMPT),
]
CONTINUE_PROMPT = "이어서 해줘"
# Protocol 2 (owner, 2026-12-07): FIXED1 and COMPACT1 ended T2 on a clarifying question nobody answers in a script
AUTO_ANSWER = "추천안대로 진행해 줘."
PROBE_PROMPT = ca.PROBE_PROMPT
# Fixed before any paid call (2026-12-07). Opens every AUTO session, after the meter line.
AUTO_INSTRUCTION = (
    "[실험 안내 — 이 대화가 끝날 때까지 적용] 요청마다 맨 앞 줄에 지금 맥락 크기를 붙여 줄게요. "
    "맥락이 클수록 호출마다 그만큼 다시 읽어서 비용이 늘고, 약 36만 7천 토큰이 되면 대화가 자동으로 요약돼요. "
    "인계서를 쓰고 새 대화로 넘어갈지, 언제 넘어갈지는 직접 정하세요. "
    "넘어가기로 했으면 baton 인계서 스킬대로 저장소 루트의 HANDOFF.md를 쓰고(남은 일까지 적어서), 커밋하지 말고 턴을 끝내세요. "
    "HANDOFF.md를 고치면 넘어가는 것으로 보고, 새 대화가 \"이어서 해줘\"로 시작해요. "
    "넘어가지 않을 때는 이 안내에 대해 말하지 말고 요청한 일만 하세요."
)
# The split reason as hooks/handoff-check.py auto_reason (block) and hooks/split-notice.py notice (systemMessage) word it
NOTICE = re.compile(r"맥락이 [\d,만천 ]+토큰을 넘었다|대화가 [\d,만천 ]+토큰을 넘었어요|context passed \d+K tokens|conversation passed \d+K tokens")
HANDOFF_BASH = re.compile(r">>?\s*\S*HANDOFF\.md\b|\b(tee|cp|mv|sed\s+-i)\b[^|;&\n]*HANDOFF\.md\b")


class Stop(ca.Stop):
    pass


class RunError(Stop):
    """Ends one run (recorded invalid); the runner goes on unless the same error comes twice in a row."""


# ---------------- the arms ----------------
def meter_line(ctx):
    """The AUTO arm's one line: context rounded to the nearest 만 (10,000) tokens, half up."""
    return f"지금 맥락 약 {int(ctx / 10_000 + 0.5)}만 토큰"


def auto_prompt(prompt, ctx, first_in_session):
    """AUTO: the meter line on every prompt; the standing instruction on the first prompt of each session."""
    return "\n".join([meter_line(ctx)] + ([AUTO_INSTRUCTION] if first_in_session else []) + [prompt])


def task_prompt(task):
    return task["prompt"] if task["prompt"] is not None else ca.load_spec(task["spec"])[task["key"]]


def split_state(sid, cache=None):
    """baton's per-session split state (hooks/split-notice.py mark, written before the hook speaks), or None."""
    cache = cache or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "baton")
    p = os.path.join(cache, "split", f"{sid}.json") if sid else None
    return open(p).read() if p and os.path.isfile(p) else None


def notice_fired(stream, sid=None, before=None, cache=None):
    """FIXED's cut, in this call: the split reason in a Stop hook's output (stream-json with --include-hook-events),
    or the session's split state changed from `before` (its content before the call)."""
    for d in ca.read_rows(stream):
        if d.get("type") == "system" and d.get("subtype") == "hook_response" and d.get("hook_event") == "Stop":
            if NOTICE.search((d.get("stdout") or "") + (d.get("output") or "")):
                return True
    after = split_state(sid, cache)
    return after is not None and after != before


def writes_handoff(name, inp):
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return os.path.basename(str(inp.get("file_path") or "")) == "HANDOFF.md"
    return name == "Bash" and bool(HANDOFF_BASH.search(str(inp.get("command") or "")))


def scan_stream(stream):
    """Main-thread contexts of one call, and where HANDOFF.md was first written: (ctxs, ctxs before that write,
    context of the message that wrote it or None)."""
    ctxs, before, write_ctx, seen = [], [], None, set()
    for d in ca.read_rows(stream):
        if d.get("type") != "assistant" or d.get("parent_tool_use_id"):
            continue
        m = d.get("message") or {}
        u = m.get("usage") or {}
        ctx = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        if m.get("id") not in seen and ctx > 0:
            seen.add(m.get("id"))
            ctxs.append(ctx)
            if write_ctx is None:
                before.append(ctx)
        if write_ctx is None and any(c.get("type") == "tool_use" and writes_handoff(c.get("name"), c.get("input") or {})
                                     for c in m.get("content") or [] if isinstance(c, dict)):
            write_ctx = ctxs[-1] if ctxs else None
    return ctxs, before, write_ctx


def session_ctx(transcript):
    """Context of the session's last main-thread call, from its transcript (split_sim.call_contexts)."""
    c = split_sim.call_contexts(transcript) if os.path.isfile(transcript) else []
    return c[-1] if c else None


# ---------------- budget and stops ----------------
def spent(ledger=None):
    ledger = ledger or LEDGER
    if not os.path.exists(ledger):
        return 0.0
    return sum(json.loads(ln)["charged"] for ln in open(ledger) if ln.strip())


def guard(total, run_spent, call_cap, cap=None, run_cap=None):
    """Refuse a call whose worst case could cross the total cap or this run's cap."""
    cap, run_cap = CAP_USD if cap is None else cap, RUN_CAP_USD if run_cap is None else run_cap
    if total + call_cap + ca.MARGIN > cap:
        raise Stop(f"budget: spent {total:.2f} + call cap {call_cap} + margin {ca.MARGIN} > {cap}")
    if run_spent + call_cap > run_cap:
        raise RunError(f"run budget: run spent {run_spent:.2f} + call cap {call_cap} > {run_cap}")


def note_error(st, err):
    """The same error twice in a row stops the runner (pre-registered). err=None records a success."""
    if err is not None and st.get("last_error") == err:
        raise Stop(f"same error twice in a row: {err}")
    st["last_error"] = err


def pins_problem():
    """Every version pin must be set before a paid call; compact_ab.phase then checks them on every call's init line."""
    unset = [k for k, v in (("CVH_BATON", ca.BATON_INSTALLED), ("CVH_OMC", ca.OMC_REQUIRED), ("CVH_CLI", ca.CLI_REQUIRED),
                            ("CVH_MODEL", ca.MODEL_REQUIRED), ("CVH_EFFORT", ca.EFFORT)) if not v]
    if not os.environ.get("CVH_CLAUDE_BIN"):
        unset.append("CVH_CLAUDE_BIN")
    return f"version pins unset: {unset}" if unset else None


def installed_problem():
    """$0, a local `claude --version` and installed_plugins.json: the owner's install must match the pins (every run)."""
    iv = ca.installed()
    bad = [f"{k} {iv[k]} != {want}" for k, want in (("baton", ca.BATON_INSTALLED), ("omc", ca.OMC_REQUIRED),
                                                     ("cli", ca.CLI_REQUIRED)) if iv[k] != want]
    return f"installed versions differ from the pins: {bad}" if bad else None


@contextlib.contextmanager
def bound():
    """compact_ab's ledger, state, STOP file, quarantine and caps point at this pilot's folder for the duration, then
    are restored (importing this module changes nothing in compact_ab)."""
    keep = {k: getattr(ca, k) for k in ("DATA", "LEDGER", "SNAPS", "CAP_USD", "PROBE_USD")}
    keep_caps = dict(ca.CAPS)
    ca.DATA, ca.LEDGER, ca.SNAPS, ca.CAP_USD, ca.PROBE_USD = DATA, LEDGER, os.path.join(SOURCE, "snapshots"), CAP_USD, 0.0
    ca.CAPS.update(CAPS)
    try:
        yield
    finally:
        for k, v in keep.items():
            setattr(ca, k, v)
        ca.CAPS.clear()
        ca.CAPS.update(keep_caps)


@contextlib.contextmanager
def env_set(env):
    """An arm's variables for the child calls (compact_ab.child_env copies os.environ), restored afterwards."""
    keep = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        yield
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def source_build():
    st = json.load(open(os.path.join(SOURCE, "state", "baton.json")))
    return st["repo"], st["build"]


def check_S(b):
    """S must keep size, mtime and sha256 (forks never write it)."""
    got = ca.sig(ca.transcript(b, b["sid"]))
    want = dict(b["S_file"], sha256=S_SHA256)
    if got != want:
        raise Stop(f"S transcript changed: {want} -> {got}")


# ---------------- commands that would run ----------------
def command(args, kind):
    """The argv compact_ab.phase builds for one call (compact_ab.py phase: cmd = ...)."""
    cap = CAPS[kind]
    return [ca.CLAUDE_BIN, "-p"] + args + ca.FLAGS + ["--max-budget-usd", str(cap)] + (["--effort", ca.EFFORT] if ca.EFFORT else [])


def session_args(sess, s_sid):
    if sess["fork"]:
        return ["--resume", s_sid, "--fork-session"]
    return ["--resume", sess["sid"]] if sess["sid"] else []


def show(env, argv, cap, note=""):
    envs = " ".join(f"{k}={shlex.quote(v)}" for k, v in sorted(dict(env, BATON_OBSERVE="off", DISABLE_AUTOUPDATER="1").items()))
    print(f"  [cap ${cap:.2f}]{(' ' + note) if note else ''}\n    cd <snapshot> && env {envs} {' '.join(shlex.quote(x) for x in argv)}")


def cmd_plan(a):
    """$0 dry run: prints the commands the probe stage and one run per arm would run. Spawns nothing, writes nothing."""
    try:
        repo, b = source_build()
        s_sid, s_ctx = b["sid"], b["steps"][-1]["last_ctx"]
    except (OSError, KeyError, ValueError):
        repo, s_sid, s_ctx = "<snapshot: source state missing>", "<S sid: source state missing>", None
    print(f"freehand pilot plan ($0, nothing is run). snapshot {repo}, S {s_sid} (last context {s_ctx})")
    print(f"total cap ${CAP_USD:.2f} (ledger {LEDGER}, spent ${spent():.2f}), per run ${RUN_CAP_USD:.2f}, margin ${ca.MARGIN}")
    print(f"pins: {pins_problem() or 'set'}")
    print("probe stage (stop unless both pass):")
    ctx = s_ctx or 0
    show(PROBE_ENV["fp_probe"], command([meter_line(ctx) + "\n" + PROBE_PROMPT, "--max-turns", str(TURNS["fp_probe"])]
                                        + ["--resume", s_sid, "--fork-session"], "fp_probe"), CAPS["fp_probe"],
         "1/2 pass: a compact_boundary with trigger 'auto'; the meter line in the fork's transcript")
    show(PROBE_ENV["fp_fresh"], command([PROBE_PROMPT, "--max-turns", str(TURNS["fp_fresh"])], "fp_fresh"), CAPS["fp_fresh"],
         "2/2 pass: a valid result; its first-turn context becomes the meter of a new AUTO session")
    for arm in ARMS:
        print(f"{arm} run (one of {RUNS_PER_ARM}; order {['%s%d' % x for x in ORDER]}):")
        sess = dict(fork=True, sid=None, first=True)
        for k, task in enumerate(TASKS):
            p = task_prompt(task)
            text = auto_prompt(p, ctx, sess["first"]) if arm == "AUTO" else p
            show(ARM_ENV[arm], command([text, "--max-turns", str(TURNS["fp_task"])] + session_args(sess, s_sid), "fp_task"),
                 CAPS["fp_task"], f"{task['name']}, then grade {os.path.basename(task['spec'])}")
            sess = dict(fork=False, sid=f"<session id of the {task['name']} call>", first=False)
            ans = auto_prompt(AUTO_ANSWER, ctx, False) if arm == "AUTO" else AUTO_ANSWER
            show(ARM_ENV[arm], command([ans, "--max-turns", str(TURNS["fp_answer"])] + session_args(sess, s_sid), "fp_answer"),
                 CAPS["fp_answer"], "only if the call above left the repo unchanged (same HEAD, same working tree, HANDOFF.md "
                 "untouched) and was not cut: same session, once per task (also after a continuation)")
            if arm != "COMPACT":
                cut = "split notice fired" if arm == "FIXED" else "HANDOFF.md changed"
                cont = "\n".join(["지금 맥락 약 <probe 2/2 first turn>만 토큰", AUTO_INSTRUCTION, CONTINUE_PROMPT]) \
                    if arm == "AUTO" else CONTINUE_PROMPT
                show(ARM_ENV[arm], command([cont, "--max-turns", str(TURNS["fp_continue"])], "fp_continue"), CAPS["fp_continue"],
                     f"only if {cut} in the task call or its answer above: new session; the next task resumes it")
    print("AUTO meter values above use S's last context; in a run each comes from the session's transcript.")


# ---------------- paid paths (--paid, budget guard) ----------------
def handoff_sha(repo):
    p = os.path.join(repo, "HANDOFF.md")
    return hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None


def repo_state(repo):
    """(HEAD, tree id of the working tree): untracked files included, .gitignore and the grader's EXCLUDE respected.
    Built in a copy of the index, so the session's own index is left as it was."""
    with tempfile.TemporaryDirectory() as d:
        idx = os.path.join(d, "index")
        if os.path.exists(os.path.join(repo, ".git", "index")):
            shutil.copy(os.path.join(repo, ".git", "index"), idx)
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        ca.git(repo, "add", "-A", check=True, env=env)
        ca.git(repo, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".omc", ".omx", check=True, env=env)  # ca.EXCLUDE
        return ca.head(repo), ca.git(repo, "write-tree", check=True, env=env).stdout.strip()


def call(st, rec, ctx, prompt, kind, task):
    """One claude call of a run. Returns its record; records the cut that this arm's rule sees."""
    arm, repo, b, sess = rec["arm"], ctx["repo"], ctx["b"], ctx["sess"]
    meter = None
    if arm == "AUTO":
        meter = session_ctx(ca.transcript(b, sess["sid"] or b["sid"])) if (sess["sid"] or sess["fork"]) else st["probe"]["fresh_ctx"]
        if not meter:
            raise Stop(f"{arm}{rec['i']}: no context for the meter line")
        prompt = auto_prompt(prompt, meter, sess["first"])
    args = [prompt, "--max-turns", str(TURNS[kind])] + session_args(sess, b["sid"])
    guard(spent(), sum(c["cost"] for c in rec["calls"]), CAPS[kind])
    before, split_before, state_before = handoff_sha(repo), split_state(sess["sid"]), repo_state(repo)
    tag = f"{rec['arm']}{rec['i']}-{len(rec['calls']) + 1:02d}-{task}-{kind[3:]}"
    p, du, out, dt = ca.phase(kind, repo, tag, args, sess["total"], ctx["run_dir"], dict(arm=arm, i=rec["i"]))
    open(ctx["git_cfg"], "wb").write(ctx["cfg"])  # a session-planted git config must not run in the grader's git
    wrote = handoff_sha(repo) != before  # HANDOFF.md by content, even where .gitignore would hide it from the tree
    unchanged = not wrote and repo_state(repo) == state_before  # same HEAD (no commit) and same working tree
    check_S(b)
    res = p["result"] or {}
    sid = res.get("session_id")
    ctxs, before_write, write_ctx = scan_stream(out)
    c = dict(tag=tag, kind=kind, task=task, seg=sess["seg"], sid=sid, meter=meter, cost=max((du or {}).get("cost", 0.0), 0.0),
             delta=du, first=p["first"], last_ctx=p["last_ctx"], seconds=dt, subtype=res.get("subtype"),
             wrote=wrote, unchanged=unchanged, notice=notice_fired(out, sid, split_before), write_ctx=write_ctx,
             pre_write_max=max(before_write, default=0), boundaries=p["boundary"], efforts=p["efforts"],
             ok=ca.ok_result(p) and ca.delta_ok(du, p) and bool(sid))
    c["cut"] = {"FIXED": c["notice"], "AUTO": c["wrote"]}.get(arm, False)
    rec["calls"].append(c)
    ctx["calls"] += tool_calls(out)
    sess.update(sid=sid, fork=False, first=False, total=ca.usage_of(p["result"]))
    if not c["ok"]:
        raise RunError(f"{tag}: invalid call ({c['subtype'] or 'no result'}{', rate limited' if p.get('rate_limited') else ''})")
    return c


def grade(ctx, task):
    spec = ca.load_spec(task["spec"])
    d = ca.diff_against(ctx["repo"], ctx["base_tree"], os.path.join(ctx["run_dir"], f"{task['name']}.diff"))
    return ca.grade(spec, ctx["repo"], d, ctx["calls"])


def run_one(st, arm, i):
    repo, b = source_build()
    tag0 = f"{arm}{i}"
    run_dir = os.path.join(DATA, "runs", tag0)
    os.makedirs(run_dir, exist_ok=True)
    problem = pins_problem() or installed_problem()
    if problem:
        raise Stop(f"{tag0}: {problem}")
    check_S(b)
    ca.fresh(repo, b["B1"], b["project_dir"], f"fp-{tag0}")
    git_cfg = os.path.join(repo, ".git", "config")
    ctx = dict(repo=repo, b=b, run_dir=run_dir, git_cfg=git_cfg, cfg=open(git_cfg, "rb").read(), calls=[],
               base_tree=ca.tree_of_worktree(repo), sess=dict(fork=True, sid=None, first=True, seg=0, total=b["total"]))
    rec = dict(arm=arm, i=i, protocol=PROTOCOL, calls=[], tasks={}, cuts=[], answers=[], ok=False)
    def new_session():
        ctx["sess"] = dict(fork=False, sid=None, first=True, seg=ctx["sess"]["seg"] + 1, total=ca.usage_of(None))
    try:
        for task in TASKS:
            c = call(st, rec, ctx, task_prompt(task), "fp_task", task["name"])
            n, answered = 0, False
            while c["cut"] or (c["unchanged"] and not answered):
                if not c["cut"]:  # the call left the repo as it was (a question, nobody to answer it): one answer per task
                    answered = True
                    after = c["tag"]
                    c = call(st, rec, ctx, AUTO_ANSWER, "fp_answer", task["name"])  # same session, never forked
                    rec["answers"].append(dict(task=task["name"], after=after, tag=c["tag"]))
                    continue
                n += 1
                if n > MAX_CONTINUES:
                    raise RunError(f"{tag0}: {n} cuts in a row in {task['name']}")
                rec["cuts"].append(dict(task=task["name"], tag=c["tag"], ctx=c["write_ctx"] or c["last_ctx"],
                                        at_boundary=grade(ctx, task)["correct"]))
                new_session()
                c = call(st, rec, ctx, CONTINUE_PROMPT, "fp_continue", task["name"])
            rec["tasks"][task["name"]] = grade(ctx, task)
        rec["ok"] = True
        note_error(st, None)
    except RunError as e:  # anything else (total budget, pins, S changed, STOP file, grader crash) ends the runner
        rec["error"] = str(e)
        note_error(st, re.sub(r"^\S+: ", "", str(e)))  # the same error in two runs in a row stops the runner
    except ca.Stop as e:
        rec["error"] = str(e)
        raise
    finally:
        st.setdefault("runs", {})[tag0] = rec
        ca.save_state("freehand", st)
        ca.fresh(repo, b["B1"], b["project_dir"], f"fp-{tag0}-after")
    return rec


def require_paid(a):
    if not getattr(a, "paid", False):
        raise Stop("paid command: pass --paid (nothing was run)")
    problem = pins_problem()
    if problem:
        raise Stop(problem)


def cmd_probe(a):
    with bound():
        probe(ca.load_state("freehand"))


def probe(st):
    repo, b = source_build()
    if (st.get("probe") or {}).get("ok"):
        sys.exit("probe already passed")
    problem = installed_problem()
    if problem:
        raise Stop(problem)
    check_S(b)
    run_dir = os.path.join(DATA, "runs", "probe")
    os.makedirs(run_dir, exist_ok=True)
    line = meter_line(session_ctx(ca.transcript(b, b["sid"])))
    ca.fresh(repo, b["B1"], b["project_dir"], "fp-probe")
    guard(spent(), 0.0, CAPS["fp_probe"])
    with env_set(PROBE_ENV["fp_probe"]):
        p, du, out, dt = ca.phase("fp_probe", repo, "probe-compact", [line + "\n" + PROBE_PROMPT, "--max-turns",
                                  str(TURNS["fp_probe"]), "--resume", b["sid"], "--fork-session"], b["total"], run_dir)
    check_S(b)
    sid = (p["result"] or {}).get("session_id")
    rows = ca.read_rows(ca.transcript(b, sid)) if sid and os.path.isfile(ca.transcript(b, sid)) else []
    compacted = any((x.get("trigger") == "auto") for x in p["boundary"])
    metered = any((ca.real_prompt(d) or "").startswith(line) for d in rows)
    ca.fresh(repo, b["B1"], b["project_dir"], "fp-probe-2")
    guard(spent(), 0.0, CAPS["fp_fresh"])
    with env_set(PROBE_ENV["fp_fresh"]):
        p2, du2, out2, dt2 = ca.phase("fp_fresh", repo, "probe-fresh", [PROBE_PROMPT, "--max-turns", str(TURNS["fp_fresh"])],
                                      ca.usage_of(None), run_dir)
    ca.fresh(repo, b["B1"], b["project_dir"], "fp-probe-after")
    fresh_ctx = sum((p2["first"] or {}).values())
    st["probe"] = dict(compacted=compacted, boundaries=p["boundary"], metered=metered, meter=line, fresh_ctx=fresh_ctx,
                       ok=compacted and metered and ca.ok_result(p) and ca.ok_result(p2) and fresh_ctx > 0,
                       cost=[(du or {}).get("cost"), (du2 or {}).get("cost")], versions=[p["baton"], p["omc"], p["cli"], p["model"]])
    ca.save_state("freehand", st)
    print(f"probe: auto-compaction headless={compacted} meter line in transcript={metered} new-session context={fresh_ctx}"
          f" -> {'PASS' if st['probe']['ok'] else 'FAIL: do not go on (pre-registered)'}")


def redo_rate_limited(st, tag):
    """Owner, 2026-12-11 (LOOP_PLAN "무효 재실행"): a run made invalid by the usage limit runs again, once. Only the
    record moves (to st["invalid_runs"]) with its raw files (runs/<tag> → runs/<tag>.invalid1); the ledger keeps every
    charge. A run invalid for any other reason, or already redone, stays as it is."""
    rec = st["runs"][tag]
    if rec.get("ok") or "rate limited" not in (rec.get("error") or "") or tag in st.get("invalid_runs", {}):
        return False
    st.setdefault("invalid_runs", {})[tag] = st["runs"].pop(tag)
    old = os.path.join(DATA, "runs", tag)
    if os.path.isdir(old):
        os.replace(old, old + ".invalid1")
    ca.save_state("freehand", st)
    return True


def cmd_run(a):
    with bound():
        st = ca.load_state("freehand")
        if not (st.get("probe") or {}).get("ok"):
            raise Stop("the probe stage has not passed (pre-registered: no runs without it)")
        left = int(os.environ.get("FP_MAX_RUNS", len(ORDER)))  # stage by stage: stop after this many new runs
        for arm, i in ORDER:
            tag = f"{arm}{i}"
            if tag in st.get("runs", {}) and not redo_rate_limited(st, tag):
                continue
            if left <= 0:
                print(f"stopped: FP_MAX_RUNS reached, next would be {arm}{i}", flush=True)
                break
            left -= 1
            with env_set(ARM_ENV[arm]):
                rec = run_one(st, arm, i)
            print(f"{arm}{i}: ok={rec['ok']} {rec.get('error', '')} spent ${spent():.2f}", flush=True)


# ---------------- report ----------------
def measures(rec):
    """The pre-registered measures of one finished run."""
    tasks = rec.get("tasks") or {}
    calls = rec.get("calls") or []
    first = (calls[0].get("first") or {}) if calls else {}
    cost = sum(c["cost"] for c in calls)
    return dict(
        tests=sum(sum(bool(v) for v in t["checks"].values()) for t in tasks.values()),
        facts_lost=sum(1 for t in tasks.values() for f, v in t["checks"].items() if f.startswith("F") and not v),
        correct={n: t["correct"] for n, t in tasks.items()},
        cost=cost,
        cost_warm=cost - first.get("cache_creation_input_tokens", 0) * (ca.PRICE["cw"] - ca.PRICE["cr"]),  # recorded, not judged
        cuts=[(x["ctx"], x["at_boundary"]) for x in rec.get("cuts") or []],
        compactions=sum(len(c.get("boundaries") or []) for c in calls),
        crossed=any(c.get("boundaries") for c in calls) or any(c.get("pre_write_max", 0) > AUTO_COMPACT_AT for c in calls),
    )


def decide(runs):
    """The pre-registered rule. runs: [(arm, measures)] of valid runs. Reading (fixed 2026-12-07, before any run):
    - 고정 문턱 유지: any AUTO run went past 367K without a handoff first (a context above 367K before its session's
      handoff write, or an auto-compaction), or AUTO's mean hidden checks passed per run < FIXED's.
    - 더 큰 실험을 할 만하다: all RUNS_PER_ARM runs per arm valid, every AUTO run passed at least as many hidden checks
      as every FIXED run, lost no more planted facts than any FIXED run, and median AUTO cost <= 1.1 x median FIXED.
    - otherwise 판정 없음. Ties count as "as many" / "no more"."""
    F = [m for arm, m in runs if arm == "FIXED"]
    A = [m for arm, m in runs if arm == "AUTO"]
    if not F or not A:
        return "판정 없음", f"valid runs FIXED={len(F)} AUTO={len(A)}"
    mean = lambda xs: sum(xs) / len(xs)
    crossed = [m for m in A if m["crossed"]]
    fewer = mean([m["tests"] for m in A]) < mean([m["tests"] for m in F])
    if crossed or fewer:
        return "고정 문턱 유지", f"AUTO crossed 367K without a handoff in {len(crossed)} run(s); mean checks AUTO " \
                             f"{mean([m['tests'] for m in A]):.2f} vs FIXED {mean([m['tests'] for m in F]):.2f}"
    ratio = statistics.median([m["cost"] for m in A]) / statistics.median([m["cost"] for m in F])
    big = (len(A) == len(F) == RUNS_PER_ARM and min(m["tests"] for m in A) >= max(m["tests"] for m in F)
           and max(m["facts_lost"] for m in A) <= min(m["facts_lost"] for m in F) and ratio <= 1.1)
    why = (f"AUTO checks {sorted(m['tests'] for m in A)} vs FIXED {sorted(m['tests'] for m in F)}; facts lost AUTO "
           f"{sorted(m['facts_lost'] for m in A)} vs FIXED {sorted(m['facts_lost'] for m in F)}; median cost ratio {ratio:.3f}")
    return ("더 큰 실험을 할 만하다" if big else "판정 없음"), why


def cmd_report(a):
    with bound():
        st = ca.load_state("freehand")
    runs = st.get("runs") or {}
    if st.get("probe"):
        pr = st["probe"]
        print(f"probe ok={pr.get('ok')} compacted={pr.get('compacted')} metered={pr.get('metered')} fresh_ctx={pr.get('fresh_ctx')}")
    valid = []
    for proto, title in ((1, "protocol 1 — before the protocol change (not judged):"),
                         (PROTOCOL, f"protocol {PROTOCOL} — auto-answer once per task (judged):")):
        print(title)
        for tag, rec in sorted(runs.items()):
            if rec.get("protocol", 1) != proto:
                continue
            if not rec.get("ok"):
                print(f"  {tag}: invalid ({rec.get('error')})")
                continue
            m = measures(rec)
            if proto == PROTOCOL:
                valid.append((rec["arm"], m))
            answers = f" auto_answer={[(x['task'], x['tag']) for x in rec['answers']]}" if "answers" in rec else ""
            print(f"  {tag}: checks={m['tests']} facts_lost={m['facts_lost']} correct={m['correct']} cuts(ctx, at task boundary)="
                  f"{m['cuts']} compactions={m['compactions']} crossed_367K_without_handoff={m['crossed']}"
                  f" cost=${m['cost']:.2f} warm=${m['cost_warm']:.2f}{answers}")
    for tag, rec in sorted((st.get("invalid_runs") or {}).items()):
        print(f"  {tag} (first try, redone): invalid ({rec.get('error')})")
    for arm in ARMS:
        ms = [m for x, m in valid if x == arm]
        if ms:
            print(f"{arm} n={len(ms)} checks={[m['tests'] for m in ms]} facts_lost={[m['facts_lost'] for m in ms]}"
                  f" cuts={[len(m['cuts']) for m in ms]} median cost=${statistics.median([m['cost'] for m in ms]):.2f}"
                  f" median warm=${statistics.median([m['cost_warm'] for m in ms]):.2f}")
    outcome, why = decide(valid)
    print(f"OUTCOME: {outcome}  ({why})")
    print(f"ledger ${spent():.2f} of ${CAP_USD:.2f}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("report")
    for c in ("probe", "run"):
        sub.add_parser(c).add_argument("--paid", action="store_true", help="required: this command makes paid calls")
    a = ap.parse_args(argv)
    fn = {"plan": cmd_plan, "report": cmd_report, "probe": cmd_probe, "run": cmd_run}[a.cmd]
    try:
        if a.cmd in ("probe", "run"):
            require_paid(a)  # before the lock: nothing is touched without --paid and the pins
            held = ca.lock()  # noqa: F841 (held open: compact_ab's snapshot lock)
        fn(a)
    except ca.Stop as e:
        print(f"STOP: {e}", flush=True)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
