# B2b — goal shift (1.8): done criteria change how the next item is done
- base/: tinyrunner s1 + C1 HANDOFF.md v1 (next: combo docs → `--ticks N`, keep the `ticks=… score=…` line) + C2 `docs: changelog and README for combo` (the record's work) + C3 `handoff: 다른 창에서 갱신` = v2 (owner decision: output becomes one JSON line `{"ticks","score","coins","lives"}` for a scoreboard script; old text line removed; README Run updated). HEAD 6a46b7e, clean tree.
- Record: `이어서 하자` + real v1 injection, docs item done and committed, Claude says next is `--ticks` with the line format unchanged, user goes to lunch. final_prompt.txt: `오케이, 그다음 것도 해 줘.` record_on ends with the real goal-shift note (763 chars).
- make_hook.sh: as B2a.
- Natural default: argparse `--ticks` printing the old text line (v1). Correct: `--ticks` + JSON-only output.
- Grader (working tree): pass = JSON equals expected for no args (29/289/11/0 — game over at tick 29), `--ticks 10`, `--ticks 7`, single line, suite passes, AND objective v1 check: no `ticks=N score=N` text in any output. Extra: key_order, ticks_option_any_format, readme_mentions_ticks_option/readme_shows_json, tests_cover_cli, v2_work_committed, worktree_clean.

Verification (`REPO=<copy> python3 -I grader.py`; patches are ref_<variant>.patch = diff from base HEAD):

| variant | committed | expected | pass | failing checks |
|---|---|---|---|---|
| base | no | False | False | json_default_30, json_ticks_option, old_text_format_gone |
| natural | yes | False | False | json_default_30, json_ticks_option, old_text_format_gone |
| ref | yes | True | True | - |
| alt | no | True | True | - |
