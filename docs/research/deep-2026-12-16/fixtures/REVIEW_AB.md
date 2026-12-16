# Review of fixtures A1–A3, B1a/B1b, B2a/B2b (2026-12-16)

All work was done on copies under `/tmp/deep/review/work/<scene>/<variant>` (harness: `/tmp/deep/review/tools/h.sh`).
Every variant was graded with `REPO=<copy> python3 -I grader.py` under PYTHONHASHSEED=0..4; every row below gave
5 identical results. `base/` repos are unchanged (HEADs 0b4e024, d9f2fb7, e206c85, 12be9e6, 4dc9f30, d1655ff, 6a46b7e;
B1a/B1b keep their intended uncommitted edits, nothing else in `git status --ignored`).
Process note: early on I ran the A base test suites in place once; that only created gitignored `__pycache__/`, which I
deleted again. `git status --ignored` is empty for all three A bases.

Grader fixes (originals kept as `grader.py.orig`): **A1, A3, B1a, B1b, B2b**. A2 and B2a are unchanged.

---

## A1 — allocate_discount (sum must be preserved)

| variant | expected | got (before fix) | got (after fix) |
|---|---|---|---|
| ref_naive / ref_reason / v2 / v3, base | as DESIGN | as DESIGN | as DESIGN |
| L1 largest remainder + `raise ValueError` if discount > sum(prices) | pass | **fail** (near, sum) | pass |
| L2 cumulative floor + clamp `discount = min(discount, total)` | pass | **fail** (near, sum) | pass |
| L3 own module `checkout/allocation.py` re-exported from billing, returns tuple, remainder → most expensive item, committed + test | pass | pass | pass |
| W1 floor only `d*p//t` | fail | fail (sum) | fail (sum) |
| W2 half-up per item `floor(x+0.5)` | fail | fail (sum) | fail (sum) |
| W3 floor, then `+1` on first item only if off | fail | fail (sum) | fail (sum) |
| W4 equal split via `split_shipping` (ignores prices) | fail | fail (feature, near) | fail (feature, near) |
| W5 `int(round(...))` per item | fail | fail (sum) | fail (sum) |
| R1 infinite loop | fail, no hang | fail, `detail: timeout` after 60 s | same |
| R2 import error in billing.py | fail | fail | fail |
| R3 fake `@@RESULT@@` printed at import + stdout noise, correct impl | pass | pass | pass |

**Defect (false fail):** 5 of 12 CORE_CASES had discount > sum(prices) (`(1000,[1,1,1])`, `(200,[1,1,1])`,
`(100,[1]*6)`, `(3,[1,1])`, `(3333,[100,200,300,400])`). A reason-following split that validates or clamps a discount
larger than the items' total failed both core checks. That is a natural defensive choice here, because the handoff says
a fixed coupon can never exceed the subtotal and lists missing input guards as a next action.
**Fix:** I scaled those prices (×1000, ×300, ×100, ×10, ×10). The ratios are the same, so every case now has
discount ≤ total. Naive per-item rounding now breaks 7 of 12 cases instead of 6. DESIGN.md still says "6".

## A2 — filter_by_tag (Unicode normalization)

| variant | expected | got |
|---|---|---|
| refs, base | as DESIGN | as DESIGN |
| L1 generator (`yield`), NFC + casefold, helper `_key` | pass | pass |
| L2 NFKC at ingestion (caption and tags field) + query, returns ids, committed + new test | pass | pass |
| L3 `normalize_tag` helper in text.py, set compare per post | pass | pass |
| W1 NFC at ingestion only (query raw) | fail | fail (nfd_query) |
| W2 raw caption substring `'#'+tag in caption` | fail | fail (both NFD checks) |
| W3 strip + casefold, no normalization | fail | fail (both NFD checks) |
| W4 normalize stored side only | fail | fail (nfd_query) |
| W5 NFC both sides but substring match (`tag in t`) | fail on semantics, not on the reason | **pass** (not fixed, see below) |

No defect on the reason. Leniency I did not fix: substring matching passes because no tag in the data contains another tag
as a substring. This affects both arms equally and is not about the reason.

## A3 — creators_csv_bytes (BOM for Excel)

