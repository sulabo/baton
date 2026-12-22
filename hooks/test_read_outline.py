#!/usr/bin/env python3
"""hooks/read-outline.py — 큰 파일을 대화에서 처음 통째로 읽으려 하면 그 한 번을 막고 목차(줄 번호)를 보인다. 같은 호출을 다시 하면 통과."""
import json, os, re, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "read-outline.py")
FILL = "filler text " * 10  # 120자 한 줄


def big_md(sections=("Install", "Usage", "Hooks"), per=60):
    """# Guide(1줄) 뒤에 절마다 제목 한 줄 + 채움 줄 per개. 2만 자를 넘는다. 채움 줄 둘은 소제목이라 목차 항목당 3,000자를 넘지 않는다."""
    lines = ["# Guide"]
    for name in sections:
        body = [FILL] * per
        for i in (per // 3, 2 * per // 3):
            body[i] = "### more"
        lines += ["## " + name] + body
    return "\n".join(lines) + "\n"


import importlib.util
_spec = importlib.util.spec_from_file_location("read_outline_hook", HOOK)
ro = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ro)


class OutlineTest(unittest.TestCase):
    def test_a_fence_closes_only_on_its_own_kind(self):  # 짝이 안 맞는 울타리 하나가 뒤 목차를 지우지 않는다
        got = ro.outline("# A\n```\n~~~\n```\n## B\n## C\n", ".md")
        self.assertEqual([n for n, _ in got], [1, 5, 6])
        got = ro.outline("````md\n```\n# not\n```\n````\n## B\n", ".md")
        self.assertEqual(got, [(6, "## B")])

    def test_a_byte_order_mark_does_not_hide_line_one(self):
        self.assertEqual(ro.outline("\ufeff# T\n## a\n## b\n", ".md"), [(1, "# T"), (2, "## a"), (3, "## b")])

    def test_the_message_says_it_is_not_an_error(self):  # Claude Code는 거절 이유를 "hook error" 머리말로 보인다
        for lang, word in (("ko", "오류"), ("en", "not an error")):
            self.assertIn(word, ro.message(lang, "a.md", "x" * 30000, [(1, "# a")]))


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text, root=None):
        p = os.path.join(root or self.root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_hook(self, inp, sid="s1", env=None, agent=None, tool="Read", cwd=None):
        """막았으면 그 이유 글, 통과시켰으면 ""."""
        self.n += 1
        e = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        e.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"),
                 XDG_CONFIG_HOME=os.path.join(self.root, ".config"), BATON_LANG="ko",
                 BATON_LOG=os.path.join(self.root, "runs.jsonl"))
        e.update(env or {})
        data = {"session_id": sid, "tool_name": tool, "tool_input": inp, "tool_use_id": f"toolu_{self.n}",
                "hook_event_name": "PreToolUse", "cwd": cwd or self.root}
        if agent:
            data["agent_id"] = agent
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True, env=e,
                           cwd=cwd or self.root, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return ""
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        return out["permissionDecisionReason"]

    def read(self, path, **kw):
        return dict(file_path=path, **kw)

    def entry(self, out, line, text):
        return re.search(r"^\s*%d\s+%s$" % (line, re.escape(text)), out, re.M)

    def test_first_whole_read_of_a_big_markdown_shows_its_outline(self):
        text = big_md()
        p = self.write("docs/guide.md", text)
        out = self.run_hook(self.read(p))
        self.assertIn("docs/guide.md", out)
        self.assertNotIn(self.root, out)  # 저장소 기준 경로만
        self.assertIn(f"{len(text):,}자", out)
        self.assertIn("offset", out)
        for line, head in ((1, "# Guide"), (2, "## Install"), (63, "## Usage"), (124, "## Hooks")):
            self.assertTrue(self.entry(out, line, head), (line, head, out))
            self.assertEqual(text.split("\n")[line - 1], head)  # 줄 번호가 파일의 실제 줄

    def test_the_same_call_again_goes_through(self):
        p = self.write("guide.md", big_md())
        self.assertTrue(self.run_hook(self.read(p)))
        self.assertEqual(self.run_hook(self.read(p)), "")
        self.assertEqual(self.run_hook(self.read(p)), "")

    def test_partial_reads_go_through_and_keep_the_one_outline(self):
        p = self.write("guide.md", big_md())
        for kw in ({"offset": 60}, {"limit": 40}, {"offset": 1, "limit": 10}, {"pages": "1-2"}):
            self.assertEqual(self.run_hook(self.read(p, **kw)), "", kw)
        self.assertTrue(self.run_hook(self.read(p, offset=None, limit=None)))  # 값이 없는 키는 통째 읽기

    def sized(self, name, chars, n):
        """정확히 chars자, 목차 항목 n개인 마크다운."""
        head = "## s\n" * n
        p = self.write(name, head + "x" * (chars - len(head)))
        return p

    def left_nothing(self):  # 표지도 로그도 없다
        marks = [f for _, _, fs in os.walk(os.path.join(self.root, ".cache", "baton", "read-outline")) for f in fs]
        self.assertEqual(marks, [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "runs.jsonl")))

    def test_allow_large_goes_through_and_keeps_the_one_outline(self):
        p = self.write("guide.md", big_md())
        self.assertEqual(self.run_hook(self.read(p, allow_large=True)), "")
        self.left_nothing()
        self.assertTrue(self.run_hook(self.read(p)))  # 표시 없이 부르면 그때 한 번 막는다

    def test_only_a_true_allow_large_goes_through(self):
        p = self.write("guide.md", big_md())
        for i, value in enumerate((False, None, "true", 1)):
            self.assertTrue(self.run_hook(self.read(p, allow_large=value), sid=f"s{i}"), value)

    def test_a_sparse_outline_goes_through(self):  # 절 하나가 평균 3,000자를 넘으면 고를 게 없다
        self.assertEqual(self.run_hook(self.read(self.sized("sparse.md", 40_000, 5))), "")
        self.left_nothing()

    def test_a_dense_outline_of_the_same_size_blocks(self):
        self.assertTrue(self.run_hook(self.read(self.sized("dense.md", 40_000, 20))))

    def test_the_sparse_line_is_over_3000_characters_an_entry(self):
        self.assertTrue(self.run_hook(self.read(self.sized("at.md", 24_000, 8))))
        self.assertEqual(self.run_hook(self.read(self.sized("over.md", 24_001, 8))), "")

    def test_the_sparse_line_counts_characters_not_bytes(self):  # 한글은 바이트가 글자의 약 3배다
        text = "".join("## 절\n" + "가" * 2_990 + "\n" for _ in range(8))
        self.assertTrue(self.run_hook(self.read(self.write("korean.md", text))))

    def test_python_outline(self):
        body = [FILL.replace("filler", "# filler")] * 180
        lines = ["import os", "class Box:", "    def size(self):", "        def inner():", "            pass",
                 "async def fetch():", "    pass", "def main():"] + body
        for i in range(30, len(lines), 30):  # 목차 항목당 3,000자를 넘지 않게
            lines[i] = "def extra():"
        text = "\n".join(lines) + "\n"
        p = self.write("lib/box.py", text)
        out = self.run_hook(self.read(p))
        for line, head in ((2, "class Box:"), (3, "def size(self):"), (6, "async def fetch():"), (8, "def main():")):
            self.assertTrue(self.entry(out, line, head), (line, head, out))
        self.assertNotIn("inner", out)  # 두 단계 들여 쓴 정의는 목차에 넣지 않는다

    def test_headings_inside_code_fences_are_not_listed(self):
        text = big_md().replace("## Usage\n", "## Usage\n```sh\n# not a heading\n```\n", 1)
        out = self.run_hook(self.read(self.write("guide.md", text)))
        self.assertTrue(out)
        self.assertNotIn("not a heading", out)
        self.assertTrue(self.entry(out, 127, "## Hooks"))  # 울타리 세 줄만큼 밀린 실제 줄

    def test_small_files_go_through(self):
        self.assertEqual(self.run_hook(self.read(self.write("small.md", big_md(per=10)))), "")

    def test_files_over_the_read_limit_go_through(self):  # 256KB 넘는 파일은 Claude Code Read가 스스로 거절한다
        self.assertEqual(self.run_hook(self.read(self.write("huge.md", big_md(sections=["S"] * 40)))), "")

    def test_files_outside_the_repo_go_through(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(self.run_hook(self.read(self.write("guide.md", big_md(), root=other))), "")

    def test_files_without_an_outline_go_through(self):
        self.assertEqual(self.run_hook(self.read(self.write("notes.txt", big_md()))), "")
        few = "# Only\n## Two\n" + (FILL + "\n") * 200
        self.assertEqual(self.run_hook(self.read(self.write("few.md", few))), "")  # 목차 두 줄로는 고를 게 없다
        self.assertEqual(self.run_hook(self.read(os.path.join(self.root, "missing.md"))), "")

    def test_other_tools_go_through(self):
        p = self.write("guide.md", big_md())
        self.assertEqual(self.run_hook(self.read(p), tool="Edit"), "")
        self.assertTrue(self.run_hook(self.read(p)))  # Edit가 한 번을 써 버리지 않는다

    def test_long_outlines_are_cut_and_say_how_many_were_left_out(self):
        lines = ["# Big"]
        for i in range(1, 100):
            lines += [f"## Part {i}", FILL, FILL]
        out = self.run_hook(self.read(self.write("big.md", "\n".join(lines) + "\n")))
        listed = re.findall(r"^\s*\d+\s+#", out, re.M)
        self.assertEqual(len(listed), 80)
        self.assertRegex(out.splitlines()[-1], r"(?<!\d)20(?!\d)")
        self.assertLess(len(out), 5000)

    def test_sessions_and_subagents_each_get_one(self):
        p = self.write("guide.md", big_md())
        self.assertTrue(self.run_hook(self.read(p), sid="s1"))
        self.assertTrue(self.run_hook(self.read(p), sid="s2"))
        self.assertTrue(self.run_hook(self.read(p), sid="s1", agent="agent1"))
        self.assertEqual(self.run_hook(self.read(p), sid="s1", agent="agent1"), "")
        self.assertEqual(self.run_hook(self.read(p), sid="s1"), "")

    def test_a_worktree_outside_the_project_folder(self):
        wt = os.path.join(self.root, "wt")
        os.makedirs(wt)
        subprocess.run(["git", "init", "-q", wt], check=True)
        p = self.write("guide.md", big_md(), root=wt)
        out = self.run_hook(self.read(p), cwd=wt, env={"CLAUDE_PROJECT_DIR": os.path.join(self.root, "proj")})
        self.assertIn("`guide.md`", out)

    def test_switch_off(self):
        p = self.write("guide.md", big_md())
        self.assertEqual(self.run_hook(self.read(p), env={"BATON_READ_OUTLINE": "off"}), "")

    def test_english(self):
        out = self.run_hook(self.read(self.write("guide.md", big_md())), env={"BATON_LANG": "en"})
        self.assertIn("offset", out)
        self.assertIn("same call again", out)
        self.assertNotIn("자", out)

    def test_logs_the_outline_without_the_path(self):
        text = big_md()
        self.run_hook(self.read(self.write("secret-plan.md", text)))
        with open(os.path.join(self.root, "runs.jsonl"), encoding="utf-8") as f:
            raw = f.read()
        rows = [json.loads(l) for l in raw.splitlines()]
        self.assertEqual([r["event"] for r in rows], ["read_outline"])
        self.assertEqual((rows[0]["session_id"], rows[0]["chars"], rows[0]["entries"], rows[0]["ext"], rows[0]["subagent"]),
                         ("s1", len(text), 10, ".md", False))
        self.assertNotIn("secret-plan", raw)  # 경로·내용은 남기지 않는다

    def test_bad_input_is_silent(self):
        for raw in ("", "[]", "{", json.dumps({"tool_name": "Read", "session_id": "../x"}),
                    json.dumps({"tool_name": "Read", "tool_input": {"file_path": 3}, "session_id": "s"})):
            r = subprocess.run([sys.executable, HOOK], input=raw, capture_output=True, text=True, timeout=20,
                               env={**os.environ, "XDG_CACHE_HOME": os.path.join(self.root, ".cache")})
            self.assertEqual((r.returncode, r.stdout), (0, ""), raw)


if __name__ == "__main__":
    unittest.main()
