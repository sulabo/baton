---
name: driftmap
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/lib/fresh.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/lib/check.sh *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/concepts.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/candidates.py scan *)
description: Builds a concept-level graph of the project's knowledge and keeps it fresh. Checks where decisions, code and docs say different things, where there are two sources of truth, and where references are broken, then creates or updates CONCEPTS.md. The output is an LLM wiki that an AI can quote directly. Triggers on English requests such as "build a concept map", "map the concepts in this repo", "find where the docs and code disagree", "check this repo for drift", "concept graph", "is CONCEPTS.md still fresh", "show concept candidates", "alias candidates". Also triggers on Korean requests such as "개념 지도 만들어줘", "지식 정리해줘", "문서랑 코드 안 맞는 거 찾아줘", "온톨로지 점검", "개념 그래프", "신선도 점검", "개념 후보 보여줘", "별칭 후보".
---

# Ontology — concept graph and check-up

## Language

Reply in the user's language. Write CONCEPTS.md in the language of the existing file; if there is none, in the language the user writes in.

## Modes — five of them; decide which one first

Whether `CONCEPTS.md` exists settles most cases.

| Mode | When | What it does | Cost |
|---|---|---|---|
| **① First build** | There is no `CONCEPTS.md` | All of steps 1–6. Pick the concepts and fill the four faces and the edges | High |
| **② Check-up** | It exists, and you want to know its current state | Steps 3–5. **Don't touch any file**; write only in the report | Medium |
| **③ Update** | It exists, and something changed since | Steps 3–7. Refill only the concepts that need a re-check | Medium |
| **④ Freshness check** | Often. The default entry point | Looks only at git history and the decision log. Computes which concepts need a re-check, then stops | Almost none (except the first run) |
| **⑤ Candidate review** | It exists, and the user says "show candidates", "alias candidates", "new concept candidates" | Shows the alias and new-concept candidates found in the session logs and puts **only what a person picks** into the map | Low (a script) |

**"Almost none" does not apply to the first run.** An existing `CONCEPTS.md` has no metadata lines,
so every concept starts as `checked=unknown`. The first two or three runs are really mode ①.

**Mode ④ looks at both git history and `DECISIONS.md`.** Looking only at files misses the whole state of
"the code is the same but the decision changed" — that is, "not built yet". That is exactly why this skill exists.

**Mode ④ is the default entry point.** Run ④ first to pick the concepts that need a re-check. If there are none, stop there.
If there are some, take only those into ② or ③. Don't re-check every concept every time.

**The difference between ② and ③ matters.** A check-up is a diagnosis; an update is the treatment.
"What is out of sync right now?" is ②. "Clean it up" is ③. If unsure, start with ②, report, then ask.

**Some signals mode ④ can't catch.** A person has to notice these and come in.

- The concept changed as a whole (the concept list itself has to be redone)
- Many docs were retired at once
- A big implementation finished at once
- Nobody has looked for a long time

## What to read — only the files of your mode

The steps and formats are in files in this skill's folder. Once the mode is picked, read its files in one go, in full, before you start; leave the others closed.

| Mode | Read |
|---|---|
| ① First build | `FIRST_BUILD.md`, `MAP.md`, `WRITING.md` |
| ② Check-up | `FRESHNESS.md`, `MAP.md` |
| ③ Update | `FRESHNESS.md`, `MAP.md`, `WRITING.md`; if the concept list itself is redone, also step 2 in `FIRST_BUILD.md` |
| ④ Freshness check | `FRESHNESS.md` |
| ⑤ Candidate review | `CANDIDATES.md`; for promoting a new concept also `MAP.md` and `WRITING.md` |

- `MAP.md`: the Korean and English key names, `concepts/` notes, the shape of one concept (faces, metadata line, status words), the four kinds of mismatch, edges, steps 3–5, `AGENTS.md`, broken references, re-running, limits.
- `FIRST_BUILD.md`: steps 1–2 (survey, pick concepts) and the skeleton of a new `CONCEPTS.md`.
- `WRITING.md`: step 6 (the output format of `CONCEPTS.md`) and step 7 (fixing, only after approval).
- `FRESHNESS.md`: the freshness script, its verdicts, decision changes.
- `CANDIDATES.md`: the candidate script and what to do with the person's pick.

The plugin folder is `${CLAUDE_PLUGIN_ROOT}`. The files above write it as a variable that the shell doesn't have, so put this folder in its place in every command you run from them. On Codex, if it is empty here, it is the folder two levels above this file's folder.

If a `concepts/` folder with `_색인.md` sits next to `CONCEPTS.md`, don't edit `CONCEPTS.md` by hand: it is generated from those notes. Before re-reading or changing concepts there, in any mode, read "When `concepts/` exists" in `MAP.md`.

## Don'ts

- Splitting into 30 concepts (can't be maintained)
- Making a new separate file for the relation map (nobody opened one in a week)
- Storing shared-file relations in the metadata line (they explode around hub files)
- Writing an edge on one side only (that is prose, not a graph)
- Checking paths without checking whether they are tracked (an outside repo comes out as "fresh")
- Fixing files in mode ② (a diagnosis is not a treatment)
- Writing mode ⑤ candidates into `CONCEPTS.md` before a person picks them (prompt phrases leak into a tracked file)
- Inventing new status words (counting becomes impossible)
- Marking severity with symbols (call it by name)
- Judging "doc error" without looking at the code (misjudges "not built yet")
- Confirming a subagent report as a defect without checking the source
- Filling in decision records by guessing
- Closing a "not built yet" by fixing the doc
- Leaving `CONCEPTS.md` uncommitted
- Keeping the output only in a central folder
