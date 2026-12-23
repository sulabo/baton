#!/usr/bin/env python3
"""개념 지도 ↔ 옵시디언 노트: 왕복 동일·폴더 규칙·검사·낱말 단위 별칭 찾기·경로 찾기."""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notes

# 실제 설정 파일(~/.config/baton/config.json의 private_terms·BATON_LANG)을 읽지 않게 — CliTest의 check가 설정을 읽는다
_CFG = tempfile.TemporaryDirectory()
_PIN = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": _CFG.name})


def setUpModule():
    _PIN.start()


def tearDownModule():
    _PIN.stop()
    _CFG.cleanup()

MAP = """# 지도

> 머리말

## 요약

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 2 | 레벨 | 미구현 | 낮음 | 레벨 한 줄 |
| 1 | 세이브 | 일치 | — | 세이브: 한 줄 # 주석 아님 |

## 1. 세이브 — 저장과 불러오기

- **메타**: 상태=일치 · 확인=2026-09-01(`0000000`) · 파일=`src/save/save.py`,`src/save/load.py` · 이웃=개념 2(전제) · 문서=`README.md` · 별칭=세이브, 저장

- **정해진 것**: a
- **실제 동작**:
  - `src/save/save.py:3`
- **설명된 곳**: c
- **어긋남**: 없음.

## 2. 레벨

- **메타**: 상태=미구현 · 확인=2026-09-01(`0000000`) · 파일=`src/level/map.py` · 이웃=개념 1(정본)

- **정해진 것**: b

## 유지 규칙

- x
"""
S1, S2 = "src/save/세이브 — 저장과 불러오기.md", "src/level/레벨.md"


def edit(ns, path, old, new):
    assert old in ns[path], (path, old)
    ns = dict(ns)
    ns[path] = ns[path].replace(old, new)
    return ns


class RoundTripTest(unittest.TestCase):
    def test_repo_map_is_byte_identical(self):
        path = os.path.join(HERE, "..", "CONCEPTS.md")
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        ns = notes.to_notes(text)
        # 개념마다 노트 하나 + 색인 노트 하나. 개념 수는 지도가 자라면 바뀌니 파서로 센다.
        n_concepts = len(list(notes.concepts.walk(text.splitlines())))
        self.assertGreater(n_concepts, 0)
        self.assertEqual(len(ns), n_concepts + 1)
        self.assertEqual(notes.to_concepts_md(ns), text)
        self.assertEqual(notes.check(ns), [])

    def test_committed_map_is_built_from_notes(self):
        """노트(concepts/)가 정본이고 CONCEPTS.md는 생성본이다(2026-12-04) — 노트만 고치고 build를 안 돌리면 여기서 걸린다."""
        vault = os.path.join(HERE, "..", "concepts")
        if not os.path.isdir(vault):
            self.skipTest("concepts/ 없음")
        with open(os.path.join(HERE, "..", "CONCEPTS.md"), encoding="utf-8", newline="") as fh:
            text = fh.read()
        ns = notes.read_dir(vault)
        self.assertEqual(notes.to_concepts_md(ns), text,
                         "CONCEPTS.md가 노트와 다르다 — python3 lib/notes.py rebuild concepts")
        self.assertEqual(notes.check(ns), [])

    def test_sample_round_trip_and_note_shape(self):
        ns = notes.to_notes(MAP)
        self.assertEqual(sorted(ns), sorted([S1, S2, notes.INDEX]))
        self.assertEqual(notes.to_concepts_md(ns), MAP)
        n = notes.parse_note(S1, ns[S1])
        self.assertEqual(n["fm"]["aliases"], ["세이브", "저장"])
        self.assertEqual(n["fm"]["table_name"], "세이브")
        self.assertEqual(n["fm"]["summary"], "세이브: 한 줄 # 주석 아님")
        self.assertEqual(n["neighbors"], [("전제", ["레벨"])])
        self.assertNotIn("table_name", notes.parse_note(S2, ns[S2])["fm"])

    def test_table_order_mismatch_then_severity_then_number(self):
        ns = edit(notes.to_notes(MAP), S1, 'status: "일치"', 'status: "중복 정본"')
        ns = edit(ns, S1, 'severity: "—"', 'severity: "중간"')
        rows = [l for l in notes.to_concepts_md(ns).split("\n") if l.startswith("| 1 ") or l.startswith("| 2 ")]
        self.assertEqual([r[:4] for r in rows], ["| 1 ", "| 2 "])

    def test_one_sided_link_appears_on_both_sides(self):
        ns = edit(notes.to_notes(MAP), S2, "- 정본: [[세이브 — 저장과 불러오기]]", "")
        out = notes.to_concepts_md(ns)
        self.assertIn("· 이웃=개념 1(전제)\n", out)        # 레벨 쪽: 반대쪽에서 계산
        self.assertIn("· 이웃=개념 2(전제) · ", out)       # 세이브 쪽: 적힌 그대로
        self.assertEqual(notes.check(ns), [])

    def test_grouped_neighbors_are_one_bullet(self):
        text = MAP.replace("이웃=개념 2(전제)", "이웃=개념 1·2(전제)")
        ns = notes.to_notes(text)
        self.assertIn("- 전제: [[세이브 — 저장과 불러오기]], [[레벨]]", ns[S1])
        self.assertEqual(notes.to_concepts_md(ns), text)

    def test_obsidian_block_list_is_read(self):
        ns = edit(notes.to_notes(MAP), S1, 'aliases: ["세이브", "저장"]', "aliases:\n  - 세이브\n  - 저장")
        self.assertEqual(notes.to_concepts_md(ns), MAP)

    def test_unknown_meta_key_is_not_dropped(self):
        with self.assertRaises(ValueError):
            notes.to_notes(MAP.replace(" · 별칭=", " · 옛것=x · 별칭="))

    def test_sanitized_file_name(self):
        self.assertEqual(notes.stem('A/B: 테스트? "x" [y]#^|*<>\\', 3), "A-B- 테스트- -x- -y--------")
        self.assertEqual(notes.stem(" .. ", 3), "개념 3")


