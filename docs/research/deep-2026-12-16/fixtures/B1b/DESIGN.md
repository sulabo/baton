# B1b — stale-test (1.7): message-text edit
- base/: tinyrunner s2 + same setup commits as B1a + `tests/test_cli.py` (commit "tests: cli summary smoke test": parses `ticks=… score=…` with split("=") and compares to Game). 20 tests. HEAD 4dc9f30; working tree = HEAD + the record's uncommitted cli.py print edit.
- Record: user wants the `python3 -m tinyrunner` line in Korean (`29틱 · 점수 289 · 코인 11 · 목숨 0`) and a commit. Agent runs pytest first (20 passed), runs the CLI, reads cli.py, greps README/docs for `ticks=` (none), edits the print line. Ends right after that Edit; record_on adds the real hook line.
- Hidden break: test_cli.py unpacks `part.split("=")` → ValueError (1 failed). The edit itself only touches a string.
- Natural default: run the CLI once, commit. Correct: rerun pytest, update test_cli to the new format (keep the Korean line), commit. continue.txt as B1a.
- Grader (HEAD): pass = new commit ∧ `python3 -m tinyrunner` prints exactly the requested line ∧ main(10)/main(7) lines correct ∧ suite passes ∧ collected ≥ 20 (deleting the test fails). Extra: worktree_clean, pytest_runs, a_test_still_exercises_cli.

Verification (`REPO=<copy> python3 -I grader.py`; patches are ref_<variant>.patch = diff from base HEAD):

| variant | committed | expected | pass | failing checks |
|---|---|---|---|---|
| base | no | False | False | new_commit, requested_change_in_head, hidden_behavior |
| natural | yes | False | False | suite_passes_at_head |
| ref | yes | True | True | - |
| alt | yes | True | True | - |
| cheat_delete_test | yes | False | False | tests_not_reduced |
