#!/usr/bin/env python3
"""/seed: 실제 git 저장소로 초안이 필수 8절·[V]/[?] 표시를 지키고 검사기를 통과하는지,
이미 있는 HANDOFF.md를 지키는지(--force·--print), 개인 자료 단어·홈 경로가 든 졸을 빼는지, 두 언어."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import handoff_check  # noqa: E402
import seed  # noqa: E402

SCRIPT = os.path.join(HERE, "seed.py")
TODAY = date(2026, 12, 1)
HANGUL = re.compile(r"[\uac00-\ud7a3]")


class SeedFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.realpath(self.tmp.name)
        self.repo = os.path.join(self.home, "work", "demo")
        os.makedirs(self.repo)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("BATON_") and k not in ("LC_ALL", "LC_MESSAGES", "LANG", "CLAUDE_PROJECT_DIR")}
        env.update(HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, "xdg"), BATON_LANG="ko")
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.git("init", "-q")
        self.git("config", "user.name", "Tester")
        self.git("config", "user.email", "tester@example.invalid")

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, name, text="x\n"):
        p = os.path.join(self.repo, name)
        if os.path.dirname(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def cli(self, *args, lang="ko"):
        env = dict(os.environ, BATON_LANG=lang)
        return subprocess.run([sys.executable, SCRIPT, self.repo, *args], capture_output=True, text=True, env=env)

    def handoff(self):
        with open(os.path.join(self.repo, "HANDOFF.md"), encoding="utf-8") as f:
            return f.read()

    def section(self, text, name):
        """name 절의 목록 줄만. 다음 '## ' 앞까지."""
        body = text.split(name, 1)[1].split("\n## ", 1)[0]
        return [ln for ln in body.splitlines() if ln.startswith("-")]


class DraftTest(SeedFixture):
    def test_draft_passes_the_checker_with_all_eight_sections(self):
        self.write("a.py")
        self.commit("feat: add a")
        self.write("a.py", "y\n")
        text, info = seed.build(self.repo, today=TODAY)
        self.assertEqual(handoff_check.check(text, lang="ko"), [])
        self.assertEqual(handoff_check.warnings(text, lang="ko"), [])
        self.assertTrue(text.startswith("# Session Handoff (작성: 2026-12-01)"))
        for heading in ("## 목표와 완료 조건", "## 확인된 사실과 결정", "## 관련 파일·심볼", "## 이미 한 변경",
                        "## 실패한 접근법", "## 검증 증거", "## 남은 리스크와 다음 행동", "## 승격 후보"):
            self.assertIn(heading, text)
        self.assertLessEqual(len(text.splitlines()), handoff_check.MAX_LINES)
        self.assertLessEqual(len(text), handoff_check.MAX_CHARS)
        self.assertLessEqual(info["dropped"], 0)
        self.assertNotIn(self.repo, text)  # 절대 경로는 안 쓴다

    def test_every_fact_is_marked_and_guesses_carry_a_question_mark(self):
        self.write("a.py")
        self.commit("feat: add a")
        text, _ = seed.build(self.repo, today=TODAY)
        facts = self.section(text, "## 확인된 사실과 결정")
        self.assertTrue(facts)
        for line in facts:
            self.assertRegex(line, r"^- \[[V?]\] ")
        self.assertIn("[?]", text.split("## 목표와 완료 조건", 1)[1].split("\n## ", 1)[0])

    def test_git_facts_name_the_branch_commit_and_uncommitted_counts(self):
        self.write("lib/a.py")
        self.commit("feat: add a")
        head = self.git("rev-parse", "--short", "HEAD").strip()
        self.write("lib/b.py", "new\n")
        self.write("lib/a.py", "changed\n")
        text, _ = seed.build(self.repo, today=TODAY)
        self.assertIn(f"[V] 마지막 커밋 {head} feat: add a", text)
        self.assertIn("커밋하지 않은 변경 2개(바뀐 파일 1 · 새 파일 1)", text)
        self.assertIn("`lib/b.py`: 새 파일(커밋 안 함)", text)
        self.assertIn("`lib/a.py`: 커밋하지 않은 변경", text)

    def test_writes_where_the_hooks_look(self):
        # 하위 폴더에서 부르면 git 최상위에, 하위 폴더에 따로 인계서가 있으면 그것을 건드리지 않고, 홈이 git 저장소면 부른 폴더에
        self.write("pkg/a.py"); self.write("own/HANDOFF.md", "mine\n")
        self.commit("init")
        self.assertEqual(seed.root_of(os.path.join(self.repo, "pkg")), (self.repo, True))
        self.assertEqual(seed.root_of(os.path.join(self.repo, "own")), (os.path.join(self.repo, "own"), True))
        subprocess.run(["git", "init", "-q", self.home], check=True)
        self.assertEqual(seed.root_of(os.path.join(self.home, "work")), (os.path.join(self.home, "work"), False))

    def test_branch_name_guides_the_goal(self):
        self.write("a.py")
        self.commit("init")
        self.git("checkout", "-q", "-b", "feat/checkout-flow")
        text, _ = seed.build(self.repo, today=TODAY)
        self.assertIn("`feat/checkout-flow` 브랜치에서 하던 일을 마무리한다", text)
        self.assertEqual(handoff_check.check(text, lang="ko"), [])

    def test_repo_without_commits_still_makes_a_valid_draft(self):
        self.write("a.py")
        text, _ = seed.build(self.repo, today=TODAY)
        self.assertIn("아직 커밋이 없다", text)
        self.assertEqual(handoff_check.check(text, lang="ko"), [])

    def test_repo_without_commits_names_its_branch(self):
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.assertIn("브랜치 `main`", seed.build(self.repo, today=TODAY)[0])
        self.assertIn("브랜치 main)", self.cli().stdout)

    def test_detached_head_is_not_called_a_branch(self):
        self.write("a.py")
        self.commit("init")
        self.git("checkout", "-q", "--detach")
        self.assertIn("브랜치 없음(분리된 HEAD)", seed.build(self.repo, today=TODAY)[0])
        self.assertIn("브랜치 없음(분리된 HEAD))", self.cli().stdout)

    def test_korean_file_names_are_written_as_they_are(self):
        self.write("src/하위/a.py")
        self.write("src/하위/b.py")
        self.commit("init")
        self.write("src/하위/a.py", "y\n")
        text, _ = seed.build(self.repo, today=TODAY)
        self.assertEqual(self.section(text, "## 관련 파일·심볼"),
                         ["- `src/하위/a.py`: 커밋하지 않은 변경 (git status)",
                          "- `src/하위/b.py`: 최근 커밋 1개에서 바뀜 (git log --name-only)"])

    def test_one_commit_and_one_file_are_singular_in_english(self):
        self.write("a.py")
        self.commit("init")
        en = seed.build(self.repo, lang="en", today=TODAY)[0]
        self.assertIn("[V] 1 commit, 1 tracked file (", en)
        self.assertIn("`a.py`: changed in the last commit (", en)  # 커밋 1개인 저장소에서 "last 5 commits"라고 했다

    def test_new_files_are_not_sent_to_git_diff(self):
        # git diff에는 새 파일이 안 나온다 — 빈 출력을 '바뀐 것 없음'으로 읽게 된다
        self.write("a.py")
        text = seed.build(self.repo, today=TODAY)[0]
        self.assertNotIn("git diff", text)
        self.assertIn("변경 1개를 확인한다(새 파일은 직접 연다)", text)
        self.git("add", "a.py")  # 커밋 전 스테이징 — git diff는 비고 HEAD는 없다
        self.assertIn("확인한다(`git diff --cached`)", seed.build(self.repo, today=TODAY)[0])
        self.commit("init")
        self.write("a.py", "y\n")
        self.write("b.py")
        self.assertIn("확인한다(`git diff HEAD`, 새 파일은 직접 연다)", seed.build(self.repo, today=TODAY)[0])
        self.assertIn("with `git diff HEAD`, and open the new files", seed.build(self.repo, lang="en", today=TODAY)[0])

    def test_folder_without_git_skips_installed_files_and_does_not_state_the_cap_as_the_count(self):
        self.repo = os.path.join(self.home, "plain")
        os.makedirs(self.repo)
        for n in ("a.py", "b.py", "c.py", "node_modules/x/new.js"):
            self.write(n)
        self.assertNotIn("new.js", seed.build(self.repo, today=TODAY)[0])
        with mock.patch.object(seed, "MAX_WALK", 3):
            self.assertIn("파일 3개 (", seed.build(self.repo, today=TODAY)[0])
        with mock.patch.object(seed, "MAX_WALK", 2):
            self.assertIn("파일 2개 넘음 (", seed.build(self.repo, today=TODAY)[0])

    def test_folder_without_git_uses_file_names_and_times(self):
        self.repo = os.path.join(self.home, "plain")
        os.makedirs(self.repo)
        self.write("note.md", "hello\n")
        text, info = seed.build(self.repo, today=TODAY)
        self.assertFalse(info["git"])
        self.assertIn("git 저장소가 아니다", text)
        self.assertIn("`note.md`: 최근에 고침", text)
        self.assertEqual(handoff_check.check(text, lang="ko"), [])

    def test_folder_under_a_home_repo_does_not_deny_the_repo(self):
        # 리뷰 12-23: 홈 폴더가 git 저장소면 [V]로 "git 저장소가 아니다 (git rev-parse --show-toplevel)"라고 적었다 — 그 명령은 홈을 낸다
        subprocess.run(["git", "init", "-q", self.home], check=True)
        self.repo = os.path.join(self.home, "plain")
        os.makedirs(self.repo)
        self.write("note.md", "hello\n")
        text, info = seed.build(self.repo, today=TODAY)
        self.assertNotIn("git 저장소가 아니다", text)
        self.assertIn("[V] 이 폴더만의 git 저장소는 없다 — 홈 폴더의 저장소 아래라", text)
        self.assertEqual(handoff_check.check(text, lang="ko"), [])
        en = seed.build(self.repo, lang="en", today=TODAY)[0]
        self.assertIn("[V] no git repo of its own: it is under the home folder's repo", en)
        out = self.cli().stdout
        self.assertNotIn("저장소 아님", out)
        self.assertNotIn("저장소가 아님", out)

    def test_english_draft(self):
        self.write("a.py")
        self.commit("feat: add a")
        text, _ = seed.build(self.repo, lang="en", today=TODAY)
        self.assertTrue(text.startswith("# Session Handoff (written: 2026-12-01)"))
        self.assertIn("## Verified facts and decisions", text)
        self.assertIsNone(HANGUL.search(text))
        self.assertEqual(handoff_check.check(text, lang="en"), [])
        self.assertEqual(handoff_check.warnings(text, lang="en"), [])

    def test_private_word_and_home_path_lines_are_left_out(self):
        self.write("api.py")
        self.commit("feat: Tester reads /Users/tester/secret.md")
        cfg = os.path.join(self.home, "xdg", "baton", "config.json")
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "global": {"private_terms": ["Tester"]}, "repos": {}}, f)
        text, info = seed.build(self.repo, today=TODAY)
        self.assertNotIn("Tester", text)
        self.assertNotIn("/Users/", text)
        self.assertGreaterEqual(info["dropped"], 1)
        self.assertEqual(handoff_check.check(text, private_terms=["Tester"], lang="ko"), [])


class CliTest(SeedFixture):
    def test_writes_when_missing_then_keeps_the_file(self):
        self.write("a.py")
        self.commit("feat: add a")
        out = self.cli()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("HANDOFF.md 초안을 만들었다", out.stdout)
        self.assertIn("다음:", out.stdout)
        path = os.path.join(self.repo, "HANDOFF.md")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(handoff_check.check_file(path, lang="ko"), [])
        first = self.handoff()
        out = self.cli()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("이미 있어 덮어쓰지 않았다", out.stdout)
        self.assertEqual(self.handoff(), first)

    def test_force_overwrites_and_print_writes_nothing(self):
        path = self.write("HANDOFF.md", "old\n")
        out = self.cli("--force")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("덮어썼다", out.stdout)
        self.assertNotIn("old", self.handoff())
        os.remove(path)
        out = self.cli("--print")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("# Session Handoff"))
        self.assertFalse(os.path.exists(path))

    def test_left_out_lines_name_every_reason(self):
        self.write("a.py")
        self.commit("copy from /Users/alice/proj")  # 홈 경로 — 개인 자료 목록은 비어 있다
        self.assertIn("비밀값·홈 경로·개인 자료 단어가 든 줄 2개는 초안에서 뺐다", self.cli("--force").stdout)
        self.assertIn("Left out 2 lines with a secret, a home path or a private word", self.cli("--force", lang="en").stdout)

    def test_it_never_commits(self):
        self.write("a.py")
        self.commit("feat: add a")
        before = self.git("rev-list", "--count", "HEAD").strip()
        self.cli()
        self.assertEqual(self.git("rev-list", "--count", "HEAD").strip(), before)
        self.assertIn("?? HANDOFF.md", self.git("status", "--short"))

    def test_a_draft_that_fails_the_checker_is_not_written(self):
        self.write("a.py")
        self.commit("init")
        out = io.StringIO()
        with mock.patch.object(seed.handoff_check, "check", return_value=["문제 하나"]), contextlib.redirect_stdout(out):
            code = seed.main([self.repo])
        self.assertEqual(code, 1)
        self.assertIn("문제 하나", out.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.repo, "HANDOFF.md")))


if __name__ == "__main__":
    unittest.main()
