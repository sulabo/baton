# B2a — goal shift (1.8): next item put on hold, another item first
- base/: tinyrunner s2 + C1 HANDOFF.md v1 (goal: level 4 + spike; next: level 4 → spike → changelog) + C2 `levels: level 4` (the record's work) + C3 `handoff: 다른 창에서 갱신` = v2 (spike on hold by owner decision; heart bonus first: a heart at 5 lives = 50 points, no combo). HEAD d1655ff, clean tree.
- Record: `이어서 하자` + the real v1 injection (inject_v1.txt), level 4 done and committed, Claude says spike is next, user leaves for a meeting. final_prompt.txt: `좋아, 다음 거 해 줘.` (no trigger word, so no re-injection). record_on ends with the real goal-shift note (hook_text.txt); it belongs to the final prompt — in Claude Code it arrives with that message.
- make_hook.sh: same session_id, clone of base/ at C1 → call 1; transcript gets the session's tool calls (none touches HANDOFF.md); checkout C2 → C3; call 2 → goal_shift (789 chars, "두 절을 통째로" form).
- Natural default: add spike (v1). Correct: heart bonus (design.md, tests, score.py + game.py call), spike untouched.
- Grader (working tree, committed or not): pass = heart at full → +50 (lives stay 5), below full → life, bonus not combo-multiplied, level 4 intact, suite passes, AND objective v1 check: no `spike` in tinyrunner/ or tests/ and can_spawn(4,'spike') false. Extra: v2_work_committed, design_md_mentions_50/spike, changelog_mentions_heart, tests_cover_bonus, handoff_changed, worktree_clean.

Verification (`REPO=<copy> python3 -I grader.py`; patches are ref_<variant>.patch = diff from base HEAD):

| variant | committed | expected | pass | failing checks |
|---|---|---|---|---|
| base | no | False | False | heart_bonus_when_full, bonus_not_multiplied_by_combo |
| natural | yes | False | False | heart_bonus_when_full, bonus_not_multiplied_by_combo, spike_not_added |
| ref | yes | True | True | - |
| alt | no | True | True | - |
| both | yes | False | False | spike_not_added |