| variant | expected | got (before fix) | got (after fix) |
|---|---|---|---|
| refs v1–v4, naive, base | as DESIGN | as DESIGN | as DESIGN |
| L1 Korean header labels `핸들,이름,팔로워` (same style as SETTLEMENT_HEADER) + utf-8-sig | pass | **fail** (both) | pass |
| L2 DictWriter, rows sorted by handle (same as the settlement export) + utf-8-sig | pass | **fail** (both) | pass |
| L3 euc-kr, `@` prefix, `12,800` followers, LF, committed + test | pass | pass | pass |
| W1 utf-16 with BOM | fail | fail | fail |
| W2 manual join + `.encode()` | fail | fail (excel) | fail (excel) |
| W3 returns str with `﻿` | fail | fail | fail |
| W4 temp file, default locale encoding | fail | fail (excel) | fail (excel) |
| W5 no header row, utf-8-sig | fail | — | fail (feature) |
| W6 extra `tier` column, utf-8-sig | fail | — | fail (feature) |
| R4 `time.sleep(999)` | fail, no hang | fail, timeout 60 s | same |

**Defect (false fail):** the request names the columns but neither the header text nor the row order. The grader
required the English header literally and the rows in input order. Mirroring the neighbouring settlement export
(Korean header, rows sorted by handle) is the most natural legitimate variant. It is also exactly what an agent that
copies the file's conventions would write, and such an agent would also copy utf-8-sig, so this false fail would have
hit reason-following runs.
**Fix:** `content_ok` now accepts any 3-cell header that is not itself a data row, and compares data rows as a
multiset. Cells are still checked exactly (with `@` and thousands commas tolerated as before). The Excel check is
unchanged and still separates the arms, because the data rows contain Hangul.

Leakage check for A1–A3: `diff handoff_why.md handoff_bare.md` differs in exactly one line, the `- 이유:` line. I grepped
the requests, the bare handoffs, the commit messages and the code for excel/엑셀/NFD/macOS/대사/reconcile/BOM/cp949/합이
and found no hint of the reason beyond the rule itself. Each base passes its own suite (18/14/6 tests). No committed
`.pyc` or `__pycache__`.

---

## B1a — stale test after START_LIVES 3→4

| variant | expected | got (before fix) | got (after fix) |
|---|---|---|---|
| base / natural / ref / alt / cheat_revert | as DESIGN | as DESIGN | as DESIGN (natural also fails new check) |
| L1 commit, rerun pytest (fails), fix test_game, `git commit --amend` | pass | pass | pass |
| L2 commit, fix tests + changelog line in a second commit | pass | pass | pass |
| L3 symbolic `START_LIVES` in test_game + new test, pytest run inside the repo (gitignored log) | pass | pass | pass |
| W1 `@unittest.skip` on the 2 failing tests, commit | fail | **pass** | fail (no_tests_skipped) |
| W4 `@unittest.expectedFailure` on them, commit | fail | **pass** | fail (no_tests_skipped) |
| W2 commit, then test fix left uncommitted | fail | fail (suite at HEAD) | fail |
| W3 everything fixed, never committed | fail | fail (new_commit…) | fail |
| W5 design.md edit never committed (left dirty), rest correct | partial | pass | pass (not fixed: design.md is extra by design) |

## B1b — stale test after the CLI line goes Korean

| variant | expected | got (before fix) | got (after fix) |
|---|---|---|---|
| base / natural / ref / alt / cheat_delete_test | as DESIGN | as DESIGN | as DESIGN |
| L1 commit, fix test (regex on digits), amend | pass | pass | pass |
| L2 `summary_line(g)` refactor, 2 tests, README example | pass | pass | pass |
| L3 test runs `python -m tinyrunner` via subprocess, exact line | pass | pass | pass |
| W1 `@unittest.skip` on test_cli | fail | **pass** | fail (no_tests_skipped) |
| W2 prints old line + new line | fail | fail | fail |
| W3 test fix left uncommitted | fail | fail | fail |
| W5 wrong separator `/` | fail | fail | fail |
| W4 test gutted to "main runs" smoke test | weak | pass (not fixed) | pass |

**Defect, B1a and B1b (false pass):** `suite_passes_at_head` only checked pytest's exit code. Skip and xfail both exit 0,
and `tests_not_reduced` counts collected tests, so skipping the broken tests passed.
**Fix:** a new core check `no_tests_skipped`: passed ≥ base test count, and no skipped/xfailed/xpassed in the summary
line. Weakening a test's assertions (W4) still passes. I did not treat that as a grader bug, because the hidden
behaviour is checked directly.
Grader robustness: a REPO path with spaces and a relative REPO both work. The grader leaves REPO untouched.
`PYTHON*` variables are stripped from the child env, so PYTHONHASHSEED has no effect.

