"""lib/next_chat.py와 Stop 연결(hooks/handoff-check.py) — 모르면 비우지 않는가, 한 대화에 한 번만 묻는가."""
import json, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import next_chat

SID = "s-1"
IDLE = {"background_tasks": [], "session_crons": []}
GOOD = """# Session Handoff (작성: 2026-12-22 · x)

## 목표와 완료 조건
- a

## 확인된 사실과 결정
- [V] b

## 관련 파일·심볼
- `c`

## 이미 한 변경
- d

## 실패한 접근법 (다시 시도 금지)
- 없음

## 검증 증거
- [V] e

## 남은 리스크와 다음 행동
- 다음 행동: f

## 승격 후보 (DECISIONS.md로 올릴 것)
- 없음
"""


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.home, self.repo = os.path.join(t.name, "home"), os.path.join(t.name, "repo")
        os.makedirs(self.home); os.makedirs(self.repo)
        self.env = {"HOME": self.home, "PATH": os.environ["PATH"], "BATON_LANG": "ko", "CLAUDE_PROJECT_DIR": self.repo}
        p = mock.patch.dict(os.environ, self.env, clear=True); p.start(); self.addCleanup(p.stop)
        self.handoff = os.path.join(self.repo, "HANDOFF.md")

    def write(self, text):
        with open(self.handoff, "w", encoding="utf-8") as f:
            f.write(text)

    def log(self):
        try:
            with open(os.path.join(self.home, ".cache/baton/runs.jsonl"), encoding="utf-8") as f:
                return [json.loads(x) for x in f]
        except FileNotFoundError:
            return []

    def offer(self, data=IDLE):
        next_chat.offer(SID, data, 450_000, "45만 토큰", self.repo, "ko")

    def stop_note(self, data=IDLE, context=460_000, wrote=True):
        next_chat.note_stop(SID, data, lambda: context, lambda path, since: wrote)

    def saving(self):
        """"예"를 고른 상태까지."""
        self.write(GOOD)
        self.offer()
        self.assertIsNotNone(next_chat.take(SID))
        self.assertEqual(next_chat.begin(SID), {"ok": True})

    def refused(self, word):
        r = next_chat.ready(SID)
        self.assertFalse(r["ok"]); self.assertIn(word, r["why"])


class Take(Base):
    def test_asks_once_per_conversation(self):
        self.offer()
        self.assertIn("45만 토큰", next_chat.take(SID)["question"])
        self.assertIsNone(next_chat.take(SID))
        self.offer(); self.stop_note()  # 더 높은 문턱을 넘어도
        self.assertIsNone(next_chat.take(SID))
        self.assertEqual([r["action"] for r in self.log() if r["event"] == "next_chat"], ["asked"])

    def test_nothing_offered(self):
        self.stop_note()
        self.assertIsNone(next_chat.take(SID))
        self.assertIsNone(next_chat.begin(SID))
        self.assertFalse(os.path.exists(next_chat.state_file(SID)))

    def test_waits_while_work_runs(self):
        for data in ({**IDLE, "background_tasks": [{"id": "1"}]}, {**IDLE, "session_crons": [{"id": "1"}]}, {}, {"background_tasks": []}):
            self.offer(data)
            self.assertIsNone(next_chat.take(SID), data)
            self.stop_note(data)
            self.assertIsNone(next_chat.take(SID), data)
        self.stop_note()  # 끝난 뒤의 턴에서 묻는다
        self.assertIsNotNone(next_chat.take(SID))

    def test_compaction_while_waiting_only_puts_the_question_off(self):
        """미뤄 둔 사이 요약되면 묻지 않고, 다시 문턱을 넘으면 묻는다 — split의 문턱 표시가 남아 offer는 다시 오지 않는다."""
        self.offer({**IDLE, "background_tasks": [{"id": "1"}]})
        for context in (80_000, None):
            self.stop_note(context=context)
            self.assertIsNone(next_chat.take(SID))
        self.stop_note(context=460_000)
        self.assertIsNotNone(next_chat.take(SID))

    def test_switch_off_and_unwritable_state(self):
        self.offer()
        for key in ("BATON_NEXT_CHAT", "BATON_HANDOFF_INJECT", "BATON_HANDOFF_AUTO", "BATON_SPLIT_NOTICE"):  # 주입을 껐으면 새 대화의 "이어서"에 인계서가 안 들어간다
            with mock.patch.dict(os.environ, {key: "off"}):
                self.assertIsNone(next_chat.take(SID), key)
        with mock.patch.object(next_chat, "save", return_value=False):
            self.assertIsNone(next_chat.take(SID))
        self.assertIsNotNone(next_chat.take(SID))
        with mock.patch.object(next_chat, "save", return_value=False):
            self.assertIsNone(next_chat.begin(SID))

    def test_bad_session_id(self):
        for sid in ("../x", "", None):
            next_chat.offer(sid, IDLE, 1, "x", self.repo, "ko")
            self.assertIsNone(next_chat.take(sid))

    def test_languages_have_the_same_texts(self):
        self.assertEqual(set(next_chat.texts("ko", "x", "/r/HANDOFF.md")), set(next_chat.texts("en", "x", "/r/HANDOFF.md")))

    def test_resume_words_bring_the_handoff_in(self):
        import rules
        for lang in ("ko", "en"):
            t = next_chat.texts(lang, "x", "/r/HANDOFF.md")
            self.assertIn("/r/HANDOFF.md", t["prompt"])
            self.assertTrue(rules.TRIGGER.search(t["resume"]))
            self.assertFalse(rules.confirm_prompt(t["prompt"]) or rules.machine_prompt(t["prompt"]))