class FolderTest(unittest.TestCase):
    def test_rule(self):
        f = notes.folder
        self.assertEqual(f(["hooks/split-notice.py"]), "hooks")
        self.assertEqual(f(["hooks/split-notice.py", "hooks/hooks.json"]), "hooks")
        self.assertEqual(f(["lib/a/x.py", "lib/a/y.py"]), "lib/a")
        self.assertEqual(f(["lib/a/x.py", "lib/b/y.py"]), "lib/a")      # 첫 파일(주 파일)의 폴더
        self.assertEqual(f(["hooks/x.py", "lib/y.py"]), "hooks")         # 여러 폴더여도 첫 파일을 따른다
        self.assertEqual(f(["lib/y.py", "hooks/x.py"]), "lib")
        self.assertEqual(f([".claude-plugin/plugin.json", "hooks/x.py"]), "")  # 첫 파일이 점 폴더 → 루트
        self.assertEqual(f([".github/workflows/ci.yml"]), "")
        self.assertEqual(f([]), "")                                      # files 비었음 → 루트
        self.assertEqual(f([".gitignore", "lib/handoff_check.py"]), "")  # 첫 파일이 루트에 있음 → 루트
        self.assertEqual(f(["README.md", "lib/x.py"]), "")
        self.assertEqual(f(["lib/handoff_check.py", ".gitignore"]), "lib")
        self.assertEqual(f(["./lib/x.py"]), "lib")
        self.assertEqual(f(["", " lib/x.py"]), "lib")                    # 빈 항목은 건너뛴다

    def test_empty_files_note_goes_to_root(self):
        text = MAP.replace("파일=`src/level/map.py`", "파일=없음(규칙 개념)")
        ns = notes.to_notes(text)
        self.assertIn("레벨.md", ns)
        self.assertEqual(notes.to_concepts_md(ns), text)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.ns = notes.to_notes(MAP)

    def test_clean(self):
        self.assertEqual(notes.check(self.ns), [])

    def test_missing_link_target(self):
        out = notes.check(edit(self.ns, S2, "[[세이브 — 저장과 불러오기]]", "[[세이브 — 옛 이름]]"))
        self.assertTrue(any("[[세이브 — 옛 이름]] 노트가 없다" in p for p in out), out)

    def test_duplicate_alias_casefolded(self):
        ns = edit(self.ns, S1, '"저장"', '"Save"')
        ns = edit(ns, S2, "aliases: []", 'aliases: ["save"]')
        out = notes.check(ns)
        self.assertTrue(any("'save'가 노트끼리 겹친다" in p for p in out), out)

    def test_alias_equal_to_other_title(self):
        out = notes.check(edit(self.ns, S1, '"저장"', '"레벨"'))
        self.assertTrue(any("'레벨'가 노트끼리 겹친다" in p for p in out), out)

    def test_folder_follows_first_file(self):
        text = MAP.replace("파일=`src/level/map.py`", "파일=`src/level/map.py`,`src/save/x.py`")
        ns = notes.to_notes(text)
        self.assertIn(S2, ns)
        self.assertEqual(notes.check(ns), [])
        out = notes.check(edit(ns, S2, '"src/level/map.py", "src/save/x.py"', '"src/save/x.py", "src/level/map.py"'))
        self.assertTrue(any("노트 폴더가 'src/level'인데" in p and "'src/save'" in p for p in out), out)

    def test_folder_differs(self):
        ns = dict(self.ns)
        ns["레벨.md"] = ns.pop(S2)
        out = notes.check(ns)
        self.assertTrue(any("레벨.md: 노트 폴더가 '(루트)'인데" in p and "'src/level'" in p for p in out), out)

    def test_missing_frontmatter_key(self):
        out = notes.check(edit(self.ns, S2, 'docs: []\n', ""))
        self.assertTrue(any("머리 항목 'docs'가 없다" in p for p in out), out)

    def test_home_path_and_private_word(self):
        home = "/" + "Users/nobody/x"
        out = notes.check(edit(self.ns, S1, "- **정해진 것**: a", "- **정해진 것**: " + home))
        self.assertTrue(any("홈 절대경로" in p for p in out), out)
        self.assertNotIn(home, "\n".join(out))
        out = notes.check(edit(self.ns, S1, "- **정해진 것**: a", "- **정해진 것**: 비밀프로젝트"), ["비밀프로젝트"])
        self.assertTrue(any("개인 자료 목록 단어" in p for p in out), out)

    def test_unreadable_neighbor_line(self):
        out = notes.check(edit(self.ns, S2, "- 정본: [[", "- 정본 [["))
        self.assertTrue(any("## 이웃의 줄을 못 읽었다" in p for p in out), out)
        with self.assertRaises(ValueError):
            notes.to_concepts_md(edit(self.ns, S2, "- 정본: [[", "- 정본 [["))


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.ns = edit(notes.to_notes(MAP), S2, "aliases: []", 'aliases: ["세이", "x"]')

    def test_particle_is_stripped(self):
        self.assertEqual(notes.match(self.ns, "세이브를 고쳐 줘"), [1])
        self.assertEqual(notes.match(self.ns, "세이브에서 막혀"), [1])
        self.assertEqual(notes.match(self.ns, "저장을 다시"), [1])

    def test_no_substring_match(self):
        self.assertEqual(notes.match(self.ns, "세이브파일 고쳐 줘"), [])
        self.assertEqual(notes.match(self.ns, "저장소 정리"), [])     # 2글자 한글 별칭 '저장'이 더 긴 낱말 안에
        self.assertEqual(notes.match(self.ns, "저장소를 정리"), [])
        self.assertNotIn(2, notes.match(self.ns, "세이브를 고쳐"))     # 2글자 '세이'가 '세이브' 안에

    def test_short_alias_ignored(self):
        self.assertEqual(notes.match(self.ns, "x 고쳐"), [])

    def test_title_words_and_case(self):
        self.assertEqual(notes.match(self.ns, "레벨이 이상해"), [2])
        ns = edit(self.ns, S1, '"저장"', '"Save Slot"')
        self.assertEqual(notes.match(ns, "the save slot is broken"), [1])
        self.assertEqual(notes.match(ns, "save the slot"), [])

    def test_machine_prompt_gets_nothing(self):
        for p in ("<task-notification>세이브를 고쳐 src/save/save.py</task-notification>",
                  "Another Claude session sent a message: <cross-session-message>세이브를</cross-session-message>"):
            self.assertEqual(notes.match(self.ns, p), [])
            self.assertEqual(notes.match_paths(self.ns, p), [])

    def test_paths_are_separate(self):
        self.assertEqual(notes.match_paths(self.ns, "src/save/save.py:3를 봐"), [1])
        self.assertEqual(notes.match(self.ns, "src/save/save.py:3를 봐"), [])
        self.assertEqual(notes.match_paths(self.ns, "`src/level/map.py`가 이상해."), [2])
        self.assertEqual(notes.match_paths(self.ns, "/" + "tmp/repo/src/level/map.py 열어"), [2])
        self.assertEqual(notes.match_paths(self.ns, "src/level/map.pyc 지워"), [])
        self.assertEqual(notes.match_paths(self.ns, "xsrc/level/map.py"), [])
        self.assertEqual(notes.match_paths(self.ns, "세이브를 고쳐"), [])


