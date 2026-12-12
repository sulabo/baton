#!/usr/bin/env python3
"""hooks/concept-build.py — AI가 개념 노트를 고치면 CONCEPTS.md를 노트에서 다시 만들고 노트 검사 문제를 알린다."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "concept-build.py")
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import notes

MAP = """# 지도

> 머리말

## 요약

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 1 | 세이브 | 일치 | — | 세이브 한 줄 |

## 1. 세이브 — 저장과 불러오기

- **메타**: 상태=일치 · 확인=2026-09-01(`0000000`) · 파일=`src/save/save.py` · 이웃=없음 · 문서=`README.md`

- **정해진 것**: a
"""
NOTE = "concepts/src/save/세이브 — 저장과 불러오기.md"


class ConceptBuildHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.put("CONCEPTS.md", MAP)
        for rel, text in notes.to_notes(MAP).items():
            self.put("concepts/" + rel, text)
        self.assertTrue(os.path.isfile(os.path.join(self.root, NOTE)))
        self.git("init", "-q"); self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *a):
        subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True)

    def put(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def get(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8", newline="") as f:
            return f.read()

    def edit_note(self, old, new):
        text = self.get(NOTE)
        self.assertIn(old, text)
        self.put(NOTE, text.replace(old, new))

    def run_hook(self, rel, tool="Edit", extra_env=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"),
                   XDG_CONFIG_HOME=os.path.join(self.root, ".config"), BATON_LANG="ko")
        env.update(extra_env or {})
        stdin = json.dumps({"session_id": "s1", "tool_name": tool, "hook_event_name": "PostToolUse",
                            "tool_input": {"file_path": os.path.join(self.root, rel)}})
        r = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def test_note_edit_rebuilds_the_map_and_says_so(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        out = self.run_hook(NOTE)
        self.assertEqual(out, "[baton] concepts/ 노트에서 CONCEPTS.md를 다시 만들었다 — 노트와 같이 커밋한다.")
        self.assertIn("정해진 것**: a2", self.get("CONCEPTS.md"))
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")   # 훅이 쓴 판이라 다음 수정도 다시 만든다
        self.assertIn("다시 만들었다", self.run_hook(NOTE, tool="Write"))
        self.assertIn("정해진 것**: a3", self.get("CONCEPTS.md"))
        self.assertEqual(self.run_hook(NOTE), "")   # 바뀐 것이 없으면 조용하다

    def test_other_files_tools_and_the_off_switch_are_quiet(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.put("concepts/.obsidian/x.md", "")
        for rel, tool, env in (("README.md", "Edit", None), ("src/save/save.py", "Edit", None), (NOTE, "Read", None),
                               ("concepts/.obsidian/x.md", "Write", None), (NOTE, "Edit", {"BATON_CONCEPT_BUILD": "off"})):
            self.assertEqual(self.run_hook(rel, tool, env), "", (rel, tool, env))
        self.assertEqual(self.get("CONCEPTS.md"), MAP)

    def test_repo_without_a_vault_is_quiet(self):
        os.remove(os.path.join(self.root, "concepts", notes.INDEX))
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(self.run_hook(NOTE), "")
        self.assertEqual(self.get("CONCEPTS.md"), MAP)

    def test_hand_edited_map_is_kept_and_a_direct_edit_is_flagged(self):
        self.put("CONCEPTS.md", MAP.replace("> 머리말", "> 손으로 고친 머리말"))
        out = self.run_hook("CONCEPTS.md")
        self.assertEqual(out, "[baton] CONCEPTS.md는 concepts/ 노트에서 만드는 파일이라 이 수정은 다음에 다시 만들 때 사라진다"
                              " — 같은 수정을 노트에 한다.")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        out = self.run_hook(NOTE)
        self.assertTrue(out.startswith("[baton] CONCEPTS.md에 노트에 없는 수정이 있어 다시 만들지 않았다"), out)
        self.assertIn("notes.py\" build concepts > CONCEPTS.md.new && mv CONCEPTS.md.new CONCEPTS.md", out)
        self.assertIn("손으로 고친 머리말", self.get("CONCEPTS.md"))
        self.put("CONCEPTS.md", self.get("CONCEPTS.md").replace("> 손으로 고친 머리말", "> 머리말").replace("a\n", "a2\n"))
        self.assertEqual(self.run_hook("CONCEPTS.md"), "")   # 노트와 같은 판이면 잃을 것이 없다

    def test_note_problems_are_reported(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: [[없는 노트]]")
        out = self.run_hook(NOTE)
        self.assertIn("다시 만들었다", out)
        self.assertIn("[baton] 노트 검사(notes.py check): %s: [[없는 노트]] 노트가 없다" % NOTE[len("concepts/"):], out)

    def test_english(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(self.run_hook(NOTE, extra_env={"BATON_LANG": "en"}),
                         "[baton] Rebuilt CONCEPTS.md from the notes in concepts/ — commit it together with the notes.")


if __name__ == "__main__":
    unittest.main()
