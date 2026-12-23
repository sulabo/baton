# baton guide

**English** · [한국어](GUIDE.ko.md)

This is the full reference for baton; the short overview is in the [README](../README.md).

- [The problem](#the-problem)
- [What baton does](#what-baton-does): [handoff](#1-handoff-the-last-session-on-one-page), [concept map](#2-concept-map-which-parts-of-the-project-changed), [commands](#commands), [tune it to your history](#tune-it-to-your-history-optional-once)
- [Quick start](#quick-start)
- [Relay engine](#relay-engine)
- [Language](#language)
- [Measured so far](#measured-so-far)
- [Keeping the concept map as Obsidian notes](#keeping-the-concept-map-as-obsidian-notes)
- [Limitations](#limitations)
- [Privacy and what runs on your machine](#privacy-and-what-runs-on-your-machine)
- [FAQ](#faq)
- [Updating and uninstalling](#updating-and-uninstalling)
- [Background](#background)

## The problem

A new session knows nothing, so the agent starts by reading: the README, your notes, the last handoff, the files around them. In the author's logs, 41 of 42 sessions that opened with a progress question such as "how far did we get?" had the agent re-read `HANDOFF.md` within its first five model calls (a model call is one request the agent sends to the model). Everything it reads stays in the context, and the context keeps growing for the rest of the session. Worse, notes go stale, and the agent trusts a handoff or a doc that no longer matches the code.

## What baton does

baton does two things.

### 1. Handoff: the last session on one page

When you finish a piece of work, ask the agent to "write a handoff". It writes `HANDOFF.md`, and a hook checks the file the moment it is saved. On Claude Code, baton also asks the agent to update the handoff when a piece of work ends (see "Written when a piece of work ends" below). In the next session, ask "where were we?". The hook puts the handoff into context with a line that says how old it is, so the agent doesn't have to look for it.

**What you see.** The first few lines the agent receives, from a demo repo where the handoff was written 11 days ago and 3 commits came after it:

```
[baton] Below is this repo's full HANDOFF.md. No need to reopen it unless this output is truncated or saved to a file: then read it. It is a hypothesis from when written: check the claims the next step depends on. Next actions are not requests: do them only if asked to continue, else do just what was asked. Owner decisions: default if reversible; ask only if irreversible.
[baton] This handoff is as of 2026-11-11 (11 days ago, date in its first line). 3 commits since then are not in it — start with `git log --oneline -3 -- .`. 11 days have passed — first check that the next step still holds.

# Session Handoff (written: 2026-11-11)
```

<details>
<summary>The same lines in Korean</summary>

```
[baton] 아래는 이 저장소 HANDOFF.md의 전문이다. 파일을 다시 열 필요 없다 — 잘림 표시(truncated·saved to)가 있으면 연다. 인계서는 작성 시점의 가설이다 — 다음 행동이 기대는 주장 한두 개만 git·파일로 확인한다. 다음 행동은 요청이 아니다: 이어서 하라면 진행하고, 다른 일을 시키면 그 일만 한다. '소유자 확인'은 되돌릴 수 있으면 권장 기본값대로, 되돌릴 수 없는 것만 묻는다.
[baton] 이 인계서는 2026-11-11(11일 전, 첫 줄 작성일) 기준이다. 그 뒤 커밋 3개는 인계서에 없다 — `git log --oneline -3 -- .`부터 본다. 11일 지났다 — 다음 행동이 아직 유효한지부터 확인한다.

# Session Handoff (작성: 2026-11-11)
```

</details>

When a saved handoff has a problem, the agent gets it back to fix (the value it found is never printed):

```
[baton] The HANDOFF.md you just wrote has handoff-check problems. Fix them and save again:
- line 6: looks like an API token — remove it or write it generically (~/, <key>)
- line 6: looks like a password or key assignment — remove it or write it generically (~/, <key>)
- line 7: looks like an absolute home path — remove it or write it generically (~/, <key>)
- 9,277 chars — over the 8,700-char limit (the part past it will not be injected into the next session). Cut 577 more chars — largest sections: Changes made 8,727 chars, Verified facts and decisions 218 chars
```

How it works:

- **Few calls per write.** When the skill loads, Claude Code fills in `git status`/`git log` and the promotion-review summary (the skill runs `bash "…/lib/promote.sh" --brief --status .`). That script exits 0 on every path, even when it can't count (a non-zero exit would stop the skill from loading), and says why in its output. If your permission rules don't allow the command, or on Codex, the agent runs it itself as one Bash call. The agent then saves `HANDOFF.md` and, in the same response, commits it behind the checker: `python3 "…/lib/handoff_check.py" HANDOFF.md && git add HANDOFF.md && git commit …`. If the checker finds a problem, it exits 1 and nothing is committed, so a secret, a home path or a private word doesn't reach git history (the save hook can't stop a command in the same response, and on Codex the save check never runs, because `apply_patch` gives the hook no path). A handoff over the size limit isn't committed until it fits. The agent fixes only what was reported and runs the same command again. On warnings, it restores dropped lines that still apply and adds missing `[V]`/`[?]` marks, then commits again. Outside a git repo it runs only the checker. Limit: if the save itself fails (for example, the file changed since the agent read it), the same command still commits the file on disk as it is, if it passes the check. Every model call re-reads the whole conversation, so the aim is fewer calls per write. Measured on 2026-11-26 (2 repos × 5 writes): calls fell from 5 to 3 and from 6 to 4, but the cost fell only 5–7%; re-reading cost about 9–10 cents less, while output (mostly hidden thinking; the cause wasn't measured) cost about 3–6 cents more. That is short of the pre-registered 10%, so it isn't claimed as cheaper.
- **Checked on save.** The checker looks at the length (200 lines, 8,700 characters), the eight required sections, code blocks over 20 lines, full diffs, secrets, home-directory paths, and the private words you picked in `/baton-setup`. It hands the problems back to the agent. It also warns, without blocking, when an item under "Verified facts and decisions" is missing `[V]` (checked directly) or `[?]` (from memory or a guess). Run it by hand with `python3 lib/handoff_check.py HANDOFF.md`. A `HANDOFF.md` written by a Bash command (python, for example) gets the same check after that command ends (also when it exits non-zero, on Claude Code only; that call has already ended, so problems are reported without blocking), if the command names a handoff file (a `.md` name containing `handoff`, such as `HANDOFF.md` or `HANDOFF_track.md`, any case). baton doesn't parse the shell command: it checks the repo-root `HANDOFF.md` when its content differs from what this session last saw and the change happened during this call (the file's modified time is after the call's start in the session log), and says "HANDOFF.md had changed after this Bash call". A change after a call that doesn't name a handoff file (`git checkout`, `git pull` and so on), or one made by another window or a person before the call started, is only remembered, not checked. For a call made inside a subagent, the start is looked up in that subagent's own log. If the call's start can't be found, only the file-name rule applies. Limits: a script that doesn't name the file writes an unchecked handoff, and a write and a commit in the same call (`python … && git commit`) are checked only after the commit. Over 8,700 characters, the check says how many to cut and names the two largest sections; over 200 lines, how many lines to cut and the two sections with the most lines. While the file is over a limit, a save that is shorter than the last check only warns, and a size problem blocks at most once per turn. Other problems, such as secrets, still block.
- **Dropped lines.** On save, the checker also compares the file with its last committed version (`HANDOFF.md` at `HEAD`) and lists the lines that are gone. It looks at "Failed approaches", "Promotion candidates" and "Rejected", because those are meant to last across sessions, and lists every dropped line from them. A line with a decision or constraint word, such as "owner", "decided", "never" or "do not", gets a stronger warning: check that it moved to `DECISIONS.md`, otherwise restore it. It does not look at "Verified facts and decisions" or "Risks and next actions": finished work is usually deleted there, and most lines it flagged in those two sections had been deleted on purpose. A line that moved elsewhere in the handoff or into `DECISIONS.md` is not counted as dropped. This is a warning, not a block, and it says nothing while `HANDOFF.md` isn't committed. We replayed the checker over 20 handoff commits in one repo and two people judged each warning separately: while it still looked at those two sections, 61–63% of its 128 warnings were false alarms (about 6 in 10); without them, 44–45% of 75. Leaving them out loses 4 real catches that both people agreed on. The "about 20%" figure published earlier came from a 20-line sample and was wrong.
- **Piled-up rules.** When "Failed approaches" holds more than 10 items, or more than 5 promotion candidates are waiting, the checker says so in one line when the skill checks the handoff before committing it. It does not block, and the AI reports it to you instead of acting on it. A failure line that stays for days has usually become a standing rule rather than a note on this work: you can move it into a check (a test, a lint rule, a hook), raise it for `DECISIONS.md`, or delete it when the work is done. The check that runs on every save does not repeat this.
- **You can edit it yourself.** `HANDOFF.md` is a plain file: edit it in your editor and the next session gets your version. You can also ask the AI "fix this in the handoff". baton remembers the AI's version each time the AI saves the handoff and when an AI turn ends. When you type a prompt and the file differs from the AI's version, the items of the AI's version that are gone without a similar line (in the sections the dropped-lines check looks at: Failed approaches, Promotion candidates, Rejected) are remembered as lines you removed. The dropped-lines warning then doesn't ask the AI to restore them — in a new session too, until the last committed version changes (commit, pull, checkout, reset). Lines the AI dropped are still reported, even if you edit something else afterwards. When the handoff is loaded, one line goes with it: a person may have edited it, so the AI carries your edits forward and doesn't restore removed lines, plus any problems left because your edit skipped the save-time check (size, required sections). A line the AI slightly reworded and you then removed counts as the same line when the words are similar, and a line you removed and put back is dropped from the record. Limits: a line you removed may be reported again (the safe side) when you edit while an AI turn is running, before a turn that a task notification (not you) started, or when another window on the same folder ends a turn or runs Bash after your edit and before your prompt. In rare cases a line the AI dropped can be missed instead: when you type a prompt at the very moment another window's AI writes the handoff (before its save-time check runs), and for writes neither the save-time check nor the Bash hook saw in a turn that was interrupted (Esc), such as Codex's `apply_patch`, and writes by background work that finishes after the turn ended. With `BATON_HANDOFF_CHECK=off` this is off too. On a machine where baton has never seen that handoff, it compares with the last commit only, as before.
- **Loaded only when you ask.** The hook looks for words about continuing: by default Korean words such as "이어서" (continue), "어디까지" (how far), "인계" (handoff), the word "handoff", and English phrases such as "where were we", "pick up where we left off", "catch me up", and "how far did we get". Other prompts get no handoff. Single English words like "continue" or "status" are left out on purpose: in our own prompt log every extra match they would add came from pasted instructions, tool output, or SQL. A word only has to appear somewhere in the prompt, so a work request that merely mentions "handoff" gets the handoff too. Even without a trigger, a repo that has a `HANDOFF.md` gets one line once per session saying the handoff exists (the full text is still loaded only when you ask); `BATON_HANDOFF_POINTER=off` turns that line off.
- **Fits in one piece.** A handoff that passes the check goes in whole. The one exception: when a request to update the handoff goes in with the same prompt, its share comes off the cap first, so a handoff close to the cap can be cut. Everything the hook adds (header, freshness line and must-read line included) stays under Claude Code's 10,000-character cap for hook output. Past that cap, Claude Code would save the text to a file and pass on only a preview.
- **Once per session.** The same handoff goes into a session once. If `HANDOFF.md` changed since, only the changed lines go in: each under its section heading, `+` for a line added or edited and `-` for a line removed, with the unchanged line just before so the place is clear. If only blank lines or trailing spaces changed, nothing goes in. The whole handoff goes in again when changed lines alone would not carry it, for example when the session was compacted since or that cannot be checked (compaction is when a long conversation is replaced by a summary), when the changed lines are more than half of the new text, when lines were reordered, or when the first injection was cut short or the new text is over the limit. With changed lines, the age line, the draft line and the must-read line are not added again. Messages from other sessions or subagents (`<agent-message>`, `<cross-session-message>`) and task notifications (`<task-notification>`) get nothing, because no person asked.
- **A freshness line.** The date comes from the handoff's first 3 lines, or else from the last commit of `HANDOFF.md`. The commit count is the number of commits that touched this folder since `HANDOFF.md` was last committed. After 7 days, the line also says to check the next step first. When baton can't count (uncommitted edits to the handoff, a shallow clone, or git taking more than 3 seconds), it says so instead of printing "no commits".
- **Must-read entries.** In "Files and symbols", put `(must read)` (or `(필독)`) after up to 3 entries that the next session has to read before acting. When the handoff is injected, those entries go in one line right after the freshness line, so they are seen even if the handoff is cut. The checker warns when more than 3 are marked, and counts that line toward the 8,700-character limit.
- **Written when a piece of work ends (Claude Code).** baton counts the files edited in the session since a handoff was last written in it (or since the session started). Once that reaches 3 (`BATON_HANDOFF_NUDGE_FILES`), the Stop hook, which runs when the agent ends its turn, leaves a request once per session to update `HANDOFF.md`. Since 1.6.0 it doesn't hold the turn and prints nothing: the request goes in once, with your next prompt in that session (a message from another session or a task notification leaves it for the prompt after), and the agent updates the handoff before it answers that prompt, so the handoff edits no longer land under the answer. The request is deleted on that prompt and never moves to another conversation. If that prompt is "confirm the handoff", or the switches below would have stopped the request (`BATON_HANDOFF_AUTO=off`, or both `BATON_HANDOFF_NUDGE` and `BATON_SPLIT_NOTICE` off), it doesn't go in and waits for your next prompt. Its room comes out of the injection's output cap first. If you `/clear` or close the window before the next prompt, the request is gone; a new conversation that starts with a continuation prompt still gets the handoff with a line giving its date and, if it is committed, how many commits came after it. The agent starts from the current file and carries forward every line that is still true, instead of rewriting it from memory. It skips the promotion review, does not commit, and tells you in one line at the end of its answer; the save hook runs the check. That line says the update is a draft: you can open `HANDOFF.md`, edit or delete lines, and say "confirm the handoff". The agent then commits the file as it is, through the same checker gate, without rewriting it or restoring lines you deleted; it fixes only what the checker blocks and tells you what it changed. While `HANDOFF.md` has uncommitted changes, the injection adds one line saying it is an unconfirmed draft. `BATON_HANDOFF_DRAFT=off` keeps the earlier line and drops that injected line. If the repo has a `HANDOFF.md` in another format, baton only suggests and doesn't rewrite it. This is on by default. `BATON_HANDOFF_AUTO=off` brings back the old behavior: a short suggestion to you, and you decide. `BATON_HANDOFF_NUDGE=off` turns off both for this files-edited rule; the context rule below has its own switch. Writing a named handoff such as `HANDOFF_api.md` counts as writing one, and so does a Bash call after which the save-time check above checked a changed repo-root `HANDOFF.md`, even a write inside a python command that the session log doesn't show. For this count the file's modified time is not used, so a `git checkout` or another window's write doesn't count as writing the handoff; only `HANDOFF.md` is checked and injected.
- **Saved when the context grows (Claude Code).** baton looks at the context sent with each model call. When it passes 250K tokens, and again when it passes 450K (`BATON_SPLIT_TOKENS`, default `250000,450000`), the Stop hook leaves the same request once, and the agent updates `HANDOFF.md` before it answers your next prompt, but only after a turn that did work after the handoff was last written. Work means a file edited with `Write`/`Edit`, an `Agent`/`Task` call whose subagent edited or wrote files (if its record can't be found, read-only kinds such as Explore, Plan or reviewers don't count), or a Bash command that clearly writes a file (`sed -i`, a `>`/`>>` redirect to a path outside temp folders, `tee`, `mv`, `cp`, `git mv`); a Bash command that writes `HANDOFF.md` counts as writing the handoff. A turn that only asks or reads leaves no request, even if an earlier turn did work; the threshold waits and is asked once at the end of the next turn that does work. A turn starts at a human prompt, a message from another session, or a task notification. A background subagent's edits (a delegation Claude Code reports as launched in the background) count once, when its completion notification arrives, matched by its `<tool-use-id>` (that delegation's tool_use id): in the turn that notification opens, or in a running turn it is added to if a notification or another session opened that turn or the turn did work itself. A completion added to a turn you opened with a question doesn't make that question work, so that turn leaves no request; the delegation counts in the next turn that a notification or another session opens (a turn that does work is asked anyway). Other notifications and messages from other sessions don't re-check a delegation still running, and writing a handoff drops delegations still waiting. It also doesn't ask while a new conversation would start almost as large (the context is not yet 24K tokens past the first call). The agent tells you in one line that, by a recount of the author's sessions, from this size on, starting a new conversation and saying "where were we" is usually cheaper. Below 250K (a lowered threshold) it says only that you can continue in a new conversation, since the recount doesn't back a cost claim there. It says the same at thresholds from about 367K up, where default settings would have summarized (so at the 450K default): the recount compared moving on only with continuing uncut, not with automatic summarizing. While the auto-compact window is smaller than 1M (the default), it makes the cost claim only at the 250K threshold and only while the context is under 300K: in the 2026-12-03 recount, which cut sessions at 367K, 300K and 350K were usually a loss. baton doesn't suggest `/compact`. If the files-edited rule and the context rule fire at the same Stop, the agent is asked once. With `BATON_HANDOFF_AUTO=off` or a `HANDOFF.md` in another format, you get a short notice instead. The defaults come from sessions with a 1M-token context window. On a 200K window the conversation is compacted before 250K, so the rule doesn't fire. With Claude Code's default settings (2.1.334 on), a 1M-window model is auto-compacted at about 367K, so only the 250K threshold fires, and its line also says the conversation will be summarized automatically at about 367K tokens; 450K fires only if you set the auto-compact window back to 1M (`CLAUDE_CODE_AUTO_COMPACT_WINDOW` or `autoCompactWindow` in your user settings; a window set with `/autocompact` isn't read yet, so baton assumes the default). You can lower `BATON_SPLIT_TOKENS`, but whether starting fresh is cheaper at that size wasn't measured (in the 1M-window sessions, 150K was usually a loss). `/baton-setup` says so in one line when your sessions were compacted before reaching the first threshold. `BATON_SPLIT_NOTICE=off` turns this off.
- **`/promote`** lists constraints that survived several days of handoffs as candidates for `DECISIONS.md`. It doesn't write the decision for you: the reasons and the rejected alternatives exist only in the head of whoever decided.

### 2. Concept map: which parts of the project changed

Ask "Build a concept map for this repo". The `driftmap` skill picks the 8–12 ideas that matter, such as a game's scoring rule or your login flow, and writes `CONCEPTS.md`. Each concept is tied to its decision, its code files and its docs, plus the commit it was last checked at. After that, only concepts whose files changed get a second look, and the map records where the decision log, the code, and the docs disagree.

**Concept index, once per session.** If the repo has a `CONCEPTS.md`, the first prompt you type in a session also gets a short index of it, whether or not you asked to continue. It has one line per concept: the name, the subtitle after "—" in its heading if there is one, and up to three of its files. The agent picks from that list. Nothing matches your words against concept titles, because people rarely use the concepts' names.

- **Cost.** At most 1,500 characters per session, and they stay in context on every turn after that. It is on by default; `BATON_CONCEPT_INDEX=off` turns it off.
- **When.** Once per session, and again after a compaction. Never on messages from other sessions or task notifications. Not at all when the hook can't keep its per-session memory (no session id, or an unwritable cache).
- **With the handoff.** When the handoff goes in on the same prompt, the index comes after it and gives way. A handoff that passes the check is never cut for it. If the index doesn't fit, the subtitles go first, then all but the first file, then the last concepts, and a closing line says how many were left out.
- **Cautions.** A concept whose state can mislead the agent gets a short note next to its name: stale doc, two sources of truth, not built yet, or undecided. When the map names the concept that decides overlapping facts, the note names it too. In Claude Code, opening a file with Read adds one line as well: for a stale doc, when you open the doc the map says is stale; otherwise, when you open one of the concept's files. The line says what disagrees, the date the concept was last checked, and where to read (the concept's note, or its line in `CONCEPTS.md`). It comes once per concept per session; `BATON_CONCEPT_CAUTION=off` turns that line off. Codex has no Read tool, so there the note in the index is all you get.
- **Gone files.** The index lists only files that exist in the repo. When files the map lists are gone, the concept gets a note next to its name, such as `(2 files gone)`, so the agent isn't sent to them and you can tell the map needs an update.
- **Concepts the handoff points to.** When a concept's lead file (the first file the map lists that still exists) appears in the handoff's "Files and symbols" or "Next actions" section, that concept goes first in the index with `(in handoff)` next to its name. It is the last to go when the index is shortened.
- **Effect.** Still being measured. In 24 runs (4 everyday questions, 3 runs each, with and without the index), it helped on 2 questions and did worse on the other 2.

The index from the same demo repo, on a first prompt that doesn't ask to continue:

```
[baton] Index of this repo's concept map (CONCEPTS.md). Open the files of the concept that fits the task first. A concept is a navigation anchor — check actual behavior in the code. For evidence read only its `## N.` section.
1. lives — starting number of lives · files: src/lives.ts
2. score — points per coin · files: src/score.ts
3. levels — level list, still empty · files: src/levels.ts
```

<details>
<summary>The same index in Korean</summary>

```
[baton] 이 저장소 개념 지도(CONCEPTS.md) 색인이다. 작업에 맞는 개념의 파일부터 연다. 개념은 탐색 앵커다 — 실제 동작은 코드로 확인한다. 근거는 지도 전체가 아니라 그 개념의 `## N.` 절만 읽는다.
1. 목숨 — 시작할 때 목숨 수 · 파일: src/lives.ts
2. 점수 — 코인 하나당 점수 · 파일: src/score.ts
3. 레벨 — 레벨 목록, 아직 비어 있음 · 파일: src/levels.ts
```

</details>

**What you see.** In the same demo repo, one commit changed `src/lives.ts`. The next session starts with one line, and `/drift` shows which concepts to revisit:

```
[baton] 2 concepts in the concept map need another look (1 unchanged). For details: /drift
```

The same line comes back at most once a day; when the number of concepts to re-check changes, it shows at once. `BATON_DRIFT_NOTICE=off` turns it off.

```
#    Concept   Status          Verdict
---- --------- --------------- ------------------------------
1    lives     agrees          needs a re-check — 1 commit
2    score     agrees          fresh
3    levels    not built yet   needs a re-check — no baseline

Summary: re-check 2 · fresh 1 · rule concepts 0
```

- Concept 1: a file it depends on changed after the commit it was checked at.
- Concept 2: nothing changed, so it is marked fresh and needs no second look.
- Concept 3 was never checked, so it has no baseline. baton flags it instead of counting it as fresh. When baton can't count something, it says so instead of showing 0.
- "Rule concepts" are concepts with no files, such as a rule that lives only in the decision log.

<details>
<summary>The same output in Korean</summary>

```
[baton] 개념 지도에서 다시 확인할 개념이 2개 있어요(그대로인 개념 1개). 자세히 보려면 /drift
```

```
#    개념                 상태       판정
---- ---------------------- ------------ ------------------------------
1    목숨                 일치       재확인 필요 — 커밋 1건
2    점수                 일치       신선
3    레벨                 미구현    재확인 필요 — 기준 없음

요약: 재확인 2 · 신선 1 · 규칙 개념 0
```

</details>

<details>
<summary><strong>How the map decides what is fresh</strong></summary>

A disagreement is often not a stale doc. It can be a decision that was made but never built, so comparing docs only with other docs would "fix" a doc that was right. That is why each concept is compared across three sources: the decision log, the code, and the docs.

Every concept ends with one metadata line:

```
- **Meta**: status=agrees · checked=2026-11-20(`9cd1928`) · files=`src/lives.ts` · neighbors=Concept 2(premise) · docs=`docs/guide.md`
```

That is: the status (`agrees`: decision, code, and docs agree; the status words are a closed list of eight), the commit it was checked at (`9cd1928`), the code files it depends on, its neighbors, and the docs that describe it. A Korean map writes the same line with Korean keys, and baton reads both (see [Language](#language)). baton doesn't judge freshness; it counts commits. If none of those files, code or docs, has a commit after `9cd1928`, the concept is fresh and needs no second look. A doc-only change is reported as its own kind of re-check.

There are nine verdicts, and five of them are kinds of "can't tell".

| Verdict | Meaning |
|---|---|
| fresh | No commit since the check. Nothing to re-read |
| needs a re-check — N commits | The files changed |
| needs a re-check — no baseline | No check commit is recorded |
| needs a re-check — baseline lost | The commit is not in this clone (for example, a squashed branch seen from a fresh clone) |
| needs a re-check — baseline outside the current history | The commit exists but is not an ancestor of HEAD (the old commit of a squashed or rebased branch, another branch, a cherry-pick source) |
| needs a re-check — path gone | A file is missing (even one of several) |
| needs a re-check — not tracked | The file is in a nested repo |
| check the docs — N doc commits | The code is unchanged and only files listed in `docs=` changed. Only the docs need a look, so it doesn't count as a re-check and doesn't trigger the session-start notice. A rule concept stays a re-check, because its docs are the rule |
| needs a re-check — N doc paths gone | A file listed in `docs=` is gone |
| rule concept — tracked only through decision changes | A concept with no files. If its recorded commit is lost or outside the history, decision changes can't be counted, so it becomes a re-check. A rule concept whose commit is unknown does not trigger the notice: new maps usually start that way, and an alert on every session would be ignored. `/drift` still shows it as "no baseline, docs not checked" |

A concept that a newer decision points to (through a `Related:` line, `관련:` in Korean) is marked for a re-check as well.

Instruction files such as `AGENTS.md` or `DECISIONS.md` don't go in `files=`. They change almost daily, so a concept that lists them would always need a re-check. Changes to the decision log are tracked on their own.

</details>

### Commands

| Command | What it does |
|---|---|
| `/drift` | Shows which concepts need a re-check, and stops there |
| `/promote` | Lists handoff items worth promoting to the decision log |
| `/baton-setup` | Tunes thresholds, a private-words block list and the output language from your own session history. Writes only what you pick. If no auto-compact window is set, sets it to 1M and tells you |
| `/baton-doctor` | Checks that this repo is ready: git, `CONCEPTS.md`, metadata lines, tracked handoff, `DECISIONS.md`, config. Shows the output language and where it came from, and warns when a personal skill with the same name as a plugin skill (such as `~/.claude/skills/handoff`) hides it |
| `/baton-explain` | Shows what the rules decide for a prompt. Changes nothing |
| `/seed` | Drafts `HANDOFF.md` from the git record: branch, recent commits, uncommitted changes. Guessed lines are marked `[?]`. Never overwrites an existing handoff |
| `/cost-check` | Works out what your last 30 days of sessions cost at API prices, and how much less on paper had each moved to a fresh session past 250K tokens. Reads only |
| `/baton-gauge` | Turns on the context gauge in Claude Code's status line: context in tokens and the room left before auto-compact (or a % of the window when it compacts at the window), and about how many fewer tokens each call would read after a handoff now (an estimate). Writes your settings only after you say yes |

The concept map skill is now `/baton:driftmap`. Its old name, `/baton:ontology`, is gone; asking in words works as before.

### Tune it to your history (optional, once)

The default thresholds come from the author's history. `/baton-setup` runs the same method on yours and proposes changes (on Codex, ask "set up baton" to call the skill). Nothing in baton's config changes until you pick. The one thing it writes without asking is the auto-compact window, below.

- **What it reads**: Claude Code session logs opened at this repo's top level (`~/.claude/projects`, or `projects` under `CLAUDE_CONFIG_DIR` if set), the git author, tracked files and untracked files that aren't ignored, the working-folder names in other projects' session logs (as candidates for project names), and `HANDOFF.md`, `DECISIONS.md`, `CONCEPTS.md`. Codex sessions aren't counted yet.
- **What it proposes**: the auto-write and nudge threshold (after how many edited files), extra trigger phrases, the output language (`BATON_LANG`, from the share of your past prompts that contain Korean), and a **private-words list** for the checker to block (your name, email, and other project names, only the ones you pick). With fewer than 10 sessions it recommends the defaults. It shows the context thresholds (250K and 450K tokens) and where they come from, but doesn't propose them from your history.
- **What it writes**: only the values you pick, to `~/.config/baton/config.json` (under `XDG_CONFIG_HOME` if set), mode 600, with a per-repo section and a global section.
- **The one thing written without asking**: if `autoCompactWindow` is not in Claude Code's user settings file (`~/.claude/settings.json`, or the one under `CLAUDE_CONFIG_DIR`), setup writes `1000000`. Since Claude Code 2.1.334, 1M-window models compact at about 367K tokens by default. With this value, compaction waits until the window is nearly full, so you decide when a conversation is cut. A value that is already there is kept. If the `CLAUDE_CODE_AUTO_COMPACT_WINDOW` environment variable or a per-model window saved with `/autocompact` is set, setup says that it takes precedence and leaves it alone. Right after writing, it tells you what it wrote and how to undo it: delete that one key. The longer a conversation, the more each call rereads, which is why baton saves a handoff at 250K and 450K tokens and suggests a new conversation. Whether this is cheaper or more accurate than automatic compaction has not been calculated. On a 200K-window model nothing changes.
- **Where private data ends up**: when you run it as a skill, the scan output (the private-word candidates) and the apply command line go into the agent's context and the Claude Code session log. If you don't want that, put the words in a file outside the repo and pass it with `--private-terms-file`, or run it yourself in a terminal outside the session.
- **Order of precedence**: environment variable > repo section > global section > default. `python3 lib/config.py` shows the values in effect.

### Cost check: your last 30 days with the rule applied

`/cost-check` (new in 1.1.1) reads the Claude Code session logs of every project for sessions started in the last 30 days (today included), and works out two numbers: what those sessions cost at API prices, and what they would have cost had each one written a handoff and moved to a fresh session once its context passed 250K tokens (the default context threshold). It is a calculation on your own records, not a measurement. Without the plugin: `git clone https://github.com/sulabo/baton` and run `python3 baton/lib/cost_check.py`.

- **Options**: `--days N` (default 30), `--tokens N` (default 250000), `--min-calls N` (default 20 calls before the first compaction; shorter sessions are left out).
- **Where your limit goes**: add `--where` to see where the limit goes instead of the cost: the three things that filled the context most, what subagents used on top, and how often a file was read again. It also splits what every session carries from its first call by source (instruction files, the skill list, MCP, hook text, the system prompt and tool definitions) and says how much less those sessions would have read without that text (a calculation); what Claude Code itself puts in is listed apart. Calls that ran commands are split into command output, the commands the AI wrote, other text the AI wrote and text that came in between, with the commands that printed the most. What subagents carry from their first call is split by source too, with the kinds of subagent that used the most. It also shows how your limit is split between cache reads, cache writes and output, the share of output you never see on screen (thinking and the like), and how much limit each token written into a file used (a calculation). If you have run relay legs, it compares them with the main thread: how many times lighter the same work was on paper, an estimate that does not credit what the main thread already knows and assumes a model price ratio. It also counts what is on the lists of your five most recent sessions but was never called in the window (skills by plugin, agent kinds, MCP servers) and the text that hooks put in again and again. For each plugin and MCP server it puts the size in the starting context beside the number of calls, so you can see how much turning one off would take out at most (a calculation). Commands you typed, calls the AI made and calls subagents made all count. Only sessions started in the window whose records are still here are counted, and a plugin used only for its hooks or status line also shows 0, so check that nothing else needs it before you turn it off. When those pass a threshold it ends with a few things to try: turning off what you never call, trimming a hook that repeats itself, moving a correction you keep making into a lint rule, a test or a hook instead of another line in an instruction file, and asking Claude for a prompt audit and a harness audit. Those last lines are suggestions, not a calculation. The sizes of the sources are estimated from the character count of the recorded text. Whatever enters the context is read again on every later call, so each share counts those re-reads. It is an estimate from your own records, not a measurement. Use it with `--days N`; `--tokens` and `--min-calls` do not apply to this output.
- **Assumptions it prints with the result**: API prices, not your bill (on Pro or Max this is not what you pay); Opus 5.5 list prices, the same for every model, with cache writes priced by the 5-minute/1-hour split the logs show and output tokens added to both sides; a second line gives the most it could be in theory (every cache write at the 5-minute price, output left out); each session counts only up to its first auto-compaction, and subagents, sessions opened in a temp folder (`/tmp` and the like) or under a `.data/` folder, `claude -p` and SDK runs, and Codex sessions are left out, so the spend is lower than what you really used; if switching would have cost more, it says so; each switch adds writing the handoff, starting the new session with a 4,000-token handoff and 3 calls to get going; after a switch the same work is done in the same order, so if the new session re-reads files the saving is smaller.
- **On the author's last 30 days** (2026-11-29): 50 sessions, $459 at API prices; about 15% less on paper at the prices Claude Code is billed with output counted, up to about 25% in theory (every cache write billed at the 5-minute price, output left out). Recalculated on 2026-11-30 at the prices the tool now uses. These sessions are from before Claude Code 2.1.334, when 1M-token conversations auto-compacted near 970K. With the 2.1.334 default (auto-compact at about 367K), the same calculation comes out much smaller.
- **What it reads and sends**: it reads `~/.claude/projects/*/*.jsonl` (under `CLAUDE_CONFIG_DIR` if set) and sends or saves nothing.
- **The last line**: after a result (not after an error or an empty count), one line says what to do next: how to install baton when you ran it from a clone, and the team-version interest issue (#52). No price.

### Handoff draft: the first page

`/seed` drafts `HANDOFF.md` from this repo's git record alone, so the first handoff doesn't start from a blank page.

- **What it reads**: the branch, the last commit (subject and date), the commit count, the number of tracked files, uncommitted changes (changed and new files), and the files changed in the last 5 commits. Local git only; no network request.
- **What it writes**: a draft with all 8 required sections. Values read from git are `[V]`; guessed lines (the goal, the current work) are `[?]`. Check each `[?]` and turn it into `[V]`.
- **It never overwrites**: if `HANDOFF.md` already exists it is left as it is and the command says so. Use `--force` to replace it, or `--print` to see the draft without writing.
- **Lines it leaves out**: any line with a secret, an absolute home path, or a word from the private-words list you picked in `/baton-setup`. It reports only how many.
- **Without git**: it uses the folder's file names and modification times instead.

### Context gauge: how full this conversation is

`/baton-gauge` turns on a status line (`lib/gauge.py`) that shows, on one line, how full this conversation's context is and what a handoff now would save per call. For example: `[baton] context 310K tokens · ~57K until auto-compact · hand off now: ~236K fewer tokens per call (est.)`.

- **Auto-compact**: since Claude Code 2.1.334, 1M-window models compact at about 367K tokens by default (a 400K compact window). When the compact window is smaller than the model's, the gauge drops the % (which would read about 37% just before compaction) and shows tokens and the room left until compaction, estimated as the window − 33K (the gap in the two examples in Claude Code's docs, not a published formula). The window comes from `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (100000 or more), then `autoCompactWindow` in the user settings file, then 400K for a 1M window; it is capped by the model's window. A window set with `/autocompact` or `--autocompact` isn't read.
- **Context**: when the compact window is the model's own (200K windows, or 1M set back to 1M), Claude Code's own `used_percentage` of this session's window (computed from the last call's tokens when it is missing early on), and the tokens behind it. A 200K window shows its own %: there the conversation is compacted before 250K, so the context notice never fires.
- **Saving**: context now minus (this conversation's first-call context + 4K for the handoff), in tokens each later call would read less. Until the context is 24K past the first call, it says there is nothing to gain yet. It is an estimate per call, not money: writing the handoff and the new session's first calls are not subtracted.
- **Cost line**: only from 250K up to about 367K (where default settings would summarize) and only with a 1M compact window (the recount behind it is of sessions that ran close to 970K), the notice's own words (by a recount of the author's sessions, a new conversation is usually cheaper from this size). Outside that range it makes no cost claim.
- **Setting it up**: plugins can't set the status line, and the installed copy moves with each update. So `/baton-gauge` writes a command that runs the newest installed `gauge.py` and prints nothing if there is none. It shows the setting and asks before it writes `~/.claude/settings.json` (or `settings.json` in `CLAUDE_CONFIG_DIR`, if you set it); it keeps a copy as `settings.json.baton-bak`. To undo, set only `statusLine` back to the original value it prints; copying the backup over the file would also undo settings changed since. If you already have a status line, it wraps it: your command runs first and the gauge shows on the next line. A `statusLine` in a project's `.claude/settings.json` or `.claude/settings.local.json` takes precedence there, and the command says so.
- **Combining by hand**: give the same input to both commands, for example `i=$(cat); printf '%s' "$i" | ~/my-statusline.sh; printf '%s' "$i" | <the command /baton-gauge prints>`.
- **Off**: `BATON_GAUGE=off` (environment variable, or the global section of the config file). The language follows `BATON_LANG`, then the locale; the status line reads no repo section, so it never calls git.

### Long tasks: a relay of fresh subagents

Claude can't clear its own context, but a subagent starts with an empty one. When you hand over a long task, say "run this as a relay" (Korean: "릴레이로 해줘") and the `relay` skill runs it as a chain of fresh subagents. The conversation you talk to only plans and checks, so it grows by one short report per chunk instead of by every file and command output.

- **Plan.** It splits the task into chunks that each end in a command that proves them (a test, a lint, a script run), shows the plan in up to 8 lines and starts. It asks first only for a chunk that pushes, publishes, deletes, sends or spends money.
- **One leg per chunk.** Each chunk goes to a fresh `baton:relay-worker` subagent, one at a time. The worker reads `HANDOFF.md`, does that chunk only, runs the chunk's check after its last edit, updates `HANDOFF.md` by the handoff skill's rules (checked on save as usual, not committed) and returns at most 15 lines: status, changed files, the check command with its exit code, and what comes next.
- **Lighter legs, only in a relay.** If the conversation runs on Opus or Fable, a chunk with a fixed shape, one its check settles, goes to a Sonnet leg. A chunk that needs judgment stays on your model. If you already use Sonnet or a lighter model, or ask to keep one model, every leg runs on your model. The model of the conversation itself never changes. When a Sonnet leg's check fails, the same chunk runs again on your model, and the final report gives each leg's model and whether it passed on the first try.
- **"Done" is checked.** After each leg the conversation runs the chunk's check itself and looks at `git status`. A "done" whose check fails there goes back to a new worker with the failure.
- **When it stops.** Every chunk is done, a worker is blocked on a question only you can answer, the same check fails twice in a row for the same reason, or 8 legs have run (you can give another number when you start).
- **At the end.** One line per chunk with its check result, what is left, and that `HANDOFF.md` is an uncommitted draft: "confirm the handoff" commits it.
- **Limits.** Workers don't commit unless you ask. Every worker starts with its own fixed context and reads `HANDOFF.md` again, so a short task is better done without a relay; `/cost-check --where` estimates from your records how much lighter the legs were; it has not been measured. On Codex the skill starts a general subagent and tells it to read the worker's instructions (`agents/relay-worker.md`); with no subagents it does the task the usual way. This is not the [relay engine](#relay-engine): that is a separate runner that opens fresh sessions itself, while this runs inside the `claude` you already use.

### Scout: hand the search off in a long conversation

When the conversation is already large and the AI keeps reading files to find where something is, all of that stays in the conversation and is read again on every later call. baton ships a read-only scout agent, `baton:scout`. It uses only Read, Grep and Glob, runs on Haiku and stops after at most 10 turns. It answers with at most 20 lines of `path:line — what` plus one line of what it did not find, so only that short answer stays in the conversation.

- **When it is suggested**: when the conversation holds 200,000 tokens or more and the AI takes more than 5 turns in a row that only read or search (reading several files in one turn counts once; read-only shell commands count as searching), a hook (`hooks/scout-hint.py`) tells the AI in one line. You do not see it. Once per run of exploring calls, at most three times per conversation. Calls inside subagents are not counted.
- **Why these thresholds**: run on the creator's 30 days of records, the search a scout could take over came to 4–7% of the conversation at most, and only paid off when the conversation was large and the search ran long (`DECISIONS.md`, 2026-12-05). The hint comes after the sixth such turn, so the scout only takes the search left after it, a smaller share than that. The effect is small, and how much it saves in practice has not been measured yet.
- **Change or turn off**: `BATON_SCOUT_TOKENS` (default 200000), `BATON_SCOUT_STREAK` (default 5; more than this), `BATON_SCOUT_HINT=off`. You can also call the scout yourself. Codex has no such agent format, so this is Claude Code only.

### Continue in a new conversation with one choice

Moving to a new conversation takes three steps: save a handoff, type `/clear`, and say "where were we". Now baton asks once, and if you pick "Continue in a new one" it does the three in order.

- **When it asks**: when the context has grown enough for baton to save a handoff (250K and 450K tokens by default, `BATON_SPLIT_TOKENS`). It asks after the agent finishes its answer, once per conversation. With a draft in the prompt box, another turn already running or work running in the background, or when the answer was stopped or failed, it waits for a later answer without them, so it never asks while a dev server keeps running. If you pick "Not now" or press Esc, it doesn't ask again in that conversation, and the handoff is saved with your next prompt as before. Text you type instead of picking goes to the prompt box.
- **When it doesn't clear**: it never clears unless you picked it. Even then, it leaves the conversation alone if this conversation didn't update the handoff, if only its date changed although work was done after it was last written, if the handoff failed its check, if you stopped the save, if you sent a new request meanwhile or have a draft in the prompt box, or if background work or a scheduled wake-up is pending. It then tells you in one line how to move by hand (except when you stopped it yourself). A request sent at the very moment clearing starts may not be caught.
- **The cleared conversation**: the same as typing `/clear` yourself. baton doesn't delete the session log. The handoff stays an uncommitted draft.
- **Where it works**: Claude Code in a terminal only, tried on 2.1.355. The desktop app, VS Code and Codex don't ask and work as before. Whether it makes people move more often has not been measured.
- **Turn off**: `BATON_NEXT_CHAT=off`. It also doesn't ask with `BATON_SPLIT_NOTICE=off`, `BATON_HANDOFF_AUTO=off` or `BATON_HANDOFF_INJECT=off`.

### Stale test pass note

When the agent gets a test to pass and then edits more code, that pass is from before the edit. The word "passed" is still in the conversation, though, so the agent can say the work is done without running the test again. So the first time a file in the same repository changes after a test passes, a hook (`hooks/stale-test.py`) tells the agent in one line: that pass was before this change, run it again before saying the work is done. You don't see it on screen.

- **What counts as a test**: a well-known test command that ended in success, such as `pytest`, `python -m unittest`, `npm test`, `go test`, `cargo test` or `make test`. Your own check scripts are not recognised. A run whose output shows failures (`FAILED (failures=2)`, `1 failed in 0.12s`, `NO TESTS RAN`) is not a pass, even when the last command of a pipe succeeds (`pytest | tail`). If the pipe filtered the failure lines out (`| grep -c ok`), it still counts as a pass.
- **What counts as an edit**: the file edit tools, and shell commands that write files (`sed -i`, a redirect into a file in the repo, git commands that restore or merge files). Files outside the repo and `HANDOFF.md` don't count. A redirect to a path with a variable, such as `> $S/out.txt`, is judged by the value that the same command gave `S`. A path whose value it can't work out, such as a loop variable, counts as inside the repo. It doesn't check whether the changed file has anything to do with that test.
- **How often**: once per pass. After the next pass, the next edit gets a note again. Subagents are counted apart from the main conversation. How often it actually stops a premature "done" has not been measured.
- **Turn off**: `BATON_STALE_TEST=off`. Codex edits files with `apply_patch`, which the hook can't see, so this runs in Claude Code only.

### Outline first for big files

When the agent reads a long file whole, that text stays in the conversation and is read again every time the agent answers. Often it only needed one section. So when a file in the repo is over 20,000 characters and the agent first tries to read it whole in a conversation, a hook (`hooks/read-outline.py`) blocks that one read and shows the agent the file's outline with line numbers. The agent then reads only the part it needs.

- **When it blocks**: only a read of the whole file, without `offset`, `limit` or `pages`. The outline is built from Markdown headings (`#` to `####`, skipping code blocks) and Python `class` and `def` lines (at the left edge or one level in). With fewer than three entries it doesn't block. It also doesn't block when the entries are sparse (more than 3,000 characters per entry on average, so there is little to choose from) or when the read sets `allow_large: true`. Files over 256 KB are left alone, since Claude Code refuses to read them anyway.
- **How often**: once per file per conversation. If the agent really needs all of it, reading the same file again goes through. Subagents are counted apart from the main conversation. How much reading it actually saves has not been measured.
- **Turn off**: `BATON_READ_OUTLINE=off`. Codex has no Read tool, so this runs in Claude Code only.

### Goal change note

During a conversation, another window, a relay worker or a person can change the goal or next actions in `HANDOFF.md`. The conversation still holds the old goal it was given, so the agent can keep following it. So when those two sections change in a conversation that received the handoff, the next prompt tells the agent only the changed lines, once. You don't see it on screen.

- **When**: after this conversation received the full handoff, the "Goal and done criteria" or "Risks and next actions" section changed. Changes to other sections alone don't trigger it. If the prompt calls for the handoff ("continue" and the like), the changed lines of every section go in as before.
- **When not**: if the agent opened or edited that file itself in this conversation, there is no note, because Claude Code already reports changed files. There is also no note after the conversation is compacted, or for messages a person didn't send.
- **How often**: each change is reported once. Later changes to other sections alone don't repeat it. If many lines changed, it sends one line asking the agent to reopen those two sections instead. How often it actually keeps the agent off an old goal has not been measured.
- **Turn off**: `BATON_GOAL_SHIFT=off`. `BATON_HANDOFF_INJECT=off` turns it off too. Codex session logs don't show whether the agent edited the file itself, so this runs in Claude Code only.

## Quick start

1. Install, inside Claude Code:

   ```
   /plugin marketplace add sulabo/baton
   /plugin install baton@baton
   ```

   You need `git` and `python3`. From a terminal: `claude plugin marketplace add sulabo/baton && claude plugin install baton@baton`.

2. In a new session, run `/baton-doctor` to check that the repo is ready.
3. When you finish a piece of work, say "write a handoff", then commit `HANDOFF.md`.
4. In the next session (or after `/clear`), ask "where were we?". The handoff goes in with its freshness line.
5. Say "Build a concept map for this repo". After later commits, run `/drift` to see which concepts to revisit. A decision log (`DECISIONS.md`) is optional; see the [FAQ](#faq).
   <!-- Checked 2026-11-21 with `claude -p --plugin-dir`: this request and "Check this repo for drift between docs and code." both invoked baton:driftmap. -->

<details>
<summary><strong>Codex</strong> (0.155+)</summary>

```bash
codex plugin marketplace add sulabo/baton
codex plugin add baton@baton
```

Codex runs plugin hooks only after you mark them as trusted. The Codex plugin ships the skills and hooks but not the slash commands, so ask for the skill instead of `/drift` or `/promote` (for example, a freshness check with the `driftmap` skill).

If the hooks fail with `plugin contents changed; hook approval required`, [approve them again](#codex-hook-approval).

</details>

## Relay engine

`relay/` holds a runner that keeps one conversation going across fresh sessions, and across Claude and Codex. Underneath it is the same plugin: every Claude session it opens loads the baton in the folder that `relay/` sits in (`--stage` changes that), so the baton skill writes the handoffs and the same checker checks them.

### Start

You need `git`, `python3` 3.9 or later, and the `claude` CLI. Codex is optional (log in with `codex login` first). Without it, the relay says so at the start and runs on Claude only, as with `--solo`.

```bash
git clone https://github.com/sulabo/baton ~/baton-relay
cd path/to/your-repo
~/baton-relay/relay/baton                 # the chat; all options: ~/baton-relay/relay/baton -h
python3 ~/baton-relay/relay/baton_run.py status --repo .   # what the last run did
git -C ~/baton-relay pull          # update the engine later
```

Run `relay/baton` by its path or an alias, not through a symlink: it finds the plugin from its own folder. It was tried on Claude Code 2.1.332; it relies on `claude -p` flags (`--permission-prompts`, `--include-hook-events`, `--tools`, `--plugin-dir`), so a CLI without them fails on the first call.

In the chat, `/status` shows the state and what it spent, `/exit` writes a last handoff and ends, and Ctrl-C ends without one (while a turn is running, the first Ctrl-C stops only that request). Closing the terminal ends it the way Ctrl-C does: the work so far is committed. At the end it prints the work branch and, when you started on a branch, the `git merge` line to take it.

### What it does

- **Work branch.** At the start it puts the repo on a new branch `baton/<time>`. It commits there when it switches sessions, at `/exit`, when it writes the handoff while you are away, and when it stops (with `--shadow` in its default paragraph mode, also after each turn that changed files). Between those, the work stays in your working tree. It commits only files that changed since the run started, never `.baton/`, `.omc/`, `.omx/` or `.claude/settings.local.json`, and what you had staged stays staged.
- **A fresh session when the context gets heavy.** After a turn, if the last model call's context is more than 79K tokens past the session's start (`--grow`), the same session writes the handoff. The runner checks it, asks for one fix if it fails, and commits. If it still fails, the runner commits the work and the chat stops. Then a fresh session opens with "이어서" (in English, "where were we"), so the baton hook loads the handoff. `--threshold N` sets a fixed limit instead. The 79K comes from a cost model fitted to the author's runs, not from a measured saving.
- **Codex at a usage limit.** When one of Claude's usage windows reaches 90% (the 7-day window: 97%), the runner has the handoff written while it still can and gives Codex the same `HANDOFF.md`. When Claude is already at its limit, it can't write one, so Codex gets the last `HANDOFF.md` and the pack. The runner goes back to a fresh Claude session once the window opens again; after a real limit, not before `--claude-retry-after` seconds (default 1800). If Codex hits a limit too, it stops. If Codex cannot be used at all (two calls in a row fail, for example because it is not logged in), the run goes on with Claude only, as with `--solo`. With `--solo` it waits for the window instead, up to `--max-wait` seconds (default 6 hours). A window further away, or a limit that doesn't say when it opens, stops the run.
- **The pack.** After every turn the runner rebuilds `.baton/pack.md` without calling a model: the first request, the last requests, the last answer, the files changed and commits made in this run, and approvals still waiting or refused. Every fresh session's first message ends with it, so even a hard limit with no handoff hands over the recent state.
- **Your requests in full.** Every request goes, untrimmed, to `.baton/requests.md`. The handoff request points the writer there and at this run's `git log`, and asks it to quote decisions and "don't" conditions as you said them.
- **Decisions as tests.** Each session's first work message asks the agent to leave a test for a decision when code can check it, unless your request said not to add files.
- **Waiting for you.** `claude -p` keeps its prompt cache for an hour. When nobody types for 55 minutes, the runner keeps the cache warm with a short call (about $0.01, again every 55 minutes while that stays worth it), writes the handoff while the cache is still warm, or lets it go cold, whichever its cost model says is cheaper.
- **Lean sessions.** The sessions it opens get only Bash, Read, Edit, Write, Glob, Grep and Skill, no MCP servers, and the other plugins turned on in your user settings turned off (project-level and synced plugins still load; the runner notes the first kind once in `.baton/relay-state.json`). Your `CLAUDE.md`, the hooks in your own settings, and your permission rules and mode still apply: a call they would ask about is denied in the session and comes to the chat as a question too. `--full-env` loads everything.

### What asks you first

The sessions run with a PreToolUse hook (`relay/relay_guard.py`). It denies calls that go outward (network, other services, publishing, deploys) or are hard to undo, and writes outside the repo, to the repo's Claude settings, to git config, or to `.baton/`. The chat then asks you: `y` this once, `a` for the rest of the run, `n` no. Clean-up inside the repo (`rm -r`, `find -delete`, `commit --amend`, git that moves branches) is turned back to the agent with a note to do the work another way, without asking you. The same command is turned back twice per run; the third time you are asked. A sweeping `git add -A` is denied and the agent is told to name its files.

### Options

| Option | What it does |
|---|---|
| `--solo` | Claude only. The shadow (below) is a fresh Claude session; at a limit it waits for the window. |
| `--budget USD` | Stops before the total passes this (default 10, Claude's cost as the Claude CLI reports it; Codex calls aren't counted). |
| `--model NAME` | Claude model for every session (default `sonnet`). |
| `--grow N` · `--threshold N` | When to open a fresh session: N tokens past the session's start (default 79000), or a fixed context size. |
| `--verify CMD` | After each work turn the runner itself runs your check command and writes the result into the pack. In `run`, `RELAY: DONE` counts only when the last check passed. The check runs code the agents wrote, outside Codex's sandbox and with network, so use only a check you would run yourself. |
| `--shadow` · `--shadow-at switch` | The other company's AI reads what a successor would get and reports what it would get wrong; the working agent fills that into the handoff. `switch` does this once per switch instead of after every paragraph. |
| `--allow KEY` | Grants one kind of call up front, e.g. `'Bash:npm install'`. |
| `--full-env` | Loads your MCP servers, other plugins and all tools in its sessions too. |
| `python3 relay/baton_run.py run --repo DIR --task FILE` | No chat (`relay/baton` always starts the chat): works through a task file one step at a time and stops when an approval is needed (the handoff is written first). |

### What it keeps

- `<repo>/.baton/`: the state (`relay-state.json`), your requests in full (`requests.md`), the pack, approvals and denials, the settings file the sessions use, and `relay-logs/<run>/` with each call's raw output, which holds the whole conversation. The runner adds `.baton/` to `.git/info/exclude`. Delete the folder when you no longer need it.
- `~/.cache/baton/relay/codex-home/`: Codex runs with this as its `CODEX_HOME`, never with your `~/.codex`. It holds a `config.toml`, a symlink to your `~/.codex/auth.json` (never a copy), and what Codex itself keeps there: its session logs (`sessions/`, the whole conversation), its databases, and a trust entry per repo in `config.toml`. The Codex model is set in that `config.toml` (`gpt-6.1-sol` when it is first created); edit it to change.

### Limits

- The approval check reads command words only. `python3 -c "…"` or a script that pushes gets through, and so does a Bash write outside the repo (`cp`, `>`, `tee`; only the Write and Edit tools are checked for that). The agent is only told not to.
- The Codex sessions the engine opens run without hooks. The approval check doesn't run there, and nothing keeps it from writing `.baton/requests.md`. Its workspace-write sandbox (no network) is the boundary.
- Two parties commit the handoff: the baton skill inside the session (its checker-gated commit) and the runner after its own check. Both commit on the work branch.
- "Changed since the run started" also catches edits you make in an editor during the run, so they land in the runner's commits.
- The wait rule needs a terminal. With piped input, or while Codex is working, there is no timer.
- Its messages, and what it sends the models (openers, the handoff ask, the pack, the guard's reasons), follow the [language](#language) setting. The prompts were tuned in Korean; the English ones have passed the offline tests but not yet a real run.
- How much it saves in real use has not been measured. The 79K step, the 90% window and the wait rule come from a cost model fitted to the author's runs. Whether the keep-warm call really hits the cache is checked from each call's cost after release.

## Language

baton prints its messages in English or Korean. The setting changes only the messages; files are read in both languages.

**Setting.** `BATON_LANG` takes `en`, `ko`, or `auto`. baton uses the first of these that is set:

1. the `BATON_LANG` environment variable;
2. `BATON_LANG` in the repo section of the config file (`~/.config/baton/config.json`, written by `/baton-setup`);
3. `BATON_LANG` in the global section of that file;
4. the locale: the first of `LC_ALL`, `LC_MESSAGES` and `LANG` that has a value. `ko` on its own or followed by `_`, `.`, `@` or `-` (such as `ko_KR.UTF-8`) means Korean; anything else means English;
5. on macOS, when none of those three is set (for example when Claude Code is started from an app, not a terminal): the first entry of the system language list (`AppleLanguages`), read with the same rule;
6. English.

`auto`, or any value other than `en` and `ko`, means "follow the locale". An empty `BATON_LANG` counts as not set. `/baton-setup` counts how many of your past prompts contain Korean and proposes `ko` or `en`; nothing is written until you pick. `/baton-doctor` shows the language in effect and where it came from.

**Files in both languages.** Whatever the setting, baton reads the English and the Korean forms of its files. Use one form within a file.

`HANDOFF.md` headings (the templates are in [`skills/baton/SKILL.md`](../skills/baton/SKILL.md)):

| English | Korean |
|---|---|
| `# Session Handoff (written: YYYY-MM-DD)` | `# Session Handoff (작성: YYYY-MM-DD)` |
| `## Goal and done criteria` | `## 목표와 완료 조건` |
| `## Verified facts and decisions` | `## 확인된 사실과 결정` |
| `## Files and symbols` | `## 관련 파일·심볼` |
| `## Changes made` | `## 이미 한 변경` |
| `## Failed approaches (do not retry)` | `## 실패한 접근법 (다시 시도 금지)` |
| `## Verification evidence` | `## 검증 증거` |
| `## Risks and next actions` | `## 남은 리스크와 다음 행동` |
| `- Owner decisions:` (sub-list in that section) | `- 소유자 확인:` |
| `## Promotion candidates (to DECISIONS.md)` | `## 승격 후보 (DECISIONS.md로 올릴 것)` |
| `### Rejected (do not raise again)` | `### 기각됨 (다시 올리지 않는다)` |
| `(must read)` | `(필독)` |

`CONCEPTS.md` metadata line:

| English map | Korean map |
|---|---|
| `- **Meta**:` | `- **메타**:` |
| `status=` | `상태=` |
| `checked=` (or `checked=unknown`) | `확인=` (or `확인=미상`) |
| `files=` (`files=none(rule concept)` for a rule concept) | `파일=` (`파일=없음(규칙 개념)`) |
| `neighbors=Concept 2(premise)` | `이웃=개념 2(전제)` |
| `docs=` (`docs=none` for no docs) | `문서=` (`문서=없음`) |
| `aliases=` | `별칭=` |

Status words, a closed list of eight:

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

In `DECISIONS.md`, a `Related:` line (`관련:` in Korean) names the concepts a decision touches.

[^count]: The CHANGELOG's 270 injections in 40 sessions count through 11-20 and include automated sessions. This count covers 10-04 to 11-19 and leaves out automated sessions opened in the home folder.

## Measured so far

All numbers come from one person's use (the author), on their own repositories. Each has its own period and scope. Commands and sources are in the [CHANGELOG](../CHANGELOG.md) (Korean) and [docs/research/LOOP_PLAN.md](research/LOOP_PLAN.md).

- **Handoff re-reads and snapshot runs**: see the table in the [README](../README.md#what-changed-with-baton), with each result's conditions.
- **Tokens did not go down in real use so far.** The first calls of a session cost more after install. Over the same period the fixed context (other plugins and instructions) also grew, so the two effects can't be separated. One cause was ours. From 2026-10-04 to 11-19 the usage log shows **269 injections in 39 sessions, and only 32 of them on a session's first prompt**; the rest put the same handoff in again ([LOOP_PLAN](research/LOOP_PLAN.md)).[^count] The once-per-session rule is meant to fix this. Its effect hasn't been measured yet.
- **Concept index: cost and effect not established yet.** In 24 runs (4 everyday questions × 3 × with and without, isolated), the first tool call aimed at the right file was, on average, call number 1.50 with the index and 2.33 without, with 11% fewer input tokens and 6% lower cost. But the index was better on only 2 of the 4 questions, so the result is inconclusive. In this repo (15 concepts) the index takes 1,410 characters in Korean and 1,487 in English per session (2026-12-04).
- **Where the cost goes.** We looked at 60 of the author's sessions with 20 or more model calls (2026-08-31 to 09-30, main thread only). **Most of the cost** (weighted by API prices) came from calls made after the context had grown past 2× its size at the first call. A later recount of 50 of the author's sessions (2026-10-01 on, 20 or more calls, up to the first compaction) also counted the cost of writing the handoff. With prices fitted to our experiment, starting fresh at 150K tokens came out ahead in only 24% of the sessions that got that far; at 250K it was 64%, and at 450K 60%. That is why the defaults are 250K and 450K tokens. It is an estimate from one person's sessions that assumes the same work after the split; what starting fresh saves in real use hasn't been measured. Since Claude Code 2.1.334, with default settings the conversation is auto-compacted at about 367K: cutting each session there, a recount on 2026-12-03 (58 sessions) put 250K at 56% (median gain $0.16), a thinner margin than before.

## Keeping the concept map as Obsidian notes

**You can keep the concept map as Obsidian notes.** Each concept is one note. `CONCEPTS.md` is generated from the notes, and the index, the cautions and `/drift` read that `CONCEPTS.md`. This repo has worked this way since 2026-12-04.

- The notes live in a `concepts/` folder next to the map. Each note sits in the folder of its concept's first file, so where a note is tells you where the code is.
- `[[links]]` between notes are the edges between concepts (premise, source of truth). You can see them in [Obsidian](https://obsidian.md)'s graph view.
- `aliases` in a note's frontmatter hold the words you use for that concept. Promoting an alias with `driftmap` writes it to the note too.
- When the agent writes or edits a note in Claude Code, a hook rebuilds `CONCEPTS.md` from the notes and tells the agent what the note check (`notes.py check`: links, titles, aliases, folders, private words) found. It finds the map from the folder of the edited note, so editing notes in another worktree than the one the session opened rebuilds that worktree's map. `BATON_CONCEPT_BUILD=off` turns the hook off.
  - It doesn't rebuild in three cases, and says why along with the command to do it yourself: `CONCEPTS.md` has uncommitted edits the notes don't have, `CONCEPTS.md` isn't committed to git, or `CONCEPTS.md` is a symlink.
  - It does overwrite a committed `CONCEPTS.md`; git keeps that version. If the committed version had lines the notes don't produce, it says how many and how to get them back.
  - An agent that edits `CONCEPTS.md` itself is told the edit will be lost.
- Some edits aren't seen by the hook: notes edited in Obsidian, notes edited on Codex, and notes deleted or moved with a shell command (`rm`, `mv`). After those, rebuild the map yourself: `python3 lib/notes.py rebuild concepts` (it writes even over hand edits, and the hook keeps rebuilding after it), and check the notes with `python3 lib/notes.py check concepts` (paths are relative to the plugin folder).
- Notes point at code as `path:line`. When lines move, `python3 lib/lineshift.py concepts --write` moves those references along the git diff and rebuilds the map; a reference whose line itself changed gets a ` (줄 확인 필요)` mark to fix by hand. It never moves a check stamp. Line numbers count from the commit that last changed the note, so a new concept with no stamp, or a note whose stamp commit vanished in a squash merge, still gets its lines moved. `--check` exits 1 while anything is left to move and stops on a shallow clone, where it can't count. This repo's CI runs it on every pull request, with `--base` there to also catch a stamp that only the branch has, since a squash merge drops that commit.

**Getting started.** Turn an existing map into notes: `python3 lib/notes.py export CONCEPTS.md concepts`. If the map rebuilt from the notes would differ from the original by even one character, it writes nothing. Then compare the output of `python3 lib/notes.py normalize CONCEPTS.md` with the original, carry the changes over, and run it again. For now only Korean maps can be turned into notes.

**Not done yet.** Aliases only count where prompts are already matched against titles: the rule judgment shown by `baton-explain` and the experimental concept injection (`BATON_CONCEPT_INJECT`). Nothing picks concepts by aliases by default. In the author's own logs (one person, one repo), matching prompt words to concept titles picked the right concept <strong>0–1%</strong> of the time when it found a single candidate. So the experimental concept injection (`BATON_CONCEPT_INJECT`) stays off, and the agent picks from the index itself. Aliases are not in the index yet. The context compiler, which would pick concepts, files and decisions per prompt (`python3 lib/compiler.py explain "<prompt>"`), exists as code but is not wired to a hook. Design: [docs/CONCEPT_GRAPH.md](CONCEPT_GRAPH.md) (Korean).

## Limitations

- Handoff loading answers a few English phrases ("where were we", "pick up where we left off", "catch me up", "how far did we get", "from the last session"), but not a bare "continue". Add your own words with `/baton-setup` (`BATON_HANDOFF_TRIGGERS_EXTRA`). In a prompt longer than 1,000 characters, only the first 200 are searched for these phrases.
- The auto-write counts edited files, not finished work. Editing 3 files in the middle of a task also triggers it (once per session).
- Freshness is tracked per file, so an unrelated edit in a listed file still marks the concept for a re-check.
- Only committed history counts. Uncommitted changes are invisible to `/drift` and to the handoff's commit count.
- Reversed decisions aren't detected automatically. We tried it and took it out.
- The first concept map is expensive: every concept needs its metadata line filled in.
- The default thresholds were tuned on a few repositories from a single user, and the 7-day age warning has no measurement behind it yet. `/baton-setup` re-fits the thresholds only when the repo has 10 or more Claude Code sessions.
- Once per session has blind spots. After `/rewind`, or when another hook removed the injected text, baton still thinks the handoff is in context and doesn't add it again; the agent then reads the file itself. Without a readable session log path, a compaction can't be seen either. On Codex, whether `/new` keeps the same session id is unverified; if it does, the first "continue" after `/new` gets no handoff.
- Named handoffs (`HANDOFF_*.md`) count for the auto-write and the nudge but are not checked or injected. A doc named like `handoff-design.md` also counts as a handoff write, which can suppress a nudge.
- The handoff checker misses `postgres://user:pw@host` style URLs, `npm_` and `hf_` tokens, and non-JWT Bearer values. It wrongly flags long `sk-` branch names, CI runner home paths, and secret assignments whose value is a timestamp string.
- If the agent writes `HANDOFF.md` in several `Edit` steps, every intermediate save comes back with "required section missing".
- The hooks look for `HANDOFF.md` in the folder you opened the conversation in, then at its git top level. If a subfolder has its own `HANDOFF.md`, conversations opened there use only that one. If your home folder is itself a git repo, conversations opened in other folders below it don't use the handoff in your home folder.
- On Codex, the context-growth notice, the handoff auto-write and nudge, and the save-time check don't run (different session log format, and `apply_patch` gives no file path). The skill runs the checker itself instead.
- The relay engine has limits of its own: see [its limits](#limits).

## Privacy and what runs on your machine

- The hooks are Python and shell scripts that run locally: at session start, before a file is read, after `Bash` commands, file edits, reads and searches, on each prompt, and when a turn ends. One TypeScript module (`next-chat.ts`) asks whether to continue in a new conversation. Read [`hooks/`](../hooks/) before installing if that matters to you.
- The [relay engine](#relay-engine) is not a hook and is different: it runs `claude` and `codex`, which call their models, and it keeps your requests and each call's output under `<repo>/.baton/` and Codex's session logs under `~/.cache/baton/relay/codex-home/` ([what it keeps](#what-it-keeps)).
- The hooks and the scripts they call make no network requests. They read your git history and files in the repo. <!-- Basis: static search of hooks/, lib/, tools/ for urllib, requests, curl, wget, socket, http.client, URLs, and git fetch/pull/push/clone — 0 matches. Not a runtime trace. -->
- The handoff and context-growth hooks append one line to `~/.cache/baton/runs.jsonl` for every prompt, every handoff check, and every notice. The folder is mode 700 and the file 600. Past 20 MB, the log is renamed to `runs.jsonl.1` (replacing the previous one) and a new log starts. A line holds the repo path, what the rules decided, and what was loaded. Prompt text is never stored: only a hash, the length, and the trigger words and concept titles that matched. Change where it goes with `BATON_LOG` or `XDG_CACHE_HOME`. Turn it off with `BATON_OBSERVE=off`.
- To protect your edits to a handoff, baton keeps a small record per handoff file under `~/.cache/baton/handoff-files/`: the version's hash and hashes of the item text and words in the sections the dropped-lines check looks at — **no handoff text** (folder 700, files 600, removed by the Stop hook once untouched for 30 days).
- To inject a handoff only once, baton keeps a small file per session under `~/.cache/baton/injected/` (a hash of the handoff, its text and the session log size, mode 600, removed once older than 7 days). Other small cache and per-session state files go in the same folder. The save-time check's per-session memory (`handoff-seen/`) and the context-threshold state (`split/`) are removed by the Stop hook once untouched for 30 days; the current session's own are kept and their time refreshed, so a window left open longer keeps them as long as it ends a turn at least once every 30 days.
- `/cost-check` reads every project's session logs from the last 30 days in `~/.claude/projects` (under `CLAUDE_CONFIG_DIR` if set) and prints totals only. It saves nothing and makes no network requests.
- The context gauge (`/baton-gauge`) reads the status-line input Claude Code gives it and, once per conversation, the session log up to its first model call. It keeps that call's context size under `~/.cache/baton/gauge/` (removed by the Stop hook once untouched for 30 days).
- The scout hint reads only the end of the session log and marks each run it told about with an empty file under `~/.cache/baton/scout/` (the Stop hook deletes those untouched for 30 days).
- The stale test pass note keeps, for each repository the tests ran in, the last passing test command (up to 80 characters), its time and the repository folder under `~/.cache/baton/stale-test/` (the Stop hook deletes those untouched for 30 days).
- The big-file outline leaves an empty marker file under `~/.cache/baton/read-outline/` for each file it showed an outline for. The file name is a hash of the path, so the path itself is not kept (the Stop hook deletes those untouched for 30 days).
- `/baton-setup` reads more than the hooks do (other projects' folder names, your git author, untracked files), and its scan output can end up in the session log. See [Tune it to your history](#tune-it-to-your-history-optional-once) for what it reads and how to keep private words out of the session.
- The handoff, concept-index and context-growth hooks have off switches (`BATON_HANDOFF_INJECT=off`, `BATON_HANDOFF_POINTER=off` for the one-line note that a handoff exists, `BATON_CONCEPT_INDEX=off`, `BATON_CONCEPT_CAUTION=off` for the one-line note when you open a file of a flagged concept, `BATON_HANDOFF_CHECK=off`, `BATON_HANDOFF_NUDGE=off`, `BATON_SPLIT_NOTICE=off`, `BATON_DRIFT_NOTICE=off` for the concept-map notice at session start, `BATON_CONCEPT_BUILD=off` for rebuilding `CONCEPTS.md` after the agent edits a concept note, `BATON_STALE_TEST=off` for the one-line note when a file changes after a test passed, `BATON_READ_OUTLINE=off` for showing the outline before the first whole read of a big file, `BATON_GOAL_SHIFT=off` for the note that the handoff's goal or next actions changed, `BATON_NEXT_CHAT=off` for the question about continuing in a new conversation, `BATON_HANDOFF_AUTO=off`, which turns the auto-write back into a suggestion, and `BATON_HANDOFF_DRAFT=off`, which drops the draft note and the unconfirmed-draft line), set as an environment variable or in the config file that `/baton-setup` writes. The zero-count reminder has none, so disable the plugin to stop it (it is a note that appears when one of baton's check scripts prints a zero, asking the agent to tell "really zero" from "couldn't count").

## FAQ

**Does baton send anything over the network?**
The hooks don't: a search of their scripts found no network calls (not a runtime trace), and they write only under `~/.cache/baton/`, except that a hook rebuilds `CONCEPTS.md` when you keep [concept notes](#keeping-the-concept-map-as-obsidian-notes). The [relay engine](#relay-engine) is the exception: it runs `claude` and `codex`, which call their models. See [Privacy](#privacy-and-what-runs-on-your-machine).

**Does it save tokens?**
In snapshot runs, yes, for progress questions. In real use it hasn't shown that yet; see [Measured so far](#measured-so-far).

**How is this different from `/compact` or `/resume`?**
They keep one conversation going, as a summary plus the messages after it. baton is for starting a new session: it gives the agent a short handoff that you can read and edit, and tells it how old that handoff is. You can use both. In our test at a task boundary (a scripted session in the baton repo, 5 runs each), both carried the work over correctly after the handoff fix, and the handoff run cost about 1.7× as much as the `/compact` run (median, with the prompt cache counted as warm; 1.2× on the raw reported cost). A second repo was dropped on 2026-11-25 because its `/compact` runs had also received a handoff. Our pre-registered rule needs two repos, so it gives no verdict. See [docs/research/compact-vs-handoff.md](research/compact-vs-handoff.md#correction-2026-11-25).

**Can I use it in English?**
Yes. Messages are in English unless your locale is Korean; set `BATON_LANG=en` to choose English. English requests start the skills, handoff loading answers phrases such as "where were we" or "pick up where we left off", and English handoffs and concept maps are read like Korean ones. Add more trigger words with `/baton-setup`. See [Language](#language).

**Do I need `DECISIONS.md`?**
No. File freshness works from git history alone. Without a tracked `DECISIONS.md`, `AGENTS.md`, or `CLAUDE.md`, the decision-side check is skipped, so baton can't catch "decided but not built yet", and concepts without files aren't tracked.

**Does it change my files?**
The hooks only print notices and hand problems and requests back to the agent; they don't edit your repo themselves, with one exception: if you keep concept notes in `concepts/`, a hook rebuilds `CONCEPTS.md` after the agent edits a note (`BATON_CONCEPT_BUILD=off` turns this off). `CONCEPTS.md` and `HANDOFF.md` are written by the agent when you ask for them. On Claude Code, the agent also updates `HANDOFF.md`, before answering your next prompt, when the Stop hook leaves a request (after 3 or more edited files, or when the context passes 250K and 450K tokens and the turn did work since the last handoff), and doesn't commit it (`BATON_HANDOFF_AUTO=off` turns this off). `/baton-setup` writes the values you pick to `~/.config/baton/config.json`. Without asking, it also sets `autoCompactWindow` in Claude Code's user settings file if that key is missing, and tells you how to undo it ([details](#tune-it-to-your-history-optional-once)).

## Updating and uninstalling

Claude Code (restart after updating):

```bash
claude plugin marketplace update baton
claude plugin update baton@baton
claude plugin uninstall baton@baton        # remove
claude plugin marketplace remove baton     # and forget the marketplace
```

Plugins are read only when Claude Code starts. A window left open keeps running the old version until you restart it. In a window opened on 1.0.2 or later, baton says so once per conversation ("The baton running in this window (…) differs from the installed version (…)"); a window still open on 1.0.1 or a beta has no such notice, so restart it after updating.

Codex:

```bash
codex plugin marketplace upgrade baton
codex plugin remove baton@baton            # remove
codex plugin marketplace remove baton
```

Right after a release, if it says `already up to date` but you don't have the new version, run `codex plugin add baton@baton`. If you do nothing, Codex installs it at the first start after the next commit in the baton repo.

### Codex hook approval

`plugin contents changed; hook approval required` means baton's hooks have stopped; the skills still work. Open a new `codex` in a terminal, trust the baton hooks again in `/hooks`, then start a new conversation (one that was already open may not read the new approval, [openai/codex#66711](https://github.com/openai/codex/issues/66711)).

Codex checks that the whole plugin folder is the same as when you approved it, so you approve once more whenever a new version is installed. baton's hooks don't write any file to their own folder that would undo the approval (checked on Codex 0.179.0).

Up to 1.12.1, even a docs-only commit in the baton repo undid the approval. Codex now gets the plugin from a `codex-plugin` branch that changes only at a release, so you approve again only for a new version. If you installed 1.12.1 or earlier, there is nothing to do: the first time you start Codex after this change it moves over by itself, and you approve once more.

If you installed from a folder you cloned (`~/baton-codex`), keep updating with `git -C ~/baton-codex pull && codex plugin add baton@baton`. Pinning a tag such as `--ref v1.12.0` is not recommended: with tags up to 1.12.1 the approval lapses at every start, and with later tags you get the newest release on the day you install, not the pinned one. The first start or the first `codex plugin marketplace upgrade` after installing can still move you to the newest release once. After that, only running `codex plugin add baton@baton` again does (checked on Codex 0.179.0).

## Background

How the design got here, what was tried and dropped, and what still doesn't work: [docs/NORTH_STAR_배경.md](NORTH_STAR_배경.md) and [docs/NORTH_STAR.md](NORTH_STAR.md) (Korean). Decisions and their reasons: [DECISIONS.md](../DECISIONS.md). Changes per release: [CHANGELOG.md](../CHANGELOG.md) (Korean).
