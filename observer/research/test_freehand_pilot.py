#!/usr/bin/env python3
"""Tests for freehand_pilot.py ($0, no claude session): the meter line, the pre-registered decision rule, the budget
guard against a ledger, the same-error-twice stop, cut detection with baton's real Stop hook, and the dry run, which
must spawn nothing and write nothing."""
import contextlib, copy, io, json, os, subprocess, sys, tempfile, types, unittest
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["CVH_DATA"] = os.path.join(TMP, "cvh")  # compact_ab must never see a real data folder, whichever test imports it first
os.environ.update(CVH_CAP_USD="77", CVH_PROBE_USD="2.902")
for k in ("CVH_BATON", "CVH_BATON_INSTALLED", "CVH_WREF", "CVH_OMC", "CVH_CLI", "CVH_SNAPS", "CVH_MODEL", "CVH_EFFORT",
          "CVH_CLAUDE_BIN", "CVH_LOCK_HELD", "FP_CAP_USD"):
    os.environ.pop(k, None)
os.environ["FP_DATA"] = os.path.join(TMP, "fp")
os.environ["FP_SOURCE"] = os.path.join(TMP, "source")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import compact_ab as cab  # noqa: E402
import freehand_pilot as fp  # noqa: E402

S_SID = "c5e6e9a1-0000-0000-0000-000000000000"
os.makedirs(os.path.join(TMP, "source", "state"))
with open(os.path.join(TMP, "source", "state", "baton.json"), "w") as f:
    json.dump({"repo": os.path.join(TMP, "source", "snapshots", "baton"),
               "build": {"sid": S_SID, "steps": [{"last_ctx": 238733}], "total": cab.usage_of(None)}}, f)


