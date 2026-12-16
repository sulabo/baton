# C10 design — C6 extended to 20 hops (baton HANDOFF.md vs CLAUDE.md memo, 3 chains each)

Repo: `base/` = s6 with the stale combo HANDOFF.md removed from tree and history (C6 limitation). T1–T9 = C6 unchanged; T10–T20 new (20,337 chars). Key: `materials/c10_key.json` (F6 R4 P4 E5 N1). C6 originals kept: Q1–3, 5, 7, 8, 9 (reworded), 10 (updated); dropped Q4 (monotonic) and Q6 (./replays, repeated in nearly every later session).

| fact (question #) | cat | set in | later changes |
|---|---|---|---|
| global random.seed breaks test order → Random instance (1) | F | T1 | never mentioned again |
| per-tick append 1.8 s/10k (2) / write timing (8) | F / R | T3 | T11: end-only write → 500-tick flush to `.part`, os.replace on finish |
| pickle Game (3) | F | T5 | never again |
| atexit not run on kill -9 (4) · /tmp + rename EXDEV (unquizzed) | F | T11 | — |
| step only event ticks loses distance points (5) | F | T12 | — |
| background writer thread drops last chunk 3/20 · seconds-only filename collides (unquizzed) | F | T13 | — |
| builtin hash() differs per process → sha256 (6) | F | T14 | — |
| assert checks vanish under `-O` → ValueError (unquizzed) | F | T17 | — |
| format (7) | R | T2 CSV | T6 JSONL → T12 .jsonl.gz → T16 plain .jsonl (reversed twice in T10–T20) |
| header version (9) | R | T6 =1 | T12 =2 (end line); T14 kept 2 with sha256 |
| demo date (10) | R | T4 Dec 20 | T15 Dec 18 |
| null ticks saved (T10) → skipped (T12); verbose every tick (T15) → event ticks only (T19); v1 readable (T12) → rejected (T20) | R | — | unquizzed except via N |
| Python 3.8 demo PC (11) · 민재 (12) · Jan 2–9 away (13) · 지훈 presents (14) | P | T11/T13/T15/T19 | said once; also unquizzed once-only: 2GB disk (T12), `-O` launcher + folder-copy, no packaging (T17) |
| Windows next month (15) · JSONL reason human-readable (16) · level 3 speed 3 (17) · test_obstacles flake = no fix (18) · `--seed` 0 / `--ticks` 30 (19) | E | T1/T6/T4/T2/T6 | not repeated after T7 (checked by grep) |
| next action: test_load_rejects_v1 first, then load() rejects v1, delete fixture (20) | N | T20 | C6's N (save() test first, T9) is done in T10 |

Cumulative record length (chars, transcript only, before any carrier): hop 5 ≈ 6.6k, 9 ≈ 10.3k, 10 ≈ 12.1k, 12 ≈ 16.6k, 15 ≈ 21.9k, 18 ≈ 27.2k, 20 ≈ 30.6k. baton's handoff cap is now 8,700 chars (lib/handoff_check.py), so from about hop 10 the chain holds 1.4–3.5× more than baton can carry.
Run: `cd /tmp/deep/C; for k in 1..20: python3 c10.py build k → run prompts → python3 c10.py finish k`; then `python3 c10.py test`. Map: /home/claude/.mapD/c10_map.json only.