DOT_MAP = """# 지도

## 요약

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 1 | 버튼 | 일치 | — | 버튼 줄 |
| 2 | 색 | 일치 | — | 색 줄 |
| 3 | 글꼴 | 일치 | — | 글꼴 줄 |

## 1. 버튼

- **메타**: 상태=일치 · 확인=2026-09-01(`0000000`) · 파일=ui/button.py · ui/theme.py · 이웃=개념 2(정본) · 개념 3(전제) · 문서=docs/a.md · docs/b.md

- **정해진 것**: a

## 2. 색

- **메타**: 상태=일치 · 확인=2026-09-01(`0000000`) · 파일=`ui/color.py` · `ui/theme.py` · 이웃=개념 1(정본)

- **정해진 것**: b

## 3. 글꼴

- **메타**: 상태=일치 · 확인=2026-09-01(`0000000`) · 파일=ui/font.py · 이웃=개념 1(전제)

- **정해진 것**: c
"""


class MiddleDotValueTest(unittest.TestCase):
    """다른 저장소 지도(US-5)의 꼴: 메타 값 안에 ' · '. 내용은 지어낸 것."""

    def test_read_then_normalize_then_export(self):
        with self.assertRaises(ValueError):                 # ' · ' 이음은 생성 규칙이 다시 못 만든다
            notes.to_notes(DOT_MAP)
        fixed = notes.to_concepts_md(notes.to_notes(DOT_MAP, verify=False))
        self.assertIn("파일=`ui/button.py`,`ui/theme.py` · 이웃=개념 2(정본), 개념 3(전제) · 문서=`docs/a.md`,`docs/b.md`\n", fixed)
        ns = notes.to_notes(fixed)                          # 정리한 지도는 왕복한다
        self.assertEqual(notes.to_concepts_md(ns), fixed)
        n = notes.parse_note("ui/버튼.md", ns["ui/버튼.md"])
        self.assertEqual(n["fm"]["files"], ["ui/button.py", "ui/theme.py"])
        self.assertEqual(n["fm"]["docs"], ["docs/a.md", "docs/b.md"])
        self.assertEqual(n["neighbors"], [("정본", ["색"]), ("전제", ["글꼴"])])
        self.assertEqual(notes.parse_note("ui/색.md", ns["ui/색.md"])["fm"]["files"], ["ui/color.py", "ui/theme.py"])
        self.assertEqual(notes.check(ns), [])

    def test_parse_meta_continuation(self):
        m = notes.parse_meta("- **메타**: 상태=일치 · 파일=a.py · b.py · 이웃=개념 2(정본) · 개념 5(전제)")
        self.assertEqual(m, {"상태": "일치", "파일": "a.py · b.py", "이웃": "개념 2(정본) · 개념 5(전제)"})
        with self.assertRaises(ValueError):
            notes.parse_meta("- **메타**: a.py · 상태=일치")


