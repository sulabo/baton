import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import area


def bash(cmd):
    return ("Bash", {"command": cmd})


def read(path):
    return ("Read", {"file_path": path})


class AreaTest(unittest.TestCase):
    def test_category_takes_the_first_match(self):
        self.assertEqual(area.category([]), area.TALK)
        self.assertEqual(area.category([read("a"), ("Edit", {})]), area.EDIT)
        self.assertEqual(area.category([("Agent", {}), bash("ls")]), area.AGENT)
        self.assertEqual(area.category([("Skill", {})]), area.SKILL)
        self.assertEqual(area.category([read("a"), bash("git log | head")]), area.EXPLORE)
        self.assertEqual(area.category([read("a"), bash("pytest")]), area.RUN)  # 읽기가 섞여도 전부 탐색이 아니면 실행
        self.assertEqual(area.category([("mcp__figma__get", {}), bash("pytest")]), area.MCP)
        self.assertEqual(area.category([("TodoWrite", {})]), area.OTHER)
        self.assertEqual(area.category([(None, None)]), area.OTHER)

    def test_segments_split_where_context_halves(self):
        self.assertEqual(area.segments([100, 200, 99, 150]), [(0, 2), (2, 4)])
        self.assertEqual(area.segments([100, 200, 100, 150]), [(0, 4)])  # 딱 절반은 압축이 아니다
        self.assertEqual(area.segments([100]), [(0, 1)])

    def test_breakdown_weights_growth_by_calls_left(self):
        rows = [
            (1000, [read("a")]),       # +500, 남은 호출 3 → 탐색(수정 전) 1500
            (1500, [bash("pytest")]),  # +20000, 남은 호출 2 → 실행 40000, 큰 호출
            (21500, [("Edit", {})]),   # 줄어듦 → 0
            (21000, [read("a")]),      # 구간 끝 — 다시 읽기만 센다
            (5000, []),                # 압축 뒤: 요약 5000×2, 대화 +1000×1
            (6000, [read("b")]),
        ]
        r = area.breakdown(rows)
        self.assertEqual(dict(r["area"]), {area.START: 4000, area.EXPLORE: 1500, area.RUN: 40000, area.EDIT: 0,
                                           area.SUMMARY: 10000, area.TALK: 1000})
        self.assertEqual((r["pre"], r["post"], r["big"]), (1500, 0, 40000))
        self.assertEqual((r["reads"], r["rereads"]), (3, 1))

    def test_exploration_after_the_first_edit_is_counted_apart(self):
        r = area.breakdown([(100, [("Write", {})]), (100, [("Grep", {})]), (400, [])])
        self.assertEqual((r["pre"], r["post"]), (0, 300))

    def test_area_adds_up_to_context_sum_when_context_only_grows(self):
        rows = [(100, [read("a")]), (250, []), (400, [bash("make")]), (900, [])]
        self.assertEqual(sum(area.breakdown(rows)["area"].values()), sum(c for c, _ in rows))

    def test_subagents_are_read_from_the_session_folder(self):
        def line(mid, ctx, side):
            return json.dumps({"type": "assistant", "isSidechain": side, "message": {"id": mid, "usage": {"input_tokens": ctx}, "content": []}})
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "s[1]", "subagents"))  # 폴더 이름의 대괄호가 glob 무늬로 읽히면 안 된다
            with open(os.path.join(d, "s[1]", "subagents", "agent-a.jsonl"), "w") as f:
                f.write(line("x", 500, True) + "\n" + line("y", 700, True) + "\n" + line("m", 9999, False) + "\n")
            open(os.path.join(d, "s[1]", "subagents", "agent-b.jsonl"), "w").close()  # 빈 기록은 세지 않는다
            self.assertEqual(area.subagents(os.path.join(d, "s[1].jsonl")), [(500, 2, 1200)])
            self.assertEqual(area.subagents(os.path.join(d, "none.jsonl")), [])
        self.assertIn("0개", area.sub_report([], 100)[0])
        self.assertIn("본선 2,400M의 50%", area.sub_report([(500e6, 2, 1200e6)], 2400e6)[1])
        self.assertIn("몫 83%", area.sub_report([(500, 2, 1200)], 2400)[1])

    def test_report_says_nothing_to_count_instead_of_zero(self):
        self.assertIn("셀 것이 없다", area.report([])[0])
        lines = area.report([area.breakdown([(100, [read("a")]), (300, [])])])
        self.assertTrue(any("50.0%" in l for l in lines))  # 시작 맥락 200, 탐색 200
        self.assertTrue(any("Read 1번" in l and "%" in l for l in lines))


if __name__ == "__main__":
    unittest.main()
