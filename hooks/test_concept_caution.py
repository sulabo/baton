#!/usr/bin/env python3
"""hooks/concept-caution.py — 착각을 부르는 상태의 개념 파일을 열면 한 줄, 세션에 개념마다 한 번."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "concept-caution.py")
MAP = """# 지도

## 1. 검사 — 인계서 검사

- **메타**: 상태=낡은 문서 · 확인=2026-11-20(`9cd1928`) · 파일=`lib/check.py`,`lib/shared.py` · 이웃=개념 2(정본) · 문서=없음

## 2. 상한

- **메타**: 상태=일치 · 확인=2026-11-20(`9cd1928`) · 파일=`lib/limit.py`,`lib/shared.py` · 이웃=없음 · 문서=없음

## 3. 조립기

- **메타**: 상태=미구현 · 확인=2026-11-20(`9cd1928`) · 파일=`lib/shared.py`,`.gitignore` · 이웃=없음 · 문서=없음
"""


class CautionHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        with open(os.path.join(self.root, "CONCEPTS.md"), "w", encoding="utf-8") as f:
            f.write(MAP)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, file_path, sid="s1", tool="Read", extra_env=None, raw=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"),
                   XDG_CONFIG_HOME=os.path.join(self.root, ".config"), BATON_LANG="ko")
        env.update(extra_env or {})
        stdin = raw if raw is not None else json.dumps(
            {"session_id": sid, "tool_name": tool, "tool_input": {"file_path": file_path}, "hook_event_name": "PostToolUse"})
        r = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def test_flagged_file_gets_one_line(self):
        out = self.run_hook(os.path.join(self.root, "lib/check.py"))
        self.assertEqual(out, "[baton] lib/check.py — 개념 1 검사 (낡은 문서: 코드와 개념 2가 기준). 근거는 CONCEPTS.md의 그 절.")

    def test_shared_file_lists_only_flagged_concepts(self):
        out = self.run_hook(os.path.join(self.root, "lib/shared.py"))
        self.assertIn("개념 1 검사 (낡은 문서", out)
        self.assertIn("개념 3 조립기 (미구현: 문서에만 있음)", out)
        self.assertNotIn("개념 2", out.replace("개념 2가 기준", ""))

    def test_dot_file_keeps_its_dot(self):
        self.assertIn("개념 3 조립기", self.run_hook(os.path.join(self.root, ".gitignore")))
        self.assertEqual(self.run_hook(os.path.join(self.root, "gitignore"), sid="s3"), "")

    def test_once_per_concept_per_session(self):
        self.assertTrue(self.run_hook(os.path.join(self.root, "lib/check.py")))
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/check.py")), "")
        out = self.run_hook(os.path.join(self.root, "lib/shared.py"))  # 개념 1은 이미 알렸다 — 3만
        self.assertNotIn("개념 1", out)
        self.assertIn("개념 3", out)
        self.assertTrue(self.run_hook(os.path.join(self.root, "lib/check.py"), sid="s2"))  # 새 세션은 다시

    def test_silent_cases(self):
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/limit.py")), "")  # 일치 개념만
        self.assertEqual(self.run_hook("/elsewhere/lib/check.py"), "")  # 저장소 밖
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/check.py"), tool="Bash"), "")
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/check.py"), extra_env={"BATON_CONCEPT_CAUTION": "off"}), "")
        self.assertEqual(self.run_hook("", raw="{not json"), "")  # fail-open
        os.remove(os.path.join(self.root, "CONCEPTS.md"))
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/check.py"), sid="s9"), "")

    def test_english(self):
        out = self.run_hook(os.path.join(self.root, "lib/check.py"), extra_env={"BATON_LANG": "en"})
        self.assertEqual(out, "[baton] lib/check.py — concept 1 검사 (stale doc: the code and concept 2 decide). "
                              "The evidence is in that section of CONCEPTS.md.")


if __name__ == "__main__":
    unittest.main()
