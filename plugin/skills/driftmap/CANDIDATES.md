# Ontology skill — candidates

## Mode ⑤ — candidate review (spec section 21: observe → candidates → verify → a person promotes)

The script does the observing, the candidates and the verification deterministically. **The agent shows them, a person picks, and only what was picked is written.**
The evidence and thresholds are in section 8 of `docs/research/ONTOLOGY_DESIGN.md` in the baton repo.

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/lib/candidates.py scan <repo root>
```

From this repo's Claude Code session logs (including sessions opened outside the repo that worked on this repo's files), it collects "a human prompt → the files edited in that turn" and gives two kinds. It reads all the session logs once, so it can take tens of seconds.

- **Alias candidates**: a turn edited a concept's `files`, but the prompt didn't match the concept's title or aliases. The phrase from that prompt.
- **New concept candidates**: after a prompt that matched no concept, files that are in no concept's `files` were edited. What it really is is **a group of files**; the phrase is a suggested name.

Both remain only if seen on 3 or more different days, not overlapping existing titles or aliases, and the number of other prompts that phrase matches (misfires) is at most the number of hits.
The candidates are only in a cache outside the repo (`~/.cache/baton/candidates/`), and prompt text is not kept.

**Don't report 0 candidates as "none".** Pass on the per-stage counts of the output as they are — whether too few sessions and turns meant it couldn't count,
or there were observations but the checks dropped them (counts per reason), are different things. If there is a `map warning:` line (`지도 경고:` in Korean output), pass it on too — concepts the parser couldn't read were left out of the candidates.

After a person picks:

| The person's answer | What to do |
|---|---|
| Promote an alias | `python3 ${CLAUDE_PLUGIN_ROOT}/lib/candidates.py promote-alias <number> "<phrase>" <repo root>` — **always quote** the phrase (if a two-word phrase is split, the argument count is wrong and it is refused). It is added only to `aliases=` (`별칭=` in a Korean map) on that concept's metadata line — or, if `concepts/` exists, to that note's `aliases` frontmatter, and `CONCEPTS.md` is rebuilt (a hand-edited `CONCEPTS.md` is refused first). If the person rephrases it (for example, drops a particle), add the rephrased words. If the phrase contains a secret, a home path, the user name, or a word from the private-words list in the config, it is refused and not written (the map may be public). It also refuses a phrase with `Concept N` in it (it would become a false edge), a section with two metadata lines or whose first metadata line is inside a code fence, and a map the parser can't read to the end — a person cleans those up first |
| Promote a new concept | The script doesn't write it. **Actually open** the candidate files, draft the four faces and the metadata line with steps 3–5 of mode ③, show it, and write it after approval. The name is picked by the person from the suggested phrases, or made up anew |
| Discard | `python3 ${CLAUDE_PLUGIN_ROOT}/lib/candidates.py dismiss <candidate id> <repo root>` — it won't show from the next scan on |
| No answer, or later | Do nothing |

**MERGE, DELETE and REPARENT are not offered as candidates** — a person judges them directly in mode ③.
