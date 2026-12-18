---
name: relay
description: Runs a long task as a relay of fresh subagents so this conversation's context stays small. This conversation only plans and checks; each chunk of work goes to a fresh `baton:relay-worker` that reads HANDOFF.md, does that one chunk, proves it with a check command, updates HANDOFF.md and returns a short report. Use when the user hands over a long, multi-step task and wants it done without watching every step, or asks for a relay. Triggers on "relay this", "run this as a relay", "keep the context fresh while you work on this", "long task, hand it off as you go". 긴 일을 새 서브에이전트들의 이어달리기로 돌려 이 대화의 맥락을 작게 유지한다. 이 대화는 계획과 확인만 하고, 일 한 덩어리마다 새 `baton:relay-worker`가 HANDOFF.md를 읽고 그 덩어리만 하고 검사 명령으로 증명하고 인계서를 고친 뒤 짧게 보고한다. "릴레이로 해줘", "이어달리기로 맡길게", "맥락 신선하게 유지하면서 끝까지 해줘", "긴 작업 맡길게"에도 발동.
---

# Relay — a long task as a chain of fresh subagents

Reply in the user's language. The model cannot clear its own context, but a subagent starts with an empty one. So in
a relay **this conversation coordinates and does no chunk work itself**: every chunk goes to a fresh worker, and this
context grows only by the workers' short reports and your checks. `HANDOFF.md` carries the state from one leg to the
next.

Use it when the task splits into **3 or more chunks** that each end in a check you can run. Fewer: just do the task.

## 1. Plan the chunks

Split the task into chunks that each:

- end in **one observable result** with a **"done when" command** that proves it (a test file, a lint, a script run,
  `git diff --stat` for pure moves). A chunk with no check you can run is not ready: split it or name its check.
- touch a handful of files, so one fresh worker finishes it well inside its context.
- do not depend on something a later chunk builds.
- can pass **inside that chunk's own scope and commit setting**. A check that needs a file the chunk is told not to
  touch, or a commit the chunk is told not to make (some checks refuse uncommitted changes), fails however well the
  worker does. Before sending each brief, read its "done when" against its "out of scope" and "commit" lines.

Mark each chunk **fixed** or **judgment**. A fixed chunk has a known shape and its "done when" settles it: fix these
tests, carry this change into the docs, write a function whose inputs and outputs the brief spells out. A judgment
chunk needs choices: a design, a first look at data whose shape nobody has checked yet, deciding what to keep. If a
fixed chunk reads or parses real data (logs, records, a real file), its "done when" also runs it against real data and
compares the result with a value you already know; a test the worker writes from its own idea of the data can pass
and still be wrong.

Show the plan to the user in at most 8 lines (numbered chunks, each with its "done when" and the leg's model) and
**start without asking**.
Ask first only for a chunk that pushes, publishes, deletes, sends or spends money; send that chunk only after a yes.
Workers do not commit unless the user asked for commits.

## 2. Run one leg per chunk

Start `baton:relay-worker` (Agent tool, `subagent_type: "baton:relay-worker"`) **in the foreground, one at a time**:
legs share the working tree and `HANDOFF.md`, so never run two at once. The brief is all the worker knows besides
`HANDOFF.md`:

```
Goal: <the whole task, one line>
Plan: <numbered chunks, one line each, this one marked "<- this leg">
This chunk: <what to do>
Done when: `<command>` exits 0 <and what its output must show, if anything>
Out of scope: <what not to touch>
Commit: no | yes: git commit -m "<message>" -- <paths>
```

**Pick the leg's model.** A relay is the one place where part of the work can run on a lighter model: a fresh leg
starts from an empty context anyway, and your check decides whether it passed. Give a fixed chunk `model: "sonnet"`
(Agent tool) only when this conversation runs on Opus or Fable. A judgment chunk never gets a lighter model. For it,
and for every chunk when this conversation already runs on Sonnet, Haiku or another model, or when the user asked to
keep one model, leave `model` out so the leg runs on this conversation's model. Never change the model of this
conversation itself, and never go below Sonnet. `/cost-check --where` later shows how much lighter the legs were, by
model (an estimate).

If `baton:relay-worker` is not an available agent type (Codex, or an older Claude Code), use a general subagent and
put this first in the brief: "First read `${CLAUDE_PLUGIN_ROOT}/agents/relay-worker.md` and follow it; where it says
`${CLAUDE_PLUGIN_ROOT}`, use the folder that holds `agents/`." On Codex, if `${CLAUDE_PLUGIN_ROOT}` is empty, it is
the folder two levels above this file's folder. With no way to start a subagent at all, say a relay is not available
here and do the task normally.

## 3. Check each report before you believe it

A worker's `done` is a claim. After each leg, check it in **one Bash call**, with the chunk's own command:

```bash
<done-when command> > "${TMPDIR:-/tmp}/baton-relay-check.log" 2>&1; echo "exit $?"; tail -n 3 "${TMPDIR:-/tmp}/baton-relay-check.log"; git status --short | head -n 30
```

Then decide:

- **Done, and your run exits 0**: the chunk is done. Every path in the report's `changed:` should show in
  `git status` (unless the brief let it commit); a changed path that no leg reported goes in your final report.
- **Done, but your run fails, or the report has no `check:` line**: it is not done. Send the same chunk again with the
  failing output's last lines in the brief. If that leg ran on a lighter model, send the same chunk again without
  `model`, on this conversation's model. That counts as a leg.
- **Partial**: send a leg for what its `left:` line says. That counts as a leg.
- **Blocked**: stop the relay (below).

Do not read the files a worker changed or ask it for diffs; the check result is the evidence. Open a file only to
settle a disagreement between the report and your check.

## 4. When to stop

Stop and report to the user when any of these happens:

- every chunk is done (checked by you);
- a worker reports `blocked`;
- **the same check fails twice in a row for the same reason**, whether in the worker's run or yours;
- **8 legs** have run (the user may set another number when starting). What is left is in `HANDOFF.md`.

Never suggest `/compact`.

## 5. Report

End with, at most:

- one line per chunk: number, done / not done, the check command with its exit code from your own run, the leg's
  model, and whether its check passed on the first try or retried (on a lighter model, retrying is how you learn
  which kinds of chunk it can take);
- what is left, and the owner question if a worker was blocked (with its recommended default);
- changed paths no leg reported, if any;
- one line: `HANDOFF.md` was updated by the workers but not committed; saying "confirm the handoff" (Korean:
  "인계서 확정") commits it as it is.
