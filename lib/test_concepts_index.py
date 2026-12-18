#!/usr/bin/env python3
"""concepts.index — 개념 색인(세션 첫 프롬프트에 넣는 개념마다 한 줄)."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import concepts

# 이 파일의 한국어 단언은 한국어 출력을 전제한다 — 언어를 고정한다(영어는 아래 EnglishIndexTest가 lang으로 따로 본다)
_PIN = mock.patch.dict(os.environ, {"BATON_LANG": "ko"})


def setUpModule():
    _PIN.start()


def tearDownModule():
    _PIN.stop()

HEAD = concepts.INDEX_HEAD.format(path="CONCEPTS.md")
MAP = """# 지도

## 요약

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 2 | 저장 | 미결 | 낮음 | 저장 슬롯이 셋이다 |
| **1** | 엔딩 | 일치 | — | 결말은 점수로 가른다 |

## 1. 엔딩 판정 — 무엇이 결말을 가르는가

- **메타**: 상태=일치 · 확인=2026-11-20(`9cd1928`) · 파일=`src/end.ts`,`src/score.ts`,`src/a.ts`,`src/b.ts`,`src/c.ts` · 이웃=없음 · 문서=`docs/g.md`

본문.

## 2. 저장 슬롯

- **메타**: 상태=미결 · 확인=2026-11-20(`9cd1928`) · 파일=`src/save.ts` · 이웃=개념 1(전제) · 문서=없음
"""


class CautionTest(unittest.TestCase):
    """쓰는 순간 착각을 막는 상태 표시 — 낡은 문서·중복 정본·미구현·미결만, 정본 이웃이 있으면 그 개념을 기준으로 적는다."""
    def one(self, state, neighbors="없음", lang="ko"):
        text = MAP.replace("상태=일치 · 확인=2026-11-20(`9cd1928`) · 파일=`src/end.ts`", "상태=%s · 확인=2026-11-20(`9cd1928`) · 파일=`src/end.ts`" % state)
        text = text.replace("· 이웃=없음 ·", "· 이웃=%s ·" % neighbors)
        return concepts.index(text, lang=lang).split("\n")[1]

    def test_marks(self):
        self.assertIn("엔딩 판정 (낡은 문서: 코드가 기준) — ", self.one("낡은 문서"))
        self.assertIn("엔딩 판정 (낡은 문서: 코드와 개념 2가 기준) — ", self.one("낡은 문서", "개념 2(정본), 개념 3(전제)"))
        self.assertIn("엔딩 판정 (중복 정본: 개념 2·3이 기준) — ", self.one("중복 정본", "개념 2·3(정본)"))
        self.assertIn("엔딩 판정 (중복 정본: 어느 쪽이 기준인지 확인) — ", self.one("중복 정본"))
        self.assertIn("엔딩 판정 (미구현: 문서가 코드보다 앞섬) — ", self.one("미구현"))

    def test_no_mark_for_settled_states(self):
        for state in ("일치", "해소됨(2026-11-21)", "확인 못 함", ""):
            self.assertTrue(self.one(state).startswith("1. 엔딩 판정 — "), state)

    def test_english_words_both_ways(self):
        self.assertIn("(stale doc: the code and concept 2 decide)", self.one("stale doc", "Concept 2(source of truth)", lang="en"))
        self.assertIn("(two sources of truth: check which one decides)", self.one("중복 정본", lang="en"))

    def test_stale_docs_reads_only_live_cited_docs(self):
        sd = concepts.stale_docs
        self.assertEqual(sd(["- **어긋남**:", "  - 가이드(`docs/a.md:3`)가 옛 값 → 해소됨(2026-11-21).", "  - 남음 `docs/live.md:4`"]),
                         ["docs/live.md"])  # 해소됨이 줄 끝에 있어도
        self.assertEqual(sd(["- **어긋남**:", "  - 해소됨 — 고쳤다.", "    - 근거 `docs/b.md:9`", "  - 남음 `docs/live.md:4`"]),
                         ["docs/live.md"])  # 해소된 항목의 하위 줄
        self.assertEqual(sd(["- **어긋남** (모두 해소됨): `docs/j.md:2`", "  - `docs/k.md:1`"]), [])  # 머리표가 해소됨
        self.assertEqual(sd(["- **어긋남:** x", "\t- `docs/d.md:5`", "\t- `docs/e.md:12~30` `docs/f.md:3–9`"]),
                         ["docs/d.md", "docs/e.md", "docs/f.md"])  # 탭 들여쓰기·물결·대시 범위·굵게 안 콜론
        self.assertEqual(sd(["- **어긋남**: 없음", "- **실제**: x", "- **어긋남**: `docs/n.md:1`"]), ["docs/n.md"])
        self.assertEqual(sd(["- **Mismatch**:", "  - resolved `docs/r.md:1`", "  - `docs/s.md:2` is old"]), ["docs/s.md"])
        self.assertEqual(sd(["- **어긋남**: `DECISIONS.md`에 없다"]), [])  # 줄 번호 없는 이름은 인용이 아니다

    def test_stale_doc_caution_skips_code_and_falls_back(self):
        row = "| # | 개념 | 상태 | 심각도 | 한 줄 |\n|---|---|---|---|---|\n| 1 | A | 낡은 문서 | 낮음 | 왜 |\n\n"
        base = "# m\n\n" + row + "## 1. A\n\n- **메타**: 상태=낡은 문서 · 파일=`lib/x.py`\n"
        c = concepts.cautions(base + "- **어긋남**: `docs/f.md:3`는 A, 코드(`lib/x.py:10`)는 B\n")[0]
        self.assertEqual((c["files"], c["why"], c["line"]), (["docs/f.md"], "왜", 7))
        self.assertEqual(concepts.cautions(base + "- **어긋남**: 안내서가 옛 값\n")[0]["files"], ["lib/x.py"])

    def test_mark_survives_shrinking(self):
        out = concepts.index(MAP.replace("상태=일치", "상태=낡은 문서"), max_chars=len(HEAD) + 120)
        self.assertIn("(낡은 문서: 코드가 기준)", out)


class IndexFormatTest(unittest.TestCase):
    def test_one_line_per_concept_with_summary_and_files(self):
        out = concepts.index(MAP)
        self.assertEqual(out, "\n".join([
            HEAD,
            "1. 엔딩 판정 — 무엇이 결말을 가르는가 · 파일: src/end.ts, src/score.ts, src/a.ts (+2)",  # 제목의 '—' 뒤가 요약
            "2. 저장 슬롯 (미결: 정해지지 않음) · 파일: src/save.ts",  # 제목에 '—'가 없으면 요약 없이 — 요약표의 한 줄 칸은 읽지 않는다. 미결은 표시
        ]) + "\n")
        self.assertEqual(out, concepts.index(MAP))  # 결정론

    def test_docs_path_goes_into_header(self):
        out = concepts.index(MAP, path="docs/CONCEPTS.md")
        self.assertTrue(out.startswith("[baton] 이 저장소 개념 지도(docs/CONCEPTS.md) 색인이다."))

    def test_no_map_and_empty_map(self):
        self.assertEqual(concepts.index(""), "")
        self.assertEqual(concepts.index("# 지도\n\n## 요약\n\n없음\n"), "")
        self.assertEqual(concepts.index("## 1. 하나\n- **메타**: 상태=폐기됨 · 파일=`a.py`\n"), "")  # 폐기만 있으면 빈 색인

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "CONCEPTS.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(MAP)
            for name in ("end", "score", "a", "b", "c", "save"):   # 명령줄은 지도가 가리키는 파일이 있는지 본다
                os.makedirs(os.path.join(d, "src"), exist_ok=True)
                open(os.path.join(d, "src", name + ".ts"), "w").close()
            r = subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), p, "index"],
                               capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout, concepts.index(MAP))


EN_MAP = """# Map

