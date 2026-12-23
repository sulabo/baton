# Ontology skill — writing and fixing `CONCEPTS.md`

Steps 6 and 7, for modes ① and ③. Steps 3–5 are in `MAP.md`; the skeleton of a new file is in `FIRST_BUILD.md`.

### 6. Output

Create **`CONCEPTS.md` inside that project** (don't collect them centrally — knowledge that leaves the project
is not read in that project). **Commit it to git** — a map that isn't committed doesn't exist on another machine.

Structure:

1. **Header** — the date written, and a status statement ("if this differs from reality, reality is right")
2. **Summary table** — `| # | Concept | Status | Severity | One line |` (Korean: `| # | 개념 | 상태 | 심각도 | 한 줄 |`). Mismatches at the top, ordered by severity within them
3. **One section per concept** — the metadata line first, then the four faces
4. **Confirmed to agree** — with evidence. **This is an asset too.** If it already exists, don't delete it
5. **Retired concepts** — don't delete them
6. **Not checked** — don't hide them
7. **Maintenance rules**

Severity is `high` · `medium` · `low` (Korean: `높음` · `중간` · `낮음`).

The parser reads `## N. title` as a concept section and ends it at the next numbered section or at any heading without a number,
so the closing sections (confirmed, retired, not checked, maintenance rules) must not have numbers.

**Match summary-table rows and body sections one to one.** A concept that was in the summary table with no body section
has really been found (docs repo #7 and #18). The file doesn't have to be at the root —
a meta-notes project keeps it at `docs/CONCEPTS.md`. Wherever it is, link to that path from `AGENTS.md`.

Then add **a one-line link** to the doc list in `AGENTS.md` (or `CLAUDE.md`).
It is found only if a file read in every session points to it.

This is how the map is read. baton's prompt hook adds a **concept index** once to a session's first human prompt (again after a compaction) —
one line per concept, `N. name — one line · files: first three files (+N)` (`파일:` in Korean output), at most 1,500 characters (`lib/concepts.py index`, turn it off with `BATON_CONCEPT_INDEX=off`). A concept whose status can mislead (stale doc, two sources of truth, not built yet, undecided) gets a note after its name, such as `(stale doc: the code and concept 9 decide)`; the concept named in `neighbors=…(source of truth)` is the one that decides. In Claude Code, opening a file with Read adds one line, once per concept per session (`hooks/concept-caution.py`, off with `BATON_CONCEPT_CAUTION=off`). For a stale doc the line fires on the stale doc itself — the paths cited **with a line number** in the unresolved part of `Mismatch` — not on the code, which is right; for the other states it fires on `files=`. The line carries the summary table's `One line` and where to read: the concept's note when `concepts/` exists, otherwise `CONCEPTS.md:<line>`. So when a doc is stale, cite it with a line number in `Mismatch`. Keep `status` and the source-of-truth neighbor accurate: these notes are only as right as the map.
The agent picks the concept that fits the task from that index and opens its files first (the index is a navigation anchor — check actual behavior in the code). So make names show what the concept is about,
and write **the first file of `files=` as the concept's entry point** (the file to open first). The one-line summary is only what follows ` — ` (a dash with spaces on both sides) in the concept heading (if there is none, only the name) — the summary table's `One line` column records how a mismatch went, so it is not read. To say in one line what a concept is about, add `— description` to its heading.
A concept whose status starts with the word `retired` (or `폐기됨`, `폐기`) is left out of the index, and home-directory absolute paths and `~/` paths are left out of its file list. Files that no longer exist in the repo are left out too, and the concept gets a note such as `(2 files gone)` — a sign its `files=` needs updating. At session start the prompt hook also moves a concept to the front, marked `(in handoff)`, when HANDOFF.md's files or next-actions section names its first file — so keep the main file first in `files=`. See the current index with `python3 ${CLAUDE_PLUGIN_ROOT}/lib/concepts.py CONCEPTS.md index`.

### 7. Fixing — only after approval

**Don't fix things on your own.** Report them split by kind.

- **Closed by fixing** (stale docs, numbers) — fix after approval
- **Must ask the owner** (adding a decision to the log after the fact, marking a reversal) — the value of a decision record is not "what"
  but **"why, and what was rejected"**, and only the person who decided has that.
  **What is banned is not "writing it for them" but "filling it in by guessing".** If the owner gives the reason and the rejected alternatives,
  write it in `DECISIONS.md`. If those two are empty, don't write it
- **Needs a judgment** — lay out options and ask. Attach a recommendation, but don't push it

**Don't delete** resolved items; **mark them "resolved(date)"** (`해소됨(날짜)` in a Korean map).