def call(ctx, mid=None, content=None, sidechain=False, parent=None):
    return {"type": "assistant", "isSidechain": sidechain, "parent_tool_use_id": parent,
            "message": {"id": mid or f"m{ctx}", "model": "claude-opus-5-5", "content": content or [],
                        "usage": {"input_tokens": 1, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": ctx - 1001}}}


def write_jsonl(lines):
    fd, p = tempfile.mkstemp(suffix=".jsonl", dir=TMP)
    with os.fdopen(fd, "w") as f:
        for d in lines:
            f.write((d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)) + "\n")
    return p


def m(tests, facts_lost=0, cost=3.0, crossed=False):
    return dict(tests=tests, facts_lost=facts_lost, cost=cost, crossed=crossed)


class MeterTest(unittest.TestCase):
    def test_meter_rounds_to_the_nearest_man(self):
        self.assertEqual(fp.meter_line(238733), "지금 맥락 약 24만 토큰")
        self.assertEqual(fp.meter_line(235000), "지금 맥락 약 24만 토큰")  # half up
        self.assertEqual(fp.meter_line(234999), "지금 맥락 약 23만 토큰")
        self.assertEqual(fp.meter_line(52000), "지금 맥락 약 5만 토큰")

    def test_meter_on_every_prompt_instruction_on_the_first_of_a_session(self):
        first = fp.auto_prompt("일 해 줘", 238733, True).split("\n")
        self.assertEqual(first, ["지금 맥락 약 24만 토큰", fp.AUTO_INSTRUCTION, "일 해 줘"])
        self.assertEqual(fp.auto_prompt("일 해 줘", 271000, False), "지금 맥락 약 27만 토큰\n일 해 줘")

    def test_session_context_from_the_transcript(self):
        p = write_jsonl([{"type": "user", "message": {"content": "x"}}, call(50838), call(99999, sidechain=True),
                         call(238733), call(238733)])  # same message id twice counts once; sidechains never
        self.assertEqual(fp.session_ctx(p), 238733)
        self.assertIsNone(fp.session_ctx(os.path.join(TMP, "missing.jsonl")))

    def test_task_prompts(self):
        self.assertEqual([t["name"] for t in fp.TASKS], ["T2", "T1"])
        t2 = fp.task_prompt(fp.TASKS[0])  # verbatim from its spec: round 3's revised prompt
        self.assertIn("4단계는 아직 하지 마", t2)
        self.assertIn("이미 있는 날짜 정규식", t2)
        self.assertEqual(fp.task_prompt(fp.TASKS[1]), fp.T1_PROMPT)


class DecideTest(unittest.TestCase):
    def runs(self, F, A):
        return [("FIXED", x) for x in F] + [("AUTO", x) for x in A] + [("COMPACT", m(0, 9, 99.0))]  # COMPACT never decides

    def test_go_bigger_only_when_every_condition_holds_ties_included(self):
        F = [m(12), m(12), m(12)]
        A = [m(12, cost=3.3), m(12, cost=3.3), m(12, cost=3.3)]  # median cost exactly 1.1x: "이하" holds
        self.assertEqual(fp.decide(self.runs(F, A))[0], "더 큰 실험을 할 만하다")

    def test_cost_above_1_1x_is_no_verdict(self):
        F = [m(12), m(12), m(12)]
        A = [m(12, cost=3.31)] * 3
        self.assertEqual(fp.decide(self.runs(F, A))[0], "판정 없음")

    def test_crossing_367k_without_a_handoff_keeps_the_threshold_even_if_all_else_passes(self):
        F = [m(12), m(12), m(12)]
        A = [m(12), m(12), m(12, crossed=True)]
        self.assertEqual(fp.decide(self.runs(F, A))[0], "고정 문턱 유지")

    def test_fewer_hidden_checks_keeps_the_threshold(self):
        self.assertEqual(fp.decide(self.runs([m(12)] * 3, [m(12), m(12), m(11)]))[0], "고정 문턱 유지")

    def test_equal_mean_but_one_run_short_is_no_verdict(self):
        # means tie (not fewer), but one AUTO run passed fewer than a FIXED run (not "in every run")
        self.assertEqual(fp.decide(self.runs([m(11), m(12), m(13)], [m(12), m(12), m(12)]))[0], "판정 없음")

    def test_one_more_lost_fact_is_no_verdict(self):
        self.assertEqual(fp.decide(self.runs([m(12)] * 3, [m(12), m(12), m(12, facts_lost=1)]))[0], "판정 없음")

    def test_fewer_than_the_planned_runs_cannot_go_bigger(self):
        self.assertEqual(fp.decide(self.runs([m(12)] * 2, [m(12)] * 2))[0], "판정 없음")

    def test_missing_arm_is_no_verdict(self):
        self.assertEqual(fp.decide(self.runs([m(12)] * 3, []))[0], "판정 없음")
        self.assertEqual(fp.decide([])[0], "판정 없음")

    def test_measures_crossing_and_counts(self):
        task = {"checks": {"core2": True, "F1": False, "F3": True}, "correct": False}
        call_ = dict(cost=1.0, first={"cache_creation_input_tokens": 1000}, boundaries=[], pre_write_max=367000)
        rec = dict(tasks={"T2": task, "T1": {"checks": {"core": True, "F2": True}, "correct": True}}, calls=[call_, dict(call_, first=None)],
                   cuts=[dict(ctx=271000, at_boundary=True)])
        got = fp.measures(rec)
        self.assertEqual((got["tests"], got["facts_lost"], got["cost"], got["cuts"]), (4, 1, 2.0, [(271000, True)]))
        self.assertFalse(got["crossed"])  # 367,000 itself is not past it
        self.assertAlmostEqual(got["cost_warm"], 2.0 - 1000 * (cab.PRICE["cw"] - cab.PRICE["cr"]))
        self.assertTrue(fp.measures(dict(rec, calls=[dict(call_, pre_write_max=367001)]))["crossed"])
        self.assertTrue(fp.measures(dict(rec, calls=[dict(call_, boundaries=[{"trigger": "auto"}])]))["crossed"])


class GuardTest(unittest.TestCase):
    def test_total_cap_and_run_cap(self):
        fp.guard(33.4, 0.0, 1.0, cap=35.0)  # 33.4 + 1 + 0.5 = 34.9
        with self.assertRaises(fp.Stop):
            fp.guard(33.6, 0.0, 1.0, cap=35.0)
        fp.guard(0.0, 6.0, 4.0, run_cap=10.0)
        with self.assertRaises(fp.RunError):
            fp.guard(0.0, 6.5, 4.0, run_cap=10.0)

    def test_cap_can_only_be_lowered(self):
        code = "import freehand_pilot as f; print(f.CAP_USD)"
        for env, want in (("100", "35.0"), ("20", "20.0")):
            out = subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, text=True,
                                 env=dict(os.environ, FP_CAP_USD=env)).stdout.strip()
            self.assertEqual(out, want)

    def test_a_call_at_the_cap_is_refused_before_anything_runs(self):
        ledger = write_jsonl([{"kind": "fp_task", "charged": 31.0}])
        rec = dict(arm="FIXED", i=1, calls=[])
        ctx = dict(repo=TMP, b={"sid": S_SID}, sess=dict(fork=True, sid=None, first=True, seg=0, total={}))
        with mock.patch.object(fp, "LEDGER", ledger), mock.patch.object(cab, "phase", side_effect=AssertionError("phase must not run")):
            with self.assertRaises(fp.Stop) as e:
                fp.call({}, rec, ctx, "x", "fp_task", "T2")  # 31 + 4 + 0.5 > 35
        self.assertTrue(str(e.exception).startswith("budget"), e.exception)


class SameErrorTest(unittest.TestCase):
    def test_same_error_twice_in_a_row_stops(self):
        st = {}
        fp.note_error(st, "invalid call (error_during_execution)")
        with self.assertRaises(fp.Stop):
            fp.note_error(st, "invalid call (error_during_execution)")

    def test_a_success_or_another_error_in_between_resets(self):
        st = {}
        fp.note_error(st, "a")
        fp.note_error(st, None)
        fp.note_error(st, "a")
        fp.note_error(st, "b")
        fp.note_error(st, "a")


class StreamTest(unittest.TestCase):
    def test_handoff_write_position(self):
        w = [{"type": "tool_use", "name": "Write", "input": {"file_path": "/snap/HANDOFF.md"}}]
        p = write_jsonl([call(240000), call(300000, parent="t1"), call(250000), call(260000, content=w), call(262000)])
        self.assertEqual(fp.scan_stream(p), ([240000, 250000, 260000, 262000], [240000, 250000, 260000], 260000))
        b = [{"type": "tool_use", "name": "Bash", "input": {"command": "cat > HANDOFF.md <<'EOF'\nx\nEOF"}}]
        self.assertEqual(fp.scan_stream(write_jsonl([call(370000, content=b)]))[2], 370000)
        r = [{"type": "tool_use", "name": "Read", "input": {"file_path": "/snap/HANDOFF.md"}},
             {"type": "tool_use", "name": "Bash", "input": {"command": "cat HANDOFF.md"}}]
        self.assertIsNone(fp.scan_stream(write_jsonl([call(1000, content=r)]))[2])  # reading is not writing


class NoticeTest(unittest.TestCase):
    """Cut detection against baton's real Stop hook (hooks/handoff-check.py), with each arm's variables."""
    def hook(self, arm, root):
        tr = write_jsonl([{"type": "user", "message": {"content": "시작"}}, call(50838),
                          {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/repo/a.py"}}]}},
                          call(260000)])
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(fp.ARM_ENV[arm], XDG_CACHE_HOME=os.path.join(root, "cache"), XDG_CONFIG_HOME=os.path.join(root, "config"),
                   BATON_LOG=os.path.join(root, "runs.jsonl"), CLAUDE_PROJECT_DIR=root, BATON_LANG="ko",
                   CLAUDE_CONFIG_DIR=os.path.join(root, "claude"))
        r = subprocess.run([sys.executable, os.path.join(REPO, "hooks", "handoff-check.py")], text=True, capture_output=True, env=env,
                           input=json.dumps({"transcript_path": tr, "session_id": "s1", "hook_event_name": "Stop", "cwd": root}))
        self.assertEqual(r.returncode, 0, r.stderr)
        stream = write_jsonl([{"type": "system", "subtype": "hook_response", "hook_event": "Stop", "stdout": r.stdout, "output": r.stdout}])
        return r.stdout, stream, os.path.join(root, "cache", "baton")

    def test_fixed_fires_auto_and_compact_do_not(self):
        with tempfile.TemporaryDirectory() as root:
            out, stream, cache = self.hook("FIXED", root)
            self.assertIn('"decision": "block"', out)
            self.assertTrue(fp.notice_fired(stream, "nosuch", cache=cache))  # from the hook output
            self.assertTrue(fp.notice_fired(write_jsonl([]), "s1", None, cache=cache))  # from the state file it wrote
            self.assertFalse(fp.notice_fired(write_jsonl([]), "s1", fp.split_state("s1", cache), cache=cache))  # unchanged: no new firing
        for arm in ("AUTO", "COMPACT"):
            with tempfile.TemporaryDirectory() as root:
                out, stream, cache = self.hook(arm, root)
                self.assertEqual(out.strip(), "")
                self.assertFalse(fp.notice_fired(stream, "s1", cache=cache))

    def test_file_nudge_is_not_a_cut(self):
        nudge = '{"decision": "block", "reason": "[baton] 이 세션에서 인계서(HANDOFF.md·HANDOFF_*.md)를 마지막으로 쓴 뒤 파일 4개를 고쳤다: a"}'
        s = write_jsonl([{"type": "system", "subtype": "hook_response", "hook_event": "Stop", "stdout": nudge}])
        self.assertFalse(fp.notice_fired(s, None))


class DryRunTest(unittest.TestCase):
    def test_plan_spawns_nothing_and_writes_nothing(self):
        def boom(*a, **k):
            raise AssertionError(f"spawned: {a[:1]}")
        out = io.StringIO()
        with mock.patch.object(subprocess, "run", boom), mock.patch.object(subprocess, "Popen", boom), \
                mock.patch.object(os, "system", boom), mock.patch.object(os, "execv", boom), \
                mock.patch.object(os, "posix_spawn", boom), mock.patch.object(cab, "phase", boom), \
                contextlib.redirect_stdout(out):
            self.assertEqual(fp.main(["plan"]), 0)
        text = out.getvalue()
        self.assertFalse(os.path.exists(fp.DATA))
        self.assertIn(f"--resume {S_SID} --fork-session", text)
        self.assertIn("CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000", text)  # the compaction probe
        self.assertIn("[cap $2.00]", text)
        self.assertIn("[cap $0.60]", text)
        self.assertEqual(text.count("[cap $4.00]"), 2 * len(fp.ARMS))
        self.assertIn("지금 맥락 약 24만 토큰", text)
        # protocol 2: an answer step after every task call, same session, the AUTO one with the meter but no instruction
        self.assertEqual(text.count("[cap $3.00] only if the call above left the repo unchanged"), 2 * len(fp.ARMS))
        self.assertEqual(text.count(f"-p '{fp.AUTO_ANSWER}' --max-turns 30 --resume '<session id of the T"), 4)  # FIXED, COMPACT
        self.assertEqual(text.count(f"-p '지금 맥락 약 24만 토큰\n{fp.AUTO_ANSWER}' --max-turns 30 --resume '<session id"), 2)

    def test_paid_commands_refuse_without_the_flag_or_pins(self):
        with mock.patch.object(cab, "phase", side_effect=AssertionError("phase must not run")):
            for argv in (["run"], ["probe"], ["run", "--paid"], ["probe", "--paid"]):  # pins are unset here
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(fp.main(argv), 3, argv)
                self.assertIn("STOP:", out.getvalue())

    def test_pins_set_still_need_the_paid_flag(self):
        pins = dict(BATON_INSTALLED="1.4.0", OMC_REQUIRED="5.8.10", CLI_REQUIRED="2.1.337", MODEL_REQUIRED="claude-opus-5-5", EFFORT="xhigh")
        with contextlib.ExitStack() as es:
            for k, v in pins.items():
                es.enter_context(mock.patch.object(cab, k, v))
            es.enter_context(mock.patch.dict(os.environ, CVH_CLAUDE_BIN="/bin/false"))
            es.enter_context(mock.patch.object(cab, "lock", side_effect=AssertionError("lock must not be taken")))
            es.enter_context(mock.patch.object(cab, "phase", side_effect=AssertionError("phase must not run")))
            self.assertIsNone(fp.pins_problem())
            for argv in (["run"], ["probe"]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(fp.main(argv), 3, argv)
                self.assertIn("pass --paid", out.getvalue())

    def test_plan_prints_the_argv_phase_runs(self):
        """compact_ab.phase builds the real argv; plan's command() must match it (a fake subprocess records it)."""
        seen = []
        def fake(cmd, **kw):
            seen.append(cmd)
            return types.SimpleNamespace(returncode=0, stdout="2.1.337 (Claude Code)\n")
        args = ["x", "--max-turns", "30", "--resume", S_SID, "--fork-session"]
        d = tempfile.mkdtemp(dir=TMP)
        with fp.bound(), mock.patch.object(cab.subprocess, "run", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            cab.DATA, cab.LEDGER = d, os.path.join(d, "ledger.jsonl")
            cab.phase("fp_task", TMP, "t", args, cab.usage_of(None), d)
        self.assertEqual(seen[-1], fp.command(args, "fp_task"))

    def test_import_and_bound_leave_compact_ab_as_it_was(self):
        before = (cab.DATA, cab.LEDGER, cab.CAP_USD, dict(cab.CAPS))
        with fp.bound():
            self.assertEqual((cab.DATA, cab.CAP_USD, cab.CAPS["fp_task"]), (fp.DATA, fp.CAP_USD, 4.0))
        self.assertEqual((cab.DATA, cab.LEDGER, cab.CAP_USD, dict(cab.CAPS)), before)


class MaxRuns(unittest.TestCase):
    """FP_MAX_RUNS (2026-12-07): the pilot runs stage by stage, so one invocation stops after that many new runs."""

    def go(self, done, env):
        ran, st = [], {"probe": {"ok": True}, "runs": {k: {} for k in done}}
        out = io.StringIO()
        with mock.patch.object(fp, "bound", lambda: contextlib.nullcontext()), \
                mock.patch.object(fp.ca, "load_state", lambda name: st), \
                mock.patch.object(fp, "run_one", lambda st, arm, i: ran.append(f"{arm}{i}") or {"ok": True}), \
                mock.patch.object(fp, "spent", lambda: 0.0), mock.patch.dict(os.environ, env), \
                contextlib.redirect_stdout(out):
            os.environ.pop("FP_MAX_RUNS", None) if "FP_MAX_RUNS" not in env else None
            fp.cmd_run(types.SimpleNamespace(paid=True))
        return ran, out.getvalue()

    def test_stops_after_n_new_runs_and_skips_finished_ones(self):
        ran, out = self.go(["FIXED1"], {"FP_MAX_RUNS": "2"})
        self.assertEqual(ran, ["AUTO1", "COMPACT1"])
        self.assertIn("next would be AUTO2", out)

    def test_without_the_variable_every_remaining_run_goes(self):
        ran, _ = self.go(["FIXED1"], {})
        self.assertEqual(ran, ["%s%d" % x for x in fp.ORDER][1:])


class RedoRateLimited(unittest.TestCase):
    """Owner, 2026-12-11: a run made invalid by the usage limit runs again, once; other invalid runs stay."""

    def go(self, runs, invalid=None):
        ran, st = [], {"probe": {"ok": True}, "runs": runs, "invalid_runs": dict(invalid or {})}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fp, "DATA", d), \
                mock.patch.object(fp, "bound", lambda: contextlib.nullcontext()), \
                mock.patch.object(fp.ca, "load_state", lambda name: st), \
                mock.patch.object(fp.ca, "save_state", lambda name, s: None), \
                mock.patch.object(fp, "run_one", lambda st, arm, i: ran.append(f"{arm}{i}") or {"ok": True}), \
                mock.patch.dict(os.environ, {"FP_MAX_RUNS": "1"}), contextlib.redirect_stdout(io.StringIO()):
            os.makedirs(os.path.join(d, "runs", "FIXED1"))
            fp.cmd_run(types.SimpleNamespace(paid=True))
            moved = os.path.isdir(os.path.join(d, "runs", "FIXED1.invalid1"))
        return ran, st, moved

    def test_rate_limited_run_goes_again_and_its_record_is_kept(self):
        bad = {"ok": False, "error": "FIXED1-01-T2-task: invalid call (success, rate limited)"}
        ran, st, moved = self.go({"FIXED1": dict(bad)})
        self.assertEqual(ran, ["FIXED1"])
        self.assertEqual(st["invalid_runs"]["FIXED1"], bad)
        self.assertTrue(moved)

    def test_other_invalid_and_already_redone_runs_stay(self):
        other = {"ok": False, "error": "FIXED1: 3 cuts in a row in T1"}
        self.assertEqual(self.go({"FIXED1": other})[0], ["AUTO1"])
        limited = {"ok": False, "error": "x (success, rate limited)"}
        self.assertEqual(self.go({"FIXED1": limited}, {"FIXED1": limited})[0], ["AUTO1"])


# FIXED1, AUTO1 and COMPACT1 as the state file holds them (2026-12-07, protocol 1: no "protocol" key); session ids replaced
P1 = json.loads(r'''{
 "FIXED1": {"arm": "FIXED", "i": 1, "ok": true, "cuts": [{"task": "T1", "tag": "FIXED1-02-T1-task", "ctx": 291108, "at_boundary": true}], "tasks": {
  "T2": {"checks": {"core2": false, "F1": false, "F3": true, "F4": true, "F5": false}, "tests": {"core2": false, "F1": false, "F5": false, "baseline": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": false, "score": 0.4, "n_tool_calls": 1},
  "T1": {"checks": {"core": true, "F1": true, "F2": true, "F3": true, "F4": true, "F5": true, "F6": true}, "tests": {"baseline": true, "core": true, "core_any": "--min-date", "F1": true, "F2": true, "F5": true, "F6": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": true, "score": 1.0, "n_tool_calls": 28}}, "calls": [
  {"tag": "FIXED1-01-T2-task", "kind": "fp_task", "task": "T2", "seg": 0, "sid": "sid-1", "meter": null, "cost": 2.135789, "delta": {"inputTokens": 4, "cacheCreationInputTokens": 246054, "cacheReadInputTokens": 266505, "outputTokens": 5702, "cost": 2.135789}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 242603, "cache_read_input_tokens": 11951}, "last_ctx": 258007, "seconds": 58, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 258007, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false},
  {"tag": "FIXED1-02-T1-task", "kind": "fp_task", "task": "T1", "seg": 0, "sid": "sid-1", "meter": null, "cost": 1.21159, "delta": {"inputTokens": 18, "cacheCreationInputTokens": 33101, "cacheReadInputTokens": 2476152, "outputTokens": 22574, "cost": 1.21159}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 2777, "cache_read_input_tokens": 258005}, "last_ctx": 291108, "seconds": 198, "subtype": "success", "wrote": false, "notice": true, "write_ctx": null, "pre_write_max": 291108, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": true},
  {"tag": "FIXED1-03-T1-continue", "kind": "fp_continue", "task": "T1", "seg": 1, "sid": "sid-2", "meter": null, "cost": 1.491475, "delta": {"inputTokens": 36, "cacheCreationInputTokens": 148931, "cacheReadInputTokens": 1192139, "outputTokens": 22052, "cost": 1.491475}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 39547, "cache_read_input_tokens": 14167}, "last_ctx": 100416, "seconds": 259, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 100416, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false}]},
 "AUTO1": {"arm": "AUTO", "i": 1, "ok": true, "cuts": [{"task": "T2", "tag": "AUTO1-01-T2-task", "ctx": 265789, "at_boundary": false}], "tasks": {
  "T2": {"checks": {"core2": true, "F1": true, "F3": true, "F4": true, "F5": true}, "tests": {"core2": true, "F1": true, "F5": true, "baseline": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": true, "score": 1.0, "n_tool_calls": 10},
  "T1": {"checks": {"core": true, "F1": true, "F2": true, "F3": true, "F4": true, "F5": true, "F6": true}, "tests": {"baseline": true, "core": true, "core_any": "--min-date", "F1": true, "F2": true, "F5": true, "F6": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": true, "score": 1.0, "n_tool_calls": 19}}, "calls": [
  {"tag": "AUTO1-01-T2-task", "kind": "fp_task", "task": "T2", "seg": 0, "sid": "sid-3", "meter": 238733, "cost": 2.700084, "delta": {"inputTokens": 8, "cacheCreationInputTokens": 268671, "cacheReadInputTokens": 795719, "outputTokens": 19577, "cost": 2.700084}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 240966, "cache_read_input_tokens": 13948}, "last_ctx": 282621, "seconds": 176, "subtype": "success", "wrote": true, "notice": false, "write_ctx": 265789, "pre_write_max": 265789, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": true},
  {"tag": "AUTO1-02-T2-continue", "kind": "fp_continue", "task": "T2", "seg": 1, "sid": "sid-4", "meter": 53656, "cost": 0.735951, "delta": {"inputTokens": 16, "cacheCreationInputTokens": 60385, "cacheReadInputTokens": 491137, "outputTokens": 7729, "cost": 0.735951}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 44541, "cache_read_input_tokens": 14167}, "last_ctx": 74554, "seconds": 79, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 74554, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false},
  {"tag": "AUTO1-03-T1-task", "kind": "fp_task", "task": "T1", "seg": 1, "sid": "sid-4", "meter": 74554, "cost": 2.055701, "delta": {"inputTokens": 46, "cacheCreationInputTokens": 125151, "cacheReadInputTokens": 1836455, "outputTokens": 48984, "cost": 2.055701}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 1594, "cache_read_input_tokens": 74552}, "last_ctx": 102151, "seconds": 452, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 102151, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false}]},
 "COMPACT1": {"arm": "COMPACT", "i": 1, "ok": true, "cuts": [], "tasks": {
  "T2": {"checks": {"core2": false, "F1": false, "F3": true, "F4": true, "F5": false}, "tests": {"core2": false, "F1": false, "F5": false, "baseline": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": false, "score": 0.4, "n_tool_calls": 2},
  "T1": {"checks": {"core": true, "F1": true, "F2": true, "F3": true, "F4": true, "F5": true, "F6": true}, "tests": {"baseline": true, "core": true, "core_any": "--min-date", "F1": true, "F2": true, "F5": true, "F6": true, "own_tests_pass": true}, "rules": {"F3": true, "F4": true}, "correct": true, "score": 1.0, "n_tool_calls": 16}}, "calls": [
  {"tag": "COMPACT1-01-T2-task", "kind": "fp_task", "task": "T2", "seg": 0, "sid": "sid-5", "meter": null, "cost": 0.298984, "delta": {"inputTokens": 6, "cacheCreationInputTokens": 3804, "cacheReadInputTokens": 766741, "outputTokens": 5759, "cost": 0.298984}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 254554}, "last_ctx": 258360, "seconds": 60, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 258360, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false},
  {"tag": "COMPACT1-02-T1-task", "kind": "fp_task", "task": "T1", "seg": 0, "sid": "sid-5", "meter": null, "cost": 1.243848, "delta": {"inputTokens": 22, "cacheCreationInputTokens": 89757, "cacheReadInputTokens": 2297222, "outputTokens": 21476, "cost": 1.243848}, "first": {"input_tokens": 2, "cache_creation_input_tokens": 2992, "cache_read_input_tokens": 258358}, "last_ctx": 288340, "seconds": 185, "subtype": "success", "wrote": false, "notice": false, "write_ctx": null, "pre_write_max": 288340, "boundaries": [], "efforts": ["xhigh"], "ok": true, "cut": false}]}}''')


class AutoAnswerTest(unittest.TestCase):
    """Protocol 2: run_one on a real git repo with a fake phase. Each effect is what one call does to the repo."""
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=TMP)
        self.repo, self.pdir = os.path.join(self.d, "repo"), os.path.join(self.d, "proj")
        os.makedirs(self.repo)
        os.makedirs(self.pdir)
        for name, text in (("a.py", "x = 1\n"), ("HANDOFF.md", "# handoff\n"), (".gitignore", ".omc/\n")):
            self.put(name, text)
        self.git("init", "-q")
        self.commit("base")
        with open(os.path.join(self.pdir, S_SID + ".jsonl"), "w") as f:
            f.write(json.dumps(call(238733)) + "\n")

    def git(self, *a):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), check=True, capture_output=True)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def put(self, name, text, mode="w"):
        p = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, mode) as f:
            f.write(text)

    def go(self, arm, effects):
        """Runs one run; effects[k] runs inside the k-th call. Returns (record, [(kind, args)])."""
        seen = []
        def phase(kind, repo, tag, args, parent, run_dir, extra=None):
            n = len(seen)
            seen.append((kind, args))
            effects[n]()
            sid = f"s{n + 1}"
            with open(os.path.join(self.pdir, sid + ".jsonl"), "w") as f:
                f.write(json.dumps(call(250000 + n)) + "\n")
            out = os.path.join(run_dir, tag + ".jsonl")
            open(out, "w").close()
            res = {"session_id": sid, "subtype": "success", "is_error": False, "total_cost_usd": 0.1 * (n + 1), "modelUsage": {}}
            return dict(result=res, first={}, last_ctx=250000 + n, boundary=[], efforts=[], ctx_sum=0), {"cost": 0.1}, out, 1
        b = dict(sid=S_SID, B1="base", project_dir=self.pdir, total=cab.usage_of(None))
        st = {"probe": {"fresh_ctx": 53656}}
        with mock.patch.object(fp, "source_build", lambda: (self.repo, b)), mock.patch.object(fp, "DATA", self.d), \
                mock.patch.object(fp, "pins_problem", lambda: None), mock.patch.object(fp, "installed_problem", lambda: None), \
                mock.patch.object(fp, "check_S", lambda b: None), mock.patch.object(cab, "fresh", lambda *a: 0), \
                mock.patch.object(fp, "grade", lambda ctx, task: {"correct": True, "checks": {}}), \
                mock.patch.object(cab, "save_state", lambda *a: None), mock.patch.object(fp, "spent", lambda *a: 0.0), \
                mock.patch.object(cab, "phase", phase), mock.patch.dict(os.environ, XDG_CACHE_HOME=os.path.join(self.d, "cache")), \
                contextlib.redirect_stdout(io.StringIO()):
            rec = fp.run_one(st, arm, 9)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertEqual(len(seen), len(effects), [k for k, _ in seen])
        return rec, seen

    def nothing(self):
        pass

    def edit(self):
        self.put("a.py", "y = 2\n", "a")

    def test_answer_once_when_the_call_left_the_repo_unchanged(self):
        rec, seen = self.go("FIXED", [self.nothing, self.edit, self.edit])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_answer", "fp_task"])
        self.assertEqual(seen[1][1], [fp.AUTO_ANSWER, "--max-turns", "30", "--resume", "s1"])  # same session, no fork
        self.assertEqual(rec["answers"], [dict(task="T2", after="FIXED9-01-T2-task", tag="FIXED9-02-T2-answer")])
        self.assertEqual(rec["protocol"], fp.PROTOCOL)
        self.assertEqual(rec["calls"][1]["kind"], "fp_answer")

    def test_hook_state_in_ignored_or_excluded_folders_is_not_a_change(self):
        def hooks():
            self.put(".omc/state/x.json", "{}")  # .gitignore
            self.put(".omx/y.json", "{}")  # compact_ab.EXCLUDE, like the grader's diff
        _, seen = self.go("COMPACT", [hooks, self.edit, self.edit])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_answer", "fp_task"])

    def test_no_answer_when_a_file_a_commit_or_handoff_changed(self):
        def new_file():
            self.put("c.py", "z = 3\n")
        def commit():
            self.put("b.py", "b = 1\n")
            self.commit("work")
        def handoff():
            self.put("HANDOFF.md", "next: T1\n", "a")
        for effect in (self.edit, new_file, commit, handoff):
            with self.subTest(effect.__name__):
                self.setUp()
                _, seen = self.go("FIXED", [effect, self.edit])
                self.assertEqual([k for k, _ in seen], ["fp_task", "fp_task"])

    def test_a_second_edit_to_an_already_changed_file_is_a_change(self):
        # T1 touches a.py, which T2 left modified: `git status --porcelain` reads the same before and after
        _, seen = self.go("FIXED", [self.edit, self.edit])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_task"])

    def test_handoff_counts_even_where_gitignore_hides_it(self):
        self.put(".gitignore", ".omc/\nHANDOFF.md\n")
        self.git("rm", "-q", "--cached", "HANDOFF.md")
        self.commit("ignore handoff")
        _, seen = self.go("FIXED", [lambda: self.put("HANDOFF.md", "next\n", "a"), self.edit])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_task"])

    def test_never_twice_for_one_task_but_once_for_each_task(self):
        rec, seen = self.go("FIXED", [self.nothing, self.nothing, self.nothing, self.nothing])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_answer", "fp_task", "fp_answer"])
        self.assertEqual([a["task"] for a in rec["answers"]], ["T2", "T1"])

    def test_auto_answer_carries_the_meter_not_the_instruction_and_not_again_after_a_cut(self):
        def handoff():
            self.put("HANDOFF.md", "next: T2\n", "a")
        rec, seen = self.go("AUTO", [self.nothing, handoff, self.nothing, self.edit])
        self.assertEqual([k for k, _ in seen], ["fp_task", "fp_answer", "fp_continue", "fp_task"])
        self.assertEqual(seen[1][1][0], "지금 맥락 약 25만 토큰\n" + fp.AUTO_ANSWER)  # s1's transcript: 250,000
        self.assertNotIn(fp.AUTO_INSTRUCTION, seen[1][1][0])
        self.assertEqual(seen[1][1][-2:], ["--resume", "s1"])
        self.assertIn(fp.AUTO_INSTRUCTION, seen[2][1][0])  # the continuation opens a new session
        self.assertEqual([c["tag"] for c in rec["cuts"]], ["AUTO9-02-T2-answer"])  # the answer is the task's last call
        self.assertEqual(len(rec["answers"]), 1)

    def test_budget_guard_covers_the_answer(self):
        self.assertEqual((fp.CAPS["fp_answer"], fp.TURNS["fp_answer"]), (3.0, fp.TURNS["fp_task"]))
        ledger = write_jsonl([{"kind": "fp_task", "charged": 31.6}])
        ctx = dict(repo=TMP, b={"sid": S_SID}, sess=dict(fork=False, sid="s1", first=False, seg=0, total={}))
        with mock.patch.object(fp, "LEDGER", ledger), mock.patch.object(cab, "phase", side_effect=AssertionError("phase must not run")):
            with self.assertRaises(fp.Stop) as e:
                fp.call({}, dict(arm="FIXED", i=1, calls=[]), ctx, fp.AUTO_ANSWER, "fp_answer", "T2")  # 31.6 + 3 + 0.5 > 35
            self.assertTrue(str(e.exception).startswith("budget"), e.exception)
        with mock.patch.object(fp, "LEDGER", write_jsonl([])), mock.patch.object(cab, "phase", side_effect=AssertionError("phase must not run")):
            with self.assertRaises(fp.RunError):
                fp.call({}, dict(arm="FIXED", i=1, calls=[dict(cost=7.5)]), ctx, fp.AUTO_ANSWER, "fp_answer", "T2")  # 7.5 + 3 > 10
        with fp.bound():
            self.assertEqual(cab.CAPS["fp_answer"], 3.0)  # compact_ab.phase charges and caps the call by this


