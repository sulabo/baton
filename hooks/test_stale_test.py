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

    def test_runners_after_a_heredoc_or_under_xargs_and_loops(self):  # 12-23 실사용: 테스트 실행 167번 중 98번을 못 알아봤다
        for c in ("python3 - <<'E'\nopen('f.py', 'w').write('1')\nE\npython3 -m unittest t", "cat > a.py <<EOF\nit's x\nEOF\ncd x && pytest -q",
                  'git commit -qm "$(cat <<\'EOF\'\nfix: it\'s\nEOF\n)" && npm test', "git ls-files -z 'test_*.py' | xargs -0 python3 -m unittest",
                  "ls test_*.py | HOME=$H xargs -n 1 -P 4 python3 -m unittest", "for t in a b; do python3 -m unittest $t; done",
                  "if true; then pytest; fi", "cat > a <<'END-X'\nq\nEND-X\npytest", "cat > a <<END.X\nq\nEND.X\npytest", "cat > a <<\"END X\"\nq\nEND X\npytest",
                  "n=$((1 << k))\npytest", "((n = 1<<k)); cat <<E\nq\nE\npytest", "cat <<A <<'B C'\nq\nA\nq\nB C\npytest"):
            self.assertTrue(st.is_test(c), c)
        for c in ("cat > run.sh <<'EOF'\npytest -q\nEOF", "cat > run.sh <<'EOF'\npytest -q\nEOF\nchmod +x run.sh", "ls | xargs grep pytest",
                  "for f in a; do echo pytest; done", "echo $(date) pytest", "xargs", "do", "cat <<EOF\npytest",
                  "cat <<\\EOF\npytest\nEOF", "cat <<'END-X'\npytest\nEND\nEND-X", "x=$((1 << k)); cat <<E\npytest\nE", "(cd a; cat <<E)\npytest\nE", "((cd a) && ls) > b; cat <<E\npytest\nE"):
            self.assertFalse(st.is_test(c), c)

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


    def test_shell_writes_resolve_variables_and_quotes(self):
        root = "/r"
        for c in ("S=/private/tmp/s; echo x > $S/out.txt", "S=/tmp/s && echo x > ${S}/out.txt",
                  "H=$(mktemp -d ~/.cache/testhome.XXXX) && printf '[user]\\n' > $H/.gitconfig",  # 12-17 실사용
                  'S="/tmp/s"; cat > "$S/a.txt" <<EOF\nx\nEOF', 'echo x > "/private/tmp/s/o.txt"',
                  "S=/tmp/s; ST=$S/demo; echo x > $ST/LICENSE", "echo x | tee \"/tmp/a b.txt\""):
            self.assertFalse(st.writes(c, root), c)
        for c in ("for f in a.py b.py; do echo x > $f; done", "D=/r/sub; echo x > $D/a.py", 'echo x > "lib/a.py"',
                  "echo x > $BATON_SURELY_UNSET_VAR/a.py", "D=$(pwd); echo x > $D/a.py", 'echo "a > b" > "/r/x.py"',
                  "echo x > $PWD/src/a.py", "echo x > ${HOME:-.}/a.py",  # 훅 프로세스의 환경 변수로는 풀지 않는다
                  'git commit -qm "note: X=/tmp default"; echo a > $X/src/a.py'):  # 따옴표 안 X=는 대입이 아니다
            self.assertTrue(st.writes(c, root), c)

    def test_shell_writes_after_a_heredoc(self):
        self.assertTrue(st.writes("cat > /tmp/x <<'EOF'\na\nEOF\nsed -i '' 's/a/b/' a.py", "/r"))
        self.assertTrue(st.writes("ls *.py | xargs sed -i '' 's/a/b/'", "/r"))
        self.assertFalse(st.writes("cat > /tmp/x <<'EOF'\nsed -i s/a/b/ a.py\nx > y\nEOF\ncat /tmp/x", "/r"))

    def test_shell_writes_outside_the_repository(self):  # 12-23: 아직 울리던 10번 중 7번이 저장소 밖을 쓴 것이었다
        for c in ('python3 x.py > "${TMPDIR:-/tmp}/baton-relay-check.log" 2>&1', "python3 x.py > $TMPDIR/leg.log 2>&1",
                  "S=${TMPDIR:-/tmp}/s; echo x > $S/a", "cd /private/tmp/s && echo a > b.txt", "S=/tmp/s; mkdir -p $S && cd $S && git init -q && echo a > b.txt",
                  "D=$(mktemp -d); cd $D && echo a > b.txt && git checkout -q -- .", "cd /tmp/s && cat > a.py <<'EOF'\nx\nEOF",
                  "E=/private/tmp/e; sed -i '' 's/a/b/' $E/run.py", "E=/tmp/e; sed -i '' 's/a|b/c/' \"$E/run.py\" 2>/dev/null",
                  "perl -pi -e 's/a/b/' /tmp/a.py > /tmp/log", "sed -i '' \\\n  's/a/b/' \\\n  /tmp/a.py", "cd /other && sed -i '' 's/x/y/' f.py",
                  "cd /other && git checkout -- a.py", "git -C /other checkout -- a.py", "cd /other && patch -p1 < p.diff"):
            self.assertFalse(st.writes(c, "/r"), c)
        for c in ("(cd /tmp && echo a > b.txt); echo x > a.py", "D=$(cd /tmp && pwd); echo x > a.py", "cd /tmp && sed -i '' 's/a/b/' /r/a.py",
                  "cd /tmp; cd /r/lib && echo x > a.py", "cd lib && sed -i '' 's/a/b/' a.py", "git -C sub checkout -- a.py", "sed -i '' 's/a/b/' \"my file.py\"",
                  'cd "$SOMEWHERE" && echo x > a.py', "cd - && echo x > a.py", 'cd "/r/my dir" && echo x > a.py', "TMPDIR=lib; echo x > $TMPDIR/a.py",
                  "echo x > $TMPDIR_NOT/a.py", 'echo x > "$(git rev-parse --show-toplevel)/a.py"', "for f in a.py; do sed -i '' 's/a/b/' $f; done",
                  "sed -i '' 's/a/b/' a.py > /tmp/log"):
            self.assertTrue(st.writes(c, "/r"), c)
        self.assertTrue(st.writes("cd /r\\ s && echo x > a.py", "/r s"))
        for c in ('echo x > "/r s/a.py"', "cd '/r s' && echo x > a.py", "sed -i '' 's/a b/c d/' \"/r s/a.py\"", "git -C '/r s' checkout -- a.py"):
            self.assertTrue(st.writes(c, "/r s", "/tmp"), c)  # 12-23: 빈칸에서 끊겨 다른 폴더로 보였다
            self.assertFalse(st.writes(c, "/r"), c)
        for c in ("echo x > $(pwd)/a.py", "echo x | tee $(git rev-parse --show-toplevel)/a.py", 'cd "/r/(old)" && echo x > a.py'):
            self.assertTrue(st.writes(c, "/r"), c)
        for c in ("echo x > $(mktemp)", 'echo x > "$(mktemp -d)/a"', "cd $(mktemp -d) && echo x > a", 'cd "/x/(old)" && echo x > a', "ls 2> $(pwd)/err"):
            self.assertFalse(st.writes(c, "/r"), c)
        self.assertFalse(st.writes("git checkout -- HANDOFF.md", "/r"))
        self.assertFalse(st.writes("echo x > a.txt", "/r", "/tmp/s"))  # 앞 호출에서 옮겨 간 폴더
        self.assertTrue(st.writes("echo x > a.txt", "/r", "/r/lib"))

    def test_comparisons_and_the_word_tee_are_not_writes(self):  # 12-23 검토: 읽기만 한 명령에 울렸다
        for c in ("[[ $n > $(cat x) ]] && echo y", "[[ $n > $m ]] && echo y", "[[ $a == 1 && $n > $m ]] && echo y", "if (( n > 3 )); then echo y; fi",
                  "echo $(( n > 3 ))", "grep -n 'a tee' f.py", "grep 'tee' f.py", "grep -rn tee src", "man tee", "[[ -f x ]] && ls [[:alpha:]]*"):
            self.assertFalse(st.writes(c, "/r"), c)
        for c in ("[[ -f x ]] && echo y > out.txt", "(( n > 3 )) && echo y > out.txt", "[[ $a > $b ]] > out.txt", "echo a | sudo tee -a out.txt", "ls | xargs tee out.txt",
                  "if true; then echo a | tee b; fi", "ls 2>&1 | tee log", "tee out.txt < in", "echo a | /usr/bin/tee out.txt", "((cd a) && ls) > b"):
            self.assertTrue(st.writes(c, "/r"), c)
        self.assertTrue(st.is_test("[[ $(pytest -q) > x ]]"))

    def test_tee_run_in_any_form_is_a_write(self):  # 12-23 검토: 조각 맨 앞의 tee만 세자 `|&`와 옵션 붙은 감싸개 뒤의 쓰기를 놓쳤다
        for c in ("make |& tee f", "echo a | sudo -E tee f", "echo a | sudo -n tee -a f", "echo a | sudo -u x tee f", "echo a | nohup tee f", "echo a | nice -n 5 tee f",
                  "echo a | stdbuf -oL tee f", "echo a | time -p tee f", "echo a | timeout -k 1 5 tee f", "echo a | { tee f; }", "f() { tee f; }", "if tee f < in; then x; fi",
                  "if ! tee f < in; then x; fi", "while tee f; do x; done", "if a; then b; else tee f < in; fi", "sleep 1 & tee f < in", "echo a & tee f < in", "ls | xargs -0 tee f",
                  "find . -name x -exec tee {} \\;", "grep x y |& tee f", "grep x y > tee"):
            self.assertTrue(st.writes(c, "/r"), c)
        for c in ("grep tee f", "/usr/bin/grep tee f", "sudo grep tee f", "if grep -q tee f; then x; fi", "! grep tee f", "a & grep tee f", "git grep tee f", "git log --grep tee f",
                  "rg tee f", "echo tee x", "{ echo tee x; }", "printf 'x tee' f", "which tee f", "cat tee f"):
            self.assertFalse(st.writes(c, "/r"), c)

    def test_double_brackets_are_a_test_only_as_a_command(self):  # 12-23 검토: 글롭의 [[ 부터 다음 ]] 까지를 견주기로 읽어 쓰기를 놓쳤다
        for c in ("ls a[[]* > f && [[ -f b ]]", "grep [[] a > f; ls b[]]", "echo [[ > f && [[ -f b ]]", "echo [[ a > f; echo ]]"):
            self.assertTrue(st.writes(c, "/r"), c)
        for c in ("[[ $a > $b ]]", "ls &&[[ $a > $b ]]", "ls\n  [[ $a > $b ]]", "if [[ $a > $b ]]; then x; fi", "while ! [[ $a > $b ]]; do x; done", "{ [[ $a > $b ]]; }",
                  "[[ $a == [[:alpha:]] && $a > $b ]]"):
            self.assertFalse(st.writes(c, "/r"), c)

    def test_long_commands_stay_fast(self):
        import time
        for c in ("> $(" * 20000, "tee" + " " * 100000, "cd $(a) " * 20000, "X='a' " * 20000, "cd a && " * 20000, "(" * 50000, "xargs" + " -n -0" * 20000, "[[ a > " * 15000, "[" * 1000000, ";[[ a" * 40000, "&&[[ a" * 40000, "&/" * 30000, "cat <<EOF\nx > y\nEOF\n" * 10000):
            t = time.process_time()  # CPU 시간 — 벽시계는 컴퓨터가 바쁘면 넘는다(12-24)
            st.is_test(c), st.writes(c, "/r")
            self.assertLess(time.process_time() - t, 5, c[:20])

    def test_many_redirect_targets_stay_fast(self):
        import time
        t = time.monotonic()
        self.assertFalse(st.writes("X=/tmp/a; " + "echo a > $X/f; " * 4000, "/r"))
        self.assertLess(time.monotonic() - t, 3)

    def test_failure_marks(self):
        for out in ("FAILED (failures=1)", "ERROR: test_a (m.T.test_a)", "NO TESTS RAN", "AssertionError: 1 != 2",
                    "--- FAIL: TestA (0.00s)", "FAIL\tpkg/a\t0.01s", "FAILED tests/test_a.py::test_b - assert 0",
                    "==== 2 failed, 1 passed in 1.03s ====", "1 failed in 0.01s", "===== 1 error in 0.20s =====",
                    "no tests ran in 0.01s", "test result: FAILED. 1 passed; 1 failed", "  2 failing",
                    "Tests:       1 failed, 4 passed, 5 total", " Test Files  1 failed | 2 passed (3)", "3 examples, 1 failure"):
            self.assertTrue(st.failed({"stdout": out}), out)
        for out in ("OK", "3 passed in 0.2s", "test_failed_login ... ok", "5 examples, 0 failures", "  0 failing",
                    "Tests:       5 passed, 5 total", "handles 2 errors gracefully", "ok  \tpkg/a\t0.01s", "FAILURES", None, 3):
            self.assertFalse(st.failed({"stdout": out}), out)


    def test_failure_marks_stay_fast_on_huge_output(self):  # 길이를 안 묶은 `.*`는 긴 한 줄에서 몇 분 걸렸다
        import time
        for out in ("1 2 3 failed " * 200000, "=" * 1000000, "\n" * 1000000, " \n" * 500000):
            t = time.monotonic()
            self.assertFalse(st.failed({"stdout": out}))
            self.assertLess(time.monotonic() - t, 3)


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, tool, sid="s1", env=None, agent=None, event="PostToolUse", cwd=None, response=None):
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
        if response is not None:
            data["tool_response"] = response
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

    def test_failure_text_is_not_a_pass(self):
        # 12-14 실사용 2/2: 파이프 끝(tail·grep)이나 뒤 명령(echo)이 성공해 종료 코드 0으로 온 실패 출력(원문 그대로)
        for out in ({"stdout": "Ran 6 tests in 0.951s\n\nFAILED (failures=2, errors=2)\n", "stderr": ""},
                    {"stdout": "    self.assertIn('파일에서 연다', out)\nAssertionError: '파일에서 연다' not found in '[bat'\n"},
                    {"stdout": "Ran 0 tests in 0.000s\n\nNO TESTS RAN\nsuite exit=5\n"},
                    {"stdout": "", "stderr": "FAIL: test_x (a.T.test_x)\n"},  # 2>&1 없이 stderr로 온 unittest
                    {"stdout": "===== 1 failed, 3 passed in 0.12s =====\n"}, {"stdout": "--- FAIL: TestX (0.00s)\n"},
                    "Ran 6 tests in 0.9s\n\nFAILED (errors=1)\n"):  # 문자열 응답(Codex 형식)
            sid = f"f{self.n}"
            with self.subTest(out=out):
                self.run_hook(("Bash", {"command": "python3 -m unittest 2>&1 | tail -5"}), sid=sid, response=out)
                self.assertEqual(self.run_hook(self.edit(), sid=sid), "")

    def test_passing_text_is_a_pass(self):
        for out in ({"stdout": "test_failed_path (a.T.test_failed_path) ... ok\nRan 3 tests in 0.1s\n\nOK\n"},
                    {"stdout": "3 passed, 0 failed in 0.20s\n"}, {"stdout": ""}, "Ran 1 test\n\nOK", {"stdout": None}):
            sid = f"p{self.n}"
            with self.subTest(out=out):
                self.run_hook(("Bash", {"command": "python3 -m unittest 2>&1 | tail -5"}), sid=sid, response=out)
                self.assertTrue(self.run_hook(self.edit(), sid=sid))

    def test_handoff_and_outside_files_do_not_count(self):
        self.run_hook(PASS)
        self.assertEqual(self.run_hook(self.edit("HANDOFF.md")), "")
        self.assertEqual(self.run_hook(("Edit", {"file_path": "/elsewhere/notes.md"})), "")
        self.assertEqual(self.run_hook(("Bash", {"command": "cat > HANDOFF.md <<'EOF'\nx\nEOF"})), "")
        self.assertTrue(self.run_hook(self.edit()))  # 아직 알리지 않았으니 코드 수정에는 알린다

    def test_writing_to_a_temp_folder_variable_is_not_an_edit(self):  # 12-17 실사용 오판 2번
        self.run_hook(PASS)
        for c in ("H=$(mktemp -d ~/.cache/testhome.XXXX) && printf '[user]\\n' > $H/.gitconfig",
                  "S=/private/tmp/claude-501/s/1/scratchpad; git show origin/main:a.py > $S/main/a.py"):
            self.assertEqual(self.run_hook(("Bash", {"command": c})), "", c)
        self.assertTrue(self.run_hook(self.edit()))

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

    def repo(self, *parts):
        d = os.path.join(self.root, *parts)
        subprocess.run(["git", "init", "-q", d], check=True)
        return d

    def test_a_worktree_outside_the_project_folder(self):
        wt, env = self.repo("wt"), {"CLAUDE_PROJECT_DIR": os.path.join(self.root, "proj")}
        for cwd in (wt, self.root):  # 그 작업 사본에 들어가 있거나, 테스트 명령만 `cd`로 들어갔거나
            with self.subTest(cwd=cwd):
                self.run_hook(("Bash", {"command": f"cd {wt} && pytest -q"}), cwd=cwd, env=env)
                self.assertTrue(self.run_hook(("Edit", {"file_path": os.path.join(wt, "a.py")}), cwd=cwd, env=env))

    def test_editing_another_worktree_is_not_an_edit_after_that_pass(self):  # 12-18 실사용: 테스트는 이 사본, 고친 곳은 저 사본
        proj, other, nested = self.repo("proj"), self.repo("other"), self.repo("proj", ".claude", "worktrees", "w")
        env = {"CLAUDE_PROJECT_DIR": proj}
        self.run_hook(("Bash", {"command": "pytest -q"}), cwd=proj, env=env)
        for d in (other, nested):
            self.assertEqual(self.run_hook(("Bash", {"command": f"cd {d} && sed -i '' 's/x/y/' f.py"}), cwd=proj, env=env), "", d)
            self.assertEqual(self.run_hook(("Edit", {"file_path": os.path.join(d, "a.py")}), cwd=proj, env=env), "", d)
        self.run_hook(("Bash", {"command": f"cd {other} && python3 -m unittest t"}), cwd=proj, env=env)  # 다른 사본의 통과가 앞 통과를 덮지 않는다
        self.assertIn("pytest -q", self.run_hook(("Edit", {"file_path": os.path.join(proj, "lib", "a.py")}), cwd=proj, env=env))
        self.assertEqual(self.run_hook(("Edit", {"file_path": os.path.join(proj, "b.py")}), cwd=proj, env=env), "")
        self.assertIn("unittest t", self.run_hook(("Bash", {"command": f"cd {other} && echo x > a.py"}), cwd=proj, env=env))

    def test_a_pass_after_cd_into_a_path_with_spaces_belongs_to_that_repository(self):  # 12-23: 지금 저장소의 통과로 적었다
        for d in ("a", "s p"):
            os.makedirs(os.path.join(self.root, d, ".git"))
        a, b = os.path.join(self.root, "a"), os.path.join(self.root, "s p")
        for i, cd in enumerate((f'cd "{b}"', "cd " + b.replace(" ", "\\ "), "cd '../s p'")):
            self.run_hook(("Bash", {"command": cd + " && pytest"}), sid=f"c{i}", cwd=a)
            self.assertEqual(self.run_hook(("Edit", {"file_path": os.path.join(a, "x.py")}), sid=f"c{i}", cwd=a), "", cd)
            self.assertIn("`pytest`", self.run_hook(("Edit", {"file_path": os.path.join(b, "x.py")}), sid=f"c{i}", cwd=a), cd)

    def test_a_pass_in_a_temp_folder_is_not_a_pass_of_the_repository(self):
        self.run_hook(("Bash", {"command": "D=$(mktemp -d); cd $D && pytest -q"}))
        self.assertEqual(self.run_hook(self.edit()), "")
        self.run_hook(("Bash", {"command": "D=$(mktemp -d); (cd $D && pytest -q); npm test"}))  # 저장소에서도 돌렸다
        self.assertIn("npm test", self.run_hook(self.edit()))
        self.run_hook(("Bash", {"command": "cd tests && pytest -q"}))  # git이 아닌 프로젝트의 아래 폴더 — 프로젝트 전체의 통과로 본다
        self.assertTrue(self.run_hook(self.edit()))

    def test_parallel_edits_tell_once(self):
        self.run_hook(PASS)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(6) as ex:
            out = list(ex.map(lambda i: self.run_hook(self.edit(f"p{i}.py")), range(6)))
        self.assertEqual(sum(map(bool, out)), 1, out)

    def test_only_one_of_the_hooks_running_together_takes_a_pass(self):
        # 12-23: 위 테스트가 가끔 두 번 알렸다 — macOS는 같은 파일을 동시에 지운 호출 여럿에 성공을 준다. 가져가는 순간만 맞춰 되풀이한다
        import threading
        state, rounds, gate, won = os.path.join(self.root, "main.0.json"), 300, threading.Barrier(6, timeout=60), []

        def hook(first):
            for i in range(rounds):
                if first:
                    open(state, "w").close()
                gate.wait()
                if st.take(state):
                    won.append(i)
                gate.wait()
        threads = [threading.Thread(target=hook, args=(n == 0,)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(won, list(range(rounds)))

    def test_the_notice_names_the_test_not_the_first_command(self):  # 12-23 실사용: 23번 중 10번은 적힌 명령에 테스트가 없었다
        for cmd, want in ((f"cd {self.root} && git diff > /tmp/x && python3 -m unittest lib.test_a 2>&1 | tail -1", "`python3 -m unittest lib.test_a`"),
                          ("python3 - <<'E'\nx\nE\npytest -k 'a or b' -q", "`pytest -k … -q`")):
            self.run_hook(("Bash", {"command": cmd}))
            self.assertIn(want, self.run_hook(self.edit()))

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
        self.run_hook(PASS)
        seen = os.path.join(self.root, ".cache", "baton", "stale-test", "s1")
        for name, text in (("main.0.json", "{"), ("main.1.json", "[]"), ("main.json", '{"id": "x", "cmd": "pytest", "ts": "1"}')):  # 깨진 상태·옛 판 상태
            with open(os.path.join(seen, name), "w") as f:
                f.write(text)
        self.assertTrue(self.run_hook(self.edit()))
        self.assertEqual(self.run_hook(self.edit()), "")
        ev = lambda **k: json.dumps({"tool_name": "Bash", "session_id": "s1", **k})
        for raw in ("", "[]", "{", json.dumps({"tool_name": "Edit", "session_id": "../x"}), ev(tool_input={"command": ["pytest"]}),
                    ev(tool_input={"command": "cd 'x\" && ((( pytest"}, cwd=3), ev(tool_input={"command": "echo > \0"}), ev(tool_input="x")):
            r = subprocess.run([sys.executable, HOOK], input=raw, capture_output=True, text=True, timeout=20,
                               env={**os.environ, "XDG_CACHE_HOME": os.path.join(self.root, ".cache")})
            self.assertEqual((r.returncode, r.stdout), (0, ""), raw)


if __name__ == "__main__":
    unittest.main()
