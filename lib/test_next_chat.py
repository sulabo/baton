"""lib/next_chat.py와 Stop 연결(hooks/handoff-check.py) — 모르면 비우지 않는가, 한 대화에 한 번만 묻는가."""
import importlib.util, json, os, subprocess, sys, tempfile, unittest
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

    def asked(self, before=GOOD):
        """인계서가 before일 때 물은 상태까지."""
        self.write(before)
        next_chat.offer(SID, "45만 토큰", self.repo, "ko")
        next_chat.on_stop(SID, IDLE)
        t = next_chat.take(SID)
        self.assertIsNotNone(t)
        return t


class Take(Base):
    def test_asks_once_per_conversation(self):
        t = self.asked()
        self.assertIn("45만 토큰", t["question"])
        self.assertIsNone(next_chat.take(SID))
        next_chat.offer(SID, "90만 토큰", self.repo, "ko")  # 더 높은 문턱을 넘어도
        next_chat.on_stop(SID, IDLE)
        self.assertIsNone(next_chat.take(SID))
        self.assertEqual([r["action"] for r in self.log() if r["event"] == "next_chat"], ["asked"])

    def test_nothing_offered(self):
        next_chat.on_stop(SID, IDLE)
        self.assertIsNone(next_chat.take(SID))
        self.assertFalse(os.path.exists(next_chat.state_file(SID)))

    def test_waits_while_work_runs(self):
        self.write(GOOD)
        next_chat.offer(SID, "45만 토큰", self.repo, "ko")
        for data in ({**IDLE, "background_tasks": [{"id": "1"}]}, {**IDLE, "session_crons": [{"id": "1"}]}, {}, {"background_tasks": []}):
            next_chat.on_stop(SID, data)
            self.assertIsNone(next_chat.take(SID), data)
        next_chat.on_stop(SID, IDLE)  # 끝난 뒤의 턴에서 묻는다
        self.assertIsNotNone(next_chat.take(SID))

    def test_no_handoff_file_yet_is_fine(self):
        next_chat.offer(SID, "45만 토큰", self.repo, "ko")
        next_chat.on_stop(SID, IDLE)
        self.assertIsNotNone(next_chat.take(SID))
        self.write(GOOD)
        next_chat.on_stop(SID, IDLE)
        self.assertEqual(next_chat.ready(SID), {"ok": True})

    def test_switch_off_and_unwritable_state(self):
        self.write(GOOD)
        next_chat.offer(SID, "45만 토큰", self.repo, "ko")
        next_chat.on_stop(SID, IDLE)
        with mock.patch.dict(os.environ, {"BATON_NEXT_CHAT": "off"}):
            self.assertIsNone(next_chat.take(SID))
        with mock.patch.object(next_chat, "save", return_value=False):
            self.assertIsNone(next_chat.take(SID))

    def test_bad_session_id(self):
        for sid in ("../x", "", None):
            next_chat.offer(sid, "45만 토큰", self.repo, "ko")
            self.assertIsNone(next_chat.take(sid))

    def test_languages_have_the_same_texts(self):
        self.assertEqual(set(next_chat.texts("ko", "x")), set(next_chat.texts("en", "x")))

    def test_resume_words_bring_the_handoff_in(self):
        import rules
        for lang in ("ko", "en"):
            t = next_chat.texts(lang, "x")
            self.assertTrue(rules.TRIGGER.search(t["resume"]))
            self.assertFalse(rules.confirm_prompt(t["prompt"]) or rules.machine_prompt(t["prompt"]))


class Ready(Base):
    def test_ok_only_when_changed_checked_and_idle(self):
        self.asked()
        self.write(GOOD.replace("- d", "- d2"))
        next_chat.on_stop(SID, IDLE)
        self.assertEqual(next_chat.ready(SID), {"ok": True})

    def test_unchanged(self):
        self.asked()
        next_chat.on_stop(SID, IDLE)
        r = next_chat.ready(SID)
        self.assertFalse(r["ok"]); self.assertIn("바뀌지 않아서", r["why"])

    def test_handoff_removed(self):
        self.asked()
        os.remove(self.handoff)
        next_chat.on_stop(SID, IDLE)
        self.assertFalse(next_chat.ready(SID)["ok"])

    def test_failing_check(self):
        self.asked()
        self.write(GOOD + "- 줄\n" * 300)
        next_chat.on_stop(SID, IDLE)
        r = next_chat.ready(SID)
        self.assertFalse(r["ok"]); self.assertIn("저장 검사", r["why"])

    def test_background_work(self):
        self.asked()
        self.write(GOOD.replace("- d", "- d2"))
        next_chat.on_stop(SID, {**IDLE, "background_tasks": [{"id": "1", "type": "shell"}]})
        r = next_chat.ready(SID)
        self.assertFalse(r["ok"]); self.assertIn("도는 작업", r["why"])

    def test_no_verdict_after_the_save_turn(self):
        """Stop이 못 돌았다 — 물을 때의 상태만 남아 있으면 비우지 않는다."""
        self.asked()
        self.write(GOOD.replace("- d", "- d2"))
        self.assertFalse(next_chat.ready(SID)["ok"])
        self.assertFalse(next_chat.ready("other")["ok"])


class Stop(Base):
    """진짜 Stop 훅으로 — 문턱을 넘은 턴에 물을 거리가 남고, 갱신한 턴 뒤에 판정이 선다."""

    def stop(self, tokens, lines=(), **env):
        tr = os.path.join(self.home, "t.jsonl")
        use = lambda n: {"input_tokens": n, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
        rows = [{"type": "user", "message": {"role": "user", "content": "고쳐 줘"}},
                {"type": "assistant", "message": {"id": "a", "model": "m", "usage": use(50_000), "content": [
                    {"type": "tool_use", "id": "t1", "name": "Edit", "input": {"file_path": os.path.join(self.repo, "a.py")}}]}},
                {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
                {"type": "assistant", "message": {"id": "b", "model": "m", "usage": use(tokens), "content": [{"type": "text", "text": "끝"}]}}]
        with open(tr, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        data = {"hook_event_name": "Stop", "session_id": SID, "transcript_path": tr, "cwd": self.repo, "stop_hook_active": False, **IDLE}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "handoff-check.py")], input=json.dumps(data), text=True,
                           capture_output=True, env={**self.env, **env})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def cli(self, *a):
        r = subprocess.run([sys.executable, os.path.join(HERE, "next_chat.py"), *a], text=True, capture_output=True, env=self.env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def test_whole_path(self):
        self.write(GOOD)
        self.assertEqual(self.stop(460_000), "")
        self.assertIn("45만 토큰", self.cli("take", SID)["question"])
        self.assertIsNone(self.cli("take", SID))
        self.write(GOOD.replace("- d", "- d2"))
        self.stop(461_000)
        self.assertEqual(self.cli("ready", SID), {"ok": True})
        self.cli("log", SID, "moved"); self.cli("log", SID, "rm -rf")
        self.assertEqual([r["action"] for r in self.log() if r["event"] == "next_chat"], ["asked", "moved"])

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
