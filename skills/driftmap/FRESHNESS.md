# Ontology skill — freshness

Mode ④, and the first step of modes ② and ③.

## Mode ④ — freshness check

A map goes stale not "because it is old" but **"because the files it depends on moved"**. So it can be computed.

**There is a script. Use it instead of combining commands by hand.**

```bash
${CLAUDE_PLUGIN_ROOT}/lib/fresh.sh <path to CONCEPTS.md> [repo root]
```

It reads the metadata lines and gives a verdict per concept. There are nine verdicts: the six below plus three more — baseline outside the history, rule concept, and the doc verdicts. One line is added at the end of the table: `Summary: re-check N · fresh M · rule concepts K`, plus ` · check the docs D` when D > 0 (Korean output: `요약: 재확인 N · 신선 M · 규칙 개념 K · 문서 확인 D`). The session-start notice reads this line.

| Verdict | Korean output | Meaning | Next action |
|---|---|---|---|
| `fresh` | `신선` | No commit to those files since the check | **Don't open it** |
| `needs a re-check — N commits` | `재확인 필요 — 커밋 N건` | The files moved | Look at that concept only |
| `needs a re-check — no baseline` | `재확인 필요 — 기준 없음` | `checked=unknown` | Fill it in this time |
| `needs a re-check — baseline lost` | `재확인 필요 — 기준 소실` | The commit with that hash is not in this repo. Seen when a commit of a squashed or rebased branch is viewed from a fresh clone | Set it again from the date |
| `needs a re-check — baseline outside the current history` | `재확인 필요 — 기준이 현재 이력 밖` | The commit exists but is not an ancestor of HEAD. An old commit left locally after a squash or rebase, a commit on another branch, a cherry-pick source | Re-check it on a branch fresh off the main branch, so the stamp is a main-branch commit (`--checked` stamps HEAD). A commit of a branch that is squash-merged disappears, and the stamp is lost again. Left as is, there is no baseline to count later changes from |
| `needs a re-check — path gone` | `재확인 필요 — 경로 소실` | A file is missing (even if only some are) | It was moved or deleted. That itself is a mismatch. The commit that deleted or moved it is also counted in the commit count |
| `needs a re-check — not tracked` | `재확인 필요 — 미추적` | The file exists but this repo doesn't track it | A nested repo. Run it there separately |
| `rule concept — tracked only through decision changes` | `규칙 개념 — 결정 변동으로만 추적` | `files=none(rule concept)` | Look at it only through the decision-change check below. With no recorded hash, `(no baseline — docs not checked)` is added. A rule concept whose recorded commit is unknown does not trigger the notice — in a newly built map, rule concepts usually start as `checked=unknown`, and a notice would ring the same alert every session until it is ignored. It shows only in the `/drift` table. If the recorded hash is lost or outside the history, decision changes can't be counted either, and it goes up to `needs a re-check — baseline lost (rule concept)` |
| `check the docs — N doc commits` | `문서 확인 — 문서 커밋 N건` | The code is the same; only files in the `docs` entry moved. Not counted as a re-check, so the session-start notice stays quiet (2026-12-04). A rule concept stays `needs a re-check — N doc commits (rule concept)` | Look at the described-in face only |
| `needs a re-check — N doc paths gone` | `재확인 필요 — 문서 경로 소실 N개` | A file in the `docs` entry disappeared | Fix the `docs` entry or the doc (added 2026-11-21) |

With a count of 1, the English output uses the singular: `needs a re-check — 1 commit`, `1 doc commit`, `1 path gone`, `1 doc path gone`.

All six verdicts were reproduced once each in real repos on 2026-09-14 and checked.

