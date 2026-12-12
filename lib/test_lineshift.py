#!/usr/bin/env python3
"""lineshift.py: 노트의 `경로:줄`을 git diff로 옮긴다 — 밀린 줄만 옮기고, 도장은 사람이 다시 봤다고 한 개념만 옮긴다."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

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
        return lineshift.plan(self.root, "concepts", notes.read_dir(os.path.join(self.root, "concepts")), **kw)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = lineshift.main([os.path.join(self.root, "concepts"), *args])
        return code, out.getvalue()


class PlanTest(RepoCase):
    def test_nothing_changed_is_left_alone(self):
        report, writes, count = self.plan()
        self.assertEqual((writes, count["그대로"]), ({}, 1))

    def test_doc_line_added_above_moves_the_reference_and_never_the_stamp(self):
        self.write("docs/g.md", "g1\ng2\n새 줄\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertEqual(count["참조 옮김"], 1)
        text = writes["src/세이브.md"]
        self.assertIn("`docs/g.md:2`·`docs/g.md:6`", text)          # 2번 줄은 끼운 자리 위라 그대로
        self.assertIn("`src/a.py:4`", text)
        self.assertIn('checked_commit: "%s"' % self.base, text)      # 도장은 사람 몫
        self.assertIn("checked: 2026-09-01", text)
        self.assertIn("문서 바뀜(docs/g.md)", report[0])

    def test_doc_change_away_from_any_reference_writes_nothing(self):
        # PR #91 리뷰 1: README 끝에 절을 더했더니 14개가 '문서 확인'에서 '신선'으로 넘어갔다
        self.write("docs/g.md", "g1\ng2\ng3\ng4\ng5\n새 절\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertEqual((writes, count["그대로"]), ({}, 1))
        self.assertIn("문서 바뀜(docs/g.md)", report[0])

    def test_code_change_moves_references_but_not_the_stamp(self):
        self.write("src/a.py", "a0\na1\na2\na3\na4\na5\n"); self.commit("code")
        report, writes, count = self.plan()
        text = writes["src/세이브.md"]
        self.assertIn("`src/a.py:5`", text)
        self.assertIn('checked_commit: "%s"' % self.base, text)
        self.assertIn("코드 바뀜(src/a.py)", report[0])

    def test_reference_to_a_changed_line_is_marked_and_the_slid_one_still_moves(self):
        # 재리뷰 1: 바뀐 참조만 손으로 고쳐 커밋하면 밀린 참조가 옛 번호로 굳었다 — 밀린 것은 같이 옮긴다
        self.write("docs/g.md", "새 줄\ng1\ng2 고침\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        text = writes["src/세이브.md"]
        self.assertEqual(count["사람 몫"], 1)
        self.assertIn("`docs/g.md:2` (줄 확인 필요)·`docs/g.md:6`", text)
        self.assertIn('checked_commit: "%s"' % self.base, text)
        self.assertIn("`docs/g.md:2`", report[0])

    def test_marked_reference_fails_the_notes_check_and_is_not_moved_again(self):
        # 재리뷰 3: 손으로 고치는 것을 잊고 커밋해도 틀린 번호가 조용히 남지 않는다
        self.write("docs/g.md", "새 줄\ng1\ng2 고침\ng3\ng4\ng5\n"); self.commit("doc")
        self.cli("--write", "--checked", "1")
        problems = notes.check(notes.read_dir(os.path.join(self.root, "concepts")))
        self.assertTrue(any("줄 확인 필요" in x for x in problems), problems)
        self.commit("잊고 커밋")
        self.write("docs/g.md", "또 새 줄\n" + self.read("docs/g.md")); self.commit("doc 2")
        report, writes, count = self.plan()
        text = writes["src/세이브.md"]
        self.assertEqual(text.count("(줄 확인 필요)"), 1)            # 표시는 한 번만
        self.assertIn("`docs/g.md:2` (줄 확인 필요)·`docs/g.md:7`", text)
        self.assertEqual(count["사람 몫"], 1)

    def test_reference_to_a_deleted_file_needs_a_person(self):
        os.remove(os.path.join(self.root, "docs/g.md")); self.commit("rm")
        report, writes, count = self.plan()
        self.assertEqual(count["사람 몫"], 1)
        self.assertEqual(writes["src/세이브.md"].count("(줄 확인 필요)"), 2)
        self.assertIn("내용이 바뀐 참조 2개", report[0])

    def test_checked_concept_gets_shifted_stamped_and_dated_and_changed_references_stay(self):
        self.write("src/a.py", "a0\na1\na2\na3\na4\na5\n"); self.write("docs/g.md", "g1\ng2 고침\ng3\ng4\ng5\n")
        head = self.commit("both")
        report, writes, count = self.plan(checked={1}, today="2026-12-05")
        text = writes["src/세이브.md"]
        self.assertEqual(count["다시 봄"], 1)
        self.assertIn("`src/a.py:5`", text)
        self.assertIn("`docs/g.md:2` (줄 확인 필요)", text)          # 내용이 바뀐 참조는 옛 번호에 표시를 붙여 남기고
        self.assertIn("손으로 고칠 참조('(줄 확인 필요)' 표시): `docs/g.md:2`", report[0])   # 목록으로 알린다
        self.assertIn('checked_commit: "%s"' % head, text)
        self.assertIn("checked: 2026-12-05", text)

    def test_checked_concept_with_nothing_to_move_still_gets_the_stamp(self):
        self.write("docs/g.md", "g1\ng2\ng3\ng4\ng5\n새 절\n"); head = self.commit("doc")
        report, writes, count = self.plan(checked="all", today="2026-12-05")
        self.assertIn('checked_commit: "%s"' % head, writes["src/세이브.md"])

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
        for kept in ("12:30,", "`src:3`,", "`nope.py:2`,", "3:2,", "`docs/g.md:99` (줄 확인 필요)"):
            self.assertIn(kept, text)
        self.assertIn("`docs/g.md:6`", text)
        self.assertIn("`docs/g.md:99`", report[0])                    # 기준 커밋에서 이미 없는 줄 — 손으로

    def test_ranges_and_lists_are_left_to_a_person(self):
        # 리뷰 4: `g.md:3-5`의 첫 수만 밀면 끝이 안 맞고, 범위 안이 바뀐 것도 못 본다
        for body in ("- `docs/g.md:3-5`", "- `docs/g.md:3,5`", "- `docs/g.md:3~5`", "- `docs/g.md:3..5`", "- docs/g.md:3-5"):
            self.write("concepts/src/세이브.md", note(self.base, body)); self.commit("note")
            self.write("docs/g.md", "새\n" + self.read("docs/g.md")); self.commit("doc")
            report, writes, count = self.plan()
            self.assertEqual(count["사람 몫"], 1, body)
            self.assertIn("docs/g.md:3 (줄 확인 필요)", writes["src/세이브.md"], body)   # 첫 수도 밀지 않는다

    def test_prose_after_a_bare_reference_is_not_a_range(self):
        # 세 번째 리뷰 1: 백틱 없는 참조 뒤의 쉼표+글·띄운 줄표·다음 줄 목록을 범위로 읽어 표시를 붙였다
        body = "- docs/g.md:2, 2026-12-05에 봄\n- docs/g.md:3 - 3단계\n- 끝은 docs/g.md:4\n- 1번 항목"
        self.write("concepts/src/세이브.md", note(self.base, body)); self.commit("note")
        self.write("docs/g.md", "새\n" + self.read("docs/g.md")); self.commit("doc")
        report, writes, count = self.plan()
        self.assertEqual(count["참조 옮김"], 1)
        text = writes["src/세이브.md"]
        self.assertNotIn("줄 확인 필요", text)
        for moved in ("docs/g.md:3, 2026", "docs/g.md:4 - 3단계", "docs/g.md:5\n"):
            self.assertIn(moved, text)

    def test_the_mark_written_as_prose_does_not_fail_the_check(self):
        self.write("concepts/src/세이브.md", note(self.base, "- 도구는 바뀐 참조 뒤에 (줄 확인 필요)를 붙인다.")); self.commit("note")
        self.assertEqual(notes.check(notes.read_dir(os.path.join(self.root, "concepts"))), [])

    def test_file_git_calls_binary_is_still_read_as_text(self):
        # 리뷰 5: `*.md -diff`면 조각이 안 나와 밀린 참조가 '그대로'로 보였다
        self.write(".gitattributes", "*.md -diff\n"); self.commit("attr")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertIn("`docs/g.md:3`·`docs/g.md:6`", writes["src/세이브.md"])

    def test_uncommitted_change_in_a_referenced_file_skips_the_note(self):
        # 리뷰 3: 커밋 안 된 문서 수정이 있으면 HEAD 기준 번호가 그대로 굳는다
        self.write("docs/g.md", "아직 커밋 안 한 줄\ng1\ng2\ng3\ng4\ng5\n")
        report, writes, count = self.plan(checked="all")
        self.assertEqual((writes, count["건너뜀"]), ({}, 1))
        self.assertIn("docs/g.md", report[0])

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

    def test_note_folder_with_glob_characters_reads_only_that_note(self):
        # 리뷰 7(재현 안 됨): 폴더 이름 `[id]`가 git pathspec 글롭으로 읽힐 수 있어 `:(literal)`로 넘긴다.
        # 이 테스트는 그 가드를 빼도 통과한다(git이 글자 그대로도 맞춘다) — 그런 폴더에서 도는지만 본다
        self.write("app/[id]/p.py", "p\n"); self.commit("code")
        self.write("concepts/app/[id]/페이지.md", note(self.base, "- `docs/g.md:5`", files='["app/[id]/p.py"]', no=2)); self.commit("note 2")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        report, writes, count = self.plan()
        self.assertIn("`docs/g.md:6`", writes["app/[id]/페이지.md"])


class CliTest(RepoCase):
    def test_without_write_nothing_is_written(self):
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        before = self.read()
        code, out = self.cli()
        self.assertEqual((code, self.read()), (0, before))
        self.assertIn("쓰지 않았다", out)
        self.assertIn("요약: 참조 옮김 1", out)

    def test_write_changes_only_the_reference_lines(self):
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        before = self.read()
        self.cli("--write")
        self.assertEqual(self.read(), before.replace("`docs/g.md:2`·`docs/g.md:5`", "`docs/g.md:3`·`docs/g.md:6`"))
        self.assertEqual(notes.check(notes.read_dir(os.path.join(self.root, "concepts"))), [])

    def test_index_references_are_reported_not_moved(self):
        self.write("concepts/_색인.md", "# 지도\n\n- 표는 `docs/g.md:1`에 있다.\n"); self.commit("index")
        code, out = self.cli()
        self.assertIn("_색인.md: 줄 참조 1개는 기준 커밋이 없어 옮기지 않는다", out)

    def test_outside_a_git_repo_says_it_could_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit) as e:
                lineshift.main([d])
        self.assertIn("못 셌다", str(e.exception))

    def test_check_fails_while_a_reference_is_left_to_move_and_writes_nothing(self):
        # CI 게이트(.github/workflows/ci.yml) — PR #119에서 140개를 손으로 옮겼다. 남은 것을 실패로 막는다
        code, out = self.cli("--check")
        self.assertEqual(code, 0)
        self.assertIn("옮길 참조가 없다", out)
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        before = self.read()
        code, out = self.cli("--check")
        self.assertEqual(code, 1)
        self.assertIn("lineshift.py %s --write" % os.path.join(self.root, "concepts"), out)
        self.assertEqual(self.read(), before)

    def test_check_fails_when_it_could_not_count(self):
        # 얕은 checkout이면 도장이 이력 밖이라 모두 건너뜀 — 통과로 두면 게이트가 빈 껍데기가 된다
        self.write("concepts/src/세이브.md", note("abcdef0", self.BODY)); self.commit("lost stamp")
        code, out = self.cli("--check")
        self.assertEqual(code, 1)
        self.assertIn("건너뜀 1", out)

    def test_check_does_not_combine_with_write(self):
        with self.assertRaises(SystemExit):
            lineshift.main([os.path.join(self.root, "concepts"), "--check", "--write"])

    def test_write_rebuilds_the_map_next_to_the_vault(self):
        self.write("concepts/_색인.md", "# 지도\n\n%s\n\n%s\n" % (notes.MARK_TABLE, notes.MARK_SECTIONS))
        self.write("CONCEPTS.md", notes.to_concepts_md(notes.read_dir(os.path.join(self.root, "concepts")))); self.commit("map")
        self.write("docs/g.md", "새 줄\ng1\ng2\ng3\ng4\ng5\n"); self.commit("doc")
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": os.path.join(self.root, ".cache")}):
            code, out = self.cli("--write")
        self.assertIn("CONCEPTS.md도 노트에서 다시 만들었다", out)
        self.assertIn("`docs/g.md:3`", self.read("CONCEPTS.md"))
        self.assertEqual(self.read("CONCEPTS.md"), notes.to_concepts_md(notes.read_dir(os.path.join(self.root, "concepts"))))

    def test_bad_checked_value_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            lineshift.main([os.path.join(self.root, "concepts"), "--checked", "세이브"])
        self.assertIn("--checked", str(e.exception))


if __name__ == "__main__":
    unittest.main()
