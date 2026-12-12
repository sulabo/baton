#!/usr/bin/env python3
"""hooks/concept-build.py — AI가 개념 노트를 고치면 CONCEPTS.md를 노트에서 다시 만들고 노트 검사 문제를 알린다."""
import json, os, subprocess, sys, tempfile, unicodedata, unittest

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


class HookCase(unittest.TestCase):
    SUB = ""   # 임시 폴더 아래 저장소 자리(한글 폴더 시험용)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(os.path.realpath(self.tmp.name), self.SUB) if self.SUB else os.path.realpath(self.tmp.name)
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

    def run_hook(self, rel, tool="Edit", extra_env=None, path=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.tmp.name, ".cache"),
                   XDG_CONFIG_HOME=os.path.join(self.tmp.name, ".config"), BATON_LANG="ko")
        env.update(extra_env or {})
        stdin = json.dumps({"session_id": "s1", "tool_name": tool, "hook_event_name": "PostToolUse",
                            "tool_input": {"file_path": path or os.path.join(self.root, rel)}})
        r = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""



class ConceptBuildHookTest(HookCase):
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
        self.assertTrue(out.startswith("[baton] CONCEPTS.md에 노트에 없는 커밋 안 된 수정이 있어(지우지 않게) 다시 만들지 않았다."), out)
        self.assertIn("notes.py rebuild concepts", out)
        self.assertIn("손으로 고친 머리말", self.get("CONCEPTS.md"))
        self.put("CONCEPTS.md", self.get("CONCEPTS.md").replace("> 손으로 고친 머리말", "> 머리말").replace("a\n", "a2\n"))
        self.assertEqual(self.run_hook("CONCEPTS.md"), "")   # 노트와 같은 판이면 잃을 것이 없다

    def test_command_in_the_notice_rebuilds_and_later_edits_rebuild_again(self):
        # 알림의 명령을 그대로 돌리면 지도가 노트와 같아지고, 그 뒤 노트 수정은 커밋 전에도 훅이 다시 만든다
        self.put("CONCEPTS.md", MAP.replace("> 머리말", "> 손으로 고친 머리말"))
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        out = self.run_hook(NOTE)
        cmd = out.split("다시 만들려면: ", 1)[1].split("\n")[0]
        subprocess.run(cmd, shell=True, cwd=self.root, check=True, capture_output=True,
                       env=dict(os.environ, XDG_CACHE_HOME=os.path.join(self.tmp.name, ".cache")))
        self.assertEqual(self.get("CONCEPTS.md"), notes.to_concepts_md(notes.read_dir(os.path.join(self.root, "concepts"))))
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertIn("다시 만들었다", self.run_hook(NOTE))
        self.assertIn("정해진 것**: a3", self.get("CONCEPTS.md"))

    def test_committed_hand_edit_is_overwritten_and_reported(self):
        # 커밋판은 덮어쓴다(git에 남는다) — 다만 노트로는 안 나오는 줄이 있었다고 알린다
        self.put("CONCEPTS.md", MAP + "\n## 손으로 쓴 부록\n")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "hand")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        out = self.run_hook(NOTE)
        self.assertIn("다시 만들었다", out)
        self.assertIn("[baton] 커밋된 CONCEPTS.md에 노트로는 안 나오는 줄 1개가 있었고 다시 만들며 빠졌다(첫 줄: ## 손으로 쓴 부록)", out)
        self.assertIn("git -C . show HEAD:./CONCEPTS.md", out)
        self.assertNotIn("부록", self.get("CONCEPTS.md"))

    def test_untracked_map_and_symlinked_map_say_why_they_were_kept(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        outside = os.path.join(self.tmp.name, "shared-CONCEPTS.md")
        with open(outside, "w", encoding="utf-8", newline="") as f:
            f.write(MAP)
        os.remove(os.path.join(self.root, "CONCEPTS.md"))
        os.symlink(outside, os.path.join(self.root, "CONCEPTS.md"))
        out = self.run_hook(NOTE)
        self.assertTrue(out.startswith("[baton] CONCEPTS.md가 링크라(가리키는 파일이 저장소 밖일 수 있어) 다시 만들지 않았다."), out)
        with open(outside, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), MAP)   # 저장소 밖 파일을 고쳐 쓰지 않는다
        os.remove(os.path.join(self.root, "CONCEPTS.md"))
        self.put("CONCEPTS.md", MAP)
        self.git("rm", "-q", "--cached", "CONCEPTS.md")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "untrack")
        out = self.run_hook(NOTE)
        self.assertTrue(out.startswith("[baton] CONCEPTS.md가 git에 커밋돼 있지 않아(되돌릴 판이 없어) 다시 만들지 않았다."), out)
        self.assertEqual(self.get("CONCEPTS.md"), MAP)

    def test_note_that_cannot_be_built_is_reported_and_the_map_is_left(self):
        # 반쯤 고친 노트(머리 항목이 깨졌다) — 지도는 그대로 두고 못 만든 까닭을 알린다
        self.edit_note("no: 1", "no: x")
        out = self.run_hook(NOTE)
        self.assertIn("[baton] 노트에서 CONCEPTS.md를 만들지 못했다: ", out)
        self.assertIn("[baton] 노트 검사(notes.py check): ", out)
        self.assertEqual(self.get("CONCEPTS.md"), MAP)

    def test_note_in_another_worktree_rebuilds_that_worktrees_map(self):
        # 대화는 다른 폴더(~/baton)에서 열고 워크트리의 노트를 고친다 — 볼트는 고친 파일 경로로 찾는다
        elsewhere = os.path.join(self.tmp.name, "main-checkout")
        os.makedirs(elsewhere)
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        out = self.run_hook(NOTE, extra_env={"CLAUDE_PROJECT_DIR": elsewhere})
        self.assertEqual(out, "[baton] %s/concepts/ 노트에서 %s/CONCEPTS.md를 다시 만들었다 — 노트와 같이 커밋한다." % (self.root, self.root))
        self.assertIn("정해진 것**: a2", self.get("CONCEPTS.md"))

    def test_index_name_matches_notes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("concept_build", HOOK)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        self.assertEqual(mod.INDEX, notes.INDEX)

    def test_note_problems_are_reported(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: [[없는 노트]]")
        out = self.run_hook(NOTE)
        self.assertIn("다시 만들었다", out)
        self.assertIn("[baton] 노트 검사(notes.py check): %s: [[없는 노트]] 노트가 없다" % NOTE[len("concepts/"):], out)

    def test_english(self):
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(self.run_hook(NOTE, extra_env={"BATON_LANG": "en"}),
                         "[baton] Rebuilt CONCEPTS.md from the notes in concepts/ — commit it together with the notes.")


class KoreanFolderTest(HookCase):
    """저장소가 한글 폴더 아래 — 훅이 받은 경로는 NFD, CLAUDE_PROJECT_DIR는 NFC여도 같은 폴더로 본다(macOS)."""
    SUB = "프로젝트"

    def test_nfd_path_is_the_same_folder(self):
        nfd = unicodedata.normalize("NFD", os.path.join(self.root, NOTE))
        if nfd == os.path.join(self.root, NOTE) or not os.path.exists(nfd):
            self.skipTest("이 파일 시스템은 NFD 경로로 같은 파일을 열지 않는다")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(self.run_hook(NOTE, path=nfd), "[baton] concepts/ 노트에서 CONCEPTS.md를 다시 만들었다 — 노트와 같이 커밋한다.")


if __name__ == "__main__":
    unittest.main()