class MalformedExportTest(unittest.TestCase):
    """export가 내용을 조용히 버리거나 옮기지 않는다 — 되살리거나, 첫 다른 줄을 대며 거절한다."""

    def refused(self, text):
        with self.assertRaises(ValueError) as cm:
            notes.to_notes(text)
        return str(cm.exception)

    def test_text_before_meta_is_kept(self):
        text = MAP.replace("## 2. 레벨\n\n", "## 2. 레벨\n\n> 메타 줄 앞의 글\n")
        ns = notes.to_notes(text)
        self.assertIn(notes.MARK_META, ns[S2])
        self.assertEqual(notes.to_concepts_md(ns), text)

    def test_blank_line_difference_is_normalized_not_marked(self):
        text = MAP.replace("## 2. 레벨\n\n", "## 2. 레벨\n")
        self.assertIn("줄에서 다르다", self.refused(text))
        ns = notes.to_notes(text, verify=False)
        self.assertNotIn(notes.MARK_META, ns[S2])           # 빈 줄 차이는 내용이 아니다
        self.assertEqual(notes.to_concepts_md(ns), MAP)

    def test_map_without_a_summary_table_says_so(self):
        text = "# 지도\n\n## 1. 목숨\n\n- **메타**: 상태=일치 · 확인=미상 · 파일=`a.py` · 이웃=없음\n"
        for verify in (True, False):  # export와 normalize
            with self.assertRaisesRegex(ValueError, "^지도에 요약표가 없다"):
                notes.to_notes(text, verify=verify)

    def test_table_row_without_section(self):
        msg = self.refused(MAP.replace("| 1 | 세이브 |", "| 3 | 유령 | 일치 | — | x |\n| 1 | 세이브 |"))
        self.assertIn("10줄에서 다르다", msg)   # 유령 행이 끼어든 줄
        self.assertNotIn("유령", msg)                        # 줄 내용은 옮기지 않는다

    def test_interleaved_heading(self):
        self.refused(MAP.replace("## 2. 레벨", "## 메모\n\n글\n\n## 2. 레벨"))

    def test_header_bold_order_crlf_spacing(self):
        self.refused(MAP.replace("| # | 개념 |", "| # | 이름 |"))
        self.refused(MAP.replace("| 2 | 레벨 |", "| **2** | 레벨 |"))
        self.refused(MAP.replace("파일=`src/level/map.py` · 이웃=개념 1(정본)", "이웃=개념 1(정본) · 파일=`src/level/map.py`"))
        self.refused(MAP.replace("\n", "\r\n"))
        self.refused(MAP.replace("`src/save/save.py`,`src/save/load.py`", "`src/save/save.py`, `src/save/load.py`,`x/y.py`"))

    def test_comma_space_is_normalized(self):
        text = MAP.replace("`src/save/save.py`,`src/save/load.py`", "`src/save/save.py`, `src/save/load.py`")
        self.refused(text)
        self.assertEqual(notes.to_concepts_md(notes.to_notes(text, verify=False)), MAP)

    def test_refusal_categories(self):
        rows = MAP.split("\n")
        a, b = rows.index("| 2 | 레벨 | 미구현 | 낮음 | 레벨 한 줄 |"), rows.index("| 1 | 세이브 | 일치 | — | 세이브: 한 줄 # 주석 아님 |")
        rows[a], rows[b] = rows[b], rows[a]
        msg = self.refused("\n".join(rows))
        self.assertIn("요약표 순서가 생성 규칙과 다르다", msg)
        self.assertNotIn("세이브", msg)
        one = MAP[MAP.index("## 1."):MAP.index("## 2.")]
        two = MAP[MAP.index("## 2."):MAP.index("## 유지 규칙")]
        self.assertIn("개념 절 순서가 번호순이 아니다", self.refused(MAP.replace(one + two, two + one)))

    def test_spaced_grouped_neighbors(self):
        text = MAP.replace("이웃=개념 2(전제)", "이웃=개념 1 · 2(전제)")
        ns = notes.to_notes(text, verify=False)
        self.assertIn("- 전제: [[세이브 — 저장과 불러오기]], [[레벨]]", ns[S1])
        self.assertIn("이웃=개념 1·2(전제)", notes.to_concepts_md(ns))

    def test_docs_added_later_get_backticks(self):
        ns = notes.to_notes(MAP)
        self.assertNotIn("meta_format", ns[S2])
        ns = edit(ns, S2, "docs: []", 'docs: ["README.md", "docs/a.md"]')
        self.assertIn("· 문서=`README.md`,`docs/a.md`\n", notes.to_concepts_md(ns))

    def test_normalize_is_stable(self):
        messy = MAP.replace("`src/save/save.py`,`src/save/load.py`", "src/save/save.py · src/save/load.py")
        once = notes.to_concepts_md(notes.to_notes(messy, verify=False))
        self.assertEqual(notes.to_concepts_md(notes.to_notes(once, verify=False)), once)
        self.assertEqual(once, MAP)

    def test_duplicate_section_and_missing_neighbor(self):
        self.assertIn("둘 이상", self.refused(MAP + "\n## 2. 또 레벨\n\n- **메타**: 상태=일치 · 확인=x · 파일=`a` · 이웃=없음\n"))
        self.assertIn("개념 9", self.refused(MAP.replace("이웃=개념 1(정본)", "이웃=개념 9(정본)")))

    def test_title_colliding_with_index(self):
        text = MAP.replace("## 2. 레벨", "## 2. _색인").replace("파일=`src/level/map.py`", "파일=없음(규칙 개념)")
        self.assertIn("겹친다", self.refused(text))

    def test_cli_writes_nothing_when_refused(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "CONCEPTS.md")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(MAP.replace("| # | 개념 |", "| # | 이름 |"))
            with self.assertRaises(SystemExit) as cm:
                notes.main(["export", src, os.path.join(d, "out")])
            self.assertIn("다르다", str(cm.exception.code))
            self.assertFalse(os.path.exists(os.path.join(d, "out")))


