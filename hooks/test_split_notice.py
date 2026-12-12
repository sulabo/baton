#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
HOOK = os.path.join(HERE, "handoff-check.py")  # Stop 결정은 handoff-check.py on_stop 한 곳(11-24). split-notice.py는 재기·문장만
SPLIT = os.path.join(HERE, "split-notice.py")
sys.path.insert(0, os.path.abspath(HERE))
from test_handoff_check_hook import after_stop  # Stop 뒤 한 바퀴 — 묻기는 다음 프롬프트에 AI가 받는 요청이다(12-12)


def call(ctx, sidechain=False, model="claude-opus-5-5"):
    """메인 스레드 assistant 한 줄. 맥락은 input 1 + 캐시 생성 + 캐시 읽기로 나눠 담는다."""
    return json.dumps({
        "type": "assistant",
        "isSidechain": sidechain,
        "message": {
            "model": model,
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": ctx - 1001},
        },
    })


def edit(path):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": path}}]}})


def prompt(text):
    return json.dumps({"type": "user", "message": {"content": text}})


WORK = edit("/repo/a.py")  # 마지막 인계서 뒤에 고친 파일 하나 — 맥락 까닭은 이것이 있어야 나온다(11-25)
# 자동 쓰기 뒤 한 줄 끝에 붙는 초안 안내(hooks/handoff-check.py DRAFT_NOTE, BATON_HANDOFF_DRAFT 기본 켬)
DRAFT_KO = '아직 커밋하지 않은 초안이에요. HANDOFF.md를 열어 줄을 고치거나 지운 뒤 "인계서 확정"이라고 하면 그대로 커밋해요.'
DRAFT_EN = ('It\'s a draft, saved but not committed: open HANDOFF.md to edit or delete lines, then say "confirm the handoff" to '
            'commit it as it is.')


class SplitNoticeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.transcript = os.path.join(self.root, "s.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, lines):
        with open(self.transcript, "w", encoding="utf-8") as f:
            f.write("\n".join([json.dumps({"type": "user", "message": {"content": "시작"}})] + lines) + "\n")

    def hook_env(self, extra_env=None, unset=()):
        env = os.environ.copy()
        env["XDG_CACHE_HOME"] = os.path.join(self.root, "cache")  # 실제 캐시에 쓰지 않는다
        env["XDG_CONFIG_HOME"] = os.path.join(self.root, "config")  # 실제 설정 파일을 읽지 않는다
        env["BATON_LOG"] = os.path.join(self.root, "runs.jsonl")
        for k in ("BATON_SPLIT_NOTICE", "BATON_SPLIT_TOKENS", "BATON_HANDOFF_NUDGE", "BATON_HANDOFF_NUDGE_FILES",
                  "BATON_HANDOFF_DRAFT"):
            env.pop(k, None)
        env["BATON_HANDOFF_AUTO"] = "off"  # 알림 문장을 보는 테스트 — 자동 쓰기(묻기)는 AutoSplitTest
        env["CLAUDE_PROJECT_DIR"] = self.root  # 저장소 루트의 HANDOFF.md 형식을 이 임시 폴더에서 본다
        env["BATON_LANG"] = "ko"  # 한국어 알림을 보는 테스트 — 영어는 extra_env로 덮는다
        env["CLAUDE_CONFIG_DIR"] = os.path.join(self.root, "claude")  # 실제 ~/.claude/settings.json(autoCompactWindow)을 읽지 않는다
        # 자동 압축 창을 1M으로 되돌린 사용자 — 11-25 문장 그대로. 2.1.334 기본(40만)은 unset=("CLAUDE_CODE_AUTO_COMPACT_WINDOW",)
        env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "1000000"
        if extra_env:
            env.update(extra_env)
        for k in unset:
            env.pop(k, None)
        return env

    def run_hook(self, sid="s1", extra_env=None, raw_stdin=None, unset=()):
        env = self.hook_env(extra_env, unset)
        stdin = raw_stdin if raw_stdin is not None else json.dumps(
            {"transcript_path": self.transcript, "session_id": sid, "hook_event_name": "Stop"})
        return subprocess.run([sys.executable, HOOK], input=stdin, text=True,
                              capture_output=True, env=env, check=False)

    def message(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["systemMessage"] if result.stdout.strip() else None

    def events(self):
        p = os.path.join(self.root, "runs.jsonl")
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def test_below_threshold_is_silent(self):
        # 첫 호출의 6배지만 25만 토큰 아래 — 기본 문턱은 호출 맥락의 절대 토큰 수다(11-25)
        self.write([call(40000), WORK, call(240000)])
        self.assertIsNone(self.message(self.run_hook()))

    def test_default_bands_are_250k_and_450k_once_each(self):
        self.write([call(76000), WORK, call(250000)])
        self.assertIsNone(self.message(self.run_hook()))  # 25만 "넘음"이라 딱 25만은 아니다
        self.write([call(76000), WORK, call(250000), call(251000)])
        self.assertEqual(self.message(self.run_hook()), "[baton] 대화가 25만 토큰을 넘었어요(7만 6천 → 25만 1천 토큰).\n"
                                                        "만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화로 넘어가는 쪽이 대개 더 싸요.\n"
                                                        "넘어가는 법: \"인계서 써 줘\" → /clear → \"이어서\"\n"
                                                        "이 알림은 한 번만 나와요.")
        self.assertIsNone(self.message(self.run_hook()))  # 같은 문턱 다시 안 울림
        self.write([call(76000), WORK, call(251000), call(449000)])
        self.assertIsNone(self.message(self.run_hook()))
        self.write([call(76000), WORK, call(251000), call(460000)])
        self.assertTrue(self.message(self.run_hook()).startswith("[baton] 대화가 45만 토큰을 넘었어요(7만 6천 → 46만 토큰).\n"))
        self.assertIsNone(self.message(self.run_hook()))
        self.assertEqual([e["band"] for e in self.events()], [250000, 450000])

    def test_no_edit_since_handoff_is_silent_and_band_waits(self):
        # 11-25 실사용: 질문만 한 턴 뒤에 인계서를 다시 쓰게 했다. 마지막 인계서 뒤 고친 파일이 0개면 알리지도 않고
        # 문턱도 남기지 않는다 — 나중에 파일을 고친 Stop에서 그 문턱을 한 번 알린다
        self.write([call(40000), call(260000)])
        self.assertIsNone(self.message(self.run_hook()))
        self.write([call(40000), WORK, edit("/repo/HANDOFF_track.md"), prompt("질문만"), call(260000)])
        self.assertIsNone(self.message(self.run_hook()))
        self.assertEqual(self.events(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "cache", "baton", "split", "s1.json")))
        self.write([call(40000), WORK, edit("/repo/HANDOFF_track.md"), prompt("질문만"), call(260000), edit("/repo/b.py"),
                    call(262000)])
        self.assertIn("대화가 25만 토큰을 넘었어요(4만 → 26만 2천 토큰)", self.message(self.run_hook()))

    def test_leftover_ratio_setting_is_ignored(self):
        # 예전 배수 규칙(BATON_SPLIT_RATIOS)은 12-03에 뺐다 — 환경변수나 설정 파일에 남아 있어도 토큰 기본값(25만·45만)으로 돈다
        self.write([call(40000), WORK, call(85000)])  # 예전 규칙이면 2배라 울렸다
        self.assertIsNone(self.message(self.run_hook(extra_env={"BATON_SPLIT_RATIOS": "2,3"})))
        self.write([call(40000), WORK, call(260000)])
        self.assertTrue(self.message(self.run_hook(extra_env={"BATON_SPLIT_RATIOS": "2,3"})).startswith(
            "[baton] 대화가 25만 토큰을 넘었어요(4만 → 26만 토큰).\n"))
        self.write([call(40000), WORK, call(460000)])
        self.assertTrue(self.message(self.run_hook(sid="e45", extra_env={"BATON_SPLIT_RATIOS": "abc"})).startswith(
            "[baton] 대화가 45만 토큰을 넘었어요(4만 → 46만 토큰).\n"))
        os.makedirs(os.path.join(self.root, "config", "baton"))
        with open(os.path.join(self.root, "config", "baton", "config.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "global": {"BATON_SPLIT_RATIOS": "1.5"}}, f)
        self.write([call(40000), WORK, call(260000)])
        result = self.run_hook(sid="cfg")
        self.assertEqual(result.stderr, "")
        self.assertTrue(self.message(result).startswith("[baton] 대화가 25만 토큰을 넘었어요(4만 → 26만 토큰).\n"))

    def test_state_is_per_session(self):
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNotNone(self.message(self.run_hook(sid="a")))
        self.assertIsNotNone(self.message(self.run_hook(sid="b")))

    def test_sidechain_and_synthetic_are_ignored(self):
        # 걸러야 할 줄을 맨 앞과 맨 끝에 둔다 — 필터가 빠지면 끝 값이 30만이 되어 울리거나 첫 값이 5,000으로 찍힌다
        self.write([call(5000, sidechain=True), call(5000, model="<synthetic>"), call(40000), WORK, call(50000),
                    call(300000, sidechain=True), call(300000, model="<synthetic>")])
        self.assertIsNone(self.message(self.run_hook()))
        self.write([call(5000, sidechain=True), call(5000, model="<synthetic>"), call(40000), WORK, call(260000)])
        self.assertIn("(4만 → 26만 토큰)", self.message(self.run_hook()))

    def test_long_transcript_reads_tail_only(self):
        # 512KB 넘는 기록: 끝에서 잘린 한글 멀티바이트 줄을 버리고 마지막 호출을 읽는다
        # 채움 줄은 모델의 긴 답(사용량 없음) — 사람 프롬프트로 채우면 턴이 바뀌어 이번 턴에 한 일이 없어진다(1.0.2)
        pad = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "가" * 3000}]}}, ensure_ascii=False)
        self.write([call(40000), WORK] + [pad] * 300 + [call(260000)])
        self.assertGreater(os.path.getsize(self.transcript), 512 * 1024)
        self.assertIn("(4만 → 26만 토큰)", self.message(self.run_hook()))

    def test_no_repeat_after_compaction(self):
        # 압축으로 맥락이 줄었다가 다시 문턱을 넘어도 같은 문턱은 다시 울리지 않는다
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNotNone(self.message(self.run_hook()))
        self.write([call(40000), WORK, call(260000), call(30000), call(270000)])
        self.assertIsNone(self.message(self.run_hook()))
        # 한 번에 두 문턱을 넘어 높은 쪽(45만)만 알렸으면, 압축 뒤 25만~45만에서 낮은 문턱을 다시 묻지 않는다(11-25 노트)
        self.write([call(40000), WORK, call(460000)])
        self.assertIn("45만 토큰을 넘었어요", self.message(self.run_hook(sid="jump")))
        self.write([call(40000), WORK, call(460000), call(30000), WORK, call(300000)])
        self.assertIsNone(self.message(self.run_hook(sid="jump")))

    def test_unwritable_state_means_no_notice(self):
        # 한 번만 알린다는 약속을 못 지키면 알리지 않는다 — 상태 폴더 자리에 파일을 둬서 쓰기를 막는다
        os.makedirs(os.path.join(self.root, "cache", "baton"))
        open(os.path.join(self.root, "cache", "baton", "split"), "w").close()
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNone(self.message(self.run_hook()))

    def test_odd_lines_fail_open(self):
        # 형식이 다른 줄(배열·문자열 message·숫자 아닌 usage)이 섞여도 오류 없이 나머지로 판단한다
        odd = ['["assistant"]', json.dumps({"type": "assistant", "message": "assistant"}),
               json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": "x"}}}), "{깨진 줄 assistant"]
        self.write(odd + [call(40000)] + odd + [WORK, call(260000)] + odd)
        self.assertIn("(4만 → 26만 토큰)", self.message(self.run_hook()))

    def test_session_id_with_path_chars_is_ignored(self):
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNone(self.message(self.run_hook(sid="../x")))

    def test_off_switch_and_custom_tokens(self):
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNone(self.message(self.run_hook(extra_env={"BATON_SPLIT_NOTICE": "off"})))
        self.assertIsNone(self.message(self.run_hook(extra_env={"BATON_SPLIT_TOKENS": "300000"})))
        msg = self.message(self.run_hook(extra_env={"BATON_SPLIT_TOKENS": "100000,300000"}))
        self.assertTrue(msg.startswith("[baton] 대화가 10만 토큰을 넘었어요(4만 → 26만 토큰).\n"), msg)
        for i, bad in enumerate(({"BATON_SPLIT_TOKENS": "x"}, {"BATON_SPLIT_TOKENS": "0"}, {"BATON_SPLIT_TOKENS": "-250000"},
                                 {"BATON_SPLIT_TOKENS": "250_000"}, {"BATON_SPLIT_TOKENS": ""})):
            with self.subTest(bad=bad):  # /baton-setup apply가 받지 않는 값은 토큰 기본값으로
                self.assertTrue(self.message(self.run_hook(sid=f"bad{i}", extra_env=bad)).startswith(
                    "[baton] 대화가 25만 토큰을 넘었어요(4만 → 26만 토큰).\n"))

    def test_bad_input_fails_open(self):
        for stdin in ("", "not json", "[]", json.dumps({"transcript_path": "/없는/경로.jsonl", "session_id": "x"})):
            result = self.run_hook(raw_stdin=stdin)
            self.assertEqual(result.returncode, 0, stdin)
            self.assertEqual(result.stdout, "", stdin)

    def test_english_notice(self):
        self.write([call(40000), WORK, call(260000)])
        msg = self.message(self.run_hook(extra_env={"BATON_LANG": "en"}))
        self.assertEqual(msg, "[baton] The conversation passed 250K tokens (40K → 260K tokens).\n"
                              "By a recount of the author's sessions, from this size on, moving to a new conversation is usually cheaper.\n"
                              "To move: \"write a handoff\" → /clear → \"where were we\"\n"
                              "You'll see this notice only once.")
        self.write([call(40000), WORK, call(260000), call(460000)])
        second = self.message(self.run_hook(extra_env={"BATON_LANG": "en"}))
        self.assertTrue(second.startswith("[baton] The conversation passed 450K tokens (40K → 460K tokens).\n"), second)
        self.assertNotIn("save", second)  # 절감 추정은 말하지 않는다(11-24 /compact 맞대기 실험과 맞지 않음)
        # 45만은 기본 설정이 자동 요약하는 자리를 지난 크기다 — 비용을 말하지 않는다(CLAIM_BELOW)
        self.assertEqual(second.splitlines()[1], "If you're done with the current task, try moving to a new conversation.")
        self.assertNotIn("cheaper", second)

    def test_cost_claim_stops_where_default_settings_summarize(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("split_notice", SPLIT)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        import gauge
        self.assertEqual(mod.CLAIM_BELOW, gauge.DEFAULT_1M_WINDOW - gauge.COMPACT_GAP)
        self.assertEqual([mod.claims_cheaper(b) for b in (249_999, 250_000, 366_999, 367_000, 450_000)],
                         [False, True, True, False, False])
        # 미뤄진 25만 문턱이 36만 7천을 지난 맥락에서 울리면(읽기만 한 턴 뒤, 한 턴에 크게 는 뒤) 그때도 말하지 않는다
        self.assertEqual([mod.claims_cheaper(250_000, last=n) for n in (260_000, 366_999, 367_000, 449_000)], [True, True, False, False])
        self.assertIn("대개 더 싸요", mod.user_line("ko", 250_000, None))

    def test_korean_token_counts(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("split_notice", SPLIT)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        for n, want in ((85312, "8만 5천"), (172480, "17만 2천"), (40000, "4만"), (9500, "9천"), (999, "999"),
                        (1234567, "123만 4천"), (100000, "10만")):
            self.assertEqual(mod.man(n), want)
        self.assertEqual((mod.band_label("ko", 250000), mod.band_label("en", 450000)), ("25만 토큰", "450K tokens"))

    def test_locale_decides_without_baton_lang(self):
        self.write([call(40000), WORK, call(260000)])
        drop = ("BATON_LANG", "LC_ALL", "LC_MESSAGES")
        self.assertIn("대화가 25만 토큰을 넘었어요", self.message(self.run_hook(sid="k", extra_env={"LANG": "ko_KR.UTF-8"}, unset=drop)))
        self.assertIn("The conversation passed 250K tokens", self.message(self.run_hook(sid="e", extra_env={"LANG": "C.UTF-8"}, unset=drop)))

    def test_non_claude_transcript_is_silent(self):
        # Codex 기록 모양(type=response_item)에는 맥락 정보가 없어 아무것도 내지 않는다
        lines = [json.dumps({"type": "response_item", "payload": {"type": "message", "role": "assistant"}})] * 3
        self.write(lines)
        self.assertIsNone(self.message(self.run_hook()))


class AutoSplitTest(unittest.TestCase):
    """맥락 문턱(기본 25만·45만 토큰)에서 모델이 인계서를 남기고 승인된 한 줄로 알린다(소유자 결정 11-24·11-25). /compact는 권하지 않는다.
    파일 고침 자동 쓰기와 같은 Stop 결정 — 한 Stop에 많아야 한 번 묻는다. 마지막 인계서 뒤 고친 파일이 없으면 묻지 않는다."""
    setUp, tearDown, write, run_hook, events = (SplitNoticeTest.setUp, SplitNoticeTest.tearDown, SplitNoticeTest.write,
                                                SplitNoticeTest.run_hook, SplitNoticeTest.events)
    hook_env = SplitNoticeTest.hook_env

    def run_auto(self, sid="s1", extra_env=None, **payload):
        env = dict({"BATON_HANDOFF_AUTO": "on"}, **(extra_env or {}))
        stdin = json.dumps(dict({"transcript_path": self.transcript, "session_id": sid, "hook_event_name": "Stop",
                                 "cwd": self.root}, **payload))
        r = self.run_hook(sid=sid, extra_env=env, raw_stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        return after_stop(self.hook_env(env), sid, self.root, json.loads(r.stdout) if r.stdout.strip() else None)

    def test_threshold_asks_the_model_once_per_band(self):
        self.write([call(76000), WORK, call(260000)])
        out = self.run_auto()
        self.assertEqual(set(out), {"reason"})
        reason = out["reason"]
        self.assertTrue(reason.startswith("[baton] 이 대화의 맥락이 25만 토큰을 넘었다(7만 6천 → 26만 토큰). 만든 사람의 기록으로 계산하면, "
                                          "이 크기부터는 이어 가는 것보다 인계서를 쓰고 새 대화로 넘기는 쪽이 대개 더 싸다. "
                                          "이번 턴의 최종 답을 쓰기 전에 baton 인계서 스킬("), reason)
        self.assertIn("/compact는 권하지 않는다.", reason)
        self.assertIn('그다음 이 메시지에 답하고, 답 맨 끝에 이 한 줄을 그대로 붙인다: "대화가 25만 토큰을 넘어서 인계서를 남겨 뒀어요. '
                      '만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화에서 "이어서"라고 하는 쪽이 대개 더 싸요. ' + DRAFT_KO + '"', reason)
        self.assertTrue(reason.endswith("인계서를 저장하기 전까지 이 요청은 프롬프트마다 다시 나온다."), reason)
        self.assertNotIn("아낄", reason)
        self.assertIsNone(self.run_auto())  # 같은 문턱은 다시 안 묻는다
        self.write([call(76000), WORK, call(260000), call(460000)])
        self.assertIn("45만 토큰을 넘었다", self.run_auto()["reason"])  # 다음 문턱은 한 번 더
        self.assertEqual([(e["event"], e["band"], e["mode"]) for e in self.events()],
                         [("split_notice", 250000, "ask"), ("split_notice", 450000, "ask")])

    def test_no_edit_since_handoff_never_blocks_and_asks_after_an_edit(self):
        # 11-25 실사용: 질문만 한 턴(고친 파일 0개) 뒤에 막고 인계서를 다시 쓰게 했다 — 묻지도 알리지도 않고 문턱도 남기지 않는다
        h = os.path.join(self.root, "HANDOFF.md")
        self.write([call(76000), edit(f"{self.root}/a.py"), edit(h), prompt("이건 뭐야?"), call(260000)])
        self.assertIsNone(self.run_auto())
        self.assertEqual(self.events(), [])
        self.write([call(76000), edit(f"{self.root}/a.py"), edit(h), prompt("이건 뭐야?"), call(260000), prompt("고쳐 줘"),
                    edit(f"{self.root}/b.py"), call(265000)])
        out = self.run_auto()
        self.assertIn("reason", out)
        self.assertIn("25만 토큰을 넘었다(7만 6천 → 26만 5천 토큰)", out["reason"])
        self.assertNotIn("파일 1개를 고쳤다", out["reason"])  # 파일 수 까닭(기본 3개)은 그대로
        self.assertEqual([e["mode"] for e in self.events()], ["ask"])

    def background(self, tid, agent_id, edits, flag=True):
        """뒤에서 도는 위임(run_in_background) 한 번: 메인 기록의 Agent 호출 줄과 async_launched 결과 줄. 서브에이전트 기록에는 edits.
        flag: 호출 입력의 run_in_background 값(None이면 적지 않음 — Claude Code가 알아서 뒤에서 띄운 위임)."""
        inp = {"prompt": "x", "subagent_type": "oh-my-claudecode:executor", **({} if flag is None else {"run_in_background": flag})}
        call_line = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "Agent", "input": inp}]}})
        result = json.dumps({"type": "user", "toolUseResult": {"agentId": agent_id, "status": "async_launched"},
                             "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "launched"}]}})
        d = os.path.join(os.path.splitext(self.transcript)[0], "subagents")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"agent-{agent_id}.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "isSidechain": True, "message": {"content": "task"}}) + "\n")
            for name, inp in edits:
                f.write(json.dumps({"type": "assistant", "isSidechain": True,
                                    "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}) + "\n")
        return [call_line, result]

    def note(self, tid, plain=True):
        """끝난 뒤 작업의 알림(완료 알림은 그 작업의 tool_use id를 <tool-use-id>에 담는다 — 리뷰 11-26, 실제 기록 표본 16개 전부)."""
        text = f"<task-notification><task-id>x</task-id><tool-use-id>{tid}</tool-use-id><status>completed</status></task-notification>"
        if plain:
            return prompt(text)
        return json.dumps({"type": "user", "isMeta": True, "origin": {"kind": "task-notification"}, "message": {"content": text}})

    def test_background_subagent_work_counts_at_its_notification_turn(self):
        # 리뷰 11-26(sim2): 작업 알림이 연 턴에서 뒤에서 돈 서브에이전트가 고친 것을 버렸다(1.0.1은 셌다) — 그 위임의 알림 턴에서 다시 본다
        r = self.root
        for i, plain in enumerate((True, False)):
            with self.subTest(plain=plain):
                launch = [call(40000), prompt("고쳐 줘(백그라운드로)")] + self.background("t1", "abc", [("Edit", {"file_path": f"{r}/a.py"})])
                self.write(launch + [call(100000), prompt("그동안 이건 뭐야?"), call(120000), self.note("t1", plain), call(260000)])
                out = self.run_auto(sid=f"bg{i}")
                self.assertIsNotNone(out)
                self.assertIn("25만 토큰을 넘었다", out["reason"])
        reads = self.background("t2", "rd", [("Read", {"file_path": f"{r}/a.py"})])  # 읽기만 한 위임 — 알림 턴에도 일이 아니다
        self.write([call(40000), prompt("찾아 줘(백그라운드로)")] + reads + [call(100000), self.note("t2"), call(260000)])
        self.assertIsNone(self.run_auto(sid="bg-read"))
        self.write([call(40000), prompt("고쳐 줘(백그라운드로)")] + self.background("t3", "bg3", [("Edit", {"file_path": f"{r}/a.py"})])
                   + [call(100000), prompt("이건 뭐야?"), call(260000)])  # 사람이 연 질문 턴에는 세지 않는다(알림이 와야 센다)
        self.assertIsNone(self.run_auto(sid="bg-human"))

    def queued(self, text):
        """도는 턴에 끼워 넣은 알림 줄(attachment queued_command) — 턴을 열지 않는다."""
        return json.dumps({"type": "attachment", "isSidechain": False, "attachment": {"type": "queued_command", "prompt": text}})

    def test_background_delegation_without_a_boolean_flag_counts(self):
        # 이 기계 기록(11-26): 뒤에서 뜬 위임 250개 중 run_in_background가 불리언 true인 것은 15개 — 문자열 "true"이거나 적지 않았다.
        # 결과 줄의 status async_launched로 뒤 위임을 안다
        r = self.root
        for i, flag in enumerate(("true", None)):
            with self.subTest(flag=flag):
                bg = self.background(f"t{i}", f"f{i}", [("Edit", {"file_path": f"{r}/a.py"})], flag=flag)
                self.write([call(40000), prompt("고쳐 줘")] + bg + [call(100000), prompt("그동안 이건 뭐야?"), call(120000),
                                                                self.note(f"t{i}"), call(260000)])
                self.assertIn("25만 토큰을 넘었다", self.run_auto(sid=f"flag{i}")["reason"])

    def test_completion_queued_into_a_question_turn_waits_for_a_turn_that_qualifies(self):
        # 같은 기록: 뒤 위임의 완료 알림 247개 중 222개는 도는 턴에 끼어 왔다(attachment queued_command).
        # 소유자 규칙(11-26): 질문만 한 턴은 막지 않는다 — 사람이 질문으로 연 턴에 끼어 온 완료는 그 턴을 일한 턴으로 만들지 않고,
        # 그 위임은 다음에 기계가 연 턴(또는 스스로 일한 턴)에서 센다(리뷰 11-26)
        r = self.root
        bg = self.background("t1", "abc", [("Edit", {"file_path": f"{r}/a.py"})], flag=None)
        note = "<task-notification><task-id>x</task-id><tool-use-id>t1</tool-use-id><status>completed</status></task-notification>"
        head = [call(40000), prompt("뒤에서 고쳐 줘")] + bg + [call(100000), prompt("이건 뭐야?"), call(120000), self.queued(note)]
        self.write(head + [call(260000)])
        self.assertIsNone(self.run_auto(sid="q-question"))  # 질문 턴 + 끼어 온 완료 → 막지 않는다
        self.assertEqual(self.events(), [])
        self.write(head + [call(260000), prompt("그럼 b도 고쳐 줘"), edit(f"{r}/b.py"), call(262000)])
        self.assertIn("25만 토큰을 넘었다", self.run_auto(sid="q-question")["reason"])  # 다음에 일한 턴 → 막는다(문턱이 기다렸다)
        monitor = prompt("<task-notification><event>log line</event></task-notification>")
        self.write(head + [call(200000), monitor, call(260000)])
        self.assertIsNotNone(self.run_auto(sid="q-deferred"))  # 미뤄 둔 위임은 다음에 기계가 연 턴에서 센다
        self.write(head + [call(200000), prompt("고쳐 줘"), edit(f"{r}/b.py"), call(210000), monitor, call(260000)])
        self.assertIsNone(self.run_auto(sid="q-used"))  # 그 사이 일한 턴에서 센 것으로 친다 — 알림 턴에서 다시 세지 않는다
        # 기계가 연 턴에 끼어 온 완료는 그 턴에 센다 — 한 번만
        mine = [call(40000), prompt("뒤에서 고쳐 줘")] + bg + [call(100000), monitor, call(120000), self.queued(note)]
        self.write(mine + [call(260000)])
        self.assertIsNotNone(self.run_auto(sid="q-machine"))
        self.write(mine + [call(200000), prompt("다른 질문"), call(260000)])
        self.assertIsNone(self.run_auto(sid="q-later"))  # 알림을 센 턴은 지났다 — 다음 질문 턴은 막지 않는다
        self.write(mine[:-1] + [self.queued("사람이 친 말 <tool-use-id>t1</tool-use-id>"), call(260000)])
        self.assertIsNone(self.run_auto(sid="q-human"))  # 사람이 도는 중에 친 말은 알림이 아니다
        reads = self.background("t2", "rd", [("Read", {"file_path": f"{r}/a.py"})], flag=None)
        self.write([call(40000), prompt("찾아 줘")] + reads + [call(100000), monitor,
                                                            self.queued(note.replace("t1", "t2")), call(260000)])
        self.assertIsNone(self.run_auto(sid="q-read"))  # 읽기만 한 위임은 끼어 온 알림에도 일이 아니다
        self.write(head + [call(200000), prompt("인계서 써 줘"), edit(os.path.join(r, "HANDOFF.md")), call(210000), monitor,
                           call(260000)])
        self.assertIsNone(self.run_auto(sid="q-handoff"))  # 인계서를 쓰면 미뤄 둔 위임도 넘긴 것으로 친다

    def test_only_the_notified_delegation_is_rechecked_once(self):
        # 리뷰 11-26(sim_old_bg): 끝난 뒤 위임을 잊지 않아, 인계서를 쓴 뒤의 다른 알림 턴(뒤 Bash 끝남, 일 없음, 26만)에서 다시 세어 막았다
        r = self.root
        bg = self.background("t1", "abc", [("Edit", {"file_path": f"{r}/a.py"})])
        h = edit(os.path.join(r, "HANDOFF.md"))
        bash_bg = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t9", "name": "Bash", "input": {
            "command": "python3 -m unittest", "run_in_background": True}}]}})
        self.write([call(40000), prompt("뒤에서 고쳐 줘")] + bg + [self.note("t1"), call(100000), prompt("인계서 써 줘"), h, call(120000),
                                                                prompt("테스트 뒤에서 돌려 줘"), bash_bg, call(130000), self.note("t9"),
                                                                call(260000)])
        self.assertIsNone(self.run_auto(sid="old-bg"))  # 1.0.2 초안은 여기서 막았다
        self.assertEqual(self.events(), [])
        # 다른 작업의 알림·다른 세션 메시지·Monitor 줄은 기다리던 위임을 다시 불러오지 않는다 — 그 위임의 알림 턴에서 한 번만
        peer = json.dumps({"type": "user", "isMeta": True, "origin": {"kind": "peer"},
                           "message": {"content": 'Another Claude session sent a message:\n<agent-message from="a1">끝</agent-message>'}})
        monitor = prompt("<task-notification><event>log line</event></task-notification>")
        head = [call(40000), prompt("뒤에서 고쳐 줘")] + bg + [call(100000)]
        for k, other in enumerate((self.note("t9"), peer, monitor)):
            with self.subTest(other=k):
                self.write(head + [other, call(260000)])
                self.assertIsNone(self.run_auto(sid=f"other{k}"))
        self.write(head + [peer, call(200000), self.note("t1"), call(260000)])
        self.assertIsNotNone(self.run_auto(sid="mine"))  # 그 위임의 알림이 연 턴에는 센다
        self.write(head + [self.note("t1"), call(200000), self.note("t1"), call(260000)])
        self.assertIsNone(self.run_auto(sid="twice"))  # 한 번 본 위임은 기다림에서 빠진다 — 같은 알림이 또 와도 다시 세지 않는다
        self.write([call(40000), prompt("뒤에서 고쳐 줘")] + bg + [call(100000), prompt("인계서 써 줘"), h, call(120000), self.note("t1"),
                                                                call(260000)])
        self.assertIsNone(self.run_auto(sid="after-handoff"))  # 인계서를 쓰면 기다리던 위임도 넘긴 것으로 친다

    def test_peer_message_starts_a_turn_and_stop_feedback_does_not(self):
        # 리뷰 11-26: 다른 세션 메시지(isMeta, origin.kind peer)는 턴을 여는데 열지 않는 것으로 읽었다. Stop 훅 피드백 줄은 턴을 열지 않는다
        peer = json.dumps({"type": "user", "isMeta": True, "origin": {"kind": "peer"},
                           "message": {"content": 'Another Claude session sent a message:\n<agent-message from="a1">끝</agent-message>'}})
        self.write([call(40000), WORK, call(100000), peer, call(260000)])
        self.assertIsNone(self.run_auto(sid="peer"))  # 앞 턴에 한 일은 있지만 메시지에 답한 턴은 아무것도 안 했다
        self.write([call(40000), WORK, call(100000), peer, call(260000), edit(f"{self.root}/b.py"), call(262000)])
        self.assertIn("25만 토큰을 넘었다", self.run_auto(sid="peer")["reason"])
        feedback = json.dumps({"type": "user", "isMeta": True, "hookText": "[baton] …",
                               "message": {"role": "user", "content": [{"type": "text", "text": "Stop hook feedback:\n[baton] …"}]}})
        self.write([call(40000), prompt("고쳐 줘"), WORK, call(100000), feedback, call(260000)])
        self.assertIn("25만 토큰을 넘었다", self.run_auto(sid="fb")["reason"])  # 피드백은 같은 턴이다 — 고친 일이 그대로 남는다

    def test_question_or_read_only_turn_waits_for_a_turn_that_works(self):
        # 1.0.1 재돌림(대화 6개, Stop 155곳): 막힘 10번 중 5번이 질문·읽기만 한 턴 끝이었다(앞선 턴에 한 일이 있어서).
        # 소유자 결정 11-26: 이번 턴에 일했을 때만 묻는다. 문턱은 남겨 뒀다가 다음에 일한 턴 끝에 한 번
        r = self.root
        tool = lambda name, **inp: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}})
        reads = [tool("Read", file_path=f"{r}/a.py"), tool("Bash", command="git log --oneline -3"), tool("Grep", pattern="x"),
                 tool("Bash", command="python3 x.py > /tmp/o.txt")]
        for i, turn in enumerate(([prompt("이건 뭐야?")], [prompt("어디 봐 줘")] + reads)):
            with self.subTest(i=i):
                self.write([call(40000), WORK, call(100000)] + turn + [call(260000)])
                self.assertIsNone(self.run_auto(sid=f"q{i}"))
                self.assertIsNone(self.run_auto(sid=f"n{i}", extra_env={"BATON_HANDOFF_AUTO": "off"}))  # 알림으로도 안 나온다
        self.assertEqual(self.events(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "cache", "baton", "split", "q0.json")))  # 문턱이 남지 않았다
        self.write([call(40000), WORK, call(100000), prompt("이건 뭐야?"), call(260000), prompt("그럼 고쳐 줘"), edit(f"{r}/b.py"),
                    call(262000)])
        self.assertIn("25만 토큰을 넘었다(4만 → 26만 2천 토큰)", self.run_auto(sid="q0")["reason"])
        self.assertIsNone(self.run_auto(sid="q0"))
        self.write([call(40000), edit(f"{r}/a.py"), edit(f"{r}/b.py"), edit(f"{r}/c.py"), prompt("질문만"), call(50000)])
        self.assertIn("파일 3개를 고쳤다", self.run_auto(sid="f", extra_env={"BATON_SPLIT_NOTICE": "off"})["reason"])  # 파일 수 까닭은 그대로

    def test_english_ask(self):
        self.write([call(76000), WORK, call(260000)])
        reason = self.run_auto(extra_env={"BATON_LANG": "en"})["reason"]
        self.assertTrue(reason.startswith("[baton] This conversation's context passed 250K tokens (76K → 260K tokens). "
                                          "By a recount of the author's sessions, from this size on, writing a handoff and moving to a "
                                          "new conversation is usually cheaper than continuing. Before you write the final answer "
                                          "of this turn, write or update HANDOFF.md"), reason)
        self.assertIn("Do not suggest /compact.", reason)
        self.assertIn('Then answer this message, and end your answer with exactly this one line to the user: '
                      '"The conversation passed 250K tokens, so I '
                      'saved a handoff. By a recount of the author\'s sessions, from this size on, starting a new conversation and saying '
                      '"where were we" is usually cheaper. ' + DRAFT_EN + '"', reason)
        self.assertTrue(reason.endswith("baton repeats this request on each prompt until the handoff is saved."), reason)

    def test_never_blocks_while_stop_hook_active_and_retries_later(self):
        self.write([call(40000), WORK, call(260000)])
        self.assertIsNone(self.run_auto(stop_hook_active=True))
        self.assertEqual(self.events(), [])  # 상태도 안 남긴다
        self.assertIn("reason", self.run_auto())

    def test_handoff_written_this_turn_waits_for_work_after_it(self):
        # 리뷰 11-25: 이번 턴에 인계서를 썼고 그 뒤 일이 없으면 조용하고 문턱도 남기지 않는다. 그 뒤에 일했으면 인계서가 다시 낡았다 — 묻는다
        h = os.path.join(self.root, "HANDOFF.md")
        self.write([call(40000), prompt("이어서 해 줘"), WORK, edit(h), call(260000)])
        self.assertIsNone(self.run_auto())
        self.assertEqual(self.events(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "cache", "baton", "split", "s1.json")))  # 문턱이 남지 않았다
        self.write([call(40000), prompt("이어서 해 줘"), WORK, edit(h), call(260000), edit(f"{self.root}/b.py"), call(262000)])
        out = self.run_auto()
        self.assertIn("reason", out)
        self.assertIn("25만 토큰을 넘었다(4만 → 26만 2천 토큰)", out["reason"])

    def test_stop_hook_continuation_never_blocks_and_keeps_the_band(self):
        # 자동 쓰기로 이어 간 턴(stop_hook_active)은 막지도 알리지도 않는다 — 문턱을 남기지 않아 다음 턴 끝에 묻는다
        self.write([call(40000), prompt("x"), edit(os.path.join(self.root, "HANDOFF.md")), WORK, call(260000)])
        self.assertIsNone(self.run_auto(stop_hook_active=True))
        self.assertEqual(self.events(), [])
        self.assertIn("reason", self.run_auto())

    def test_cost_claim_only_from_the_supported_band(self):
        # 리뷰 11-25: 재계산은 15만에서 대개 손해였다 — 25만 아래 문턱(낮춘 값)에서는 "대개 더 싸요"라고 하지 않는다
        self.write([call(40000), WORK, call(160000)])
        low = self.run_auto(extra_env={"BATON_SPLIT_TOKENS": "150000"})["reason"]
        self.assertIn("이 대화의 맥락이 15만 토큰을 넘었다(4만 → 16만 토큰). 이번 턴의 최종 답을 쓰기 전에 baton 인계서 스킬(", low)
        self.assertIn('"대화가 15만 토큰을 넘어서 인계서를 남겨 뒀어요. 하던 일이 끝났다면 새 대화에서 "이어서"라고 하면 이어 갈 수 있어요. '
                      + DRAFT_KO + '"', low)
        self.assertNotIn("싸", low)
        en = self.run_auto(sid="e", extra_env={"BATON_SPLIT_TOKENS": "150000", "BATON_LANG": "en"})["reason"]
        self.assertIn('"The conversation passed 150K tokens, so I saved a handoff. If you\'re done with this, you can continue in a new '
                      'conversation by saying "where were we". ' + DRAFT_EN + '"', en)
        self.assertNotIn("cheaper", en)
        note = self.run_auto(sid="n", extra_env={"BATON_SPLIT_TOKENS": "150000", "BATON_HANDOFF_AUTO": "off"})["systemMessage"]
        self.assertEqual(note.splitlines()[:2], ["[baton] 대화가 15만 토큰을 넘었어요(4만 → 16만 토큰).", "하던 일이 끝났다면 새 대화로 넘어가 보세요."])
        mixed = self.run_auto(sid="m", extra_env={"BATON_SPLIT_TOKENS": "150000,250000"})  # 높은 문턱은 그대로 비용 문장
        self.assertIsNotNone(mixed)
        self.write([call(40000), WORK, call(160000), call(260000)])
        self.assertIn("만든 사람의 기록으로 계산하면", self.run_auto(sid="m", extra_env={"BATON_SPLIT_TOKENS": "150000,250000"})["reason"])
        # 기본 설정이 자동 요약하는 자리를 지난 문턱(45만)도 비용을 말하지 않는다(CLAIM_BELOW) — 지시문과 사용자에게 쓸 한 줄 모두
        self.write([call(40000), WORK, call(460000)])
        high = self.run_auto(sid="h", extra_env={"BATON_SPLIT_TOKENS": "450000"})["reason"]
        self.assertIn("이 대화의 맥락이 45만 토큰을 넘었다(4만 → 46만 토큰). 이번 턴의 최종 답을 쓰기 전에 baton 인계서 스킬(", high)
        self.assertNotIn("싸", high)
        self.assertNotIn("cheaper", self.run_auto(sid="he", extra_env={"BATON_SPLIT_TOKENS": "450000", "BATON_LANG": "en"})["reason"])

    def test_draft_off_keeps_threshold_lines_as_they_were(self):
        # BATON_HANDOFF_DRAFT=off — 문턱 문장(split.user_line)만, 초안 안내 없이 예전 그대로. 켜면 그 문장 뒤에 초안 안내만 붙는다
        self.write([call(76000), WORK, call(260000)])
        cases = ((("ko", None), '"대화가 25만 토큰을 넘어서 인계서를 남겨 뒀어요. 만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화에서 '
                                '"이어서"라고 하는 쪽이 대개 더 싸요."', DRAFT_KO),
                 (("en", None), '"The conversation passed 250K tokens, so I saved a handoff. By a recount of the author\'s sessions, '
                                'from this size on, starting a new conversation and saying "where were we" is usually cheaper."', DRAFT_EN),
                 (("ko", "150000"), '"대화가 15만 토큰을 넘어서 인계서를 남겨 뒀어요. 하던 일이 끝났다면 새 대화에서 "이어서"라고 하면 '
                                    '이어 갈 수 있어요."', DRAFT_KO),
                 (("en", "150000"), '"The conversation passed 150K tokens, so I saved a handoff. If you\'re done with this, you can '
                                    'continue in a new conversation by saying "where were we"."', DRAFT_EN))
        for i, ((lang, tokens), old, note) in enumerate(cases):
            env = dict({"BATON_LANG": lang}, **({"BATON_SPLIT_TOKENS": tokens} if tokens else {}))
            off = self.run_auto(sid=f"off{i}", extra_env=dict(env, BATON_HANDOFF_DRAFT="off"))["reason"]
            on = self.run_auto(sid=f"on{i}", extra_env=env)["reason"]
            self.assertIn(old, off)
            self.assertNotIn(note, off)
            self.assertEqual(on, off.replace(old, old[:-1] + " " + note + '"'))  # 바뀐 것은 한 줄 끝의 초안 안내뿐

    def agent(self, tid, kind=None, agent_id=None, edits=None):
        """메인 기록의 Agent 호출 줄(+ 결과 줄). edits가 목록이면 그 서브에이전트 기록(<세션>/subagents/agent-<id>.jsonl)을 만든다."""
        inp = {"prompt": "x", **({"subagent_type": kind} if kind else {})}
        lines = [json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "Agent", "input": inp}]}})]
        if agent_id:
            lines.append(json.dumps({"type": "user", "toolUseResult": {"agentId": agent_id},
                                     "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "done"}]}}))
        if edits is not None:
            d = os.path.join(os.path.splitext(self.transcript)[0], "subagents")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, f"agent-{agent_id}.jsonl"), "w", encoding="utf-8") as f:
                for name, inp2 in edits:
                    f.write(json.dumps({"type": "assistant", "isSidechain": True, "agentId": agent_id,
                                        "message": {"content": [{"type": "tool_use", "name": name, "input": inp2}]}}) + "\n")
        return lines

    def test_read_only_delegation_is_not_work(self):
        # 리뷰 11-25: 질문만 한 턴의 Explore 위임이 막았다 — 서브에이전트가 실제로 고쳤을 때만 일로 센다
        h = os.path.join(self.root, "HANDOFF.md")
        reads = [("Read", {"file_path": "/r/a.py"}), ("Bash", {"command": "git log --oneline -3 | cat"})]
        self.write([call(40000), WORK, edit(h), prompt("이건 왜 이래?")] + self.agent("t1", "Explore", "a1", reads) + [call(260000)])
        self.assertIsNone(self.run_auto())
        self.write([call(40000), WORK, edit(h), prompt("q")] + self.agent("t1", "oh-my-claudecode:executor", "a1", reads) + [call(260000)])
        self.assertIsNone(self.run_auto(sid="exec-read"))  # 기록이 있으면 종류가 아니라 실제로 한 일로 본다
        self.write([call(40000), WORK, edit(h), prompt("고쳐 줘")]
                   + self.agent("t2", "oh-my-claudecode:executor", "a2", [("Edit", {"file_path": "/r/a.py"})]) + [call(260000)])
        self.assertIn("reason", self.run_auto(sid="exec-edit"))
        self.write([call(40000), WORK, edit(h), prompt("q")]
                   + self.agent("t3", "Explore", "a3", [("Bash", {"command": "python3 gen.py > out.json"})]) + [call(260000)])
        self.assertIn("reason", self.run_auto(sid="explore-wrote"))  # 종류가 읽기여도 실제로 쓰면 일이다

    def test_delegation_without_a_subagent_record_falls_back_to_its_kind(self):
        h = os.path.join(self.root, "HANDOFF.md")
        for i, (kind, asks) in enumerate((("Explore", False), ("Plan", False), ("oh-my-claudecode:code-reviewer", False),
                                          ("oh-my-claudecode:verifier", False), (None, True), ("oh-my-claudecode:executor", True))):
            with self.subTest(kind=kind):
                self.write([call(40000), edit(h), prompt("q")] + self.agent(f"t{i}", kind) + [call(260000)])  # 결과가 아직 없음
                out = self.run_auto(sid=f"k{i}")
                self.assertEqual(out is not None, asks, out)
        side = json.dumps({"type": "assistant", "isSidechain": True,
                           "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/r/a.py"}}]}})
        self.write([call(40000), edit(h), prompt("q")] + self.agent("t9", "Explore") + [side, call(260000)])  # 옛 형식: 사이드체인 줄
        self.assertIn("reason", self.run_auto(sid="old"))

    def test_request_blob_replay_is_not_work(self):
        # 리뷰 11-25: api-request-blob 줄은 앞선 호출(Agent·Edit·Bash)을 다시 담는다 — 인계서 뒤의 blob을 새 일로 세면 질문만 한 턴을 막는다
        h = os.path.join(self.root, "HANDOFF.md")
        def blob(*blocks):
            return json.dumps({"type": "api-request-blob", "hash": "x", "message": {"role": "assistant", "content": list(blocks)}})
        old_agent = {"type": "tool_use", "id": "t0", "name": "Agent", "input": {"prompt": "x", "subagent_type": "oh-my-claudecode:executor"}}
        old_edit = {"type": "tool_use", "name": "Edit", "input": {"file_path": f"{self.root}/a.py"}}
        for i, b in enumerate((old_agent, old_edit, {"type": "tool_use", "name": "Bash", "input": {"command": "echo x > out.txt"}})):
            with self.subTest(block=b["name"]):
                self.write([call(40000), WORK, edit(h), prompt("이건 뭐야?"), blob(b), call(260000)])
                self.assertIsNone(self.run_auto(sid=f"blob{i}"))
        r = self.root  # 파일 수 까닭(F)과 /baton-setup 분포의 edit_paths도 blob을 세지 않는다
        self.write([call(40000), blob(*[{"type": "tool_use", "name": "Edit", "input": {"file_path": f"{r}/{n}.py"}} for n in "abc"]),
                    call(50000)])
        self.assertIsNone(self.run_auto(sid="blobF", extra_env={"BATON_SPLIT_NOTICE": "off"}))

    def test_corrupt_subagent_record_falls_back_to_its_kind(self):
        h = os.path.join(self.root, "HANDOFF.md")
        d = os.path.join(os.path.splitext(self.transcript)[0], "subagents")
        os.makedirs(d, exist_ok=True)
        for i, (kind, asks) in enumerate((("Explore", False), ("oh-my-claudecode:executor", True))):
            with self.subTest(kind=kind):
                with open(os.path.join(d, f"agent-c{i}.jsonl"), "w", encoding="utf-8") as f:
                    f.write("{깨진 줄\nnot json\n")  # 있지만 읽히는 줄이 없다
                self.write([call(40000), edit(h), prompt("q")] + self.agent(f"t{i}", kind, f"c{i}") + [call(260000)])
                self.assertEqual(self.run_auto(sid=f"c{i}") is not None, asks)

    def test_bash_handoff_write_also_resets_the_file_count(self):
        # 리뷰 11-25: 파일 수 까닭(F)도 Bash로 쓴 인계서에서 처음부터 센다 — 세는 것은 그대로 편집 도구의 파일
        bash = lambda c: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]}})
        r, off = self.root, {"BATON_SPLIT_NOTICE": "off"}
        three = [edit(f"{r}/a.py"), edit(f"{r}/b.py"), edit(f"{r}/c.py")]
        self.write([call(40000)] + three + [bash("cat <<'EOF' > HANDOFF.md\n# x\nEOF"), call(50000)])
        self.assertIsNone(self.run_auto(extra_env=off))
        self.write([call(40000)] + three + [bash("cat HANDOFF.md"), call(50000)])
        self.assertIn("파일 3개를 고쳤다", self.run_auto(sid="read", extra_env=off)["reason"])
        self.write([call(40000)] + three + [bash("sed -i '' 's/a/b/' x.py"), call(50000)])  # Bash 쓰기는 F의 파일 수에 더하지 않는다
        self.assertIn("파일 3개를 고쳤다", self.run_auto(sid="sed", extra_env=off)["reason"])

    def test_new_session_would_start_almost_as_large(self):
        # split_sim.split_dollars와 같은 조건: 마지막 맥락이 첫 호출 + 2만 4천(인계서 4천 + 여유 2만)을 넘어야 묻는다
        self.write([call(240000), WORK, call(264000)])
        self.assertIsNone(self.run_auto())
        self.write([call(240000), WORK, call(264000), call(265000)])
        self.assertIn("25만 토큰을 넘었다(24만 → 26만 5천 토큰)", self.run_auto()["reason"])

    def test_delegation_and_bash_writes_count_as_work(self):
        # 리뷰 11-25: 편집 도구만 세면 위임(Agent·Task)이나 Bash로 한 일 뒤에도 묻지 않았다. Bash로 쓴 인계서는 인계서 쓰기다
        def tool(name, **inp):
            return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}})
        for i, work in enumerate((tool("Agent", prompt="x"), tool("Task", prompt="x"), tool("Bash", command="sed -i '' 's/a/b/' f.py"),
                                  tool("Bash", command="python3 gen.py > out.json"), tool("Bash", command="git mv a.py b.py"))):
            with self.subTest(i=i):
                self.write([call(40000), work, call(260000)])
                self.assertIn("reason", self.run_auto(sid=f"w{i}"))
        for i, quiet in enumerate((tool("Bash", command="awk '$1>3' f.txt; git log --oneline -3"),
                                   tool("Bash", command="python3 x.py > /tmp/out.txt 2>&1"), tool("Read", file_path="/r/a.py"),
                                   tool("Bash", command="cp a.py b.py; cat <<'EOF' > HANDOFF.md\n# x\nEOF"))):
            with self.subTest(quiet=i):
                self.write([call(40000), quiet, call(260000)])
                self.assertIsNone(self.run_auto(sid=f"q{i}"))
        sub = json.dumps({"type": "assistant", "isSidechain": True,
                          "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/r/a.py"}}]}})
        self.write([call(40000), sub, call(260000)])  # 위임 안의 편집 줄 자체는 세지 않는다 — 메인 스레드의 Agent 호출로 센다
        self.assertIsNone(self.run_auto(sid="side"))

    def test_foreign_handoff_and_auto_off_fall_back_to_notice(self):
        self.write([call(40000), WORK, call(260000)])
        with open(os.path.join(self.root, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write("# Project notes\n## Goal\n- ship\n")
        out = self.run_auto()
        self.assertEqual(set(out), {"systemMessage"})
        self.assertTrue(out["systemMessage"].startswith("[baton] 대화가 25만 토큰을 넘었어요(4만 → 26만 토큰).\n만든 사람의 기록으로"))
        self.assertEqual((self.events()[-1]["mode"], self.events()[-1]["fallback"]), ("notice", "foreign_handoff"))
        os.remove(os.path.join(self.root, "HANDOFF.md"))
        self.assertEqual(set(self.run_auto(sid="off", extra_env={"BATON_HANDOFF_AUTO": "off"})), {"systemMessage"})
        self.assertIsNone(self.run_auto(sid="no", extra_env={"BATON_SPLIT_NOTICE": "off"}))  # 맥락 알림을 끄면 아무것도 없다

    def test_both_reasons_in_one_stop_ask_once(self):
        r = self.root
        self.write([call(40000), edit(f"{r}/a.py"), edit(f"{r}/b.py"), edit(f"{r}/c.py"), call(260000)])
        out = self.run_auto()
        self.assertEqual(set(out), {"reason"})  # 묻기는 하나
        reason = out["reason"]
        self.assertTrue(reason.startswith("[baton] 이 세션에서 인계서(HANDOFF.md·HANDOFF_*.md)를 마지막으로 쓴 뒤 파일 3개를 고쳤다: "
                                          "a.py, b.py, c.py. 이 대화의 맥락이 25만 토큰을 넘었다(4만 → 26만 토큰)."), reason)
        self.assertEqual(reason.count("답 맨 끝에 이 한 줄을"), 1)
        self.assertIsNone(self.run_auto())  # 두 까닭 모두 상태가 남았다
        self.assertEqual(sorted(e["event"] for e in self.events()), ["handoff_auto", "split_notice"])
        off = self.run_auto(sid="o", extra_env={"BATON_HANDOFF_AUTO": "off"})  # 못 물으면 알림 하나에 둘 다
        self.assertEqual(set(off), {"systemMessage"})
        self.assertIn("25만 토큰을 넘었어요", off["systemMessage"])
        self.assertIn("파일을 3개 고쳤는데 인계서는 그대로예요", off["systemMessage"])

    def test_handoff_written_then_edits_in_same_turn_still_asks(self):
        # 이번 턴에 인계서를 쓴 뒤 파일 3개를 더 고쳤으면 다시 낡았다 — 알림으로 떨어지지 않고 묻는다(리뷰 11-24)
        r = self.root
        self.write([call(40000), prompt("x"), edit(f"{r}/HANDOFF.md"), edit(f"{r}/a.py"), edit(f"{r}/b.py"), edit(f"{r}/c.py"),
                    call(50000)])
        out = self.run_auto()
        self.assertIn("reason", out)
        self.assertIn("파일 3개를 고쳤다", out["reason"])
        self.write([call(40000), prompt("x"), edit(f"{r}/HANDOFF.md"), edit(f"{r}/a.py"), edit(f"{r}/b.py"), edit(f"{r}/c.py"),
                    call(260000)])
        both = self.run_auto(sid="b")  # 맥락도 넘으면 한 번에 둘 다 묻는다
        self.assertEqual(set(both), {"reason"})
        self.assertIn("25만 토큰을 넘었다", both["reason"])
        self.assertEqual([e["mode"] for e in self.events() if e["event"] == "split_notice"], ["ask"])

    def test_registered_split_notice_script_prints_nothing(self):
        self.write([call(40000), WORK, call(260000), call(460000)])
        r = subprocess.run([sys.executable, SPLIT], input=json.dumps({"transcript_path": self.transcript, "session_id": "s1",
                                                                     "hook_event_name": "Stop"}),
                           text=True, capture_output=True, env=dict(os.environ, XDG_CACHE_HOME=os.path.join(self.root, "c")))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))  # 두 번 묻지 않게 — 결정은 handoff-check.py


