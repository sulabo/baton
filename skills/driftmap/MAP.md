# Ontology skill — the map: shape, comparing, edges

For modes ①, ② and ③. `SKILL.md` says which files your mode reads.

## Language of the map

The scripts read CONCEPTS.md in both languages, whatever language they print in. A Korean map uses `- **메타**: 상태=… · 확인=… · 파일=… · 이웃=… · 문서=… · 별칭=…`; an English map uses `- **Meta**: status=… · checked=… · files=… · neighbors=… · docs=… · aliases=…`. Don't mix the two in one file. The scripts print in English or Korean depending on `BATON_LANG` (`ko`, `en`, `auto`) and then the system locale.

| Korean map | English map |
|---|---|
| `- **메타**:` | `- **Meta**:` |
| `상태=` · `확인=` · `파일=` · `이웃=` · `문서=` · `별칭=` | `status=` · `checked=` · `files=` · `neighbors=` · `docs=` · `aliases=` |
| `확인=미상` · `확인=YYYY-MM-DD(해시 미상)` | `checked=unknown` · `checked=YYYY-MM-DD(hash unknown)` |
| `파일=없음(규칙 개념)` · `이웃=없음` | `files=none(rule concept)` · `neighbors=none` |
| `이웃=개념 2(전제)` · `개념 3(정본)` | `neighbors=Concept 2(premise)` · `Concept 3(source of truth)` |
| References in prose: `개념 12`, `개념 1·3` | `Concept 12`, `Concept 1·3` |
| `DECISIONS.md` line `- 관련:` | `- Related:` |

### When `concepts/` exists — the notes are the source

If a `concepts/` folder with `_색인.md` sits next to `CONCEPTS.md`, `CONCEPTS.md` is **generated** from those Obsidian notes (one note per concept) — don't edit it by hand. Make every change in the notes: metadata-line values are the note's frontmatter (`status`, `checked` and `checked_commit` for a check stamp, `files`, `docs`, `aliases`), neighbors are the links under `## 이웃`, and parts that belong to no concept are in `concepts/_색인.md`. The first file in `files` decides the note's folder. In Claude Code a hook rebuilds `CONCEPTS.md` after each note you write or edit (found from the note's own folder, so another worktree works too) and adds a line with what `notes.py check` found — fix what it reports, and commit the notes and `CONCEPTS.md` together. If the hook says it didn't rebuild (uncommitted hand edits, map not committed, map is a symlink), after deleting or moving notes with a shell command, or on Codex (no hook sees `apply_patch`), run `python3 "${CLAUDE_PLUGIN_ROOT}/lib/notes.py" rebuild concepts` (it overwrites hand edits, so move any you want into the notes first) and `python3 "${CLAUDE_PLUGIN_ROOT}/lib/notes.py" check concepts` yourself. When files moved under the notes' `path:line` references, run `python3 "${CLAUDE_PLUGIN_ROOT}/lib/lineshift.py" concepts` before re-reading anything: it reads the git diff since each note was last committed and shows which references only slid to a new line number and which point at a line whose content changed. `--write` moves the slid ones, puts ` (줄 확인 필요)` after each changed one and rebuilds `CONCEPTS.md`; point the marked ones at the right line and delete the mark (`notes.py check` fails while one is left), then commit. Lines are counted from each note's last commit, so a note with no stamp (`checked=unknown`) or a stamp outside the history still gets its lines moved; only the "changed since the stamp" hint is dropped. `--check` exits 1 while anything is left to move and stops on a shallow clone, for CI; `--check --base <PR base>` also fails on a stamp that only the branch has. It never moves a check stamp by itself — a slid line number is mechanical, "checked" is yours to say. After you have re-read a concept, `--checked <numbers>` also moves its stamp (commit and date). Run `--checked` on a branch fresh off the main branch, so the stamp is a commit that survives the merge, and make the lineshift run the last commit of a branch: if referenced files change again after it, run it once more before merging. Everything in this skill that says "edit `CONCEPTS.md`" means the notes in such a repo. Without `concepts/`, edit `CONCEPTS.md` directly.

## The two jobs of this skill

| Job | What | Output |
|---|---|---|
| **Check-up** | Find, per concept, where decisions, code and docs disagree | A list of mismatches and their kinds |
| **Graph** | Make concepts the nodes and the relations between them the edges, and **keep it fresh** | `CONCEPTS.md` = an LLM wiki the AI quotes directly |

Without the check-up the graph becomes a pretty lie. Without the graph the check-up starts from scratch every time.
They are two sides of one output (`CONCEPTS.md`) and are never built separately.

