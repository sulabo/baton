#!/usr/bin/env python3
"""Tests for freehand_pilot.py ($0, no claude session): the meter line, the pre-registered decision rule, the budget
guard against a ledger, the same-error-twice stop, cut detection with baton's real Stop hook, and the dry run, which
must spawn nothing and write nothing."""
import contextlib, io, json, os, subprocess, sys, tempfile, types, unittest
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


if __name__ == "__main__":
    unittest.main()