class AutoCompactTest(unittest.TestCase):
    """Claude Code 2.1.334: 1M 창 모델도 기본은 자동 압축 창 40만(약 36만 7천에서 요약). 25만 알림은 곧 요약된다고 함께 알린다(/compact는
    권하지 않는다). 압축 창을 1M으로 되돌린 사용자는 11-25 문장 그대로. 비용 문장은 12-03 재계산 판정(CLAIM_UNDER_AUTO_COMPACT)을 따른다."""
    setUp, tearDown, write, run_hook, events = (SplitNoticeTest.setUp, SplitNoticeTest.tearDown, SplitNoticeTest.write,
                                                SplitNoticeTest.run_hook, SplitNoticeTest.events)
    hook_env = SplitNoticeTest.hook_env
    run_auto = AutoSplitTest.run_auto
    DEFAULT = ("CLAUDE_CODE_AUTO_COMPACT_WINDOW",)  # 정하지 않음 — 2.1.334 기본

    def run_default(self, sid="s1", extra_env=None, auto=True):
        env = dict({"BATON_HANDOFF_AUTO": "on" if auto else "off"}, **(extra_env or {}))
        stdin = json.dumps({"transcript_path": self.transcript, "session_id": sid, "hook_event_name": "Stop", "cwd": self.root})
        unset = () if self.DEFAULT[0] in env else self.DEFAULT
        r = self.run_hook(sid=sid, extra_env=env, raw_stdin=stdin, unset=unset)
        self.assertEqual(r.returncode, 0, r.stderr)
        return after_stop(self.hook_env(env, unset), sid, self.root, json.loads(r.stdout) if r.stdout.strip() else None)

    def settings(self, data):
        d = os.path.join(self.root, "claude")  # run_hook의 CLAUDE_CONFIG_DIR
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "settings.json"), "w") as f:
            json.dump(data, f)

    def test_default_window_says_the_summary_is_coming(self):
        self.write([call(76000), WORK, call(260000)])
        reason = self.run_default()["reason"]
        self.assertIn('그다음 이 메시지에 답하고, 답 맨 끝에 이 한 줄을 그대로 붙인다: "대화가 25만 토큰을 넘어서 인계서를 남겨 뒀어요. '
                      '기본 설정이면 36만 7천 토큰쯤에서 대화가 자동으로 요약돼요. 만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화로 '
                      '넘어가는 쪽이 대개 더 싸요. 하던 일이 끝났다면 새 대화에서 "이어서"라고 해 보세요. ' + DRAFT_KO + '"', reason)
        self.assertIn("대개 더 싸다. 이번 턴의 최종 답을 쓰기 전에 baton 인계서 스킬(", reason)  # 지시문의 비용 주장도 같은 판정(유지)
        self.assertIn("/compact는 권하지 않는다.", reason)
        en = self.run_default(sid="e", extra_env={"BATON_LANG": "en"})["reason"]
        self.assertIn('"The conversation passed 250K tokens, so I saved a handoff. With default settings, the conversation is summarized '
                      'automatically at about 367K tokens. By a recount of the author\'s sessions, from this size on, moving to a new '
                      'conversation is usually cheaper. If you\'re done with the current task, start a new conversation and say '
                      '"where were we". ' + DRAFT_EN + '"', en)
        for r in (reason, en):
            self.assertNotRegex(r.split("Do not suggest /compact.")[-1].split("/compact는 권하지 않는다.")[-1], r"/compact")

    def test_default_window_notice_without_auto_write(self):
        self.write([call(76000), WORK, call(260000)])
        note = self.run_default(auto=False)["systemMessage"]
        self.assertEqual(note.splitlines()[:3], ["[baton] 대화가 25만 토큰을 넘었어요(7만 6천 → 26만 토큰).",
                                                 "기본 설정이면 36만 7천 토큰쯤에서 대화가 자동으로 요약돼요.",
                                                 "만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화로 넘어가는 쪽이 대개 더 싸요."])
        en = self.run_default(sid="e", auto=False, extra_env={"BATON_LANG": "en"})["systemMessage"]
        self.assertEqual(en.splitlines()[1], "With default settings, the conversation is summarized automatically at about 367K tokens.")

    def test_window_set_back_to_1m_keeps_the_old_line(self):
        self.write([call(76000), WORK, call(260000)])
        self.settings({"autoCompactWindow": 1_000_000})
        reason = self.run_default()["reason"]
        self.assertIn('"대화가 25만 토큰을 넘어서 인계서를 남겨 뒀어요. 만든 사람의 기록으로 계산하면, 이 크기부터는 새 대화에서 '
                      '"이어서"라고 하는 쪽이 대개 더 싸요. ' + DRAFT_KO + '"', reason)
        self.assertNotIn("요약돼요", reason)
        en = self.run_auto(sid="e", extra_env={"BATON_LANG": "en"})["reason"]  # 환경변수 1M(run_hook 기본)
        self.assertNotIn("summarized", en)
        self.assertIn("starting a new conversation and saying \"where were we\" is usually cheaper.", en)

    def test_own_window_follows_the_setting(self):
        # 직접 정한 창 50만 → 46만 7천에서 요약. 45만도 울린다. 환경변수가 설정보다 먼저(60만 → 56만 7천)
        self.settings({"autoCompactWindow": 500_000})
        self.write([call(76000), WORK, call(455000)])
        own = self.run_default()["reason"]
        self.assertIn("지금 설정이면 46만 7천 토큰쯤에서 대화가 자동으로 요약돼요.", own)
        self.assertNotIn("싸", own)  # 45만 문턱은 직접 정한 창에서도 비용을 말하지 않는다(CLAIM_BELOW)
        out = self.run_default(sid="e", extra_env={"BATON_LANG": "en", "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "600000"})
        self.assertIn("With your current settings, the conversation is summarized automatically at about 567K tokens.", out["reason"])
        self.assertNotIn("cheaper", out["reason"])

    def test_200k_window_is_unchanged(self):
        # 20만 창은 25만 전에 압축 — 기본 문턱은 울리지 않는다. 낮춘 문턱(15만)은 창을 모르므로 예전 중립 문장 그대로
        self.write([call(40000), WORK, call(190000)])
        self.assertIsNone(self.run_default())
        out = self.run_default(sid="l", extra_env={"BATON_SPLIT_TOKENS": "150000"})["reason"]
        self.assertIn('"대화가 15만 토큰을 넘어서 인계서를 남겨 뒀어요. 하던 일이 끝났다면 새 대화에서 "이어서"라고 하면 이어 갈 수 있어요. '
                      + DRAFT_KO + '"', out)
        self.assertNotIn("요약", out)
        self.assertNotIn("싸", out)

    def test_dropped_verdict_removes_the_cost_claim_only_under_auto_compact(self):
        # 판정이 "뺌"이면(CLAIM_UNDER_AUTO_COMPACT=False) 기본 창에서는 비용 문장 없이, 1M으로 되돌린 사용자는 그대로
        import importlib.util
        from unittest import mock
        spec = importlib.util.spec_from_file_location("handoff_check_ac", HOOK)
        hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
        split = hook.split_mod()
        grown = (250000, 76000, 260000)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude")}), \
                mock.patch.object(split, "CLAIM_UNDER_AUTO_COMPACT", False):
            os.environ.pop("CLAUDE_CODE_AUTO_COMPACT_WINDOW", None)
            self.assertEqual(split.user_line("ko", 250000, 260000),
                             '대화가 25만 토큰을 넘어서 인계서를 남겨 뒀어요. 기본 설정이면 36만 7천 토큰쯤에서 대화가 자동으로 요약돼요. '
                             '하던 일이 끝났다면 새 대화에서 "이어서"라고 해 보세요.')
            self.assertEqual(split.user_line("en", 250000, 260000),
                             "The conversation passed 250K tokens, so I saved a handoff. With default settings, the conversation is "
                             "summarized automatically at about 367K tokens. If you're done with the current task, start a new "
                             "conversation and say \"where were we\".")
            self.assertEqual(split.notice("ko", *grown).splitlines()[2], "하던 일이 끝났다면 새 대화로 넘어가 보세요.")
            for lang in ("ko", "en"):
                reason = hook.auto_reason([], self.root, lang, grown)
                self.assertNotIn("싸", reason)
                self.assertNotIn("cheaper", reason)
            os.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "1000000"
            self.assertIn("대개 더 싸요", split.user_line("ko", 250000, 260000))
            self.assertIn("usually cheaper", hook.auto_reason([], self.root, "en", grown))

    def test_under_auto_compact_only_the_250k_threshold_makes_the_cost_claim(self):
        # 12-03 표: 367K에서 자르면 30만은 이득 31%, 35만은 0% — 판정(유지)은 25만에만 해당한다. 창을 1M으로 둔 사용자는 그대로
        import importlib.util
        from unittest import mock
        spec = importlib.util.spec_from_file_location("handoff_check_ac2", HOOK)
        hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
        split = hook.split_mod()
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude")}):
            os.environ.pop("CLAUDE_CODE_AUTO_COMPACT_WINDOW", None)
            self.assertIn("대개 더 싸요", split.user_line("ko", 250000, 260000))
            for band, last in ((300000, 310000), (350000, 360000), (260000, 270000)):
                self.assertNotIn("싸", split.user_line("ko", band, last))
                self.assertNotIn("cheaper", split.user_line("en", band, last))
                self.assertNotIn("cheaper", split.notice("en", band, 76000, last))
                self.assertNotIn("싸", split.notice("ko", band, 76000, last))
                self.assertNotIn("cheaper", hook.auto_reason([], self.root, "en", (band, 76000, last)))
                self.assertNotIn("싸", hook.auto_reason([], self.root, "ko", (band, 76000, last)))
            # 미뤄진 25만 문턱이 30만을 넘은 맥락에서 울릴 때도 말하지 않는다(표는 끊는 시점의 맥락 기준)
            self.assertIn("대개 더 싸요", split.user_line("ko", 250000, 299999))
            for last in (300000, 310000, 366000):
                self.assertNotIn("싸", split.user_line("ko", 250000, last))
                self.assertNotIn("cheaper", hook.auto_reason([], self.root, "en", (250000, 76000, last)))
            os.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "1000000"
            self.assertIn("대개 더 싸요", split.user_line("ko", 300000, 310000))
            self.assertIn("usually cheaper", hook.auto_reason([], self.root, "en", (350000, 76000, 360000)))
            self.assertIn("대개 더 싸요", split.user_line("ko", 250000, 340000))


if __name__ == "__main__":
    unittest.main()
