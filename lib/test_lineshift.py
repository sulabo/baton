#!/usr/bin/env python3
"""lineshift.py: 노트의 `경로:줄`을 git diff로 옮긴다 — 밀린 줄만 옮기고, 내용이 바뀐 줄·코드가 바뀐 개념은 사람에게 남긴다."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lineshift
import notes


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True, text=True).stdout.strip()


def note(commit, body, files='["src/a.py"]', docs='["docs/g.md"]', no=1):
    return ('---\nno: %d\nsummary: "한 줄"\naliases: []\nstatus: "일치"\nseverity: "—"\nchecked: 2026-09-01\n'
            'checked_commit: "%s"\nfiles: %s\ndocs: %s\n---\n# 세이브\n\n%s\n' % (no, commit, files, docs, body))


class MoveTest(unittest.TestCase):
    def test_lines_added_above_push_down_and_below_do_not(self):
        self.assertEqual(lineshift.move([(3, 0, 2)], 4), 6)   # 3번 줄 뒤에 두 줄
        self.assertEqual(lineshift.move([(3, 0, 2)], 3), 3)   # 끼운 자리 바로 윗줄은 그대로
        self.assertEqual(lineshift.move([(9, 0, 2)], 4), 4)

    def test_lines_removed_above_pull_up(self):
        self.assertEqual(lineshift.move([(2, 3, 0)], 7), 4)

    def test_a_changed_or_removed_line_has_no_new_number(self):
        self.assertIsNone(lineshift.move([(5, 1, 1)], 5))     # 고친 줄
        self.assertIsNone(lineshift.move([(4, 3, 0)], 6))     # 지운 줄
        self.assertEqual(lineshift.move([(5, 1, 3)], 6), 8)   # 고친 줄 바로 아래는 늘어난 만큼

    def test_several_hunks_add_up(self):
        self.assertEqual(lineshift.move([(1, 0, 1), (4, 2, 0), (20, 0, 5)], 10), 9)


class RepoCase(unittest.TestCase):
    """코드 src/a.py(5줄)·문서 docs/g.md(5줄)와 노트 하나가 든 임시 저장소. self.base = 노트의 도장 커밋."""
    BODY = "- 코드 `src/a.py:4`, 문서 `docs/g.md:2`·`docs/g.md:5`."

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = os.path.realpath(self.tmp.name)
        git(self.root, "init", "-q"); git(self.root, "config", "user.email", "t@t"); git(self.root, "config", "user.name", "t")
        self.write("src/a.py", "a1\na2\na3\na4\na5\n"); self.write("docs/g.md", "g1\ng2\ng3\ng4\ng5\n")
        self.base = self.commit("base")
        self.write("concepts/src/세이브.md", note(self.base, self.BODY)); self.commit("note")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.root, rel); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f: f.write(text)

    def read(self, rel="concepts/src/세이브.md"):
        with open(os.path.join(self.root, rel), encoding="utf-8", newline="") as f: return f.read()

    def commit(self, msg):
        git(self.root, "add", "-A"); git(self.root, "commit", "-qm", msg)
        return git(self.root, "rev-parse", "--short=7", "HEAD")

    def plan(self, **kw):
        return lineshift.plan(self.root, "concepts", notes.read_dir(os.path.join(self.root, "concepts")), "HEAD", **kw)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = lineshift.main([os.path.join(self.root, "concepts"), *args])
        return code, out.getvalue()


class PlanTest(RepoCase):
    def test_nothing_changed_is_left_alone(self):
        report, writes, count = self.plan()
        self.assertEqual((writes, count["그대로"]), ({}, 1))

    def test_doc_line_added_above_moves_the_reference_and_the_stamp_commit_only(self):
        self.write("docs/g.md", "g1\ng2\n새 줄\ng3\ng4\ng5\n"); head = self.commit("doc")
        report, writes, count = self.plan()
        self.assertEqual(count["줄만 밀림"], 1)
        text = writes["src/세이브.md"]
        self.assertIn("`docs/g.md:2`·`docs/g.md:6`", text)          # 2번 줄은 끼운 자리 위라 그대로
        self.assertIn("`src/a.py:4`", text)
        self.assertIn('checked_commit: "%s"' % head, text)
        self.assertIn("checked: 2026-09-01", text)                   # 날짜는 사람이 본 날 — 기계가 옮기지 않는다

    def test_code_change_is_never_stamped_by_the_machine(self):
        # #89의 교훈: 가리킨 줄이 그대로여도 코드에 새 동작이 들어왔을 수 있다
        self.write("src/a.py", "a1\na2\na3\na4\na5\na6 새 동작\n"); self.commit("code")
        report, writes, count = self.plan()
        self.assertEqual((writes, count["재확인"]), ({}, 1))
        self.assertIn("코드 바뀜(src/a.py)", report[0])

    def test_reference_to_a_changed_doc_line_needs_a_person(self):
        self.write("docs/g.md", "g1\ng2 고침\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertEqual((writes, count["재확인"]), ({}, 1))
        self.assertIn("내용이 바뀐 참조 1개: `docs/g.md:2`", report[0])

    def test_reference_to_a_deleted_file_needs_a_person(self):
        os.remove(os.path.join(self.root, "docs/g.md")); self.commit("rm")
        report, writes, count = self.plan()
        self.assertEqual(count["재확인"], 1)
        self.assertIn("내용이 바뀐 참조 2개", report[0])

    def test_checked_concept_gets_shifted_stamped_and_dated_and_changed_references_stay(self):
        self.write("src/a.py", "a0\na1\na2\na3\na4\na5\n"); self.write("docs/g.md", "g1\ng2 고침\ng3\ng4\ng5\n")
        head = self.commit("both")
        report, writes, count = self.plan(checked={1}, today="2026-12-05")
        text = writes["src/세이브.md"]
        self.assertEqual(count["다시 봄"], 1)
        self.assertIn("`src/a.py:5`", text)
        self.assertIn("`docs/g.md:2`", text)                         # 내용이 바뀐 참조는 옛 번호 그대로 남기고
        self.assertIn("손으로 고칠 참조(옛 줄 번호 그대로 남김): `docs/g.md:2`", report[0])   # 목록으로 알린다
        self.assertIn('checked_commit: "%s"' % head, text)
        self.assertIn("checked: 2026-12-05", text)

    def test_line_numbers_are_read_against_the_notes_last_commit_not_the_stamp(self):
        # #89 직전: 노트가 도장 뒤 커밋에서 참조만 고쳐졌다. 도장 기준으로 밀면 두 번 민다
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc 1")
        self.write("concepts/src/세이브.md", note(self.base, "- 문서 `docs/g.md:3`.")); self.commit("참조만 고침, 도장 그대로")
        self.write("docs/g.md", "새 줄\n또 새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc 2")
        report, writes, count = self.plan()
        self.assertIn("`docs/g.md:4`", writes["src/세이브.md"])

    def test_things_that_are_not_references_are_left_alone(self):
        self.write("12", "x\n" * 40)                                  # 이름이 숫자인 파일이 있어도 폴더·없는 경로는 안 건드린다
        body = "- 시각 12:30, 폴더 `src:3`, 없는 `nope.py:2`, 비율 3:2, 끝을 넘는 `docs/g.md:99`, 진짜 `docs/g.md:5`."
        self.write("concepts/src/세이브.md", note(self.base, body)); self.commit("note 2")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan(checked="all")
        text = writes["src/세이브.md"]
        for kept in ("12:30,", "`src:3`", "`nope.py:2`", "3:2,", "`docs/g.md:99`"):
            self.assertIn(kept, text)
        self.assertIn("`docs/g.md:6`", text)
        self.assertIn("`docs/g.md:99`", report[0])                    # 기준 커밋에서 이미 없는 줄 — 손으로

    def test_uncommitted_note_is_skipped_so_it_is_not_moved_twice(self):
        # 참조는 한 번 더 밀려도 파일 안에 남는 줄로 고른다(끝을 넘으면 '내용이 바뀐 참조'가 되어 우연히 안 써진다)
        self.write("concepts/src/세이브.md", note(self.base, "- 문서 `docs/g.md:2`·`docs/g.md:4`.")); self.commit("note 2")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        code, out = self.cli("--write")
        self.assertIn("`docs/g.md:3`·`docs/g.md:5`", self.read())
        code, out = self.cli("--write")                               # 커밋 전에 한 번 더
        self.assertIn("세이브: 건너뜀", out)
        self.assertIn("`docs/g.md:3`·`docs/g.md:5`", self.read())
        self.commit("shift")
        report, writes, count = self.plan()                           # 커밋 뒤에는 할 일이 없다
        self.assertEqual((writes, count["그대로"]), ({}, 1))

    def test_stamp_outside_history_is_skipped(self):
        self.write("concepts/src/세이브.md", note("0000000", self.BODY)); self.commit("bad stamp")
        report, writes, count = self.plan()
        self.assertEqual((writes, count["건너뜀"]), ({}, 1))

    def test_rule_concept_without_files_follows_its_docs(self):
        self.write("concepts/세이브.md", note(self.base, "- `docs/g.md:5`", files="[]"))
        os.remove(os.path.join(self.root, "concepts/src/세이브.md")); self.commit("rule note")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertIn("`docs/g.md:6`", writes["세이브.md"])


class CliTest(RepoCase):
    def test_without_write_nothing_is_written(self):
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        before = self.read()
        code, out = self.cli()
        self.assertEqual((code, self.read()), (0, before))
        self.assertIn("쓰지 않았다", out)
        self.assertIn("요약: 줄만 밀림 1", out)

    def test_written_notes_still_pass_the_notes_check_and_build(self):
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        self.cli("--write")
        all_notes = notes.read_dir(os.path.join(self.root, "concepts"))
        self.assertEqual(notes.check(all_notes), [])

    def test_index_references_are_reported_not_moved(self):
        self.write("concepts/_색인.md", "# 지도\n\n- 표는 `docs/g.md:1`에 있다.\n"); self.commit("index")
        code, out = self.cli()
        self.assertIn("_색인.md: 줄 참조 1개는 도장이 없어 옮기지 않는다", out)

    def test_outside_a_git_repo_says_it_could_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit) as e:
                lineshift.main([d])
        self.assertIn("못 셌다", str(e.exception))

    def test_bad_checked_value_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            lineshift.main([os.path.join(self.root, "concepts"), "--checked", "세이브"])
        self.assertIn("--checked", str(e.exception))


if __name__ == "__main__":
    unittest.main()
