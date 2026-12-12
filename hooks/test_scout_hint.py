#!/usr/bin/env python3
"""hooks/scout-hint.py — 본 대화 맥락이 크고 탐색이 길게 이어지면 정찰 에이전트를 한 줄 알린다(구간마다 한 번, 대화마다 많아야 셋)."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "scout-hint.py")
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import explore  # noqa: E402

READ = ("Read", {"file_path": "a.py"})
EDIT = ("Edit", {"file_path": "a.py"})
TEST = ("Bash", {"command": "python3 -m unittest"})


def line(mid, ctx, tools, side=False):
    return json.dumps({"type": "assistant", "isSidechain": side, "message": {
        "id": mid, "model": "claude-x", "usage": {"input_tokens": 2, "cache_creation_input_tokens": 0, "cache_read_input_tokens": ctx - 2},
        "content": [{"type": "tool_use", "id": f"t{mid}{i}", "name": n, "input": inp} for i, (n, inp) in enumerate(tools)]}})


class ScoutHintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.tr = os.path.join(self.root, "t.jsonl")
        self.lines = []
        self.k = 0

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, tools, n=1, ctx=230_000, side=False):
        for _ in range(n):
            self.k += 1
            self.lines.append(line(f"m{self.k}", ctx, [tools], side))
        with open(self.tr, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")

    def run_hook(self, tool=READ, sid="s1", env=None, agent=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        e.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"),
                 XDG_CONFIG_HOME=os.path.join(self.root, ".config"), BATON_LANG="ko", BATON_OBSERVE="off")
        e.update(env or {})
        data = {"session_id": sid, "transcript_path": self.tr, "tool_name": tool[0], "tool_input": tool[1],
                "hook_event_name": "PostToolUse"}
        if agent:
            data["agent_id"] = agent
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True, env=e, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def test_fires_past_the_streak_with_a_large_context(self):
        self.add(EDIT)
        self.add(READ, 5)
        self.assertEqual(self.run_hook(), "")  # 다섯 번은 아직
        self.add(READ)
        out = self.run_hook()
        self.assertIn("탐색 호출이 6번 이어졌고", out)
        self.assertIn("약 23만 토큰", out)
        self.assertIn("baton:scout", out)

    def test_quiet_under_the_context_threshold_and_follows_the_setting(self):
        self.add(READ, 8, ctx=150_000)
        self.assertEqual(self.run_hook(), "")
        self.assertIn("8번", self.run_hook(env={"BATON_SCOUT_TOKENS": "100000"}))
        self.assertIn("8번", self.run_hook(sid="s2", env={"BATON_SCOUT_TOKENS": "100000", "BATON_SCOUT_STREAK": "7"}))
        self.assertEqual(self.run_hook(sid="s3", env={"BATON_SCOUT_TOKENS": "100000", "BATON_SCOUT_STREAK": "8"}), "")

    def test_once_per_streak_again_after_a_break_and_at_most_three(self):
        self.add(READ, 6)
        self.assertTrue(self.run_hook())
        self.add(READ)
        self.assertEqual(self.run_hook(), "")  # 같은 구간
        for _ in range(3):
            self.add(TEST)  # 탐색 아닌 호출이 구간을 끊는다
            self.add(READ, 6)
            fired = self.run_hook()
        self.assertEqual(fired, "")  # 넷째 구간은 대화 상한(3)에 걸린다
        self.assertEqual(len(os.listdir(os.path.join(self.root, ".cache", "baton", "scout", "s1"))), 3)

    def test_quiet_inside_a_subagent_on_a_non_exploring_call_and_when_off(self):
        self.add(READ, 7)
        self.assertEqual(self.run_hook(agent="a1"), "")
        self.assertEqual(self.run_hook(tool=TEST), "")
        self.assertEqual(self.run_hook(env={"BATON_SCOUT_HINT": "off"}), "")
        self.assertTrue(self.run_hook())

    def test_subagent_lines_in_the_transcript_do_not_count_or_break(self):
        self.add(READ, 3)
        self.add(EDIT, 2, side=True)
        self.add(READ, 3)
        self.assertIn("6번", self.run_hook())

    def test_english(self):
        self.add(READ, 6)
        self.assertIn("6 exploring calls in a row", self.run_hook(env={"BATON_LANG": "en"}))

    def test_unreadable_transcript_is_quiet(self):
        self.tr = os.path.join(self.root, "missing.jsonl")
        self.assertEqual(self.run_hook(), "")


class StreakTest(unittest.TestCase):
    def test_counts_back_to_the_first_non_exploring_call(self):
        rows = [("a", 1, [EDIT]), ("b", 2, [READ]), ("c", 3, [READ, ("Grep", {})]), ("d", 4, [READ])]
        self.assertEqual(explore.streak(rows), (3, "b", 4))
        self.assertEqual(explore.streak(rows + [("e", 5, [])]), (0, None, 5))  # 도구 없는 답도 끊는다
        self.assertEqual(explore.streak([]), (0, None, 0))


if __name__ == "__main__":
    unittest.main()
