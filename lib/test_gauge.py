#!/usr/bin/env python3
"""맥락 게이지(lib/gauge.py)와 그 설정 쓰기(lib/gauge_setup.py). 실제 캐시·설정·~/.claude는 건드리지 않는다(임시 폴더)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GAUGE = os.path.join(HERE, "gauge.py")
SETUP = os.path.join(HERE, "gauge_setup.py")
sys.path.insert(0, HERE)
import gauge_setup  # noqa: E402


def call(ctx, model="claude-opus-5-5", sidechain=False):
    """메인 스레드 assistant 한 줄 — 맥락은 input + 캐시 쓰기 + 캐시 읽기(hooks/test_split_notice.py와 같은 모양)."""
    return json.dumps({"type": "assistant", "isSidechain": sidechain, "message": {
        "model": model, "usage": {"input_tokens": 1, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": ctx - 1001}}})


def status(tokens=None, size=1_000_000, pct="auto", sid="s1", transcript=None, usage="auto"):
    """상태 줄 입력. tokens는 지금 맥락(캐시 읽기에 담는다). pct="auto"면 tokens ÷ size."""
    cw = {"context_window_size": size}
    if usage == "auto":
        usage = None if tokens is None else {"input_tokens": 5, "output_tokens": 300, "cache_creation_input_tokens": 1000,
                                             "cache_read_input_tokens": tokens - 1005}
    cw["current_usage"] = usage
    cw["used_percentage"] = (tokens * 100 / size if tokens and size else None) if pct == "auto" else pct
    d = {"session_id": sid, "model": {"id": "claude-opus-5-5"}, "context_window": cw}
    if transcript:
        d["transcript_path"] = transcript
    return d


class GaugeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.transcript = os.path.join(self.root, "s.jsonl")
        self.write([call(70_000), call(90_000)])

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, lines, path=None):
        with open(path or self.transcript, "w", encoding="utf-8") as f:
            f.write("\n".join([json.dumps({"type": "user", "message": {"content": "시작"}})] + lines) + "\n")

    def run_gauge(self, data, lang="ko", env=None, raw=None, window="1000000"):
        """window: CLAUDE_CODE_AUTO_COMPACT_WINDOW. 기본은 1M으로 되돌린 사용자(% 표시), None이면 정하지 않음(2.1.334 기본 40만)."""
        e = os.environ.copy()
        for k in ("BATON_GAUGE", "BATON_LANG", "LC_ALL", "LC_MESSAGES", "LANG", "CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
            e.pop(k, None)
        e.update({"XDG_CACHE_HOME": os.path.join(self.root, "cache"), "XDG_CONFIG_HOME": os.path.join(self.root, "config"),
                  "BATON_LANG": lang, "CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude")})  # 실제 ~/.claude/settings.json을 읽지 않게
        if window:
            e["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = window
        e.update(env or {})
        r = subprocess.run([sys.executable, GAUGE], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env=e, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")  # 오류 추적을 내지 않는다
        self.assertLessEqual(len(r.stdout.splitlines()), 1)  # 한 줄 — 내 상태 줄과 합칠 수 있게
        return r.stdout.strip()

    def test_normal_1m_window_korean(self):
        out = self.run_gauge(status(310_000, transcript=self.transcript))
        self.assertTrue(out.startswith("[baton] 대화 31% (31만/100만 토큰)"), out)
        self.assertIn("지금 넘기면 호출마다 약 23만 6천 덜 읽음 (추정)", out)  # 310,000 − (70,000 + 4,000)
        self.assertIn("대개 더 쌈", out)  # 25만 이상 — 비용 문장
        self.assertNotRegex(out, r"\$|달러|원 ")  # 돈으로 말하지 않는다

    def test_normal_1m_window_english(self):
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en")
        self.assertTrue(out.startswith("[baton] context 31% (310K/1M tokens)"), out)
        self.assertIn("hand off now: ~236K fewer tokens per call (est.)", out)
        self.assertIn("usually cheaper", out)
        self.assertNotIn("$", out)

    def test_200k_window_shows_its_own_percent_and_no_cost_claim(self):
        # 200K 창은 25만 전에 압축된다 — 맥락 문턱 알림은 안 울리지만 게이지는 그 창의 %를 보인다
        out = self.run_gauge(status(150_000, size=200_000, transcript=self.transcript), lang="en")
        self.assertTrue(out.startswith("[baton] context 75% (150K/200K tokens)"), out)
        self.assertIn("~76K fewer tokens per call (est.)", out)
        self.assertNotIn("cheaper", out)

    def settings(self, data):
        d = os.path.join(self.root, "claude")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "settings.json"), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def test_1m_default_window_shows_tokens_and_room_until_compact(self):
        # 2.1.334: 1M 창도 기본 40만 창에서 약 36만 7천에 요약 — 1M 기준 %는 빼고 남은 양을 보인다
        out = self.run_gauge(status(310_000, transcript=self.transcript), window=None)
        self.assertEqual(out, "[baton] 대화 31만 토큰 · 요약까지 약 5만 7천 · 지금 넘기면 호출마다 약 23만 6천 덜 읽음 (추정)")
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window=None)
        self.assertEqual(out, "[baton] context 310K tokens · ~57K until auto-compact · hand off now: ~236K fewer tokens per call (est.)")
        self.assertNotIn("%", out)

    def test_compact_window_from_env_first_then_settings(self):
        self.settings({"autoCompactWindow": 500_000})
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window=None)
        self.assertIn("~157K until auto-compact", out)  # 설정 키: 500K − 33K − 310K
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window="600000")
        self.assertIn("~257K until auto-compact", out)  # 환경변수가 설정보다 먼저
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window="50000")
        self.assertIn("~157K until auto-compact", out)  # 10만 아래 환경변수는 무시하고 설정으로
        for bad in ("{ not json", "[1]", json.dumps({"autoCompactWindow": "500000"}), json.dumps({"autoCompactWindow": True})):
            self.settings(bad)
            out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window=None)
            self.assertIn("~57K until auto-compact", out, bad)  # 못 읽으면 조용히 기본 40만

    def test_compact_window_is_capped_by_the_model_window(self):
        out = self.run_gauge(status(310_000, transcript=self.transcript), lang="en", window="2000000")
        self.assertTrue(out.startswith("[baton] context 31% (310K/1M tokens)"), out)  # 1M으로 상한 — 되돌린 사용자와 같다
        self.assertIn("usually cheaper", out)
        out = self.run_gauge(status(150_000, size=200_000, transcript=self.transcript), lang="en", window="400000")
        self.assertTrue(out.startswith("[baton] context 75% (150K/200K tokens)"), out)  # 200K 창은 200K가 상한

    def test_200k_window_keeps_percent_by_default(self):
        out = self.run_gauge(status(150_000, size=200_000, transcript=self.transcript), window=None)
        self.assertTrue(out.startswith("[baton] 대화 75% (15만/20만 토큰)"), out)
        self.assertNotIn("요약까지", out)

    def test_no_room_left_drops_the_piece(self):
        out = self.run_gauge(status(367_000, transcript=self.transcript), lang="en", window=None)
        self.assertEqual(out, "[baton] context 367K tokens · hand off now: ~293K fewer tokens per call (est.)")
        out = self.run_gauge(status(380_000, transcript=self.transcript), window=None)
        self.assertNotIn("요약까지", out)
        self.assertTrue(out.startswith("[baton] 대화 38만 토큰 · 지금 넘기면"), out)

    def test_cost_claim_needs_a_1m_compact_window(self):
        # 비용 문장의 근거는 1M 창에서 97만 근처까지 간 세션 — 약 37만에 요약되는 환경에서는 확인되지 않았다
        for w in (None, "800000"):
            self.assertNotIn("cheaper", self.run_gauge(status(330_000, transcript=self.transcript), lang="en", window=w))
        self.settings({"autoCompactWindow": 1_000_000})
        self.assertIn("cheaper", self.run_gauge(status(330_000, transcript=self.transcript), lang="en", window=None))

    def test_null_used_percentage_is_computed_from_usage(self):
        out = self.run_gauge(status(120_000, pct=None, transcript=self.transcript), lang="en")
        self.assertTrue(out.startswith("[baton] context 12% (120K/1M tokens)"), out)

    def test_before_the_first_reply(self):
        out = self.run_gauge(status(None, pct=None, transcript=self.transcript), lang="en")
        self.assertEqual(out, "[baton] context: before the first reply")
        self.assertEqual(self.run_gauge(status(None, pct=None)), "[baton] 대화: 첫 응답 전")

    def test_zero_usage_after_compact_is_not_zero_percent(self):
        zeros = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
        out = self.run_gauge(status(None, pct=None, usage=zeros, transcript=self.transcript), lang="en")
        self.assertEqual(out, "[baton] context: before the first reply")  # 0%로 보이지 않는다
        out = self.run_gauge(status(None, pct=8, usage=zeros, transcript=self.transcript), lang="en")
        self.assertTrue(out.startswith("[baton] context 8% (80K/1M tokens)"), out)  # %가 있으면 그것으로 토큰을 센다
        self.assertIn("nothing to gain from a handoff yet", out)  # 80K ≤ 70K + 24K

    def test_below_min_gain_gives_no_number(self):
        out = self.run_gauge(status(94_000, transcript=self.transcript))  # 첫 7만 + 2만 4천 = 9만 4천, 같으면 아직
        self.assertIn("지금 넘겨도 아직 줄 것 없음", out)
        self.assertNotIn("덜 읽음", out)
        out = self.run_gauge(status(95_000, transcript=self.transcript))
        self.assertIn("약 2만 1천 덜 읽음 (추정)", out)

    def test_cost_claim_only_from_250k(self):
        self.assertNotIn("cheaper", self.run_gauge(status(249_999, transcript=self.transcript), lang="en"))
        self.assertIn("cheaper", self.run_gauge(status(250_000, transcript=self.transcript), lang="en"))
        # 기본 설정이 자동 요약하는 자리(36만 7천)부터는 비용을 말하지 않는다 — 알림과 같은 규칙(split-notice CLAIM_BELOW)
        self.assertIn("cheaper", self.run_gauge(status(366_999, transcript=self.transcript), lang="en"))
        self.assertNotIn("cheaper", self.run_gauge(status(367_000, transcript=self.transcript), lang="en"))
        self.assertNotIn("cheaper", self.run_gauge(status(600_000, transcript=self.transcript), lang="en"))

    def test_off_switch(self):
        self.assertEqual(self.run_gauge(status(310_000, transcript=self.transcript), env={"BATON_GAUGE": "off"}), "")
        cfg = os.path.join(self.root, "config", "baton")
        os.makedirs(cfg)
        with open(os.path.join(cfg, "config.json"), "w") as f:
            json.dump({"version": 1, "global": {"BATON_GAUGE": "off"}, "repos": {}}, f)
        self.assertEqual(self.run_gauge(status(310_000, transcript=self.transcript)), "")  # 설정 파일 전역 절도
        self.assertNotEqual(self.run_gauge(status(310_000, transcript=self.transcript), env={"BATON_GAUGE": "on"}), "")

    def test_malformed_input_prints_nothing_and_never_crashes(self):
        for raw in ("", "not json", "[1, 2]", "null", "[" * 100000):
            self.assertEqual(self.run_gauge(None, raw=raw), "", raw[:10])
        for bad in ({"context_window": "x"}, {"context_window": {"context_window_size": "1M", "used_percentage": "31",
                                                                 "current_usage": {"input_tokens": "a"}}},
                    {"context_window": {"current_usage": [1]}, "session_id": ["x"], "transcript_path": 5}):
            self.assertIn("[baton]", self.run_gauge(bad))  # 모양이 틀린 값은 모름으로 — 짧은 줄
        out = self.run_gauge(status(310_000, sid="../../etc", transcript=self.transcript), lang="en")
        self.assertTrue(out.startswith("[baton] context 31%"))  # 폴더 이름이 될 수 없는 sid는 캐시하지 않는다
        self.assertFalse(os.path.exists(os.path.join(self.root, "etc")))

    def test_missing_transcript_shows_size_without_estimate(self):
        out = self.run_gauge(status(310_000, transcript=os.path.join(self.root, "nope.jsonl")), lang="en")
        self.assertEqual(out, "[baton] context 31% (310K/1M tokens)")
        self.assertEqual(self.run_gauge(status(310_000), lang="en"), "[baton] context 31% (310K/1M tokens)")
        self.assertFalse(os.path.exists(os.path.join(self.root, "cache", "baton", "gauge", "s1", "first")))  # 모름은 남기지 않는다

    def test_first_call_context_is_cached_per_session(self):
        self.run_gauge(status(310_000, transcript=self.transcript))
        p = os.path.join(self.root, "cache", "baton", "gauge", "s1", "first")
        with open(p) as f:
            self.assertEqual(f.read(), "70000")
        self.write([call(150_000)])  # 기록이 바뀌어도 이 대화는 캐시를 쓴다 — 기록을 다시 열지 않는다
        self.assertIn("약 23만 6천", self.run_gauge(status(310_000, transcript=self.transcript)))
        os.remove(self.transcript)
        self.assertIn("약 23만 6천", self.run_gauge(status(310_000, transcript=self.transcript)))
        other = os.path.join(self.root, "t.jsonl")
        self.write([call(150_000)], other)
        self.assertIn("약 15만 6천", self.run_gauge(status(310_000, sid="s2", transcript=other)))  # 대화마다 따로

    def test_first_call_skips_sidechain_and_synthetic_lines(self):
        self.write([call(5_000, sidechain=True), call(9_000, model="<synthetic>"), call(70_000)])
        self.assertIn("~236K", self.run_gauge(status(310_000, transcript=self.transcript), lang="en"))

    def test_no_assistant_yet_is_not_cached(self):
        self.write([])
        self.assertEqual(self.run_gauge(status(310_000, transcript=self.transcript), lang="en"), "[baton] context 31% (310K/1M tokens)")
        self.write([call(70_000)])
        self.assertIn("~236K", self.run_gauge(status(310_000, transcript=self.transcript), lang="en"))


class GaugeSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.settings = os.path.join(self.home, ".claude", "settings.json")
        self.proj = os.path.join(self.home, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, data):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def read(self):
        with open(self.settings, encoding="utf-8") as f:
            return json.load(f)

    def setup(self, *args, lang="en", env=None):
        e = os.environ.copy()
        e.pop("CLAUDE_CONFIG_DIR", None)  # 실제 설정 폴더를 읽지 않게
        e.update({"HOME": self.home, "BATON_LANG": lang, "XDG_CONFIG_HOME": os.path.join(self.home, "config"),
                  "CLAUDE_PROJECT_DIR": self.proj})
        e.update(env or {})
        return subprocess.run([sys.executable, SETUP, *args], capture_output=True, text=True, env=e, timeout=30)

    def install(self, *versions, config_dir=None):
        for v in versions:
            d = os.path.join(config_dir or os.path.join(self.home, ".claude"), "plugins", "cache", "mkt", "baton", v, "lib")
            os.makedirs(d)
            with open(os.path.join(d, "gauge.py"), "w") as f:
                f.write(f"import sys\nprint('gauge {v}', sys.stdin.read().strip())\n")

    def run_command(self, cmd, stdin='{"a": 1}', env=None, cwd=None):
        e = os.environ.copy()
        e.pop("CLAUDE_CONFIG_DIR", None)
        e["HOME"] = self.home
        e.update(env or {})
        return subprocess.run(["sh", "-c", cmd], input=stdin, capture_output=True, text=True, env=e, cwd=cwd, timeout=30)

    def test_refuses_to_write_without_apply(self):
        r = self.setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Nothing has been written yet", r.stdout)
        self.assertIn(json.dumps(gauge_setup.COMMAND)[1:-1], r.stdout)  # 쓸 명령을 그대로 보인다
        self.assertFalse(os.path.exists(self.settings))
        self.put({"model": "opus"})
        self.setup()
        self.assertEqual(self.read(), {"model": "opus"})
        self.assertNotEqual(self.setup("yes").returncode, 0)  # apply 말고는 쓰는 길이 없다
        self.assertEqual(self.read(), {"model": "opus"})

    def test_apply_adds_status_line_and_keeps_other_settings(self):
        self.put({"model": "opus", "env": {"X": "1"}})
        os.chmod(self.settings, 0o644)
        r = self.setup("apply", lang="ko")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("statusLine을 썼다", r.stdout)
        data = self.read()
        self.assertEqual(data["model"], "opus")
        self.assertEqual(data["env"], {"X": "1"})
        self.assertEqual(data["statusLine"], {"type": "command", "command": gauge_setup.COMMAND, "padding": 0})
        self.assertEqual(os.stat(self.settings).st_mode & 0o777, 0o644)  # 권한은 그대로
        with open(self.settings + ".baton-bak") as f:
            self.assertEqual(json.load(f), {"model": "opus", "env": {"X": "1"}})  # 쓰기 전 원본
        self.assertIn("statusLine만 지운다", r.stdout)  # 되돌리기는 statusLine만 — 백업을 통째로 되돌리라고 하지 않는다
        r = self.setup("apply")
        self.assertIn("already on", r.stdout)  # 두 번 감싸지 않는다

    def test_apply_creates_missing_settings(self):
        self.assertEqual(self.setup("apply").returncode, 0)
        self.assertEqual(self.read()["statusLine"]["command"], gauge_setup.COMMAND)
        self.assertFalse(os.path.exists(self.settings + ".baton-bak"))

    def test_apply_wraps_an_existing_status_line(self):
        self.put({"statusLine": {"type": "command", "command": "read x; echo mine # note", "padding": 2, "refreshInterval": 5}})
        self.assertIn("wraps the current statusLine", self.setup().stdout)
        r = self.setup("apply")
        self.assertEqual(r.returncode, 0)
        undo = [x for x in r.stdout.splitlines() if x.startswith("To undo:")]
        self.assertEqual(len(undo), 1, r.stdout)
        self.assertIn("set only statusLine", undo[0])  # 그 사이 바뀐 다른 설정은 건드리지 않게 statusLine만
        self.assertIn('"command": "read x; echo mine # note"', undo[0])  # 원래 값을 그대로 보인다
        sl = self.read()["statusLine"]
        self.assertEqual((sl["padding"], sl["refreshInterval"], sl["type"]), (2, 5, "command"))
        self.assertIn("read x; echo mine # note", sl["command"])
        self.install("1.1.1")
        r = self.run_command(sl["command"])
        self.assertEqual(r.stdout.splitlines(), ["mine", 'gauge 1.1.1 {"a": 1}'])  # 원래 명령이 먼저, 같은 입력으로 게이지가 다음

    def test_command_runs_newest_version_or_nothing(self):
        r = self.run_command(gauge_setup.COMMAND)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))  # 설치본이 없으면 아무것도 내지 않는다
        self.install("1.0.9", "1.1.10", "1.1.2")
        self.assertEqual(self.run_command(gauge_setup.COMMAND).stdout.strip(), 'gauge 1.1.10 {"a": 1}')  # 문자열 순이 아니라 버전 순

    def test_command_ignores_modules_in_the_working_folder(self):
        self.install("1.1.1")
        work = os.path.join(self.home, "work")
        os.makedirs(work)
        for name in ("glob.py", "re.py"):
            with open(os.path.join(work, name), "w") as f:
                f.write("print('hijacked')\nraise SystemExit(3)\n")
        r = self.run_command(gauge_setup.COMMAND, cwd=work)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'gauge 1.1.1 {"a": 1}'), r.stderr)  # 작업 폴더의 glob.py가 대신 돌지 않는다

    def test_follows_claude_config_dir(self):
        cfg = os.path.join(self.home, "cfg")
        env = {"CLAUDE_CONFIG_DIR": cfg}
        r = self.setup("apply", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(cfg, "settings.json")) as f:
            self.assertEqual(json.load(f)["statusLine"]["command"], gauge_setup.COMMAND)
        self.assertFalse(os.path.exists(self.settings))  # ~/.claude에는 쓰지 않는다
        self.install("1.0.1")
        self.install("1.1.1", config_dir=cfg)
        self.assertEqual(self.run_command(gauge_setup.COMMAND, env=env).stdout.strip(), 'gauge 1.1.1 {"a": 1}')  # 돌 때 읽는다
        self.assertEqual(self.run_command(gauge_setup.COMMAND).stdout.strip(), 'gauge 1.0.1 {"a": 1}')  # 없으면 ~/.claude

    def test_leaves_broken_or_foreign_settings_alone(self):
        self.put("{ not json")
        r = self.setup("apply")
        self.assertNotEqual(r.returncode, 0)
        with open(self.settings) as f:
            self.assertEqual(f.read(), "{ not json")
        self.put({"statusLine": {"type": "static", "text": "hi"}})
        r = self.setup("apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("can't be wrapped", r.stdout)
        self.assertEqual(self.read(), {"statusLine": {"type": "static", "text": "hi"}})

    def test_warns_when_project_settings_hide_it(self):
        os.makedirs(os.path.join(self.proj, ".claude"))
        with open(os.path.join(self.proj, ".claude", "settings.local.json"), "w") as f:
            json.dump({"statusLine": {"type": "command", "command": "echo p"}}, f)
        self.assertIn("takes precedence", self.setup().stdout)

    def test_window_writes_1m_only_with_apply_and_only_when_unset(self):
        self.put({"model": "opus"})
        r = self.setup("window")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Nothing has been written yet", r.stdout)
        self.assertEqual(self.read(), {"model": "opus"})  # 읽기만
        self.assertNotEqual(self.setup("window", "yes").returncode, 0)
        self.assertEqual(self.read(), {"model": "opus"})
        r = self.setup("window", "apply", lang="ko")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), {"model": "opus", "autoCompactWindow": 1_000_000})  # 다른 설정은 그대로
        self.assertIn("autoCompactWindow만 지운다", r.stdout)  # 되돌리는 법
        self.assertIn(".baton-bak", r.stdout)  # 이번에 만든 백업은 어디 있는지 알린다
        with open(self.settings + ".baton-bak") as f:
            self.assertEqual(json.load(f), {"model": "opus"})
        self.assertIn("Not changing it", self.setup("window", "apply").stdout)  # 두 번째는 쓰지 않는다

    def test_window_keeps_a_value_the_user_set(self):
        for v in (500_000, 100_000, "400000", None):  # 무엇이든 이미 있으면 사용자의 선택
            self.put({"autoCompactWindow": v})
            r = self.setup("window", "apply")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Not changing it", r.stdout)
            self.assertEqual(self.read(), {"autoCompactWindow": v})
            self.assertFalse(os.path.exists(self.settings + ".baton-bak"))

    def test_window_creates_missing_settings_and_says_when_env_wins(self):
        r = self.setup("window", "apply", env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "300000"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("takes precedence", r.stdout)
        self.assertEqual(self.read(), {"autoCompactWindow": 1_000_000})

    def test_window_says_when_a_per_model_window_wins_and_keeps_it(self):
        ms = {"claude-x": {"autoCompactWindow": 400_000}, "claude-y": {"effort": "high"}}
        self.put({"modelSettings": ms})
        r = self.setup("window", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("claude-x", r.stdout)
        self.assertNotIn("claude-y", r.stdout)
        self.assertIn("takes precedence for that model", r.stdout)
        self.assertEqual(self.read(), {"modelSettings": ms, "autoCompactWindow": 1_000_000})
        self.put({"modelSettings": "odd"})  # 모양이 다르면 조용히 넘어간다
        self.assertEqual(self.setup("window", "apply").returncode, 0)

    def test_window_leaves_broken_settings_alone(self):
        self.put("{broken")
        r = self.setup("window", "apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Not overwriting", r.stderr)
        with open(self.settings) as f:
            self.assertEqual(f.read(), "{broken")

    def test_window_leaves_a_read_only_settings_file_alone(self):
        self.put({"model": "opus"})
        os.chmod(self.settings, 0o444)
        r = self.setup("window", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("read-only", r.stdout)
        self.assertEqual(self.read(), {"model": "opus"})
        self.assertFalse(os.path.exists(self.settings + ".baton-bak"))

    def test_window_keeps_a_backup_that_is_already_there(self):
        self.put({"model": "opus"})
        with open(self.settings + ".baton-bak", "w") as f:
            f.write("the original before /baton-gauge")
        r = self.setup("window", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), {"model": "opus", "autoCompactWindow": 1_000_000})
        with open(self.settings + ".baton-bak") as f:
            self.assertEqual(f.read(), "the original before /baton-gauge")
        self.assertNotIn(".baton-bak", r.stdout)  # 이번에 만든 백업이 아니면 가리키지 않는다

    def test_window_written_by_setup_is_what_the_gauge_reads(self):
        self.setup("window", "apply")
        old = {k: os.environ.get(k) for k in ("HOME", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_AUTO_COMPACT_WINDOW")}
        try:
            os.environ["HOME"] = self.home
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
            os.environ.pop("CLAUDE_CODE_AUTO_COMPACT_WINDOW", None)
            import gauge
            self.assertEqual(gauge.compact_window(1_000_000), 1_000_000)
            self.assertEqual(gauge.compact_window(200_000), 200_000)  # 작은 창은 모델 창으로 상한
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