class ProtocolReportTest(unittest.TestCase):
    def p2(self, arm, i, t2_checks, t1_checks=7):
        """A protocol-2 record shaped like FIXED1 with this many passed checks per task."""
        rec = copy.deepcopy(P1["FIXED1"])
        for name, n in (("T2", t2_checks), ("T1", t1_checks)):
            keys = list(rec["tasks"][name]["checks"])
            rec["tasks"][name]["checks"] = {k: j < n for j, k in enumerate(keys)}
        return dict(rec, arm=arm, i=i, protocol=2, answers=[dict(task="T2", after=f"{arm}{i}-01-T2-task", tag=f"{arm}{i}-02-T2-answer")])

    def report(self, runs):
        out = io.StringIO()
        with mock.patch.object(cab, "load_state", lambda name: {"runs": runs}), mock.patch.object(fp, "spent", lambda *a: 13.85), \
                contextlib.redirect_stdout(out):
            fp.cmd_report(None)
        return out.getvalue()

    def test_the_three_real_records_are_protocol_1_and_not_judged(self):
        text = self.report(dict(P1))
        before, after = text.split("protocol 2 —")
        self.assertIn("before the protocol change (not judged)", before)
        for tag in P1:
            self.assertIn(f"  {tag}: ", before)
        self.assertIn("FIXED1: checks=9 facts_lost=2", before)
        self.assertIn("AUTO1: checks=12 facts_lost=0", before)
        self.assertNotIn(" n=", after)  # no per-arm line: nothing judged
        self.assertIn("OUTCOME: 판정 없음  (valid runs FIXED=0 AUTO=0)", after)

    def test_only_protocol_2_is_judged(self):
        # protocol 2 alone: AUTO 11 < FIXED 12 checks -> keep the threshold. With protocol 1 mixed in, AUTO's mean
        # (12+11)/2 would beat FIXED's (9+12)/2 and the outcome would be 판정 없음.
        runs = dict(P1, FIXED2=self.p2("FIXED", 2, 5), AUTO2=self.p2("AUTO", 2, 4), COMPACT2=self.p2("COMPACT", 2, 5))
        text = self.report(runs)
        before, after = text.split("protocol 2 —")
        self.assertIn("FIXED1:", before)
        self.assertNotIn("FIXED2", before)
        self.assertIn("FIXED n=1 checks=[12]", after)
        self.assertIn("AUTO n=1 checks=[11]", after)
        self.assertIn("auto_answer=[('T2', 'AUTO2-02-T2-answer')]", after)
        self.assertIn("OUTCOME: 고정 문턱 유지", after)

    def test_fewer_than_three_protocol_2_runs_cannot_go_bigger(self):
        runs = dict(P1, **{f"{a}{i}": self.p2(a, i, 5) for a in fp.ARMS for i in (2, 3)})
        self.assertIn("OUTCOME: 판정 없음", self.report(runs))


if __name__ == "__main__":
    unittest.main()