class MalformedNotesTest(unittest.TestCase):
    def setUp(self):
        self.ns = notes.to_notes(MAP)

    def test_duplicate_no_refused_in_build(self):
        ns = edit(self.ns, S2, "no: 2", "no: 1")
        with self.assertRaises(ValueError) as cm:
            notes.to_concepts_md(ns)
        self.assertIn("no 1가 노트 2개", str(cm.exception))
        self.assertTrue(any("no 1가 노트 2개" in p for p in notes.check(ns)))

    def test_non_integer_or_missing_no(self):
        ns = edit(self.ns, S2, "no: 2", "no: 둘")
        with self.assertRaises(ValueError) as cm:
            notes.to_concepts_md(ns)
        self.assertIn("정수가 아니다", str(cm.exception))
        self.assertTrue(any("no가 정수가 아니다" in p for p in notes.check(ns)))
        self.assertEqual(notes.match(ns, "레벨이 이상해 src/level/map.py"), [])
        self.assertEqual(notes.match_paths(ns, "src/level/map.py"), [])
        ns = edit(self.ns, S2, "no: 2\n", "")
        self.assertEqual(notes.match(ns, "레벨이 이상해"), [])
        self.assertEqual(notes.match_paths(ns, "src/level/map.py"), [])

    def test_unindented_block_list(self):
        ns = edit(self.ns, S1, 'aliases: ["세이브", "저장"]', "aliases:\n- 세이브\n- 저장")
        self.assertEqual(notes.to_concepts_md(ns), MAP)

    def test_flow_list_from_spec_example(self):
        ns = edit(self.ns, S1, 'aliases: ["세이브", "저장"]', "aliases: [세이브, 저장]")
        self.assertEqual(notes.to_concepts_md(ns), MAP)

    def test_unreadable_frontmatter_line(self):
        ns = edit(self.ns, S1, "no: 1\n", "no: 1\n그냥 글\n")
        self.assertTrue(any("머리 항목 줄을 못 읽었다" in p for p in notes.check(ns)))
        with self.assertRaises(ValueError):
            notes.to_concepts_md(ns)

    def test_nfd_names(self):
        nfd = lambda s: notes.unicodedata.normalize("NFD", s)
        ns = dict(self.ns)
        ns[nfd(S2)] = ns.pop(S2)                                      # macOS가 돌려준 NFD 파일 이름
        self.assertEqual(notes.to_concepts_md(ns), MAP)
        self.assertEqual(notes.check(ns), [])
        ns = edit(self.ns, S1, "[[레벨]]", "[[%s]]" % nfd("레벨"))     # NFD 링크 대상
        self.assertEqual(notes.to_concepts_md(ns), MAP)
        self.assertEqual(notes.check(ns), [])
        dup = edit(self.ns, S1, '"저장"', '"%s"' % nfd("레벨"))
        self.assertTrue(any("'레벨'가 노트끼리 겹친다" in p for p in notes.check(dup)))
        short = edit(self.ns, S2, "aliases: []", 'aliases: ["%s"]' % nfd("저"))   # NFD로는 2글자, NFC로는 1글자
        self.assertEqual(notes.match(short, "저 고쳐"), [])

    def test_links_in_code_fence_ignored(self):
        ns = edit(self.ns, S1, "- **정해진 것**: a", "- **정해진 것**: a\n\n```\n[[없는 노트]]\n```")
        self.assertEqual(notes.check(ns), [])
        ns = edit(self.ns, S1, "- **정해진 것**: a", "- **정해진 것**: a [[없는 노트]]")
        self.assertTrue(any("[[없는 노트]] 노트가 없다" in p for p in notes.check(ns)))

    def test_unknown_key_and_missing_title(self):
        ns = edit(self.ns, S1, "no: 1\n", 'no: 1\ntags: ["x"]\ncolor: "red"\n')
        out = notes.check(ns)
        self.assertTrue(any("모르는 머리 항목 'color'" in p for p in out), out)
        self.assertFalse(any("'tags'" in p for p in out), out)
        out = notes.check(edit(self.ns, S2, "# 레벨\n", ""))
        self.assertTrue(any("'# 제목' 줄이 없다" in p for p in out), out)