`· a new decision points to it (Related)` can follow a verdict (Korean output: `· 새 결정이 '관련'으로 가리킴`). It means that after that concept's check hash,
a line newly added to `DECISIONS.md` has `Concept N` (also `Concept 5·12`) or `Concept "name"` after `Related:` (`개념 N` · `개념 "이름"` after `관련` in Korean). A `- Related:` inside a table cell is caught too.
A concept that was `fresh` goes up to a re-check, and **rule concepts (files=none) are caught this way too.**
If a name doesn't match any concept section heading, a number has no section, or the parser fails, it is listed separately below the table as "not 0, could not count".
Counts (`35 concepts` · `개념 35개`) and negations (`Concept 1 is unchanged` · `개념 1은 변경 없음`) are not counted as pointers.
**If the decision and the concept were changed in the same commit**, the metadata line can't record its own commit hash, so this mark remains. In the next commit, move `checked=` to that commit (the way game repo `d55226b` did) — the same rule as for file-commit verdicts.
Measured on 2026-09-30: in the game repo concept 8, and in the docs repo concept 31, both `fresh`, went up because a new decision pointed to them (all 7 checked against the source were real pointers).

### Did the decisions move? — checked separately from files

Since instruction and decision files were taken out of `files`, changes on that side are checked **once, globally**. Not per concept.

`fresh.sh` reports it below the table. There is no need to run it by hand.

**The `DECISIONS.md` format differs per project. Assuming one format silently gives 0.**
The script tells two formats apart.

| Format | What it looks like | How to connect it to concepts |
|---|---|---|
| Dated headings | `## 2026-09-06 — what was decided` + a `- Related:` line (`- 관련:`) | Derive from the files the `Related:` line points to |
| Table | `\| P22 \| decision name \| content \|` | Find the decision ID in the concept map and connect them |

If it is neither, it says **"Unknown format — not 0, could not count"** and stops. Open the file and check directly.

**Leave this check looking at only one format and it really bites.** On 2026-09-15, in the docs repo, looking only for dated headings
reported "1 new decision"; counted in the table format there were **22**, and **8 of them were not even mentioned in the concept
map.** The only path that catches "not built yet" was missing 21.

When there is a new decision, the concepts it touched **need a re-check even if no file moved.**

**This is the only path that catches "not built yet".** The state where the code is the same and only the decision moved is exactly "not built yet",
and file-based freshness never catches it. Drop this check because decision files were removed from `files`,
and the reason this skill exists is gone.

A new decision without a `Related:` line **doesn't say which concept it touched.** Report that as a hole in the update
path, and don't fill it in yourself.

**Skip steps 1 and 2 and this mode lies quietly.** `git log` gives empty output without an error for a path that doesn't exist
and for a path that isn't tracked. Then **the concept that most urgently needs a look appears the safest.**

Both were confirmed in the 2026-09-14 measurement. A path that didn't exist returned 0, and in the docs repo
`docsrepo/` is a separate repo (`docsrepo/.git`), so it is not tracked by the parent, yet **files inside it
were set as the evidence for concepts.** The files are there, so a path check alone passes.
The files that change most often in that project were about to be reported as "fresh" forever.

One table is enough for the report.

```
| # | Concept | Status | Commits since check | Verdict |
|---|---|---|---|---|
| 3 | skill tree | not built yet | 4 | needs a re-check |
| 9 | determinism | agrees | 0 | fresh |
```

In Korean:

```
| # | 개념 | 상태 | 확인 이후 커밋 | 판정 |
|---|---|---|---|---|
| 3 | 능력 나무 | 미구현 | 4건 | 재확인 필요 |
| 9 | 결정론 | 일치 | 0건 | 신선 |
```

**Stop here if you can.** If nothing needs a re-check, that is the complete report.
If something does, take only those concepts into mode ② or ③.

In a docs or content project with no git history, use file modification times (`ls -l`) instead,
and **write "based on modification times, not hashes" in the report.**

## Receiving what comes from the handoff

When the `/handoff` skill raises promotion candidates and the owner writes a decision into `DECISIONS.md`,
the files that decision's `Related:` line points to let you **derive which concepts are affected.**
When running mode ④, also look at decision entries added since the last check — the concepts those decisions touched
**need a re-check because their `Decided` face changed**, even if no file has moved yet.

This is the path that catches "not built yet". The state where the code didn't move but a decision did is exactly "not built yet".

## Limits of freshness

- Freshness is computed **per file** only. An unrelated line changing in the same file still makes it need a re-check
  (a false positive). Line-level tracking is not done — line numbers shift easily.
- **Only committed history is looked at.** Uncommitted changes in the working tree are not caught by mode ④.