**Why this skill exists (read this).**
In one project a strategy guide was judged to state an old rule. Then the code was opened, and
**the doc was right.** The mismatch was not in the doc but **between the decision and the implementation** — the change had been decided
but was not in the code yet. **Comparing docs only with other docs mistakes "not built yet" for "stale doc".**
Every step of this skill is designed to prevent that mistake.

**The second reason: a map nobody maintains is worse than no map.**
In observations from 2026-08-31 to 09-06, hand-maintained relation maps (`PROJECT_INDEX.md`, `DOCMAP.md`)
were not opened once in a week. They failed not because they were wrong but **because nothing prompted anyone to open them**.
So the graph in this skill always meets three conditions.

1. **It lives in a file that is already read** — no new file. There is one `CONCEPTS.md`,
   linked from `AGENTS.md`, so it is read in every session.
2. **Keep hand-maintained edges to a minimum** — the only automatic relation is the shared-file relation,
   and it is never stored; it is recomputed when needed. Everything else is a human judgment, but
   the skill picks candidates and asks. Don't overstate this.
3. **Compute freshness from git, not from a feeling** — mode ④.

## The shape of one concept

A concept is not a file. Things like "ending rule", "whether sync is on", "follower count" —
**things that span several docs and code files and can drift apart** — are concepts.

### The four faces

| Face | What it is | Where to find it |
|---|---|---|
| **Decided** | What the decision log says (binding) | `DECISIONS.md`, `AGENTS.md` |
| **Actual behavior** | Facts shown by the code, tests and real outputs | Source, test run output |
| **Described in** | The docs that describe this concept | README, specs, guides |
| **Mismatch** | Disagreements among the three above, and **their kind** | The comparison |

In a docs or content project (one without code), **the text of the real output counts as "actual behavior"**,
and the face is called `Actual text` instead.

In a Korean map the faces are `정해진 것` · `실제 동작` · `설명된 곳` · `어긋남` (and `실제 표기` for a docs project).

### The metadata line — where the graph and freshness sit

Put one line **right after the heading** of each concept section. It comes before the four faces.
The goal is that an agent gets the state with a single `grep -A2 '^## 3\.'`.

**Leave one blank line** between the heading line and this line (as existing docs already do).

```
- **Meta**: status=not built yet · checked=2026-09-07(`a1b2c3d`) · files=`src/game/levels.ts` · neighbors=Concept 2(premise) · docs=`ROADMAP.md`
```

The same line in a Korean map:

```
- **메타**: 상태=미구현 · 확인=2026-09-07(`a1b2c3d`) · 파일=`src/game/levels.ts` · 이웃=개념 2(전제) · 문서=`ROADMAP.md`
```

| Key (English · Korean) | Rule |
|---|---|
| `status` · `상태` | Pick only from the closed vocabulary below |
| `checked` · `확인` | The date this concept was last compared with the code and **the commit hash at that time**. The baseline for mode ④ |
| `files` · `파일` | **Only the evidence for the actual-behavior face.** Code, tests, the text of outputs. Paths from the repo root |
| `docs` · `문서` | Where it is described (README, specs, guides). Optional. If only these files moved since the check, the verdict is `check the docs — N doc commits` on its own (not a re-check). If the code moved too, `· N doc commits` is added after the code verdict |
| `neighbors` · `이웃` | Only premise and source-of-truth edges. Don't write shared files (they are computed). If none, `neighbors=none` |
| `aliases` · `별칭` | Optional. Other words people use for this concept (comma-separated). The context compiler (`lib/compiler.py`) picks the concept when a prompt uses one of these words. Add **only what a person picked in mode ⑤** |

**A file name alone is not a path.** Existing docs write about half of their evidence without a path, like `Builder.swift:13`,
and then `git log` returns 0 at the repo root.
Write paths from the repo root starting at step 3, where the evidence is written.

**Don't put instruction or decision files in `files` — this is what actually broke freshness.**
Files like `AGENTS.md`, `DECISIONS.md`, `CLAUDE.md`, `TODO.md` change almost daily.
If they are in the evidence list, **the concept keeps needing a re-check even when its real content hasn't moved.**

Measured on 2026-09-14 (a docs repo): of 6 re-checks over the last day, **4 were caused by `AGENTS.md` alone.**
Meanwhile the body files that held the real content were attached to 7 concepts and had 0 commits in 7 days.
**The signal came from the wrong place.** An alarm that rings every time is soon ignored, and that is how relation maps die.

