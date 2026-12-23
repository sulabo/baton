#!/usr/bin/env python3
"""hooks/concept-caution.py — 착각을 부르는 상태의 개념 파일을 열면 한 줄, 세션에 개념마다 한 번."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "concept-caution.py")
MAP = """# 지도

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 1 | 검사 | 낡은 문서 | 낮음 | 안내서가 옛 상한을 적는다 |

## 1. 검사 — 인계서 검사

- **메타**: 상태=낡은 문서 · 확인=2026-11-20(`9cd1928`) · 파일=`lib/check.py`,`lib/shared.py` · 이웃=개념 2(정본) · 문서=없음
- **어긋남**:
  - 안내서(`docs/guide.md:12`)가 옛 상한을 적는다. 결정은 `DECISIONS.md`에 없다.
  - 해소됨 — `docs/old.md:3`은 고쳤다.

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

    def test_stale_doc_fires_on_the_doc_with_why_and_place(self):
        out = self.run_hook(os.path.join(self.root, "docs/guide.md"))
        self.assertEqual(out, "[baton] docs/guide.md — 개념 1 검사 (낡은 문서: 코드와 개념 2가 기준) — 안내서가 옛 상한을 적는다 "
                              "(2026-11-20 확인 기준) [근거: CONCEPTS.md:7]")

    def test_other_files_skip_heavy_modules(self):
        # Read마다 돈다 — 지도에 이름이 없는 파일과 저장소 밖 파일은 설정·지도 모듈을 부르지 않는다(12-24: 빈 파이썬보다 70ms 넘게 더 들었다)
        code = ("import runpy, sys\ntry:\n    runpy.run_path(sys.argv[1], run_name='__main__')\nexcept SystemExit:\n    pass\n"
                "print(','.join(m for m in ('config', 'concepts', 'notes', 'rules') if m in sys.modules))")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"))
        for name, heavy in (("lib/other.py", False), ("../out/check.py", False), ("lib/check.py", True)):
            with self.subTest(name=name):
                data = {"session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": os.path.join(self.root, name)}}
                r = subprocess.run([sys.executable, "-c", code, HOOK], input=json.dumps(data), capture_output=True, text=True, env=env)
                self.assertEqual((bool(r.stdout.strip()), r.stderr), (heavy, ""))

    def test_stale_doc_is_quiet_on_code_and_on_settled_or_unnumbered_cites(self):
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/check.py")), "")  # 낡은 문서는 코드가 맞다
        self.assertEqual(self.run_hook(os.path.join(self.root, "docs/old.md")), "")  # 해소된 줄의 인용
        self.assertEqual(self.run_hook(os.path.join(self.root, "DECISIONS.md")), "")  # 줄 번호 없는 이름

    def test_note_path_when_the_map_comes_from_notes(self):
        vault = os.path.join(self.root, "concepts", "lib")
        os.makedirs(vault)
        open(os.path.join(self.root, "concepts", "_색인.md"), "w").close()
        with open(os.path.join(vault, "조립기.md"), "w", encoding="utf-8") as f:
            f.write("---\nno: 3\n---\n# 조립기\n")
        out = self.run_hook(os.path.join(self.root, "lib/shared.py"))
        self.assertIn("[근거: concepts/lib/조립기.md]", out)

    def test_shared_file_lists_only_flagged_concepts(self):
        out = self.run_hook(os.path.join(self.root, "lib/shared.py"))
        self.assertEqual(out, "[baton] lib/shared.py — 개념 3 조립기 (미구현: 문서가 코드보다 앞섬) (2026-11-20 확인 기준) [근거: CONCEPTS.md:18]")

    def test_dot_file_keeps_its_dot(self):  # 개념 3의 파일
        self.assertIn("개념 3 조립기", self.run_hook(os.path.join(self.root, ".gitignore")))
        self.assertEqual(self.run_hook(os.path.join(self.root, "gitignore"), sid="s3"), "")

    def test_no_check_date_adds_nothing(self):  # 메타 줄에 확인 날짜가 없는 지도
        with open(os.path.join(self.root, "CONCEPTS.md"), "w", encoding="utf-8") as f:
            f.write(MAP.replace("확인=2026-11-20(`9cd1928`) · ", ""))
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/shared.py")),
                         "[baton] lib/shared.py — 개념 3 조립기 (미구현: 문서가 코드보다 앞섬) [근거: CONCEPTS.md:18]")

    def test_once_per_concept_per_session(self):
        self.assertTrue(self.run_hook(os.path.join(self.root, "lib/shared.py")))
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/shared.py")), "")
        self.assertEqual(self.run_hook(os.path.join(self.root, ".gitignore")), "")  # 같은 개념 3의 다른 파일
        self.assertIn("개념 1", self.run_hook(os.path.join(self.root, "docs/guide.md")))  # 다른 개념은 알린다
        self.assertTrue(self.run_hook(os.path.join(self.root, "lib/shared.py"), sid="s2"))  # 새 세션은 다시

    def test_silent_cases(self):
        self.assertEqual(self.run_hook(os.path.join(self.root, "lib/limit.py")), "")  # 일치 개념만
        self.assertEqual(self.run_hook("/elsewhere/lib/check.py"), "")  # 저장소 밖
        self.assertEqual(self.run_hook(os.path.join(self.root, "docs/guide.md"), tool="Bash"), "")
        self.assertEqual(self.run_hook(os.path.join(self.root, "docs/guide.md"), extra_env={"BATON_CONCEPT_CAUTION": "off"}), "")
        self.assertEqual(self.run_hook("", raw="{not json"), "")  # fail-open
        os.remove(os.path.join(self.root, "CONCEPTS.md"))
        self.assertEqual(self.run_hook(os.path.join(self.root, "docs/guide.md"), sid="s9"), "")

    def test_english(self):
        out = self.run_hook(os.path.join(self.root, "docs/guide.md"), extra_env={"BATON_LANG": "en"})
        self.assertEqual(out, "[baton] docs/guide.md — concept 1 검사 (stale doc: the code and concept 2 decide) — "
                              "안내서가 옛 상한을 적는다 (as of the 2026-11-20 check) [evidence: CONCEPTS.md:7]")


if __name__ == "__main__":
    unittest.main()
