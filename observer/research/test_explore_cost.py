import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explore_cost as ec


def call(mid, ctx, *tools):
    content = [{"type": "tool_use", "name": n, "input": i} for n, i in tools]
    return {"type": "assistant", "message": {"id": mid, "usage": {"input_tokens": ctx}, "content": content}}


def bash(cmd):
    return ("Bash", {"command": cmd})


class ExploreTest(unittest.TestCase):
    def test_read_tools_and_read_commands_are_exploration(self):
        self.assertTrue(ec.is_explore("Read", {}))
        self.assertTrue(ec.is_explore("Grep", {}))
        self.assertTrue(ec.is_explore(*bash("cd lib && rtk proxy git log --oneline -5 | head")))
        self.assertTrue(ec.is_explore(*bash("ls -la; cat a.py")))
        self.assertTrue(ec.is_explore(*bash("cd x && ls -d dist 2>/dev/null; git status 2>&1 | head")))
        self.assertTrue(ec.is_explore(*bash("/usr/bin/grep -rn x lib | head; echo ---; cat a")))
        self.assertTrue(ec.is_explore(*bash('grep -n -E "a|b>c" f.md')))  # 따옴표 안의 | 와 > 는 명령이 아니다

    def test_anything_else_is_not(self):
        self.assertFalse(ec.is_explore(*bash("python3 -m unittest")))
        self.assertFalse(ec.is_explore(*bash("cat a.py && npm test")))
        self.assertFalse(ec.is_explore(*bash("git commit -m x")))
        self.assertFalse(ec.is_explore(*bash("cat > out.txt <<EOF\nx\nEOF")))
        self.assertFalse(ec.is_explore(*bash("grep x a >> b.txt")))
        self.assertFalse(ec.is_explore(*bash("python3 - <<'EOF'\nprint(1)\nEOF")))  # 정의 목록에 없는 명령은 세지 않는다
        self.assertFalse(ec.is_explore("Edit", {}))

    def test_segment_stops_at_first_edit_and_counts_growth(self):
        rows = [
            call("a", 1000, ("Read", {})),           # +500 탐색
            call("b", 1500, bash("grep -rn x .")),   # +2000 탐색
            call("b", 1500),                         # 같은 호출의 다른 줄
            call("c", 3500, bash("pytest")),         # 탐색 아님
            call("d", 3600, ("Edit", {})),           # 첫 수정 — 여기서 멈춤
            call("e", 9000, ("Read", {})),           # 수정 뒤라 안 셈
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n{broken\n")
        try:
            self.assertEqual(ec.segment(f.name), (2, 2500))
        finally:
            os.unlink(f.name)

    def test_calls_reads_main_thread_or_subagent_lines_not_both(self):
        rows = [call("a", 1000, ("Read", {})), dict(call("s", 50, ("Edit", {})), isSidechain=True), call("b", 1500, ("Edit", {}))]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        try:
            self.assertEqual([c for c, _ in ec.calls(f.name)], [1000, 1500])
            self.assertEqual([c for c, _ in ec.calls(f.name, side=True)], [50])
            self.assertEqual(ec.segment(f.name), (1, 500))  # 서브에이전트의 수정은 본선의 첫 수정이 아니다
        finally:
            os.unlink(f.name)
        self.assertIsNone(ec.calls(f.name))
        self.assertIsNone(ec.segment(f.name))

    def test_no_edit_is_none(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write(json.dumps(call("a", 1000, ("Read", {}))) + "\n")
        try:
            self.assertIsNone(ec.segment(f.name))
        finally:
            os.unlink(f.name)

    def test_by_repo_summarises_each_repo_so_a_mix_shift_shows(self):
        lines = ec.by_repo([("b", (2, 5)), ("a", (1, 10)), ("a", (3, 30))])
        self.assertEqual(lines, ["a: 세션 2개 · 탐색 토큰 중앙값 20 · 탐색 호출 중앙값 2 · 탐색 10개 이상 0/2",
                                 "b: 세션 1개 · 탐색 토큰 중앙값 5 · 탐색 호출 중앙값 2 · 탐색 10개 이상 0/1"])


if __name__ == "__main__":
    unittest.main()