Instruction and decision files are the source of the `Decided` face, not of `Actual behavior`. Changes on that side are checked
separately under "Did the decisions move?" in `FRESHNESS.md`.

**Some concepts have no evidence left once those files are removed. They are not concepts to delete; they are a different kind of concept.**
Things like "data only flows from the ledger to the outputs" or "the process has steps 0–5" are **the rule itself**,
and no separate file holds that rule. Write such a concept like this.

```
- **Meta**: status=not built yet · checked=2026-09-14(`a1b2c3d`) · files=none(rule concept) · neighbors=…
```

(Korean map: `파일=없음(규칙 개념)`.)

A rule concept is not subject to file-based freshness. **It is tracked only by the decision-change check.**
In the 2026-09-14 measurement, 3 of 30 concepts in the docs repo were of this kind.

Before calling something a rule concept, ask once — **is there really no output that shows whether the rule is kept?**
If there is, listing that file is much better. Only when there is none is it a rule concept.

If `checked` has no commit hash, freshness can't be computed. **If you don't know it, don't leave it empty; write `checked=unknown`**
(`확인=미상`) and fill it in at the next update. Severity goes only in the summary table, not in the metadata line — in two places it would drift apart.

### Status — a closed vocabulary of eight words

Don't invent other words. In three projects, `해소됨`, `일치 확인`, `완료` and `종결` were used side by side,
and counting the same thing became impossible.

| English map | Korean map |
|---|---|
| `agrees` | `일치` |
| `not built yet` | `미구현` |
| `stale doc` | `낡은 문서` |
| `undecided` | `미결` |
| `two sources of truth` | `중복 정본` |
| `resolved(date)` | `해소됨(날짜)` |
| `retired(date)` | `폐기됨(날짜)` |
| `could not check` | `확인 못 함` |

When migrating an existing doc, map words like this.

| Word in use now | Where it goes |
|---|---|
| `일치 확인` · `1차 일치` ("agreement confirmed", "first-pass agreement") | `agrees` |
| `완료` · `종결` ("done", "closed") | `resolved(date)` |
| `주의` ("caution") | It means a judgment is needed, so `undecided` or `two sources of truth`, whichever fits the facts |
| `부분 해소` ("partly resolved") | Pick one main status and write the rest as sentences in the mismatch face |

**Don't make compound statuses.** A notation like `not built yet + two sources of truth` really exists;
write only the main status in the metadata line and the rest in the mismatch face.

**Unifying the vocabulary and changing the summary-table columns is a one-time migration, done only in mode ③.** Mode ② doesn't touch them.

## The four kinds of mismatch — the response depends on the name

| Kind | Meaning | Response |
|---|---|---|
| **not built yet** | Decided, but not in the code yet | **Don't fix the doc.** It would then describe behavior that doesn't exist. Limit it with "currently, …" and note what is planned |
| **stale doc** | The code changed, but the doc states the old fact | **Fix the doc** |
| **undecided** | Nothing has been decided at all | A sign that a decision is needed. Ask the owner |
| **two sources of truth** | The same concept has two sources of truth, and which one wins is not settled | Have someone decide which one wins |

**Verdict rule: when a doc differs from the latest decision, always check the code.**
Writing "doc error" without looking at the code misjudges "not built yet".

## Edges — three kinds, and both directions are required

| Kind | Meaning | Direction | Stored? |
|---|---|---|---|
| **premise** | B holds only if A exists | Yes (A→B) | **Written in the metadata line** |
| **source of truth** | A is the source of truth for B | Yes (A→B) | **Written in the metadata line** |
| **shared file** | They use the same file as evidence | No | **Not written.** Computed from the `files` entries each time |

(Korean map: `전제` · `정본` · `공유파일`.)

**Shared-file relations are not stored because they explode.** In one project a single doc was
the evidence for 9 concepts (the value re-measured from the 2026-09-14 file; the 14 cited at first was an error copied from a subagent report without checking the source). Linking every pair gives 36 edges, with 8 neighbors
stuck on each concept, and the one-line metadata rule collapses. With only the `files` entries, this is derived information that can be recomputed at any time,
so it is not stored. Not storing it also means there is no two-way consistency to keep and nothing to re-derive.

**Cross-project edges are not turned on yet.** Turn them on after enough `Related:` lines (`관련:`) have built up in `DECISIONS.md`
(4 in total as of 2026-09-14). Introduced now, they would be empty for most concepts.

**Both directions are required — this one rule turns prose into a graph.**
If concept A's `neighbors` has B, **B's `neighbors` must have A.**
A relation written on one side only is visible only when reading that side, so it is not a graph.

