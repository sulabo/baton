#!/usr/bin/env python3
"""설정 파일: 환경변수 > 저장소 절 > 전역 절 > 기본값, 깨진 파일은 없는 것으로, 쓰기는 600·700·바꿔치기. 훅이 설정을 실제로 읽는다."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(os.path.dirname(HERE), "hooks")
sys.path.insert(0, HERE)
import config
import i18n

KEYS = ("BATON_HANDOFF_NUDGE_FILES", "BATON_SPLIT_TOKENS", "BATON_HANDOFF_TRIGGERS_EXTRA", "BATON_OBSERVE", "BATON_LOG",
        "BATON_HANDOFF_NUDGE", "BATON_HANDOFF_CHECK", "BATON_SPLIT_NOTICE", "BATON_HANDOFF_INJECT", "BATON_DRIFT_NOTICE",
        "CLAUDE_PROJECT_DIR")


class ConfigFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.xdg = os.path.join(self.tmp.name, "xdg")
        self.repo = os.path.join(self.tmp.name, "저장소")
        os.makedirs(self.repo)
        env = {k: v for k, v in os.environ.items() if k not in KEYS}
        env["XDG_CONFIG_HOME"] = self.xdg
        env["BATON_LANG"] = "ko"  # 한국어 출력을 보는 테스트 — 영어는 EnglishConfigTest
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start(); self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        os.makedirs(os.path.dirname(config.path()), exist_ok=True)
        with open(config.path(), "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False))


class ConfigTest(ConfigFixture):
    def test_precedence_env_repo_global_default(self):
        self.assertEqual(config.get("BATON_HANDOFF_NUDGE_FILES", self.repo, "3"), "3")
        self.write({"global": {"BATON_HANDOFF_NUDGE_FILES": "4"}})
        self.assertEqual(config.get("BATON_HANDOFF_NUDGE_FILES", self.repo, "3"), "4")
        self.write({"global": {"BATON_HANDOFF_NUDGE_FILES": "4"}, "repos": {config.repo_key(self.repo): {"BATON_HANDOFF_NUDGE_FILES": 5}}})
        self.assertEqual(config.get("BATON_HANDOFF_NUDGE_FILES", self.repo, "3"), "5")
        self.assertEqual(config.get("BATON_HANDOFF_NUDGE_FILES", None, "3"), "4")  # 저장소를 모르면 전역
        os.environ["BATON_HANDOFF_NUDGE_FILES"] = ""
        self.assertEqual(config.get("BATON_HANDOFF_NUDGE_FILES", self.repo, "3"), "")  # 빈 환경변수도 이긴다(기존 동작 그대로)

    def test_repo_key_normalizes_nfd_and_symlink(self):
        import unicodedata
        link = os.path.join(self.tmp.name, "link")
        os.symlink(self.repo, link)
        self.write({"repos": {config.repo_key(self.repo): {"BATON_SPLIT_TOKENS": "300000"}}})
        self.assertEqual(config.get("BATON_SPLIT_TOKENS", link), "300000")
        self.assertEqual(config.get("BATON_SPLIT_TOKENS", unicodedata.normalize("NFD", self.repo)), "300000")

    def test_bom_stripped_from_terms(self):
        self.write({"global": {"private_terms": ["\ufeff홍길동", "\ufeff"]}})
        self.assertEqual(config.terms("private_terms"), ["홍길동"])

    def test_lists_repo_adds_to_global_and_env_replaces(self):
        self.write({"global": {"private_terms": ["Kim", 3, " ", "kim2"]},
                    "repos": {config.repo_key(self.repo): {"private_terms": ["Lee", "Kim"]}}})
        self.assertEqual(config.terms("private_terms", self.repo), ["Kim", "kim2", "Lee"])
        self.assertEqual(config.terms("private_terms"), ["Kim", "kim2"])
        os.environ["private_terms"] = "x"  # BATON_ 이 아닌 이름은 환경변수로 덮지 않는다
        self.assertEqual(config.terms("private_terms"), ["Kim", "kim2"])
        os.environ["BATON_HANDOFF_TRIGGERS_EXTRA"] = "계속, 지난번 ,"
        self.assertEqual(config.terms("BATON_HANDOFF_TRIGGERS_EXTRA", self.repo), ["계속", "지난번"])

    def test_missing_malformed_and_wrong_types_act_as_absent(self):
        for bad in ("{", "[]", '"x"', json.dumps({"global": [], "repos": "x"}),
                    json.dumps({"global": {"BATON_SPLIT_TOKENS": True, "private_terms": "Kim"},
                                "repos": {config.repo_key(self.repo): ["x"]}})):
            self.write(bad)
            self.assertEqual(config.get("BATON_SPLIT_TOKENS", self.repo, "250000,450000"), "250000,450000", bad)
            self.assertEqual(config.terms("private_terms", self.repo), [], bad)
        os.remove(config.path())
        self.assertIsNone(config.load())

    def test_deep_nesting_and_oversize_act_as_absent(self):
        self.write("[" * 200000)  # json이 RecursionError를 낸다
        self.assertIsNone(config.load())
        self.write(json.dumps({"global": {"BATON_SPLIT_TOKENS": "300000"}, "pad": "x" * config.MAX_BYTES}))
        self.assertIsNone(config.load())
        self.assertEqual(config.get("BATON_SPLIT_TOKENS", None, "250000,450000"), "250000,450000")

    def test_load_parsed_once_until_file_changes(self):
        self.write({"global": {"BATON_SPLIT_TOKENS": "300000"}})
        with mock.patch("json.load", wraps=json.load) as jl:
            for _ in range(5):
                config.get("BATON_SPLIT_TOKENS", self.repo)
            self.assertEqual(jl.call_count, 1)
            config.update(None, {"BATON_SPLIT_TOKENS": "350000"})
            self.assertEqual(config.get("BATON_SPLIT_TOKENS"), "350000")

    def test_repo_key_is_git_toplevel(self):
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True)
        app = os.path.join(self.repo, "app", "src"); os.makedirs(app)
        self.assertEqual(config.repo_key(app), config.repo_key(self.repo))
        config.update(self.repo, add={"private_terms": ["홍길동"]})
        self.assertEqual(config.terms("private_terms", app), ["홍길동"])
        plain = os.path.join(self.tmp.name, "plain"); os.makedirs(plain)  # git이 아니면 경로 그대로
        self.assertEqual(config.repo_key(plain), config.repo_key(os.path.realpath(plain)))

    def test_symlinked_config_written_through(self):
        real = os.path.join(self.tmp.name, "dotfiles", "baton.json")
        os.makedirs(os.path.dirname(real))
        with open(real, "w", encoding="utf-8") as f:
            f.write("{}")
        os.makedirs(os.path.dirname(config.path()))
        os.symlink(real, config.path())
        config.update(None, {"BATON_SPLIT_TOKENS": "300000"})
        self.assertTrue(os.path.islink(config.path()))
        with open(real, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["global"], {"BATON_SPLIT_TOKENS": "300000"})

    def test_unreadable_file_acts_as_absent(self):
        self.write({"global": {"BATON_SPLIT_TOKENS": "300000"}})
        with mock.patch("builtins.open", side_effect=PermissionError("권한")):
            self.assertEqual(config.get("BATON_SPLIT_TOKENS", None, "250000,450000"), "250000,450000")

    def test_home_unset(self):
        del os.environ["XDG_CONFIG_HOME"]
        os.environ.pop("HOME", None)
        self.assertIsNone(config.path())
        self.assertEqual(config.get("BATON_SPLIT_TOKENS", self.repo, "250000,450000"), "250000,450000")
        with self.assertRaises(ValueError):
            config.update(None, {"BATON_SPLIT_TOKENS": "300000"})

    def test_write_permissions_and_preserves_other_repos(self):
        other = config.repo_key(os.path.join(self.tmp.name, "다른"))
        p = config.update(other, {"BATON_SPLIT_TOKENS": "300000,400000"})
        self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")
        self.assertEqual(oct(os.stat(os.path.dirname(p)).st_mode & 0o777), "0o700")
        config.update(self.repo, {"BATON_HANDOFF_NUDGE_FILES": "4"}, add={"private_terms": ["Kim"]})
        config.update(self.repo, add={"private_terms": ["Kim", "Lee"]})
        config.update(None, {"BATON_OBSERVE": "off"})
        data = config.load()
        self.assertEqual(data["repos"][other], {"BATON_SPLIT_TOKENS": "300000,400000"})
        self.assertEqual(data["repos"][config.repo_key(self.repo)], {"BATON_HANDOFF_NUDGE_FILES": "4", "private_terms": ["Kim", "Lee"]})
        self.assertEqual(data["global"], {"BATON_OBSERVE": "off"})
        self.assertEqual(data["version"], 1)
        self.assertEqual([f for f in os.listdir(os.path.dirname(p)) if f != "config.json"], [])  # 임시 파일이 남지 않는다
        config.update(self.repo, unset=["BATON_HANDOFF_NUDGE_FILES", "private_terms"])
        self.assertNotIn(config.repo_key(self.repo), config.load()["repos"])  # 빈 절은 지운다

    def test_malformed_file_not_overwritten(self):
        self.write("{깨진")
        with self.assertRaises(ValueError):
            config.update(self.repo, {"BATON_SPLIT_TOKENS": "300000"})
        with open(config.path(), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{깨진")

    def test_failed_write_leaves_old_file(self):
        config.update(None, {"BATON_SPLIT_TOKENS": "300000"})
        with mock.patch("json.dump", side_effect=RuntimeError("디스크")):
            with self.assertRaises(RuntimeError):
                config.update(None, {"BATON_SPLIT_TOKENS": "900000"})
        self.assertEqual(config.load()["global"], {"BATON_SPLIT_TOKENS": "300000"})
        self.assertEqual(os.listdir(os.path.dirname(config.path())), ["config.json"])

    def test_global_only_keys_ignore_repo_section(self):
        self.write({"repos": {config.repo_key(self.repo): {"BATON_OBSERVE": "off"}}})
        self.assertEqual(config.get("BATON_OBSERVE", self.repo), "")

    def test_status_does_not_echo_private_terms(self):
        config.update(self.repo, {"BATON_SPLIT_TOKENS": "300000"}, add={"private_terms": ["비밀이름"]})
        out = "\n".join(config.status(self.repo))
        self.assertIn("BATON_SPLIT_TOKENS=300000", out)
        self.assertIn("private_terms: 1개", out)
        self.assertNotIn("비밀이름", out)


    def test_status_marks_values_that_are_not_used(self):
        os.environ["BATON_LANG"] = "ko"
        config.update(None, {"BATON_SPLIT_TOKENS": "abc", "BATON_HANDOFF_AUTO": "off"})
        out = config.status(self.repo)
        self.assertIn("  BATON_SPLIT_TOKENS=abc — 쓰이지 않는 값: 쉼표로 나눈 1000 이상 정수여야 한다(예: 250000,450000)", out)
        self.assertIn("  BATON_HANDOFF_AUTO=off", out)
        os.environ["BATON_SPLIT_TOKENS"] = "250k"
        self.assertIn("  BATON_SPLIT_TOKENS=250k (환경변수) — 쓰이지 않는 값: 쉼표로 나눈 1000 이상 정수여야 한다(예: 250000,450000)",
                      config.status(self.repo))

    def test_status_does_not_call_a_relative_log_path_unused(self):
        config.update(None, {"BATON_LOG": "runs.jsonl"})  # lib/runlog.py는 상대 경로도 그대로 쓴다
        self.assertIn("  BATON_LOG=runs.jsonl", config.status(self.repo))

    def test_status_shows_environment_values_without_a_config_file(self):
        os.environ["BATON_SPLIT_TOKENS"] = "300000"
        for broken in (False, True):
            if broken:
                self.write("{broken")
            out = "\n".join(config.status(self.repo, "en"))
            self.assertIn("\n  BATON_SPLIT_TOKENS=300000 (environment variable)\n", out)


class EnglishConfigTest(ConfigFixture):
    """BATON_LANG=en이면 상태 줄·거절 이유·쓰기 오류가 영어다. 출력 언어 줄은 그 언어를 정한 곳을 말한다."""

    def setUp(self):
        super().setUp()
        os.environ["BATON_LANG"] = "en"
        self.apple = None  # macOS 언어 목록(AppleLanguages)인 척하는 값 — 기본은 못 읽음
        p = mock.patch.object(i18n, "_apple_languages", lambda: self.apple)
        p.start(); self.addCleanup(p.stop)

    def locale(self, **env):
        for k in ("BATON_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
            os.environ.pop(k, None)
        os.environ.update(env)

    def test_status_english(self):
        self.assertEqual(config.status(self.repo), [
            f"Config file: none ({config.path()}). /baton-setup has not been run. Only code defaults and environment variables apply",
            "  BATON_LANG=en (environment variable)",
            "Output language: en (source: the BATON_LANG environment variable)"])
        config.update(self.repo, {"BATON_SPLIT_TOKENS": "300000"}, add={"private_terms": ["secret name"]})
        out = "\n".join(config.status(self.repo))
        for want in (f"Config file: read ({config.path()}, mode 600)", "Section for this repo: yes", "  BATON_SPLIT_TOKENS=300000",
                     "  BATON_LANG=en (environment variable)", "  private_terms: 1 entry"):
            self.assertIn(want, out)
        self.assertNotIn("secret name", out)
        self.assertIsNone(re.search("[\uac00-\ud7a3]", out), out)
        self.write("{broken")
        self.assertIn("present but unreadable", config.status(self.repo)[0])

    def test_language_line_names_the_source(self):
        self.locale(LANG="ko_KR.UTF-8")
        self.assertEqual(config.status(self.repo)[-1], "출력 언어: ko(정한 곳: 로캘 LANG=ko_KR.UTF-8)")
        self.locale(LC_ALL="C.UTF-8", LANG="ko_KR.UTF-8")
        self.assertEqual(config.status(self.repo)[-1], "Output language: en (source: the locale, LC_ALL=C.UTF-8)")
        self.locale()
        self.assertEqual(config.status(self.repo)[-1],
                         "Output language: en (source: the default, as neither BATON_LANG nor a locale variable is set)")
        config.update(None, {"BATON_LANG": "ko"})
        self.assertEqual(config.status(self.repo)[-1], "출력 언어: ko(정한 곳: 설정 파일의 BATON_LANG)")
        os.environ["BATON_LANG"] = "auto"  # auto는 로캘을 따른다 — 설정 파일의 ko보다 환경변수가 이긴다
        os.environ["LANG"] = "en_US.UTF-8"
        self.assertEqual(config.status(self.repo)[-1], "Output language: en (source: the locale, LANG=en_US.UTF-8)")
        os.environ["BATON_LANG"] = ""  # 빈 환경변수는 없는 것 — 설정 파일의 ko가 보인다
        self.assertEqual(config.status(self.repo)[-1], "출력 언어: ko(정한 곳: 설정 파일의 BATON_LANG)")

    def test_language_line_names_the_macos_language_list(self):
        self.locale()
        self.apple = "ko-KR"
        self.assertEqual(config.status(self.repo)[-1], "출력 언어: ko(정한 곳: macOS 언어 목록 AppleLanguages=ko-KR)")
        self.apple = "en-US"
        self.assertEqual(config.status(self.repo)[-1],
                         "Output language: en (source: the macOS language list, AppleLanguages=en-US)")

    def test_invalid_reasons_english(self):
        cases = {("BATON_SPLIT_TOKENS", "999"): "must be whole numbers of 1000 or more, separated by commas "
                                                "(for example 250000,450000)",
                 ("BATON_HANDOFF_NUDGE_FILES", "0"): "must be a whole number of 1 or more",
                 ("BATON_SPLIT_NOTICE", "of"): "must be one of on/off/1/0/true/false/yes/no",
                 ("BATON_DRIFT_NOTICE", "of"): "must be one of on/off/1/0/true/false/yes/no",  # 1.0.2: 개념 지도 알림 끄기
                 ("BATON_LANG", "kr"): "must be one of ko, en, auto",
                 ("BATON_LOG", "x"): "must be an absolute path",
                 ("private_terms", "x"): "must be at least two characters long (a single character matches almost any text)",
                 ("BATON_NOPE", "1"): "unknown key"}
        for (k, v), want in cases.items():
            self.assertEqual(config.invalid(k, v), want)
        self.assertIsNone(config.invalid("BATON_DRIFT_NOTICE", "off"))  # /baton-setup apply가 받는다(SCALAR_KEYS)
        self.assertIsNone(config.invalid("BATON_SCOUT_HINT", "off"))  # 정찰 알림(hooks/scout-hint.py)
        self.assertIsNone(config.invalid("BATON_SCOUT_TOKENS", "150000"))
        self.assertIsNone(config.invalid("BATON_SCOUT_STREAK", "8"))
        self.assertEqual(config.invalid("BATON_SCOUT_TOKENS", "999"), "must be a whole number of 1000 or more (for example 200000)")
        self.assertEqual(config.invalid("BATON_SCOUT_STREAK", "0"), "must be a whole number of 1 or more")
        self.assertEqual(config.invalid("BATON_HANDOFF_NUDGE_FILES", "²"), "must be a whole number of 1 or more")  # int()가 못 읽는 숫자
        self.assertIn("BATON_DRIFT_NOTICE", config.SCALAR_KEYS)
        self.assertIsNone(config.invalid("BATON_HANDOFF_DRAFT", "off"))  # 초안 안내 끄기(12-01)
        self.assertEqual(config.invalid("BATON_HANDOFF_DRAFT", "of"), "must be one of on/off/1/0/true/false/yes/no")
        self.assertIn("BATON_HANDOFF_DRAFT", config.SCALAR_KEYS)
        self.assertIsNone(config.invalid("BATON_CONCEPT_BUILD", "off"))  # 노트를 고치면 지도 다시 만들기 끄기(12-12)
        self.assertEqual(config.invalid("BATON_CONCEPT_BUILD", "of"), "must be one of on/off/1/0/true/false/yes/no")
        self.assertIn("BATON_CONCEPT_BUILD", config.SCALAR_KEYS)
        self.assertEqual(config.invalid("BATON_LOG", "x", "ko"), "절대 경로여야 한다")
        self.assertIsNone(config.invalid("BATON_LANG", "EN", "ko"))

    def test_split_tokens_validation(self):
        for ok in ("250000,450000", "250000", " 250000 , 450000 ", "1000"):
            self.assertIsNone(config.invalid("BATON_SPLIT_TOKENS", ok), ok)
        for bad in ("", "0", "999", "250000,", "2.5e5", "250000,x", "-250000", "250000.0", "2\u00b2"):
            self.assertEqual(config.invalid("BATON_SPLIT_TOKENS", bad, "ko"), "쉼표로 나눈 1000 이상 정수여야 한다(예: 250000,450000)", bad)
        self.assertIn("BATON_SPLIT_TOKENS", config.SCALAR_KEYS)

    def test_write_errors_english(self):
        self.write("{broken")
        with self.assertRaises(ValueError) as e:
            config.update(self.repo, {"BATON_SPLIT_TOKENS": "300000"})
        self.assertIn("Not overwriting it", str(e.exception))
        self.write({"global": [], "repos": {}})
        with self.assertRaises(ValueError) as e:
            config.update(self.repo, {"BATON_SPLIT_TOKENS": "300000"})
        self.assertIn("global or repos in", str(e.exception))

    def test_cli_follows_locale(self):
        script = os.path.join(HERE, "config.py")
        env = {k: v for k, v in os.environ.items() if k not in ("BATON_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
        for lang, want in (("ko_KR.UTF-8", "설정 파일: 없음"), ("C.UTF-8", "Config file: none")):
            r = subprocess.run([sys.executable, script, self.repo], capture_output=True, text=True, env=dict(env, LANG=lang))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(want, r.stdout)


class HooksReadConfigTest(unittest.TestCase):
    """훅이 환경변수 대신 설정 파일을 읽고, 환경변수가 여전히 이기고, 깨진 설정에도 조용히 끝나는지."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.repo = os.path.join(self.root, "repo")
        os.makedirs(self.repo)
        self.xdg = os.path.join(self.root, "xdg")
        self.transcript = os.path.join(self.root, "s.jsonl")
        self.calls(100, 450)

    def calls(self, *ctxs):
        """파일 하나씩 고친 호출들. 맥락 토큰은 ctxs 차례로."""
        edits = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": f"/r/{i}.py"}}],
                                                   "usage": {"input_tokens": t}, "model": "m"}} for i, t in enumerate(ctxs)]
        with open(self.transcript, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(x) for x in [{"type": "user", "message": {"content": "시작"}}] + edits) + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, section):
        os.makedirs(os.path.join(self.xdg, "baton"), exist_ok=True)
        with open(os.path.join(self.xdg, "baton", "config.json"), "w", encoding="utf-8") as f:
            f.write(section if isinstance(section, str) else json.dumps({"repos": {config.repo_key(self.repo): section}}))

    def hook(self, name, payload, **env):
        e = {k: v for k, v in os.environ.items() if k not in KEYS}
        e.update(XDG_CONFIG_HOME=self.xdg, XDG_CACHE_HOME=os.path.join(self.root, "cache"),
                 BATON_LOG=os.path.join(self.root, "runs.jsonl"), CLAUDE_PROJECT_DIR=self.repo, BATON_LANG="ko")
        e.update(env)  # 한국어 출력을 본다(위). 영어는 각 훅의 테스트
        r = subprocess.run([sys.executable, os.path.join(HOOKS, name)], input=json.dumps(payload), text=True,
                           capture_output=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else None

    def stop(self, name, sid, **env):
        return self.hook(name, {"hook_event_name": "Stop", "transcript_path": self.transcript, "session_id": sid,
                                "cwd": self.repo}, **env)

    def test_nudge_threshold_from_repo_section_and_env_wins(self):
        # 파일 문턱만 보려고 맥락 알림을 끈다(11-24 Stop 결정 한 곳). 자동 쓰기는 Stop에서 아무것도 내지 않아(12-12) 제안 쪽으로 본다
        quiet = {"BATON_SPLIT_NOTICE": "off", "BATON_HANDOFF_AUTO": "off"}
        self.assertIsNone(self.stop("handoff-check.py", "s1", **quiet))  # 기본 3 — 2개로는 안 뜬다
        self.config({"BATON_HANDOFF_NUDGE_FILES": "2"})
        self.assertIsNotNone(self.stop("handoff-check.py", "s2", **quiet))
        self.assertIsNone(self.stop("handoff-check.py", "s3", BATON_HANDOFF_NUDGE_FILES="5", **quiet))

    def test_split_switch_from_config(self):
        self.calls(76000, 260000)
        self.config({"BATON_SPLIT_NOTICE": "off"})
        self.assertIsNone(self.stop("handoff-check.py", "s3", BATON_HANDOFF_AUTO="off"))

    def test_split_tokens_default_and_from_config(self):
        self.calls(76000, 260000)
        self.assertIn("대화가 25만 토큰을 넘었어요", self.stop("handoff-check.py", "t1", BATON_HANDOFF_AUTO="off")["systemMessage"])
        self.config({"BATON_SPLIT_TOKENS": "300000"})
        self.assertIsNone(self.stop("handoff-check.py", "t2", BATON_HANDOFF_AUTO="off"))
        self.config({"BATON_SPLIT_TOKENS": "200000,300000"})
        self.assertIn("대화가 20만 토큰을 넘었어요", self.stop("handoff-check.py", "t3", BATON_HANDOFF_AUTO="off")["systemMessage"])
        self.config({"BATON_SPLIT_RATIOS": "2,3"})  # 12-03에 뺀 예전 배수 규칙이 남아 있어도 토큰 기본값
        self.assertIn("대화가 25만 토큰을 넘었어요", self.stop("handoff-check.py", "t4", BATON_HANDOFF_AUTO="off")["systemMessage"])

    def test_private_terms_block_without_echo(self):
        self.config({"private_terms": ["홍길동"]})
        p = os.path.join(self.repo, "HANDOFF.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("# Handoff\n- 홍길동 님 요청\n")
        out = self.hook("handoff-check.py", {"hook_event_name": "PostToolUse", "tool_input": {"file_path": p}, "cwd": self.repo})
        self.assertIn("개인 자료 목록 단어 1개", out["reason"])
        self.assertNotIn("홍길동", out["reason"])

    def test_trigger_extra_injects_handoff(self):
        with open(os.path.join(self.repo, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write("# 인계\n")
        self.assertIsNone(self.hook("handoff-inject.py", {"prompt": "지난번 거 계속"}))
        self.config({"BATON_HANDOFF_TRIGGERS_EXTRA": ["지난번"]})
        self.assertIn("[baton] 아래는", self.hook("handoff-inject.py", {"prompt": "지난번 거 계속"})["hookSpecificOutput"]["additionalContext"])

    def test_broken_config_falls_back_to_defaults(self):
        p = os.path.join(self.repo, "HANDOFF.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("# Handoff\n- 경로 /Users/someone/x\n")
        self.calls(100, 260000)  # 기본 문턱(25만 토큰)을 넘는 기록
        off = {"global": {"BATON_HANDOFF_INJECT": "off", "BATON_SPLIT_NOTICE": "off", "BATON_HANDOFF_CHECK": "off"}}
        for i, bad in enumerate(["{깨진", "[" * 200000, json.dumps(dict(off, pad="x" * (1024 * 1024)))]):
            self.config(bad)  # 깨진 JSON · 깊은 중첩(RecursionError) · 1MB 넘는 파일(안의 off는 무시돼야 한다)
            self.assertIn("[baton] 아래는", self.hook("handoff-inject.py", {"prompt": "이어서"})["hookSpecificOutput"]["additionalContext"])
            self.assertIn("대화가 25만 토큰을 넘었어요", self.stop("handoff-check.py", f"b{i}", BATON_HANDOFF_AUTO="off")["systemMessage"])  # 기본 문턱 그대로
            out = self.hook("handoff-check.py", {"hook_event_name": "PostToolUse", "tool_input": {"file_path": p}, "cwd": self.repo})
            self.assertIn("홈 절대경로", out["reason"])

    def test_tilde_log_path_lands_under_home_not_cwd(self):
        home = os.path.join(self.root, "home"); os.makedirs(home)
        self.config(json.dumps({"global": {"BATON_LOG": "~/logs/runs.jsonl"}}))  # 손으로 고친 값도 "~"를 펼친다
        e = {k: v for k, v in os.environ.items() if k not in KEYS}
        e.update(HOME=home, XDG_CONFIG_HOME=self.xdg, CLAUDE_PROJECT_DIR=self.repo)
        subprocess.run([sys.executable, os.path.join(HOOKS, "handoff-inject.py")], input=json.dumps({"prompt": "버그"}),
                       text=True, capture_output=True, env=e, cwd=self.repo, check=True)
        self.assertTrue(os.path.isfile(os.path.join(home, "logs", "runs.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "~")))

    def test_observe_log_has_no_private_term_or_raw_prompt(self):
        self.config({"private_terms": ["홍길동"], "BATON_HANDOFF_TRIGGERS_EXTRA": ["지난번"]})
        p = os.path.join(self.repo, "HANDOFF.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("# Handoff\n- 홍길동 님 요청\n")
        prompt = "지난번 거 홍길동 님 일 마저 하자"
        self.assertIsNotNone(self.hook("handoff-inject.py", {"prompt": prompt, "session_id": "s1"}))
        self.assertIsNotNone(self.hook("handoff-check.py", {"hook_event_name": "PostToolUse", "tool_input": {"file_path": p},
                                                            "cwd": self.repo, "session_id": "s1"}))
        with open(os.path.join(self.root, "runs.jsonl"), encoding="utf-8") as f:
            log = f.read()
        self.assertEqual(len(log.splitlines()), 2)
        self.assertNotIn("홍길동", log)
        self.assertNotIn(prompt, log)


class NonUtf8LocaleTest(ConfigFixture):
    def test_output_and_piped_input_are_utf8_whatever_the_locale(self):
        # 로캘이 UTF-8이 아니면(LANG=en_US, 윈도우 cp949) 처음 쓰는 명령이 전부 UnicodeEncodeError로 죽고, 훅은 한글 요청을 못 알아봤다
        with open(os.path.join(self.repo, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write("# Session Handoff (작성: 2026-12-01)\n\n- 목표: 여기까지\n")
        env = dict(os.environ, HOME=self.tmp.name, CLAUDE_PROJECT_DIR=self.repo, BATON_OBSERVE="off")
        event = json.dumps({"session_id": "s1", "cwd": self.repo, "hook_event_name": "UserPromptSubmit",
                            "prompt": "어디까지 했지?"}, ensure_ascii=False).encode()
        for enc in ("latin-1", "euc_kr"):
            env["PYTHONIOENCODING"] = enc
            for script in ("seed.py", "config.py", "setup_scan.py", "gauge_setup.py"):
                args = ["--print"] if script == "seed.py" else []
                r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], cwd=self.repo, env=env, capture_output=True)
                self.assertEqual((r.returncode, r.stderr), (0, b""), (enc, script))
                self.assertRegex(r.stdout.decode("utf-8"), "[가-힣]", (enc, script))
            env["XDG_CACHE_HOME"] = os.path.join(self.tmp.name, enc)
            r = subprocess.run([sys.executable, os.path.join(HOOKS, "handoff-inject.py")], input=event, cwd=self.repo,
                               env=dict(env, HOME=os.path.join(self.tmp.name, enc)), capture_output=True)
            self.assertIn("목표: 여기까지", json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"], enc)

    def test_loading_config_after_stdin_was_read_does_not_fail(self):
        # stale-test·scout-hint·read-outline은 입력을 읽어 걸러 낸 뒤에 config를 부른다 — 읽기 시작한 stdin은 인코딩을 못 바꾼다
        code = "import sys; sys.path.insert(0, sys.argv[1]); sys.stdin.read(3); import config; print('한글')"
        r = subprocess.run([sys.executable, "-c", code, HERE], input=b'{"a": 1}', capture_output=True,
                           env=dict(os.environ, PYTHONIOENCODING="latin-1"))
        self.assertEqual((r.returncode, r.stdout.decode("utf-8").strip()), (0, "한글"), r.stderr)


if __name__ == "__main__":
    unittest.main()