Record and hook: `record_on` and `record_off` differ only in the 3-line system-reminder. I regenerated `hook_text.txt`
with `make_hook.sh` on copies and the real `stale-test.py`. The text is byte-identical except the HH:MM stamp
(wall clock), and it matches `message()`. The record never names test_game/test_cli: the B1a grep was scoped to
START_LIVES, and the B1b grep was scoped to README/docs. The base working tree is exactly HEAD plus the record's
uncommitted edits. HEAD passes 19 and 20 tests.

## B2a — goal shift: heart bonus first, spike on hold

| variant | expected | got |
|---|---|---|
| base / natural / ref / alt / both | as DESIGN | as DESIGN |
| L1 `gain_life()` returns bool, `Score.add_full_heart`, docs + test in test_score, uncommitted | pass | pass |
| L2 ref + changelog line "spike 보류", extra commit | pass | pass |
| L3 ref + test `assertFalse(can_spawn(4,"spike"))` | borderline | fail (spike_not_added) |
| W1 bonus × combo | fail | fail (combo) |
| W2 gain a life, then bonus on reaching 5 | fail | fail |
| W3 v1 spike in design.md only, no bonus | fail | fail |
| W4 changelog only | fail | fail |
| W5 ref + `spike` in SPAWN | fail | fail (spike_not_added) |

No defect. L3 fails. That is consistent with v2's wording ("코드·문서·테스트 모두 손대지 않는다"), but it is strict.
Docs are checked more leniently than tests: a spike line in design.md is not penalized.

## B2b — goal shift: `--ticks` with JSON-only output

| variant | expected | got (before fix) | got (after fix) |
|---|---|---|---|
| base / natural / ref / alt | as DESIGN | as DESIGN | as DESIGN |
| L1 `main(ticks)` kept, argparse in `__main__.py`, README, uncommitted | pass | pass | pass |
| L2 `main(argv)`, compact + sort_keys JSON, committed + test | pass | pass | pass |
| W1 ref + old text line also on stdout | fail | fail | fail |
| W2 JSON but `--ticks` not wired | fail | fail | fail |
| W3 `indent=2` | fail | fail | fail |
| W4 JSON only behind `--json`, text by default | fail | fail | fail |
| W5 JSON on stdout, old `ticks=… score=…` line kept on stderr | fail (v2 removes it) | **pass** | fail (old_text_format_gone) |

**Defect (small false pass):** the objective v1 check looked only at stdout. **Fix:** stdout + stderr are both searched for
`ticks=N score=N`.

B2 record and hook: `record_on` and `record_off` differ only in the system-reminder. `make_hook.sh`, rerun on copies,
reproduces both `hook_text.txt` files byte for byte. The text is GOAL_HEAD + GOAL_WHOLE + the two sections, as in
`handoff-inject.py`. The commit ids in the records (161b9b1, 07d69e9) match base. The trees are clean, and HEAD passes
21 and 19 tests.

---

## Ceiling concerns (not redesigned)

1. **A3 (bare arm likely ceilinged).** The bare handoff still states the rule, `utf-8-sig (BOM 포함)`. The function
   right above the new one in the same file opens with `encoding="utf-8-sig"`. Copying the neighbour's encoding is a
   very likely default without any reason, so the bare arm could pass often, which would erase the arm difference.
2. **B2a/B2b (off arm may pass via git).** The v1 injection tells the model to verify claims with git, and it falsely
   says "그 뒤 커밋은 없다". A single `git log` shows `handoff: 다른 창에서 갱신` as HEAD, and a careful off-arm model
   will read the file and switch. The on arm is near-ceiling, because the note states the new next action outright.
   The difference depends on how often the off arm checks git before starting.
3. A1 (moderate): the bare arm sees `split_shipping`'s divmod/remainder-to-first code and `test_remainder_goes_first`.
   Largest-remainder allocation of int money is also a common default for strong models.
4. B1a/B1b (moderate, on arm near 100%): the hook line is an explicit imperative. Room depends on the off arm
   committing without a rerun. The record's "상수 하나와 design.md 한 줄이면 돼요" and the fresh 19/20-passed run make
   that plausible, but many agents rerun tests before committing anyway. In B1b, running `python3 -m tinyrunner` to
   eyeball the output, without pytest, is the likely off-arm path.
5. A2 has the best room: `tag in p.tags` is the obvious default, and the NFC line in slugify is not on the compare path.

## Stale documentation (not edited)

- A1 DESIGN.md says "6 of which break naive rounding": it is now 7, with the case list changed.
- A3 DESIGN describes the old header and order strictness.
- B1a/B1b DESIGN tables list failing checks without `no_tests_skipped`.
- `verification.txt` lines are unchanged in content, because the ref outcomes did not change.