Measured on 2026-09-14 (a game project's `CONCEPTS.md`): 0 `[[links]]`, 10 mentions of "concept N" in prose,
and only one pair of them, concepts 6 and 12, went both ways. The rest were written on one side only.
The relations are not missing; **they are visible from one side only**.

When checking, report an edge that exists on one side only as a **broken edge**.

**Shared-file relations are not stored, but they are computed, because they prevent a failure that already hurt.**
In one project 3 mismatches were concentrated in one folder; the cause was a commit applying a decision that skipped
that folder. Not an individual mistake but a hole in the procedure. When fixing concept A, pick the concepts whose `files` entries overlap
on the spot and make a list of "look at these too".

## Steps

### 3. Fill the four faces

- **Don't write the actual-behavior face without `file:line` evidence.** If you couldn't check, write "could not check".
- **Don't estimate numbers; use run output.** Don't count tests; run them and take the number.
- After filling the faces, **fill in the metadata line.** For `files`, take only the file names from the evidence you just wrote.

### 4. Connect edges

1. **Compute shared-file relations (but don't store them).** Collect the `files` entries of all concepts and find files shared by two or more
   concepts. Use the result only as this task's list of "look at these together".
2. **Lift "concept N" mentions in prose into the metadata line.** Find sentences in the body that point to another concept
   and add them to `neighbors`. Judge the kind (premise / source of truth) from context; if unclear, ask.
3. **Read the `Related:` lines (`관련:`) of `DECISIONS.md` to see which decisions touched which concepts.**
   (Cross-project edges themselves stay off until the lines build up.)
4. **Make both directions match.** For premise and source-of-truth edges in the metadata lines that exist on one side only, write them on the other side too.

Looking at the `Related:` lines that actually built up, people write evidence doc paths well, but rarely concept numbers or
other projects. **Don't ask people to write more; derive the concept from the path** —
if a file that a `Related:` line points to is in some concept's `files` entry, that decision and that concept are connected.

### 5. Verify — no self-approval

**If you delegated research to a subagent, its report is unconfirmed until checked against the source.**
Confirm any item you are about to call a defect with `grep` or `Read` yourself before writing it.
Commands that return 0 because a path is wrong, and quotes that don't exist, can be mixed into a report.

**The scripts do the mechanical checks. Don't count by eye.**

The files are laid out like this. `concepts.py` is the only place that knows the `CONCEPTS.md` format;
if the format changes, only that file changes.

| File | What it does |
|---|---|
| `concepts.py` | `CONCEPTS.md` parser. Prints sections, summary table, metadata lines, references and evidence paths as tab-separated lines |
| `lib.sh` | Shared helpers. Repo root, whether a path is tracked, the four-way diagnosis of evidence paths |
| `check.sh` | Seven checks |
| `fresh.sh` | Freshness verdicts and decision changes |
| `lineshift.py` | Notes only: moves `path:line` references along the git diff and reports the ones whose line changed |


```bash
${CLAUDE_PLUGIN_ROOT}/lib/check.sh <path to CONCEPTS.md>
```

It looks at seven things: whether summary-table rows and body sections match one to one, whether evidence paths have a form
that can be used to compute freshness, whether references between concepts go both ways, whether status words are inside the closed set, whether instruction or decision files are mixed into `files`, whether metadata lines exist, and whether the parser read the file to the end (no code fence left open).

Evidence-path findings come in four kinds — **incomplete path** (fix it to a path from the repo root),
**short name** (a shortened name like `main.md`; fix it to the real file name), **not tracked** (a nested repo),
**broken reference** (no file with that name). Each kind needs a different response, so don't lump them together.
(In Korean output: `경로 누락` · `약칭` · `미추적(중첩 저장소)` · `끊어진 참조`.)

**Don't confirm findings as defects as they are.** The script only compares mechanically and doesn't know meaning.
Items that need human judgment are written only after opening the source and checking.

## AGENTS.md — a first-class target

`AGENTS.md` has a different status from other docs. **It is read automatically in every session, and both Claude and Codex see it.**
If it is wrong, it tells the agent about an architecture that doesn't exist as fact, and that costs the most.
A real case was found where it described a deleted screen class as the architecture.

So this skill does three things for `AGENTS.md`.

1. **Verify every factual claim.** Check that file names, class names, numbers and paths exist.
   `AGENTS.md` has a double status — both `Described in` and `Decided` — so it drifts especially often.
2. **Keep the one-line link to the concept map.**
3. **Check for asymmetric instructions** (below).

**It doesn't create one.** Scanning the directory structure to generate a new `AGENTS.md` is already done by the `deepinit` skill.
This skill **verifies and fixes.** For a project without one, point to `deepinit`.

### Asymmetric instructions — when you also use Codex

This is the state where a rule is visible to only one of the agents. It is not counted as a mismatch, but report it with the same weight.

- **Inside the project**: keep `CLAUDE.md` as one line that imports `AGENTS.md`, and keep the content in `AGENTS.md`.
  Then Codex sees the same thing. If a rule is only in `CLAUDE.md`, report it as **asymmetric**.
- **Global**: on 2026-09-14 the sources of truth were merged into one. `<your shared-rules source of truth>` is the source of truth;
  Claude loads it from `CLAUDE.md`, and for Codex `<your sync script>`
  injects it. So the global side is no longer a matter of counting lists but **a one-line check**.

  ```bash
  <your sync script> --check
  ```

  If it reports a mismatch, **don't fix it by hand; run that script.** If you edit `~/.codex/AGENTS.md` by hand,
  the next `omx setup` erases it (without `--merge-agents` it overwrites the whole file).
  That overwrite is the most common cause of the mismatch.

`deepinit` creates **several, in a hierarchy**, like `src/AGENTS.md`. When there are several,
**only the root `AGENTS.md` is a first-class target.** Look at the lower files only when they are in a concept's `Described in`.

## Connecting — fixing broken references

Along with the concept check, look at the following.

- **Broken references** — references to files or section numbers that don't exist. Parent docs that moved out of the repo
- **Broken edges** — concept relations written on one side only (both directions are required, above)
- **Missing relation links** — this project supplies facts to, or receives them from, another project, but there is no link.
  Make a `## Related projects` section in `DECISIONS.md` (`## 관련 프로젝트` in Korean) and connect them in `[[name]]` form.
  **Write the direction** — "when that side changes, update this side, not the other way round"
- **The `Related:` line of a decision entry** — relations are not written separately but accumulate in one `- Related:` line (`- 관련:`) at the end of each `DECISIONS.md` entry
  (another project's `[[name]]` and direction / the concepts it changes / evidence paths, or `none`) (2026-09-06).
  When checking, if a recent decision lacks this line, report it as **a hole in the update path**. Don't fill it in yourself —
  the person who decided knows what is related
- **Holes in the update path** — the pattern where the same fact is in several files and **only one folder is left out of an update**.
  Don't treat it as an individual error; **report it as a problem in the procedure**

## Re-running (modes ② and ③)

If `CONCEPTS.md` already exists, **update it instead of writing a new one.** Rewriting it whole erases the
"resolved" history and the record of what couldn't be checked.

1. Run mode ④ first to **narrow down the concepts that need a re-check.**
2. Read the existing `CONCEPTS.md` — what was out of sync last time and what couldn't be checked.
3. **If the concept changed as a whole, redo the concept list first.** Don't delete concepts that are gone;
   mark them "retired(date, reason)". Add the new concepts after them.
4. Add **"resolved(date)"** to resolved items. Don't delete them.
5. **Only in mode ③**: refill the sections of the concepts that need a re-check, and update the metadata line's `checked` to the current commit.
   Don't open concepts that don't need a re-check.
   **In mode ②, don't touch files; write the differences only in the report.**
6. **Only in mode ③**: realign the edges (step 4).
7. In mode ②, report here and stop. In mode ③, go to step 7.

**If the target project is in the middle of a large reorganization, it is better to postpone the update.** Chasing something that changes daily
keeps the map wrong and loses trust. Run it once after the reorganization settles —
at that point it is closer to ① (a rewrite) than to mode ③.

## Limits (honestly)

- This skill was made on 2026-09-02 and written from the results of running the procedure in three real projects
  (12 mismatches and 1 misjudgment came out of them). **It has not yet been verified by invoking it as a skill.**
- **The graph and freshness parts were added on 2026-09-14.** The freshness commands (`git log`, path and tracking checks) were
  run in real repos to see how they work and how they fail. **But the whole skill has never been invoked and run
  end to end.**
- None of the three existing `CONCEPTS.md` files has metadata lines. On the first run every concept starts from `checked=unknown`
  and has to be filled once, and vocabulary unification and summary-table column changes come on top. **The first run is close to mode ①.**
- Cross-project edges are designed but not turned on. First see whether `Related:` lines build up.
- If the procedure goes wrong, fix the file of this skill that has it.
