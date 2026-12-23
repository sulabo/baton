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


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.tr = os.path.join(self.root, "t.jsonl")
        self.lines = [line("m0", 230_000, [EDIT])]  # 구간을 연 끊는 호출 — 기록에 보여야 알린다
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



class ScoutHintTest(Base):
    def test_quiet_calls_skip_heavy_modules(self):
        # Bash·Read마다 돈다 — 탐색이 아니면 설정을, 어느 때도 개념 지도 모듈(rules·concepts)을 부르지 않는다
        self.add(READ, 2)
        code = ("import runpy, sys\nrunpy.run_path(sys.argv[1], run_name='__main__')\n"
                "print(','.join(m for m in ('config', 'concepts', 'rules') if m in sys.modules))")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"))
        for (tool, inp), want in ((TEST, ""), (READ, "config")):
            with self.subTest(tool=tool):
                data = {"session_id": "s1", "transcript_path": self.tr, "tool_name": tool, "tool_input": inp}
                r = subprocess.run([sys.executable, "-c", code, HOOK], input=json.dumps(data), capture_output=True, text=True, env=env)
                self.assertEqual((r.stdout.strip(), r.stderr), (want, ""))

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
        for v in ("100_000", "+100000", "999", "x", ""):  # 진단이 "쓰이지 않는다"고 하는 값이면 기본 20만
            self.assertEqual(self.run_hook(sid="s4", env={"BATON_SCOUT_TOKENS": v}), "", v)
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

    def test_no_visible_start_is_quiet(self):
        self.lines = []
        self.add(READ, 7)  # 끊는 호출이 기록에 없다 — 구간이 어디서 시작했는지 모른다
        self.assertEqual(self.run_hook(), "")

    def test_unreadable_transcript_is_quiet(self):
        self.tr = os.path.join(self.root, "missing.jsonl")
        self.assertEqual(self.run_hook(), "")


class TranscriptShapeTest(Base):
    """실제 Claude Code 기록 모양(리뷰 12-12): 한 호출이 thinking 줄·tool_use 줄로 나뉘고, 도구 결과가 크다."""

    def raw(self, obj):
        self.lines.append(json.dumps(obj))

    def call(self, mid, ctx, tools, model="claude-x"):
        u = {"input_tokens": 2, "cache_creation_input_tokens": 0, "cache_read_input_tokens": ctx - 2}
        self.raw({"type": "assistant", "message": {"id": mid, "model": model, "usage": u, "content": [{"type": "thinking", "thinking": "…"}]}})
        self.raw({"type": "assistant", "message": {"id": mid, "model": model, "usage": u,
                  "content": [{"type": "tool_use", "id": f"t{mid}", "name": n, "input": i} for n, i in tools]}})

    def result(self, size):
        self.raw({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "x" * size}]}})

    def flush(self):
        with open(self.tr, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")

    def test_a_call_split_over_lines_is_one_exploring_call(self):
        self.lines = []
        self.call("e", 230_000, [EDIT])
        for k in range(6):
            self.call(f"r{k}", 230_000, [READ])
        self.flush()
        self.assertIn("6번", self.run_hook())

    def test_large_results_fire_once_per_run(self):
        # 리뷰 재현: 결과가 80KB면 꼬리 창이 밀릴 때마다 구간 시작이 바뀌어 세 번 울렸고, 100KB 이상이면 한 번도 안 울렸다
        self.lines = []
        self.call("e", 230_000, [EDIT])
        fired = []
        for k in range(14):
            self.call(f"r{k}", 230_000, [READ])
            self.result(100_000)  # 512KB 꼬리에 끊는 호출이 안 보여 넓혀 읽는 길도 탄다
            self.flush()
            fired.append(bool(self.run_hook()))
        self.assertEqual(fired.count(True), 1)
        self.assertTrue(fired[5])

    def test_context_is_the_last_call_and_synthetic_lines_are_skipped(self):
        self.lines = []
        self.call("e", 380_000, [EDIT])
        for k in range(6):
            self.call(f"r{k}", 380_000 if k < 3 else 90_000, [READ])  # 압축 뒤 맥락이 줄었다
        self.flush()
        self.assertEqual(self.run_hook(), "")
        self.lines = []
        self.call("e", 230_000, [EDIT])
        for k in range(6):
            self.call(f"r{k}", 230_000, [READ])
        self.call("s", 230_000, [TEST], model="<synthetic>")  # 합성 줄은 구간을 끊지 않는다
        self.flush()
        self.assertIn("6번", self.run_hook(sid="s2"))


class StreakTest(unittest.TestCase):
    def test_counts_back_to_the_first_non_exploring_call(self):
        rows = [("a", 1, [EDIT]), ("b", 2, [READ]), ("c", 3, [READ, ("Grep", {})]), ("d", 4, [READ])]
        self.assertEqual(explore.streak(rows), (3, "a", 4))  # 구간을 연 끊는 호출의 id
        self.assertEqual(explore.streak(rows + [("e", 5, [])]), (0, "e", 5))  # 도구 없는 답도 끊는다
        self.assertEqual(explore.streak(rows[1:]), (3, None, 4))  # 끊는 호출이 꼬리 밖 — 시작을 모른다
        self.assertEqual(explore.streak([]), (0, None, 0))


class QuotedTest(unittest.TestCase):
    """따옴표 묶음 찾기(explore.QUOTED) — 정규식과 같은 답, 길이에 비례하는 시간. 정규식만 쓰면 `\\"` 3만 개에 26초였다(리뷰 12-23)."""

    def test_same_answer_as_the_pattern(self):
        import itertools
        up = lambda m: m.group(0).upper()
        for n in range(8):
            for parts in itertools.product(("'", '"', "\\", "a", "\n"), repeat=n):
                s = "".join(parts)
                self.assertEqual([m.span() for m in explore.QUOTED.finditer(s)], [m.span() for m in explore.QUOTED.PAT.finditer(s)], repr(s))
                self.assertEqual(explore.QUOTED.sub(up, s), explore.QUOTED.PAT.sub(up, s), repr(s))

    def test_unpaired_quotes_are_fast(self):
        import time
        t = time.monotonic()
        self.assertTrue(explore.is_explore("Bash", {"command": "cat a " + '\\"' * 100_000}))
        self.assertLess(time.monotonic() - t, 1.0)


if __name__ == "__main__":
    unittest.main()
