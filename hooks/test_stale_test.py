#!/usr/bin/env python3
"""hooks/stale-test.py — 테스트가 통과한 뒤 파일을 고치면, 그 통과가 고치기 전 결과라고 AI에게 한 줄 알린다(통과 한 번에 한 번)."""
import importlib.util, json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "stale-test.py")
_spec = importlib.util.spec_from_file_location("stale_test_hook", HOOK)
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)

PASS = ("Bash", {"command": "python3 -m pytest -q"})


class TestCommandTest(unittest.TestCase):
    def test_runners(self):
        for c in ("pytest", "pytest -q tests/", "python3 -m pytest -x", "python -m unittest discover", "py.test",
                  "cd lib && python3 -m unittest test_rules", "FOO=1 npm test", "npm run test -- --watch=false", "pnpm test",
                  "yarn test", "bun test", "go test ./...", "cargo test", "make test", "make check", "npx vitest run",
                  "npx jest", "uv run pytest", "timeout 60 pytest", "rtk pytest", "python3 hooks/test_scout_hint.py",
                  "python3 -I tools/test_site.py -v", "bash -c 'pytest -q'", "mvn test", "./gradlew test", "swift test",
                  "dotnet test", "rspec", "npm run test:unit", "make -C sub test", "bash -lc \"pytest -q\"", "bundle exec rspec spec/a_spec.rb", "tox -e py312", "deno test"):
            self.assertTrue(st.is_test(c), c)

    def test_not_runners(self):
        for c in ("grep -n pytest README.md", "cat hooks/test_scout_hint.py", "echo npm test", "git log --grep test",
                  "ls tests", "pip install pytest", 'git commit -m "chore: bump (jest 29)"', 'git commit -m "fix\n\npytest now passes"',
                  'echo "done; pytest ok"', "pytest --collect-only -q", "cargo test --no-run", "make checkout", "npm install", "sed -n 1,5p test_a.py", "vim test_a.py", ""):
            self.assertFalse(st.is_test(c), c)

    def test_shell_writes(self):
        root = "/r"
        for c in ("sed -i '' 's/a/b/' a.py", "perl -pi -e 's/a/b/' a.py", "cat > a.py <<'EOF'\nx = 1 > 0\nEOF",
                  "echo x >> lib/a.py", "printf x | tee a.txt", "git checkout -- a.py", "git restore a.py",
                  "git stash pop", "git stash", "git apply p.diff", "patch -p1 < p.diff", "echo x > /r/a.py"):
            self.assertTrue(st.writes(c, root), c)
        for c in ("python3 - <<'EOF'\nif a > b: pass\nEOF", "echo x > /tmp/y", "ls 2>/dev/null", "pytest 2>&1 | tail",
                  "grep 'a > b' x", "git status", "git log", "echo x > /private/tmp/s/out.txt", "git checkout -b feat", "git switch -c x", "cmd 2> err.log", "cat a.py",
                  "cat > HANDOFF.md <<'EOF'\nx\nEOF", "echo x > /other/a.py", ""):
            self.assertFalse(st.writes(c, root), c)


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, tool, sid="s1", env=None, agent=None, event="PostToolUse", cwd=None):
        self.n += 1
        e = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        e.update(CLAUDE_PROJECT_DIR=self.root, XDG_CACHE_HOME=os.path.join(self.root, ".cache"),
                 XDG_CONFIG_HOME=os.path.join(self.root, ".config"), BATON_LANG="ko",
                 BATON_LOG=os.path.join(self.root, "runs.jsonl"))
        e.update(env or {})
        data = {"session_id": sid, "tool_name": tool[0], "tool_input": tool[1], "tool_use_id": f"toolu_{self.n}",
                "hook_event_name": event, "cwd": cwd or self.root}
        if agent:
            data["agent_id"] = agent
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True, env=e,
                           cwd=cwd or self.root, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return ""
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        return out["additionalContext"]

    def edit(self, name="a.py"):
        return ("Edit", {"file_path": os.path.join(self.root, name)})

    def test_edit_after_a_pass_is_told_once(self):
        self.assertEqual(self.run_hook(PASS), "")
        out = self.run_hook(self.edit())
        self.assertIn("python3 -m pytest -q", out)
        self.assertIn("다시 돌린다", out)
        self.assertEqual(self.run_hook(self.edit("b.py")), "")  # 같은 통과에는 한 번만

    def test_a_new_pass_arms_it_again(self):
        self.run_hook(PASS)
        self.assertTrue(self.run_hook(self.edit()))
        self.run_hook(PASS)
        self.assertTrue(self.run_hook(("Write", {"file_path": os.path.join(self.root, "c.py")})))

    def test_no_pass_no_notice(self):
        self.assertEqual(self.run_hook(self.edit()), "")
        self.run_hook(("Bash", {"command": "ls"}))
        self.assertEqual(self.run_hook(self.edit()), "")

    def test_failed_or_background_runs_are_not_a_pass(self):
        self.run_hook(PASS, event="PostToolUseFailure")
        self.run_hook(("Bash", {"command": "pytest", "run_in_background": True}))
        self.assertEqual(self.run_hook(self.edit()), "")

    def test_handoff_and_outside_files_do_not_count(self):
        self.run_hook(PASS)
        self.assertEqual(self.run_hook(self.edit("HANDOFF.md")), "")
        self.assertEqual(self.run_hook(("Edit", {"file_path": "/elsewhere/notes.md"})), "")
        self.assertEqual(self.run_hook(("Bash", {"command": "cat > HANDOFF.md <<'EOF'\nx\nEOF"})), "")
        self.assertTrue(self.run_hook(self.edit()))  # 아직 알리지 않았으니 코드 수정에는 알린다

    def test_shell_edit_after_a_pass(self):
        self.run_hook(PASS)
        self.assertEqual(self.run_hook(("Bash", {"command": "python3 - <<'EOF'\nprint(1 > 0)\nEOF"})), "")
        self.assertTrue(self.run_hook(("Bash", {"command": "sed -i '' 's/a/b/' a.py"})))

    def test_a_test_command_that_also_writes_is_a_pass(self):
        self.run_hook(("Bash", {"command": "pytest -q > out.txt"}))
        self.assertTrue(self.run_hook(self.edit()))

    def test_subagents_are_kept_apart(self):
        self.run_hook(PASS, agent="agent1")
        self.assertEqual(self.run_hook(self.edit()), "")
        self.assertTrue(self.run_hook(self.edit(), agent="agent1"))

    def test_a_worktree_outside_the_project_folder(self):
        wt = os.path.join(self.root, "wt")
        os.makedirs(wt)
        subprocess.run(["git", "init", "-q", wt], check=True)
        self.run_hook(PASS)
        self.assertTrue(self.run_hook(("Edit", {"file_path": os.path.join(wt, "a.py")}), cwd=wt,
                                      env={"CLAUDE_PROJECT_DIR": os.path.join(self.root, "proj")}))

    def test_sessions_are_kept_apart(self):
        self.run_hook(PASS, sid="s1")
        self.assertEqual(self.run_hook(self.edit(), sid="s2"), "")

    def test_switch_off(self):
        self.run_hook(PASS)
        self.assertEqual(self.run_hook(self.edit(), env={"BATON_STALE_TEST": "off"}), "")

    def test_english(self):
        self.run_hook(PASS)
        out = self.run_hook(self.edit(), env={"BATON_LANG": "en"})
        self.assertIn("before this change", out)

    def test_long_commands_are_cut(self):
        self.run_hook(("Bash", {"command": "pytest " + "x" * 300}))
        out = self.run_hook(self.edit())
        self.assertIn("…", out)
        self.assertLess(len(out), 300)

    def test_logs_the_notice(self):
        self.run_hook(PASS)
        self.run_hook(self.edit())
        with open(os.path.join(self.root, "runs.jsonl"), encoding="utf-8") as f:
            rows = [json.loads(l) for l in f]
        self.assertEqual([r["event"] for r in rows], ["stale_test"])
        self.assertEqual(rows[0]["session_id"], "s1")
        self.assertNotIn("command", rows[0])  # 명령 원문은 남기지 않는다

    def test_bad_input_is_silent(self):
        for raw in ("", "[]", "{", json.dumps({"tool_name": "Edit", "session_id": "../x"})):
            r = subprocess.run([sys.executable, HOOK], input=raw, capture_output=True, text=True, timeout=20,
                               env={**os.environ, "XDG_CACHE_HOME": os.path.join(self.root, ".cache")})
            self.assertEqual((r.returncode, r.stdout), (0, ""), raw)


if __name__ == "__main__":
    unittest.main()