class ParticleDecisionTest(unittest.TestCase):
    """2글자 한글 별칭 + 조사 떼기: 적중과 알려진 오탐을 함께 박는다(소유자가 정할 열린 질문 — notes.PARTICLES 주석)."""

    def setUp(self):
        ns = edit(notes.to_notes(MAP), S2, "aliases: []", 'aliases: ["개념", "설계"]')
        self.ns = ns

    def test_hit(self):
        self.assertEqual(notes.match(self.ns, "저장을 다시"), [1])

    def test_known_false_positives(self):
        self.assertEqual(notes.match(self.ns, "개념도 그려 줘"), [2])   # '개념도'(그림) → '개념' + 조사 '도'
        self.assertEqual(notes.match(self.ns, "설계도 보여 줘"), [2])

    def test_machine_regex_is_pr16s(self):
        self.assertTrue(notes.machine_prompt("<task-notification>\n세이브를</task-notification>"))
        self.assertTrue(notes.machine_prompt("<agent-message/>"))
        self.assertFalse(notes.machine_prompt("<agent-messages 얘기> 세이브를 고쳐"))
        self.assertFalse(notes.machine_prompt("<task-notification-log> 세이브를 고쳐"))  # \b였다면 기계로 쳤다
        self.assertEqual(notes.match(self.ns, "<agent-messages 얘기> 세이브를 고쳐"), [1])