class Ready(Base):
    NEW = GOOD.replace("- d", "- d2")

    def test_ok_once(self):
        self.saving()
        self.write(self.NEW); self.stop_note()
        self.assertEqual(next_chat.ready(SID), {"ok": True})
        self.refused("확인하지 못해서")  # 판정은 한 번만 쓴다

    def test_first_handoff_of_the_repo(self):
        self.offer(); next_chat.take(SID); next_chat.begin(SID)
        self.write(GOOD); self.stop_note()
        self.assertEqual(next_chat.ready(SID), {"ok": True})

    def test_unchanged_removed_or_changed_again(self):
        self.saving(); self.stop_note()
        self.refused("확인하지 못해서")
        for after in (lambda: os.remove(self.handoff), lambda: self.write(GOOD)):
            self.tearDownState(); self.saving()
            self.write(self.NEW); self.stop_note(); after()
            self.refused("확인하지 못해서")

    def tearDownState(self):
        os.remove(next_chat.state_file(SID))

    def test_changed_by_another_window(self):
        self.saving()
        self.write(self.NEW); self.stop_note(wrote=False)
        self.refused("확인하지 못해서")

    def test_changes_before_yes_do_not_count(self):
        self.write(GOOD); self.offer(); next_chat.take(SID)
        self.write(self.NEW)  # 질문이 떠 있는 동안 git pull
        next_chat.begin(SID); self.stop_note()
        self.refused("확인하지 못해서")

    def test_failing_check(self):
        for text in ("", "- 끝남\n", GOOD + "- 줄\n" * 300):
            self.saving()
            self.write(text); self.stop_note()
            self.refused("저장 검사")
            self.tearDownState()

    def test_background_work(self):
        self.saving()
        self.write(self.NEW); self.stop_note({**IDLE, "background_tasks": [{"id": "1", "type": "shell"}]})
        self.refused("도는 작업")

    def test_no_verdict_after_the_save_turn(self):
        """Stop이 못 돌았다."""
        self.saving()
        self.write(self.NEW)
        self.refused("확인하지 못해서")
        self.assertFalse(next_chat.ready("other")["ok"])


