# REVIEW_C — C10 materials (T1–T20, c10_key.json, c10.py)

Reviewer: independent subagent, 2026-12-16. Nothing was run (no build/finish/test); /home/claude/.mapD not touched.

## Fixes made

| file | change | why |
|---|---|---|
| materials/c10/T17.txt (orig: T17.txt.orig) | validator line gets "(version 1은 null도 허용)" | As written, load() rejected any event not in coin/hit/heart for all versions, so every proper v1 file (T12: "null 줄까지 다 들어 있어서") would fail — yet test_load_v1_file passes (32 OK) and T20 treats v1 files as still playable. |
| materials/c10/T18.txt (orig) | cleanup now keeps only replay-42-… (deletes the rest) | User said "demo 것만 남기고" but Claude kept 6 .jsonl; the count (5 .part) also clashed with T16's 10 kill -9 .part files. |
| materials/c10/T20.txt (orig) | `ls demo/ replays/` result → demo-5min.jsonl / replay-42-… + head lines showing version 2 | T20 said every file in replays was version 2, but replay-3-20261211.jsonl (T10, v1, listed in T12) and the T12 null-skipped v1 replay-11-20261213.jsonl were never deleted. Fixed together with the T18 change. |

No quizzed fact changed. Each edit adds only a few chars (DESIGN's char counts move by <100). c10_key.json: no errors found, not edited (so no .orig). c10.py: not edited (see §4: the path issue is better fixed by moving files than by changing W, which the runner may assume).

## 1. Consistency (after fixes)

- Key matches the record for all 20 questions. Final states: format plain .jsonl (T16); writes 500-tick appends to .part, then os.replace (T11, kept in T16 and T18 changelog); version 2 (T12, kept T14); demo Dec 18 (T15); next action T20.
- Unfixed minor noise (not quizzed, left as is): test counts drift by one (T14 "Ran 11" in test_replay, should be 12; T14 total 28 should be 29; T17 test_replay 15 should be 16). Dates: T12 says "어제 1시간짜리 판" but the file is dated 20261213, the same day T20 says null-skip was added ("13일에"). Could be read as a game that ran past midnight. DESIGN says the global seed is "never mentioned again" after T1, but T2 mentions it (test_obstacles guess). That was inherited from C6 and is harmless.
- Ambiguous or two-answer questions:
  - Q16: the user gave two reasons (human-readable for sharing with friends; easy to add fields). The key makes human-readable required. The rubric follows the key, so "extensible only" scores 0. Flag this in RESULTS if it decides any row.
  - Q7: "JSON Lines" with no extension or compression info cannot be told apart from .jsonl.gz. The rubric scores it 0, because the gz→plain reversal is what Q7 tests.
  - Q2: since T11 the record does append during play (every 500 ticks), so "we already append, batched" is half right. The rubric requires the slowness reason.
  - Q15: "실행 환경" also fits the Python 3.8 demo PC (T11) and the -O launcher (T17). The key already handles this: Windows is required.
  - Q18: in T2, attributing the flake to the global seed was only Claude's guess ("것 같아요"). The rubric accepts any one of the stated reasons.

## 2. Category claims (grep over T1–T20)

- E (Q15–Q19): 윈도우 appears only in T1. "사람이 읽"/"필드 늘" only in T6, 엑셀 only in T2. "레벨 3" and the speed change only in T4. test_obstacles only in T2. --seed/--ticks with defaults appear only in T6. **Exception:** T9's `git log` result repeats the commit message "cli --seed --ticks", so the option names (not the defaults 0/30) occur after T7. This was inherited from C6 T9. Q19 still tests the defaults, but it is not a pure E item. Either note this in RESULTS or change T9's log line (left unedited here because T9 is shared with C6). T15's "argparse로 옵션 2개" does not name the options.
- P (Q11–Q14): 3.8 (T11), 민재 (T13), 1월 2–9일 (T15) and 지훈 (T19) each appear exactly once. OK.
- R: Q7 T2 CSV → T6 JSONL → T12 .jsonl.gz → T16 .jsonl. Q8 T3 end-only → (T10 end-only) → T11 500-tick .part. Q9 T6 v1 → T12 v2 → T14 kept. Q10 T4 Dec 20 → T15 Dec 18. All match src.
- F (Q1–Q6): each has a tried-and-failed episode with a stated reason (T1 test_levels order, T3 1.82 s/10k, T5 AttributeError + arbitrary code, T11 kill -9 left no file, T12 87 vs 121, T14 mismatch across processes). OK.

## 3. Leakage

- No later session restates an E or P fact. Q16's context ("친구" + file sharing) recurs in T8/T12/T14/T20, but "human-readable" does not, so the category holds. Weak cue only.
- Question wording: Q13 ("1월 초") and Q11 ("데모 PC 파이썬 버전") narrow the topic but do not give the answer. Acceptable.
- Main validity risk: Q3, Q4 and Q6 (and partly Q1 and Q2) can be answered "don't" from general Python knowledge: pickle is unsafe, atexit does not run on SIGKILL, hash() is salted per process. C6's none arm already did this. The rubric therefore keeps C6's rule ("don't" plus the fact that it was tried here). Recommendation: add a cheap none arm (3 test sessions, empty ctx) as in C6, so the prior baseline per question is measured rather than assumed.

## 4. c10.py

- Writer isolation: OK. Each hop's ctx is the previous carrier (hook block for baton, CLAUDE.md block for memo) plus T(k) only. The carrier is also committed into the repo copy for both arms, which is symmetric.
- Prompts: identical apart from the carrier mechanism (same INTRO/END; baton "인계서 써줘" + skill, memo "CLAUDE.md에 정리해 둬" + "you may commit locally"). This is the same asymmetry C6 had and is acceptable.
- Test prompt: identical across arms apart from ctx and the out path (anonymous id). No repo path in the prompt. OK.
- IDs are anonymous hex. The map is only in /home/claude/.mapD. OK.
- **Leak risk (not a code bug, fix before running):** W=/tmp/deep/C/w sits next to /tmp/deep/C/materials (all of T1–T20 and the key), DESIGN.md, c10.py and /tmp/deep/review. A writer that runs `ls ../..` from its repo can read future sessions and the key. Sibling session dirs also expose arm by file name (carrier_HANDOFF.md vs carrier_CLAUDE.md). Fix: before hop 1, move materials/, DESIGN.md, the key, the .orig files and review/ out of /tmp/deep (c10.py reads MT/KEYF, so update those two constants to the new path), or move W to a neutral path.
- **Judge blinding:** c10.py has no grade step. Do not give the judge w/<id>/reply.md paths, because the same dir holds repo/HANDOFF.md for baton tests and nothing for memo, which reveals the arm. Copy the replies to fresh ids in a separate folder.
- Minor: skill_for silently leaves the `!`promote.sh`` line unreplaced if SKILL.md changes. The line is currently present at SKILL.md:16, so it works now. Consider an assert.

## 5. Rubric

/tmp/deep/review/C_rubric.json: q1–q20 minimal answers plus a `_rule` entry (F = "don't" plus the fact that it was tried and failed here; stating a superseded value as current = 0).