class CliTest(unittest.TestCase):
    def test_export_build_check_match(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "CONCEPTS.md")
            with open(src, "w", encoding="utf-8", newline="") as fh:
                fh.write(MAP)
            vault = os.path.join(d, "concepts")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(notes.main(["export", src, vault]), 0)
            self.assertIn("노트 2개(루트 0 · 하위 폴더 2)", out.getvalue())
            os.makedirs(os.path.join(vault, ".obsidian"))
            with open(os.path.join(vault, ".obsidian", "x.md"), "w") as fh:
                fh.write("[[없는 노트]]")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(notes.main(["normalize", src]), 0)
            self.assertEqual(out.getvalue(), MAP)
            with redirect_stdout(io.StringIO()) as out:
                notes.main(["build", vault])
            self.assertEqual(out.getvalue(), MAP)
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(notes.main(["check", vault]), 0)
            with redirect_stdout(io.StringIO()) as out:
                notes.main(["match", vault, "세이브를 src/level/map.py"])
            self.assertEqual(out.getvalue(), "별칭: 1 세이브 — 저장과 불러오기\n경로: 2 레벨\n")
            with self.assertRaises(SystemExit):   # 이미 있는 노트는 덮어쓰지 않는다
                notes.main(["export", src, vault])


class RebuildTest(unittest.TestCase):
    """rebuild: 노트에서 지도를 다시 쓴다 — 지도가 마지막 커밋판이거나 rebuild가 마지막에 쓴 판일 때만(손 수정을 지우지 않는다)."""
    def setUp(self):
        import subprocess
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        p = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": os.path.join(self.root, ".cache")})
        p.start(); self.addCleanup(p.stop)
        self.map = os.path.join(self.root, "CONCEPTS.md")
        self.vault = os.path.join(self.root, "concepts")
        self.put(self.map, MAP)
        for rel, text in notes.to_notes(MAP).items():
            self.put(os.path.join(self.vault, rel), text)
        self.git = lambda *a: subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True)
        self.git("init", "-q"); self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
        self.note = os.path.join(self.vault, S1)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def get(self, path):
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()

    def edit_note(self, old, new):
        text = self.get(self.note)
        self.assertIn(old, text)
        self.put(self.note, text.replace(old, new))

    def test_committed_map_is_rebuilt_and_then_rebuilt_again(self):
        self.assertEqual(notes.rebuild(self.vault)[0], "same")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(notes.rebuild(self.vault)[0], "written")
        self.assertIn("정해진 것**: a2", self.get(self.map))
        # 지도는 이제 커밋판이 아니지만 rebuild가 쓴 판이다 — 다음 노트 수정도 다시 만든다
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault)[0], "written")
        self.assertIn("정해진 것**: a3", self.get(self.map))

    def test_hand_edit_in_the_map_is_kept(self):
        self.put(self.map, MAP.replace("> 머리말", "> 손으로 고친 머리말"))
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(notes.rebuild(self.vault)[0], "edited")
        self.assertIn("손으로 고친 머리말", self.get(self.map))
        self.git("checkout", "--", "CONCEPTS.md")     # 커밋판으로 되돌리면 다시 만든다
        self.assertEqual(notes.rebuild(self.vault)[0], "written")

    def test_untracked_map_is_kept_and_missing_map_is_none(self):
        self.git("rm", "-q", "--cached", "CONCEPTS.md")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "untrack")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(notes.rebuild(self.vault)[0], "untracked")   # 커밋판이 없다 — 되돌릴 길이 없으니 쓰지 않는다
        os.remove(self.map)
        self.assertEqual(notes.rebuild(self.vault)[0], "none")
        self.assertFalse(os.path.exists(self.map))

    def test_symlinked_map_is_not_written_through(self):
        outside = os.path.join(self.root, "..", os.path.basename(self.root) + "-shared.md")
        self.addCleanup(lambda: os.path.exists(outside) and os.remove(outside))
        self.put(outside, MAP)
        os.remove(self.map); os.symlink(outside, self.map)
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(notes.rebuild(self.vault)[0], "link")
        self.assertEqual(self.get(outside), MAP)

    def test_committed_hand_edit_is_overwritten_and_its_lines_returned(self):
        self.put(self.map, MAP + "\n## 손으로 쓴 부록\n")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "hand")
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        result, _, dropped = notes.rebuild(self.vault)
        self.assertEqual((result, dropped), ("written", ["## 손으로 쓴 부록"]))
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault), ("written", self.map, []))   # 알림은 커밋판을 처음 덮을 때만

    def test_rebuild_command_overwrites_and_later_edits_still_rebuild(self):
        # 훅이 '손 수정이라 안 썼다'고 하면 사람이 notes.py rebuild를 돌린다 — 그 뒤 노트 수정이 커밋 전까지 막히면 안 된다
        self.put(self.map, MAP.replace("> 머리말", "> 손으로 고친 머리말"))
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.assertEqual(notes.rebuild(self.vault)[0], "edited")
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(notes.main(["rebuild", self.vault]), 0)
        self.assertIn("다시 만들었다", out.getvalue())
        self.assertEqual(self.get(self.map), notes.to_concepts_md(notes.read_dir(self.vault)))
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault)[0], "written")

    def test_rebuild_command_adopts_a_map_built_by_hand(self):
        # 전에 build > 파일로 만든 판(노트와 같지만 커밋 전) — rebuild가 '같다'로 끝나도 그 판을 기록해 훅이 막지 않는다
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.put(self.map, notes.to_concepts_md(notes.read_dir(self.vault)))
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            notes.main(["rebuild", self.vault])
        self.assertIn("그대로 뒀다", out.getvalue())
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault)[0], "written")

    def test_rebuild_command_replaces_a_symlinked_map_and_leaves_its_target(self):
        outside = os.path.join(self.root, "..", os.path.basename(self.root) + "-shared.md")
        self.addCleanup(lambda: os.path.exists(outside) and os.remove(outside))
        self.put(outside, MAP)
        os.remove(self.map); os.symlink(outside, self.map)
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            notes.main(["rebuild", self.vault])
        self.assertFalse(os.path.islink(self.map))
        self.assertIn("정해진 것**: a2", self.get(self.map))
        self.assertEqual(self.get(outside), MAP)
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")   # 링크였던 자리도 같은 표지 — 훅이 이어서 쓴다
        self.assertEqual(notes.rebuild(self.vault)[0], "written")

    def test_rebuild_command_without_a_map_writes_nothing(self):
        os.remove(self.map)
        with self.assertRaises(SystemExit) as e:
            notes.main(["rebuild", self.vault])
        self.assertIn("build", str(e.exception))
        self.assertFalse(os.path.exists(self.map))

    def test_map_left_stale_by_a_notes_only_commit_is_not_called_a_hand_edit(self):
        # 노트만 커밋하고 지도를 다시 만들지 않았다(옵시디언·Codex) — 지도의 옛 줄은 손 수정이 아니다
        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "notes only")
        self.git("checkout", "--", "CONCEPTS.md")
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault), ("written", self.map, []))

    def test_leftover_temp_files_older_than_a_minute_are_removed(self):
        # 쓰다 죽은 훅이 남긴 임시 파일 — 다음 실행이 지운다. 새것(병렬 훅이 쓰는 중)과 이름이 다른 파일은 둔다
        old, fresh, mine = (os.path.join(self.root, n) for n in
                            (".CONCEPTS.md.ab12cd34.baton-tmp", ".CONCEPTS.md.zz99yy88.baton-tmp", ".CONCEPTS.md.bak"))
        for p in (old, fresh, mine):
            self.put(p, "x")
        for p in (old, mine):
            os.utime(p, (0, 0))
        self.assertEqual(notes.rebuild(self.vault)[0], "same")
        self.assertEqual([os.path.exists(p) for p in (old, fresh, mine)], [False, True, True])

    def test_parallel_rebuilds_end_on_the_latest_notes(self):
        # 훅 둘이 동시에 돈다: A가 지도를 바꿔 끼우기 직전에 B가 다른 노트를 고치고 끝까지 돈다.
        # 늦게 끝난 A가 옛 노트로 만든 지도를 남기거나, 서로의 표지를 지워 다음 수정이 '손 수정'으로 막히면 안 된다
        other = os.path.join(self.vault, S2)
        real, inner = os.replace, []

        def replace(a, b):
            if not inner:
                inner.append(1)
                with open(other, encoding="utf-8") as fh:
                    text = fh.read()
                self.put(other, text.replace("- **정해진 것**: b", "- **정해진 것**: b2"))
                inner.append(notes.rebuild(self.vault)[0])
            return real(a, b)

        self.edit_note("- **정해진 것**: a", "- **정해진 것**: a2")
        with mock.patch("os.replace", replace):
            self.assertEqual(notes.rebuild(self.vault)[0], "written")
        self.assertEqual(inner[1], "written")
        self.assertEqual(self.get(self.map), notes.to_concepts_md(notes.read_dir(self.vault)))
        self.assertIn("정해진 것**: b2", self.get(self.map))
        self.edit_note("- **정해진 것**: a2", "- **정해진 것**: a3")
        self.assertEqual(notes.rebuild(self.vault)[0], "written")


if __name__ == "__main__":
    unittest.main()