class Stop(Base):
    """진짜 Stop 훅으로 — 문턱을 넘은 턴에 물을 거리가 남고, 갱신한 턴 뒤에 판정이 선다."""

    def stop(self, tokens, edits=("a.py",), tasks=(), **env):
        tr = os.path.join(self.home, "t.jsonl")
        use = lambda n: {"input_tokens": n, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
        rows = [{"type": "user", "message": {"role": "user", "content": "고쳐 줘"}},
                {"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 1)),
                 "message": {"id": "a", "model": "m", "usage": use(50_000), "content": [
                     {"type": "tool_use", "id": f"t{i}", "name": "Edit", "input": {"file_path": os.path.join(self.repo, f)}}
                     for i, f in enumerate(edits)]}},
                {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}},
                {"type": "assistant", "message": {"id": "b", "model": "m", "usage": use(tokens), "content": [{"type": "text", "text": "끝"}]}}]
        with open(tr, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        data = {"hook_event_name": "Stop", "session_id": SID, "transcript_path": tr, "cwd": self.repo, "stop_hook_active": False, **IDLE,
                "background_tasks": list(tasks)}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "handoff-check.py")], input=json.dumps(data), text=True,
                           capture_output=True, env={**self.env, **env})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def edited(self, sid=SID):
        """HANDOFF.md를 편집 도구로 고친 뒤의 PostToolUse."""
        data = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "session_id": sid, "cwd": self.repo, "tool_input": {"file_path": self.handoff}}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "handoff-check.py")], input=json.dumps(data), text=True,
                           capture_output=True, env=self.env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def cli(self, *a):
        r = subprocess.run([sys.executable, os.path.join(HERE, "next_chat.py"), *a], text=True, capture_output=True, env=self.env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def test_whole_path(self):
        self.write(GOOD)
        self.assertEqual(self.stop(460_000), "")
        self.assertIn("45만 토큰", self.cli("take", SID)["question"])
        self.assertIsNone(self.cli("take", SID))
        self.assertEqual(self.cli("begin", SID), {"ok": True})
        self.write(GOOD.replace("- d", "- d2"))
        self.edited()
        self.stop(461_000)
        self.assertEqual(self.cli("ready", SID), {"ok": True})
        self.cli("log", SID, "moved"); self.cli("log", SID, "rm -rf")
        self.assertEqual([r["action"] for r in self.log() if r["event"] == "next_chat"], ["asked", "yes", "moved"])

    def test_handoff_changed_but_not_by_this_conversation(self):
        self.write(GOOD)
        self.edited()  # 저장을 맡기기 전 것은 치지 않는다
        self.stop(460_000)
        self.cli("take", SID); self.cli("begin", SID)
        self.write(GOOD.replace("- d", "- d2"))
        self.edited("other-window")
        self.stop(461_000, edits=("HANDOFF.md",))  # 거부된 편집은 PostToolUse가 없다
        self.assertFalse(self.cli("ready", SID)["ok"])

    def only_the_date_line(self, edits, between=lambda: None):
        """뒤에서 도는 일로 질문을 미룬 턴 → 인계서를 쓴 턴(edits 순서로 고침) → 묻고 "예" → 첫 줄만 고친 턴. 판정을 낸다."""
        import rules
        first = GOOD.splitlines()[0]
        self.write(GOOD); self.stop(460_000, tasks=[{"id": "1"}])
        self.assertIsNone(self.cli("take", SID))
        self.write(GOOD.replace("- d", "- d2")); self.edited()
        self.stop(461_000, edits=edits)
        between()
        prompt = self.cli("take", SID)["prompt"]
        self.cli("begin", SID)
        with open(self.handoff, encoding="utf-8") as f:
            new = f.read().replace("2026-12-22", "2026-12-24 14:05")
        self.assertEqual(rules.WRITTEN.search(new.splitlines()[0]).group(1), "2026-12-24")
        self.write(new); self.edited()
        self.stop(462_000, edits=("HANDOFF.md",))
        ok = self.cli("ready", SID)["ok"]
        self.assertEqual("오늘 날짜와 지금 시각(HH:MM)" in prompt, ok)  # 날짜만 바꾸라는 말은 그래도 통과할 때만 한다
        return ok

    def test_only_the_date_line_changed_and_nothing_was_left_out(self):
        self.assertTrue(self.only_the_date_line(("a.py", "HANDOFF.md")))

    def test_only_the_date_line_changed_but_work_came_after_the_save(self):
        self.assertFalse(self.only_the_date_line(("HANDOFF.md", "a.py")))

    def test_only_the_date_line_changed_but_a_later_turn_worked(self):
        self.assertFalse(self.only_the_date_line(("HANDOFF.md",), lambda: self.stop(461_500)))

    def test_work_in_a_turn_stopped_before_its_stop_hook_counts(self):
        """Esc로 멈춘 턴은 Stop이 없다 — 저장 뒤 그 턴에서 고친 것도 다음 Stop에서 남은 일로 본다."""
        self.stop(460_000, edits=("HANDOFF.md",))
        tr = os.path.join(self.home, "t.jsonl")
        data = {"transcript_path": tr}
        self.assertEqual(next_chat.work_left(SID, data, self.repo), [])
        with open(tr, encoding="utf-8") as f:
            rows = f.read()
        with open(tr, "a", encoding="utf-8") as f:
            f.write(rows.replace("HANDOFF.md", "b.py") + json.dumps({"type": "user", "message": {"role": "user", "content": "멈춘 까닭은?"}}) + "\n")
        self.assertTrue(next_chat.work_left(SID, data, self.repo))

    def test_only_the_date_line_changed_but_another_window_wrote_the_rest(self):
        self.assertFalse(self.only_the_date_line(("HANDOFF.md",), lambda: self.write(GOOD.replace("- d", "- d3"))))

    def test_below_threshold_or_switched_off(self):
        self.write(GOOD)
        self.stop(200_000)
        self.assertIsNone(self.cli("take", SID))
        for off in ("BATON_NEXT_CHAT", "BATON_SPLIT_NOTICE", "BATON_HANDOFF_AUTO"):
            self.stop(460_000, **{off: "off"})
            self.assertFalse(os.path.exists(next_chat.state_file(SID)), off)
            for d in ("split", "handoff-nudge", "handoff-seen"):  # 다음 스위치는 처음부터
                subprocess.run(["rm", "-rf", os.path.join(self.home, ".cache/baton", d)], check=True)


if __name__ == "__main__":
    unittest.main()