| # | Concept | Status | Severity | One line |
|---|---|---|---|---|
| 2 | save | undecided | low | three save slots |
| **1** | ending | agrees | — | the score decides the ending |
| 3 | old | retired(2026-11-01) | — | merged |

## 1. ending rule — what decides the ending

- **Meta**: status=agrees · checked=2026-11-20(`9cd1928`) · files=`src/end.ts`,`src/score.ts`,`src/a.ts`,`src/b.ts`,`src/c.ts` · neighbors=none · docs=`docs/g.md`

Body.

## 2. save slots

- **Meta**: status=undecided · checked=2026-11-20(`9cd1928`) · files=`src/save.ts` · neighbors=Concept 1(premise)

## 3. old idea

- **Meta**: files=`src/old.ts`

## 4. rule only

- **Meta**: status=agrees · files=none(rule concept) · neighbors=none
"""
EN_HEAD = concepts.INDEX_HEAD_EN.format(path="CONCEPTS.md")


class HandoffFocusTest(unittest.TestCase):
    """인계서가 짚은 파일이 든 개념을 앞에 둔다(12-18: baton 대화 31개 중 26개가 '이어서'로 시작 — 인계서가 길을 이끈다).
    다른 저장소는 상한 1,500자에 개념 11개가 숨었다 — 인계서가 가리키는 개념이 숨지 않게."""

    def test_focused_concept_goes_first_with_mark(self):
        out = concepts.index(MAP, focus="다음은 `src/save.ts`를 고친다")
        self.assertEqual(out.splitlines()[1:], [
            "2. 저장 슬롯 (미결: 정해지지 않음) (인계서에 나옴) · 파일: src/save.ts",
            "1. 엔딩 판정 — 무엇이 결말을 가르는가 · 파일: src/end.ts, src/score.ts, src/a.ts (+2)",
        ])

    def test_only_the_lead_file_counts(self):  # 함께 적은 파일(둘째부터)만 나오면 짚지 않는다
        self.assertNotIn("인계서에 나옴", concepts.index(MAP, focus="`src/score.ts`"))
        self.assertIn("1. 엔딩 판정 (인계서에 나옴)", concepts.index(MAP, focus="`src/end.ts`"))

    def test_no_focus_is_unchanged(self):
        self.assertEqual(concepts.index(MAP, focus=""), concepts.index(MAP))
        self.assertEqual(concepts.index(MAP, focus="상관없는 `src/other.ts`"), concepts.index(MAP))

    def test_whole_path_only(self):
        for text in ("src/save.ts.bak", "xsrc/save.ts", "src/save.tsx", "old/src/save.ts", "src/save.ts/x"):
            self.assertNotIn("인계서에 나옴", concepts.index(MAP, focus=text), text)
        for text in ("src/save.ts를 본다", "`src/save.ts:12`", "(src/save.ts)", "src/save.ts.", "src/save.ts#L3"):
            self.assertIn("인계서에 나옴", concepts.index(MAP, focus=text), text)

    def test_review_path_forms(self):  # 검토(12-18): NFD로 붙여 넣은 한글 경로, 지도의 './'
        import unicodedata
        m = "## 1. 결정\n- **메타**: 상태=일치 · 파일=`docs/결정 기록.md`\n\n## 2. 저장\n- **메타**: 상태=일치 · 파일=`./src/save.ts`\n"
        self.assertIn("1. 결정 (인계서에 나옴)", concepts.index(m, focus=unicodedata.normalize("NFD", "`docs/결정 기록.md`")))
        self.assertIn("2. 저장 (인계서에 나옴)", concepts.index(m, focus="`src/save.ts`"))
        self.assertIn("2. 저장 (인계서에 나옴)", concepts.index(m, focus="`./src/save.ts`"))

    def test_focused_concept_survives_the_limit(self):
        full = concepts.index(MAP, focus="src/save.ts")
        first = full.splitlines()[1]
        tight = concepts.index(MAP, len(HEAD) + len(first) + 2 + 28, focus="src/save.ts")  # 둘째 개념의 가장 짧은 줄도 안 들어간다
        self.assertIn("2. 저장 슬롯", tight)
        self.assertIn("… 1개 더", tight)  # 앞에 둔 개념이 아니라 뒤의 개념이 빠진다
        self.assertNotIn("1. 엔딩", tight)

    def test_gone_files_do_not_focus(self):
        with tempfile.TemporaryDirectory() as root:
            out = concepts.index(MAP, focus="src/save.ts", root=root)  # 저장소에 없는 파일은 보이지 않으니 앞에 두지도 않는다
        self.assertNotIn("인계서에 나옴", out)

    def test_english_mark(self):
        self.assertIn("2. 저장 슬롯 (undecided: nothing decided yet) (in handoff) · files: src/save.ts",
                      concepts.index(MAP, lang="en", focus="src/save.ts"))


class EnglishIndexTest(unittest.TestCase):
    """영어 지도(- **Meta**: … files=…)도 같은 규칙으로 읽고, lang="en"이면 머리말·낱말이 영어다."""

    def test_english_map_in_english(self):
        self.assertEqual(concepts.index(EN_MAP, lang="en"), "\n".join([
            EN_HEAD,
            "1. ending rule — what decides the ending · files: src/end.ts, src/score.ts, src/a.ts (+2)",
            "2. save slots (undecided: nothing decided yet) · files: src/save.ts",
            "4. rule only",  # 3은 메타 줄에 상태가 없고 요약표 상태가 retired라서 빠진다. 규칙 개념(files=none)은 파일 부분이 없다
        ]) + "\n")

    def test_head_matches_the_guide(self):
        self.assertEqual(EN_HEAD, "[baton] Index of this repo's concept map (CONCEPTS.md). Open the files of the concept that fits "
                                  "the task first. A concept is a navigation anchor — check actual behavior in the code. For "
                                  "evidence read only its `## N.` section.")
        with open(os.path.join(os.path.dirname(HERE), "docs", "GUIDE.md"), encoding="utf-8") as f:
            self.assertIn(EN_HEAD, f.read())

    def test_language_follows_lang_not_the_map(self):
        ko = concepts.index(MAP, lang="en")
        self.assertTrue(ko.startswith(EN_HEAD))
        self.assertIn("2. 저장 슬롯 (undecided: nothing decided yet) · files: src/save.ts\n", ko)
        self.assertIn("2. save slots (미결: 정해지지 않음) · 파일: src/save.ts\n", concepts.index(EN_MAP, lang="ko"))

    def test_overflow_line_in_english(self):
        text = "\n".join("## %d. c%d — summary\n- **Meta**: status=agrees · files=`a%d.py`" % (i, i, i) for i in range(1, 60))
        out = concepts.index(text, 400, lang="en")
        self.assertLessEqual(len(out), 400)
        self.assertRegex(out.splitlines()[-1], r"^… \d+ more — see the summary table in CONCEPTS.md$")

    def test_retired_status_word_in_meta(self):
        self.assertEqual(concepts.index("## 1. a\n- **Meta**: status=retired(2026-01-01) · files=`a.py`\n", lang="en"), "")

    def test_cli_follows_baton_lang_and_locale(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "CONCEPTS.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(EN_MAP)
            run = lambda **env: subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), p, "index"], capture_output=True,
                                               text=True, check=True, cwd=d, env=env).stdout
            base = {k: v for k, v in os.environ.items() if k not in ("BATON_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
            base["XDG_CONFIG_HOME"] = os.path.join(d, "cfg")  # 실제 설정의 BATON_LANG을 읽지 않게
            self.assertTrue(run(**base, BATON_LANG="en").startswith(EN_HEAD))
            self.assertTrue(run(**base, LANG="ko_KR.UTF-8").startswith("[baton] 이 저장소 개념 지도(CONCEPTS.md) 색인이다."))
            self.assertTrue(run(**base, LANG="C.UTF-8").startswith(EN_HEAD))


class IndexQuirkTest(unittest.TestCase):
    def test_meta_value_with_middle_dot_continues_previous_key(self):
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=src/a.py · src/b.py · 이웃=없음\n"
        self.assertIn("1. 하나 · 파일: src/a.py, src/b.py\n", concepts.index(text))

    def test_loose_middle_dot_like_field_but_not_inside_numbers(self):
        # field()처럼 '·' 한쪽에만 공백이 있어도 항목을 나눈다. '개념 1·2'의 붙은 '·'는 값 안의 글자다
        line = "- **메타**: 상태=일치 ·파일=`a.py` · 이웃=개념 1·2(정본)"
        self.assertEqual(concepts.meta_fields(line), {"상태": "일치", "파일": "`a.py`", "이웃": "개념 1·2(정본)"})
        self.assertIn("1. 하나 · 파일: a.py\n", concepts.index("## 1. 하나\n" + line + "\n"))

    def test_three_digit_concept_numbers(self):
        # 번호가 두 자리를 넘어도 절·요약표·참조·이웃이 같은 개념이다. 전에는 '## 100.'이 절로 안 읽혀 조용히 사라졌다
        text = ("| # | 개념 | 상태 | 한 줄 |\n|---|---|---|---|\n| 100 | 백 | 미결 | x |\n\n"
                "## 99. 구십구\n- **메타**: 상태=일치 · 이웃=개념 100\n\n## 100. 백\n- **메타**: 상태=일치 · 파일=`b.py` · 이웃=개념 99\n")
        lines = text.splitlines()
        self.assertEqual([n for n, _, _ in concepts.walk(lines)], ["99", "100"])
        self.assertEqual(concepts.table_states(lines), {"100": "미결"})
        self.assertIn("100. 백 · 파일: b.py", concepts.index(text))
        import compiler
        self.assertEqual(compiler.NUM.findall("이웃=개념 100·101"), ["100·101"])
        import notes
        self.assertEqual(notes.NEIGHBOR_GROUP.fullmatch("개념 100").group(1), "100")
        out = subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), "/dev/stdin", "refs"], input=text,
                             capture_output=True, text=True).stdout
        self.assertEqual(sorted(out.split("\n")[:-1]), ["100\t99", "99\t100"])

    def test_dates_years_and_versions_are_not_concept_numbers(self):  # PR #85 리뷰 2와 낮음
        lines = ["## 1. 하나", "## 2026.12.04 회고", "본문", "## 1.2.0 릴리스", "## 1000. 너무 큼", "## 999. 끝"]
        self.assertEqual([n for n, _, _ in concepts.walk(lines)], ["1", "999"])
        self.assertEqual(concepts.REF.findall("개념 2026년판, 개념 3, 2026-12-04"), ["3"])

    def test_middle_dot_inside_backticks_or_before_unknown_word_is_not_a_separator(self):  # PR #85 리뷰 LOW B
        self.assertEqual(concepts.meta_fields("- **메타**: 상태=일치 · 파일=`docs/a ·b.md` · 이웃=없음")["파일"], "`docs/a ·b.md`")
        self.assertEqual(concepts.meta_fields("- **메타**: 상태=낡은 문서 ·README=옛 설명 · 파일=`a.py`"),
                         {"상태": "낡은 문서 ·README=옛 설명", "파일": "`a.py`"})
        self.assertEqual(concepts.meta_files("docs/결정·기록.md, `docs/a ·b.md`"), ["docs/결정·기록.md", "docs/a ·b.md"])
        self.assertEqual(concepts.meta_files("a.py ·b.py"), ["a.py", "b.py"])  # 공백 붙은 '·'는 여전히 나눈다

    def test_meta_and_states_read_every_key_with_one_parser(self):  # PR #85 리뷰 LOW F
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write("| # | 개념 | 상태 |\n|---|---|---|\n| 1 | a | 구현 |\n\n| 크기 | 수 | 비고 |\n|---|---|---|\n| 150 | 4 | 이상한값 |\n\n"
                     "## 1. a\n- **메타**:상태=구현 ·확인=2026-12-04(`abc1234`) ·파일=`a.py` ·이웃=개념 1·2\n")
        try:
            run = lambda cmd: subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), fh.name, cmd],
                                             capture_output=True, text=True, check=True).stdout
            self.assertEqual(run("meta"), "1\ta\t구현\t2026-12-04\tabc1234\ta.py\t개념 1·2\t-\n")
            self.assertEqual(run("states"), "구현\n")   # 본문 표의 '이상한값'은 상태가 아니다
        finally:
            os.unlink(fh.name)

    def test_related_reads_three_digit_numbers(self):  # PR #85 리뷰 LOW D — REL_NUM의 세 자리
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write("## 100. 백\n본문\n")
        try:
            out = subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), fh.name, "related"],
                                 input="+- 관련: 개념 100·101\n", capture_output=True, text=True, check=True).stdout
            self.assertEqual(out, "100\n?\t개념 101(절 없음)\n")
        finally:
            os.unlink(fh.name)

    def test_files_with_and_without_backticks_line_numbers_and_notes(self):
        text = ("## 1. 하나\n- **메타**: 상태=일치 · 파일=`a.py:12`(코드), b/c.py, `a.py` · 이웃=없음\n\n"
                "## 2. 규칙\n- **메타**: 상태=일치 · 파일=없음(규칙 개념) · 이웃=없음\n\n"
                "## 3. 메타 없음\n본문만.\n")
        out = concepts.index(text).splitlines()
        self.assertEqual(out[1:], ["1. 하나 · 파일: a.py, b/c.py", "2. 규칙", "3. 메타 없음"])

    def test_retired_concepts_are_skipped_by_meta_or_table(self):
        text = ("| # | 개념 | 상태 | 한 줄 |\n|---|---|---|---|\n| 2 | 둘 | 폐기됨 | 옛것 |\n\n"
                "## 1. 하나\n- **메타**: 상태=폐기됨(2026-11-01) · 파일=`a.py`\n\n## 2. 둘\n본문.\n\n## 3. 셋\n- **메타**: 상태=일치\n")
        self.assertEqual(concepts.index(text).splitlines()[1:], ["3. 셋"])

    def test_table_without_known_header_is_not_read_and_fenced_headings_are_not_concepts(self):
        text = "| a | b |\n|---|---|\n| 1 | 요약 아님 |\n\n```\n## 9. 예시\n```\n## 1. 하나\n"
        self.assertEqual(concepts.index(text).splitlines()[1:], ["1. 하나"])


class IndexReviewTest(unittest.TestCase):
    """리뷰(11-22)가 잡은 것들."""

    def test_backticked_path_with_comma_line_numbers_stays_whole(self):
        self.assertEqual(concepts.meta_files("`lib/a.py:12,30`,`lib/b.py:1~3` · c.py, `d e.py`(설명)"),
                         ["lib/a.py", "lib/b.py", "c.py", "d e.py"])

    def test_home_paths_are_dropped_like_the_handoff_checker(self):
        import handoff_check
        home = [p for name, p in handoff_check.SECRETS if name == "홈 절대경로"][0]
        for path, private in (("/Users/kim/x.py", True), ("/home/kim/x.py", True), ("/root/x.py", True),
                              ("C:\\Users\\kim\\x.py", True), ("/Users/Shared/x.py", False), ("lib/x.py", False),
                              ("/mnt/c/Users/kim/x.py", True), ("/mnt/c/Users/Public/x.py", False)):
            self.assertEqual(bool(home.search(path)), private, path)  # 검사기와 같은 범위
            self.assertEqual(concepts.meta_files("`%s`" % path), [] if private else [path], path)
        self.assertEqual(concepts.meta_files("`~/notes/a.md`,`src/a.py`"), ["src/a.py"])

    def test_nfd_text_is_normalized(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "## 1. 저장 — 슬롯\n- **메타**: 상태=일치 · 파일=`a.py`\n")
        self.assertIn("1. 저장 — 슬롯 · 파일: a.py", concepts.index(nfd))

    def test_subtitle_needs_spaced_dash_and_retired_needs_first_word(self):
        text = ("## 1. A—B\n- **메타**: 상태=일치\n\n## 2. 둘\n- **메타**: 상태=미결(폐기 검토 중)\n\n"
                "## 3. 셋\n- **메타**: 상태=retired\n\n## 4. 넷\n- **메타**: 상태=폐기됨(2026-11-01, 합침)\n\n## 5. \n본문\n")
        self.assertEqual(concepts.index(text).splitlines()[1:], ["1. A—B", "2. 둘 (미결: 정해지지 않음)"])  # 빈 제목 절도 뺀다. 미결은 첫 낱말로 표시

    def test_huge_map_is_capped_and_fast(self):
        import time
        text = "\n".join("## %d. 개념%d — 설명\n- **메타**: 상태=일치 · 파일=`a%d.py`,`b.py`,`c.py`,`d.py`" % (i, i, i)
                         for i in range(1, 5001))  # 5,000개 + 아래 3,000개 — 상한(INDEX_MAX_CONCEPTS) 밖은 세기만 한다
        text += "\n" + "\n".join("## 9%d. x\n" % (i % 10) for i in range(3000))
        t = time.monotonic()
        out = concepts.index(text)
        self.assertLess(time.monotonic() - t, 2.0)
        self.assertLessEqual(len(out), concepts.INDEX_LIMIT_CHARS)
        self.assertRegex(out.splitlines()[-1], r"^… \d+개 더 — CONCEPTS.md 요약표$")
        n_items = len(list(concepts.walk(text.splitlines())))
        shown = len(out.splitlines()) - 2
        self.assertEqual(int(out.splitlines()[-1].split()[1][:-1]), n_items - shown)  # 상한 밖 개념도 센다
        self.assertGreater(n_items, concepts.INDEX_MAX_CONCEPTS)


class IndexBudgetTest(unittest.TestCase):
    def big_map(self, n):
        parts = []
        for i in range(1, n + 1):
            files = ",".join("`src/mod%02d/file%d.py`" % (i, k) for k in range(4))
            parts.append("## %d. 개념%02d — 이 개념의 한 줄 요약이다 조금 길게\n- **메타**: 상태=일치 · 파일=%s\n" % (i, i, files))
        return "\n".join(parts)

    def test_fits_under_default_limit(self):
        for n in (1, 5, 12, 30):
            out = concepts.index(self.big_map(n))
            self.assertLessEqual(len(out), concepts.INDEX_LIMIT_CHARS, n)
            self.assertTrue(out.startswith(HEAD))

    def test_shrink_order_summaries_then_files_then_concepts(self):
        text = self.big_map(12)
        full = concepts.index(text, 10 ** 6)
        self.assertEqual(full.count("한 줄 요약"), 12)
        # 요약을 뒤쪽부터 뗀다 — 파일 셋은 그대로
        out = concepts.index(text, len(full) - 1)
        self.assertEqual(out.count("한 줄 요약"), 11)
        self.assertNotIn("요약이다", out.splitlines()[-1])
        self.assertEqual(out.count("(+1)"), 12)
        # 요약을 다 뗀 다음에야 파일을 줄인다
        no_sum = concepts.index(text, len(full) - 12 * len(" — 이 개념의 한 줄 요약이다 조금 길게"))
        self.assertEqual((no_sum.count("한 줄 요약"), no_sum.count("(+1)")), (0, 12))
        one = concepts.index(text, len(no_sum) - 1)
        self.assertEqual((one.count("(+1)"), one.count("(+3)")), (11, 1))
        self.assertNotIn("…", one)
        # 파일까지 다 줄여도 안 맞으면 뒤쪽 개념을 빼고 몇 개 더 있는지 말한다
        cut = concepts.index(text, 400)
        self.assertLessEqual(len(cut), 400)
        self.assertNotIn("(+1)", cut)
        lines = cut.splitlines()
        shown = len(lines) - 2
        self.assertEqual(lines[-1], "… %d개 더 — CONCEPTS.md 요약표" % (12 - shown))
        self.assertGreater(shown, 0)

    def test_too_small_for_one_concept_is_empty(self):
        self.assertEqual(concepts.index(self.big_map(3), len(HEAD) + 5), "")
        self.assertEqual(concepts.index(self.big_map(3), 0), "")


class GoneFilesTest(unittest.TestCase):
    """root를 주면 저장소에 있는 파일만 보이고, 지도에 적힌 파일이 없어진 개념에는 표시가 붙는다(실사용: 14개 중 3개가 없는 경로)."""

    def repo(self, *paths):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for p in paths:
            full = os.path.join(d.name, p)
            if p.endswith("/"):
                os.makedirs(full, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w").close()
        return d.name

    def test_without_root_paths_are_not_checked(self):
        self.assertEqual(concepts.index(MAP, root=None), concepts.index(MAP))
        self.assertIn("2. 저장 슬롯 (미결: 정해지지 않음) · 파일: src/save.ts\n", concepts.index(MAP, root=None))

    def test_only_present_files_are_shown_and_counted(self):
        root = self.repo("src/end.ts", "src/score.ts", "src/a.ts", "src/c.ts")   # src/b.ts·src/save.ts는 없다
        self.assertEqual(concepts.index(MAP, root=root).splitlines()[1:], [
            "1. 엔딩 판정 (없는 파일 1개) — 무엇이 결말을 가르는가 · 파일: src/end.ts, src/score.ts, src/a.ts (+1)",
            "2. 저장 슬롯 (미결: 정해지지 않음) (없는 파일 1개)",   # 파일이 모두 없어도 줄은 남고, '파일:'은 없다
        ])

    def test_anchor_after_a_present_file_is_not_gone(self):
        # 검토(12-18): meta_files는 ':12'만 떼고 '#절'은 남긴다 — 그 파일이 있으면 있는 것이다
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=`docs/x.md#sec`,`docs/y.md#sec`\n"
        self.assertEqual(concepts.index(text, root=self.repo("docs/x.md")).splitlines()[1:],
                         ["1. 하나 (없는 파일 1개) · 파일: docs/x.md#sec"])

    def test_path_root_is_the_git_top_of_the_map_folder(self):
        top = self.repo("app/CONCEPTS.md")
        subprocess.run(["git", "init", "-q", top], check=True)
        self.assertEqual(os.path.realpath(concepts.path_root(os.path.join(top, "app"))), os.path.realpath(top))
        plain = self.repo("CONCEPTS.md")   # git이 아니면 그 폴더
        self.assertEqual(concepts.path_root(plain), plain)

    def test_all_present_adds_no_mark(self):
        root = self.repo("src/end.ts", "src/score.ts", "src/a.ts", "src/b.ts", "src/c.ts", "src/save.ts")
        self.assertEqual(concepts.index(MAP, root=root), concepts.index(MAP))

    def test_globs_are_kept_not_guessed(self):
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=`docs/*.md`,`a?.py`,`src/[ab].py`,`gone.py`\n"
        self.assertEqual(concepts.index(text, root=self.repo()).splitlines()[1:],
                         ["1. 하나 (없는 파일 1개) · 파일: docs/*.md, a?.py, src/[ab].py"])

    def test_directory_counts_as_present(self):
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=`lib/`,`hooks`\n"
        self.assertEqual(concepts.index(text, root=self.repo("lib/", "hooks/")).splitlines()[1:], ["1. 하나 · 파일: lib/, hooks"])

    def test_paths_are_relative_to_root(self):
        root = self.repo("docs/x.md")
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=`docs/x.md`,`x.md`\n"
        self.assertEqual(concepts.index(text, root=root).splitlines()[1:], ["1. 하나 (없는 파일 1개) · 파일: docs/x.md"])

    def test_a_failed_check_counts_as_present(self):
        text = "## 1. 하나\n- **메타**: 상태=일치 · 파일=`a.py`\n"
        with mock.patch.object(concepts.os, "stat", side_effect=PermissionError):
            self.assertEqual(concepts.index(text, root=self.repo()).splitlines()[1:], ["1. 하나 · 파일: a.py"])

    def test_mark_survives_shrinking(self):
        names = []
        parts = []
        for i in range(1, 13):
            names += ["src/m%02d/a.py" % i, "src/m%02d/b.py" % i]
            parts.append("## %d. 개념%02d — 이 개념의 한 줄 요약이다 조금 길게\n- **메타**: 상태=일치 · 파일=`src/m%02d/a.py`,"
                         "`src/m%02d/b.py`,`src/m%02d/gone.py`\n" % (i, i, i, i, i))
        out = concepts.index("\n".join(parts), 400, root=self.repo(*names))
        rows = [l for l in out.splitlines()[1:] if not l.startswith("…")]
        self.assertLessEqual(len(out), 400)
        self.assertNotIn("요약이다", out)   # 요약을 다 떼고 파일까지 줄인 단계
        self.assertGreater(len(rows), 0)
        for row in rows:
            self.assertRegex(row, r"^\d+\. 개념\d+ \(없는 파일 1개\) · 파일: src/m\d+/a\.py \(\+1\)$")

    def test_english_mark(self):
        root = self.repo("src/end.ts")
        self.assertEqual(concepts.index(EN_MAP, lang="en", root=root).splitlines()[1:], [
            "1. ending rule (4 files gone) — what decides the ending · files: src/end.ts",
            "2. save slots (undecided: nothing decided yet) (1 file gone)",
            "4. rule only",
        ])

    def test_cli_checks_against_the_repo_root(self):
        # 명령줄도 훅과 같은 색인을 낸다 — 지도가 docs/ 아래 있어도 경로는 저장소 루트 기준이다(lib/lib.sh ROOT, lib/fresh.sh)
        root = self.repo("src/end.ts", "docs/")
        subprocess.run(["git", "init", "-q", root], check=True)
        p = os.path.join(root, "docs", "CONCEPTS.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(MAP)
        out = subprocess.run([sys.executable, os.path.join(HERE, "concepts.py"), p, "index"],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("1. 엔딩 판정 (없는 파일 4개) — 무엇이 결말을 가르는가 · 파일: src/end.ts\n", out)
        self.assertNotIn("src/save.ts", out)


class RealMapTest(unittest.TestCase):
    def test_this_repo_map_first_files_exist(self):
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "CONCEPTS.md"), encoding="utf-8") as f:
            out = concepts.index(f.read())
        self.assertLessEqual(len(out), concepts.INDEX_LIMIT_CHARS)
        firsts = [l.split(" · 파일: ", 1)[1].split(", ")[0].split(" (+")[0] for l in out.splitlines()[1:] if " · 파일: " in l]
        self.assertGreater(len(firsts), 5)
        self.assertEqual([p for p in firsts if not os.path.exists(os.path.join(root, p))], [])


if __name__ == "__main__":
    unittest.main()
