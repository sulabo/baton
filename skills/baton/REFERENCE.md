# Handoff skill — reference

`SKILL.md` says what to do. This file keeps the reasons and the measurements behind those rules, moved out of the
skill in 1.0.3 so that the skill itself stays small. Read it when the why matters: the owner asks, or a rule seems not
to fit the situation. Nothing here changes what the skill tells you to do.

## Purpose

Instead of dragging a long conversation on, leave the work state in a short file and pick it up in a new session.
An unpublished internal experiment by the author found a lower cost than a cold start, with accuracy equal or better. It is not reproducible from this repo, so no figure is given here.
The core value is the "Failed approaches" item — it keeps the next session from repeating the same dead ends.
**That experiment used the 7-item version, before the promotion candidates section existed.** The
8th item was added later.

**Second purpose: promotion review.**
The handoff is overwritten every time, so each version is short-lived. But **what repeats across versions** is not.
If the same judgment was made three times over, it is not session state but a standing rule, and it belongs in
`DECISIONS.md`, not `HANDOFF.md`. It means you are paying to make that judgment again every time.

Past versions are not archived separately. **The git history is the archive.** Reading past versions in full is not
needed: `promote.sh` extracts the sections the review looks at.

**When to use it.** When a piece of work is done, when the topic changes, or when the context feels about 70% full.
For "review what to promote" on its own, the skill does step 1 only and reports.

## Why a write takes so few calls (1.0.3)

In 10 real handoff writes with 1.0.1 (Opus, about 220–245K tokens of context), a write always went: the skill, one
Bash call (`promote.sh --brief`, `git status`, `git log`), `Write` HANDOFF.md, one Bash call for the commit, and the
final two lines. That is 5–6 assistant calls. Each call reads the whole context again from the prompt cache, about
$0.05 at that size. The skill text was 24.7 KB (about 8K tokens) and was written to the cache on every write, about
$0.06. A write with a warm cache cost about $0.42–0.57.

1.0.3 changes four things. Measured (W2, `docs/research/handoff-write-w2.md`): calls per write 5 → 3
and 6 → 4; cost per write 5–7% lower, short of the pre-registered 10%; re-reading cost about 9–10 cents less, output
about 3–6 cents more (mostly hidden thinking; the cause was not measured).

- **Step 1 is filled in when the skill loads.** Claude Code's dynamic context injection runs the line made of an
  exclamation mark and a command in backticks, and puts its output in place of the line, so the promotion review and
  `git status`/`git log` cost no call. `${CLAUDE_PLUGIN_ROOT}` is substituted, and the command runs in the session's
  folder; `promote.sh` moves up to the repo root itself. If the permission rules don't allow the command, Claude Code
  asks the model to run it first, and Codex shows the line as it is: in both cases the model runs it as one Bash call.
  The line is quoted, `bash "${CLAUDE_PLUGIN_ROOT}/lib/promote.sh" --brief --status .`, and `allowed-tools` allows
  `Bash(bash "${CLAUDE_PLUGIN_ROOT}/lib/promote.sh" *)`. Probed on Claude Code 2.1.331 with a plugin path that contains
  a space: the quoted form matched its `allowed-tools` pattern and its output was filled in at load.
- **`promote.sh --brief` always exits 0.** If an injected command exits non-zero, Claude Code fails to load the whole
  skill ("Shell command failed for pattern …"; probed again on 2.1.331), and no handoff can be written. So every path that cannot run (not a
  repo, no or untracked HANDOFF.md, no committed version, git errors, an unreadable file) says why in its output and
  exits 0; stderr goes to stdout; after 10 seconds (`BATON_PROMOTE_TIMEOUT`, counted from before its language lookup)
  it stops its whole process group, git included, and says it was not counted. The repo state (`--status`) comes first,
  so a timeout still leaves it. Outside a git repo it prints only that one line, with no usage line.
  The full form still exits 2 when it cannot run.
- **Save and commit in one response, with the commit behind the checker.** Probed on Claude Code 2.1.332: in one
  assistant message, `Write` ran and then the Bash call, in that order; a PostToolUse block on the `Write` still let
  the Bash call run, and the block reason arrived afterwards. Probed again on 2.1.331: the `Write`'s PostToolUse hook
  finishes before the Bash call starts (a 1.5 s hook ended before the Bash's first line ran), and its block does not
  stop the Bash call. So a plain `git add && git commit` in the same response committed what the save check blocks (a
  secret, a home path, a private word), and it stayed in git history even after a second commit fixed the file; on
  Codex, where the save check never runs (`apply_patch` gives the hook no path), that would happen every time. The commit therefore runs behind the checker:
  `python3 "${CLAUDE_PLUGIN_ROOT}/lib/handoff_check.py" HANDOFF.md && git add HANDOFF.md && git commit …`. The checker
  exits 1 on a problem and 0 on warnings only, and its output is not silenced, so the model sees what to fix. A file
  over a size limit is a problem for the checker, so the commit is refused until the file fits (the save hook, in
  contrast, only warns while a too-long file is getting shorter). On a refusal the model fixes only what the checker
  or the check line reported and runs the same command again. Warnings are acted on in the next response: once the
  commit moves `HEAD`, the dropped-lines check compares with the new version and does not show them again.
  `Write` and `Edit` refuse a file that was not opened with the Read tool in the conversation; the copy that the
  injection hook puts into context does not count, so a handoff not yet read is read first, in one response together
  with any check Bash call.
- **The skill moved its explanations here**, from 24.7 KB to under 12 KB.

Why not to pipe `promote.sh --brief` through `head` or `tail`: cut output is what made earlier runs call it a second
time (2026-11-24 experiment 2: 4 of 5 runs in one repository). The short form was made for that reason: at most 8 lines,
the most important first, one line when there is nothing to promote.

## Promotion review

There are three signals, and **they are different in kind.**

| Signal | What it looks at | Detected automatically |
|---|---|---|
| **Repeated failure** | The same "Failed approaches" item survives on **3 or more different days** | Yes |
| **Dropped** | A standing constraint that was in 2 or more earlier versions is gone from the latest | Yes |
| **Reversal** | A decision is turned around | **No.** Only when the owner points it out |

**Reversal was left out of automatic detection because we tried it and it did not work.** It is a comparison of
meaning, so counting strings cannot catch it. Measurement showed instead that **dropped items are the more valuable
signal**. In one repository, lines like these lived only in the handoff and had quietly dropped out:

```
- These figures are published only rounded (owner decision, date)
- Never push directly to the upstream repository
- Do not put personally identifying information in outputs
```

All three are **decisions the owner made** and belong in `DECISIONS.md`. Even a record of a reversal had dropped out
that way.

Dropped candidates that carry a decision marker (owner decision, final, forbidden, never, adopted, lifted, canonical,
a decision ID; in Korean handoffs 소유자 결정·확정·금지·절대·채택·해제·정본) are listed first. Not all of them are worth
promoting. **A person decides which are finished work and which are live constraints.**

**Count days, not versions. This one choice decides almost the whole signal.**

A handoff is committed several times a day, and each time the "Failed approaches" section is copied over whole.
Measured 2026-09-15: of one repository's last 8 versions, **3 were identical to the version before.**
Counted by commit, that copying shows up as "repetition".

| Unit counted | Items that survived 3 or more times |
|---|---|
| 8 commits | 8 |
| **8 different days** | **1** |

(Measured 2026-09-15. As the handoff history grows, the window of the last 8 versions moves and the same numbers will
not come back. The evidence is the mechanism, not the number: **counting by commit inflates same-day copies into
repetition.**)

**7 of the 8 were by-products of committing several times on the same day.** The remaining one is a real standing
constraint: "do not change figures or attribution in the name of tone". In a game repository, too, 13 went down to 9.

So the script uses **only the latest version of each day**. Surviving on different days means surviving across
several work sessions, and that is the evidence of a standing rule.

| Repeated | Action |
|---|---|
| 3 or more different days | Raise it as a candidate, and say where it goes (below) |
| 2 days | Do not promote it. **Shorten it to one line** in the handoff |
| 1 day | Leave it |

**0 can mean "could not count", not "none".** Handoff section headings differ between repositories. One version has
`## E. 실패한 접근법`, another has no such section at all. The script counts the versions where extraction came back
empty as "format mismatch", takes them out of the denominator, and prints that. The script reads both the English and
the Korean template headings.

If HANDOFF.md is not tracked, the script says so and stops: while it is untracked, this review can never work.

**Why read the rejected list first.** Otherwise the same candidates come back in every version. In real history, one
repository's count of failure items stayed the same for nine versions in a row. Once an item crosses the threshold,
it stays put. If the same eight items come up every time, nobody reads that section any more — exactly the way the
relationship-map document died.

### Where a repeated failure goes

A failure line that keeps surviving is usually no longer about this piece of work: it has become a standing rule, and
the handoff is the wrong place to keep one. In the creator's 61 committed handoffs the "Failed approaches" section held
a median of 16 items, about 20% of the file. So when you raise a repeated failure, say where it should go, taking the
first that fits:

1. **A check**: a test, a lint rule, a hook or a permission rule. Fits when the line names something a machine can
   match: a command, a path, a pattern, an exit code. A check holds the rule every time; a test or a lint rule takes
   no context, and a hook adds text only when it fires.
2. **`DECISIONS.md`**: a judgment only a person can make (why this design, what was rejected).
3. **Delete**: the work the line guarded is finished, or a check already holds it.

A check is a proposal too. Name the test or the hook rule in one line and write it only when the owner says so. Once
a check holds the rule, the line leaves the handoff. A line to delete is not a promotion candidate: name it in your
report and let the owner say so. The command-line checker (the one step 2 runs before the commit) warns, without
blocking, when "Failed approaches" has more than 10 top-level items or more than 5 promotion candidates are waiting.
That warning stays until the list is shorter, commit or not, and it is something to report, not something to act on:
do not delete lines or write checks because of it. The save hook does not repeat it.

## Writing the handoff

**Why 200 lines and 8,700 characters.** Lines: owner decision 2026-09-22. Characters: the checker limit, the amount
that still goes in whole after the injection hook adds its header, the freshness line and the concept index. Hook
output over the 10,000-character cap in the Claude Code docs is moved to a file, so the hook keeps everything, header
and freshness line included, within 9,600 characters. When a handoff or status question comes in, the plugin hook puts
this file into context up to 200 lines and 9,600 characters of hook output — anything past that is left out. That is
why the next actions go near the top.

**Must-read marks.** The injection hook repeats the `(must read)` entries in one line right after the freshness line,
so they survive truncation. The checker warns when more than 3 are marked, and counts that line twice toward the
8,700 characters (it goes in twice).

**[V] and [?].** A line without a mark costs an extra edit after the check.

**A handoff is a hypothesis from the time it was written, not a fact.** The next session may read this file days
later, in another folder, in a repository with commits piled up in between. When it injects the file, the hook adds
the written date, how many days ago that was, and the number of commits since; the reader checks only the one or two
claims the next action depends on. The writer has three jobs.

- **The written date in the first line.** The hook counts the age from this date. Without it, the hook uses the last
  commit date of HANDOFF.md.
- **Each next action as a pair: "current state (evidence) → what to do".** A bare command gets run as it is even
  after the state has changed. With the pair, the reader checks the state first and decides the action again if the
  state is different. Example: "`split-notice.py` is registered but has never fired in a real window (the installed
  copy is the 10-04 version) → reinstall, then check in a new window".
- **Next actions the next session can do without asking.** In a 2026-11-24 experiment, every failed handoff run was a
  new session that stopped to ask the questions its handoff told it to ask. Hence the **Owner decisions** sub-list,
  with a recommended default and whether the action is reversible.
- **Next actions are not requests.** In a 2026-11-30 seven-session experiment, sessions given a different task read
  the handoff's next actions as instructions and built (2 of 3 chains) or released (3 of 3) ahead of the request.
  So the template and the injected header say: do next actions when asked to continue; otherwise do only what was
  asked. This keeps the 11-24 rule (no stopping to ask) for "continue" prompts.

Each verified fact says how it was checked (command, file, date), so the reader can check it again the same way.

**Why not through Bash.** A Bash write is checked only afterwards, by the hook that runs after a Bash call that names
a handoff file.

**What the checker does.** It checks the 8 required sections, 200 lines, 8,700 characters (including the must-read
line, which goes in twice), code blocks over 20 lines, full diffs, secrets and absolute home paths. Over 8,700
characters, it says how many to cut and names the two largest sections; while the file is over a limit, a save that
makes it shorter than the last check only warns, and a size problem blocks at most once per turn. If a list item under
"Verified facts and decisions" ("확인된 사실과 결정" in the Korean template) has no [V] or [?] mark, it warns without
blocking. It also warns, without blocking, about lines dropped since the last committed version (lines in "Failed
approaches", "Promotion candidates" and "Rejected"; "Verified facts and decisions" and "Risks and next actions" are
not checked) and about more than 3 must-read marks. On Claude Code, saving with `Write`/`Edit` makes a hook run the
checker and add one line to the context: "check passed (N lines, M chars)", or the problems and warnings. Codex's
`apply_patch` gives the hook no path, so no check line appears there.

**Why commit.** The `-- HANDOFF.md` keeps files the user had already staged out of this commit. Outside a git
repository there is nothing to commit: the skill then runs only the checker. Without a commit, the
next version cannot see this one, and the promotion review does not work. The commit prints one line,
`[branch sha] handoff: …`, so `git log` or `git show` afterwards adds nothing.

## Stop hook

When 3 or more files (`BATON_HANDOFF_NUDGE_FILES`) were edited since the last handoff, the baton Stop hook asks you,
once per session, to write the handoff (`BATON_HANDOFF_AUTO`, on by default; not on Codex). Since 1.6.0 it does not
stop the turn and prints nothing (owner decision 2026-12-12: the handoff edits used to land under the answer). It
records the request for the session instead, and the injection hook adds it to the next prompt and to every prompt
after it, except "confirm the handoff", until the save-time check sees you save the repo-root `HANDOFF.md` (Write or
Edit, or a Bash command that names the handoff file; a change by git, an editor or another window does not end it). So
you update the handoff before you answer that prompt. If the session is closed or cleared with `/clear` first, the
request moves to the repo when the session ends (`SessionEnd`), and the next conversation in that repo to send a prompt
takes it, worded for a new conversation: update `HANDOFF.md` from the repo state (git log, git diff, the files listed)
before you answer. Another window open in the repo gets nothing while the first session is open. Nothing is
added while `BATON_HANDOFF_AUTO=off`, or while both `BATON_HANDOFF_NUDGE` and `BATON_SPLIT_NOTICE` are off. The
request's room comes out of the injection's output cap first.
This request only comes on Claude Code, where the save-time check runs by itself. There is no step 1 call on this
path: the user did not ask for a promotion review or a commit. Keep the update short: the changes made and the next
actions matter most.

The same hook also asks once when the context of a model call passes 250K tokens and again at 450K
(`BATON_SPLIT_TOKENS`, `BATON_SPLIT_NOTICE`), but only at the end of a turn that did work after the handoff was last
written (a turn that only asked or read is not asked about; the threshold waits for the next turn that does work): a file
edited with `Write`/`Edit`, an `Agent`/`Task` call whose subagent edited or wrote files (read-only kinds such as
Explore don't count when its record can't be found), or a Bash command that clearly writes a file (`sed -i`, a
`>`/`>>` redirect to a path outside temp folders, `tee`, `mv`, `cp`, `git mv`). A Bash command that writes
`HANDOFF.md` counts as writing the handoff, and so does a Bash call that names a handoff file and during which the
repo-root `HANDOFF.md` changed (so a write inside a python heredoc counts too). A turn starts at a human prompt, a
message from another session or a task notification (Stop hook feedback stays in the same turn); a background
subagent's edits count once, when its completion notification arrives (matched by `<tool-use-id>`): in the turn the
notification opens, or in a running turn it is queued into if a notification or another session opened that turn or
the turn did work itself. Queued into a turn a person opened, it does not make that turn work; it counts in the next
turn a notification or another session opens. It also
doesn't ask when the new conversation would start almost as large (the context is not yet 24K tokens past the first
call). Then the line tells the user the handoff was saved; from 250K up to about 367K (`CLAIM_BELOW`, where default settings would summarize) it adds that, by a
recount of the author's sessions, a new conversation is usually cheaper from this size on (below 250K, and at the 450K default, it makes no cost
claim; with an auto-compact window smaller than 1M, only the 250K threshold makes it, and only under 300K of context). The 250K and 450K defaults come from sessions with a 1M-token context window; with a 200K window the
conversation is compacted before 250K and the rule doesn't fire; `BATON_SPLIT_TOKENS` can be lowered, but whether that
is cheaper at that size wasn't measured (in the 1M-window sessions, 150K was usually a loss). The older ratio rule
(`BATON_SPLIT_RATIOS`) was removed on 2026-12-03; a value left in the config file or environment is ignored. Never
suggest `/compact`. One Stop asks at most once, for both reasons together.

**The line after an automatic write calls it a draft** (`BATON_HANDOFF_DRAFT`, on by default; owner decision
2026-12-01). After the threshold sentences above, it adds that the handoff is saved but not committed, that the user
can open `HANDOFF.md` and edit or delete lines, and that saying "confirm the handoff" (Korean: "인계서 확정") commits it
as it is. With only the files-edited reason, it goes between "I updated the handoff." and the off-switch sentence.
`BATON_HANDOFF_DRAFT=off` keeps the earlier line word for word. While `HANDOFF.md` has uncommitted changes (edited,
staged or untracked; not an ignored file), the injection hook adds one line after the freshness line saying it is an
unconfirmed draft that the person may not have reviewed. It says nothing when git can't be run, and it is left out
when it would push the freshness line and itself past the freshness line's length cap, so the injection budget stays
as it was (the freshness line already says "It has uncommitted edits." there), or when the person-edit note needs
its room.

## Confirming a draft

The owner's reason for the draft step (2026-12-01): in the compact-vs-handoff experiments the next session followed
both a compaction summary and a handoff (round 2: 10 of 10 correct in both arms, `docs/research/compact-vs-handoff-r3.md`).
What a handoff has and a summary does not is that a person can read it, edit or delete lines, and keep their own
sentences word for word. So an automatic write is a draft, and the person confirms it.

"Confirm the handoff" commits the file as it is now. The skill does not rewrite or update it, because that would
replace the person's edits with the agent's. It runs only the gated commit (`handoff: confirm`), so the checker still
blocks secrets, home paths and size problems; it fixes only those and says what it changed. A size block (over 8,700
characters or 200 lines) is the exception: the skill does not cut lines to fit, because the lines it would cut may be
the person's own, and the person's edits win. It tells the person the handoff is too long and leaves what to cut to
them; the closing line says what still blocks the commit. It does not restore
dropped lines on this path. Deleted lines are already handled by the person-edit memory (`lib/person.py`): when the
person types a prompt, the injection hook compares `HANDOFF.md` with the last AI-saved version and records the lines
the person removed, and the dropped-lines warning (save-time check and the gate's checker) leaves those out. That
memory can miss a deletion (for example when `BATON_HANDOFF_CHECK=off`, or when the person edited during the agent's
turn), so on this path the skill changes nothing for any warning: the person saw the draft and confirmed it.

## Context gauge

`/baton-gauge` (`lib/gauge.py`) is a status line, not a hook: it never asks for a handoff. It shows the context as a
% of the session's window (Claude Code's `used_percentage`, which counts input tokens) when Claude Code compacts at
that window. Since 2.1.334 a 1M-window model compacts at about 367K by default. The compact window comes from
`CLAUDE_CODE_AUTO_COMPACT_WINDOW`, then `autoCompactWindow`, else 400K for a 1M window (`/autocompact` isn't
readable); when it is smaller than the model's window, the gauge shows tokens and the room left until compaction
(window − 33K, an estimate) instead of the %. It also shows, as an estimate, the tokens each call would read less after a handoff now: context now − (first-call context + 4K for the handoff). At or below
first call + 24K (`MIN_GAIN`, the same rule as the Stop hook) it says there is nothing to gain yet instead of a number.
It says "per call (est.)", never money saved. Only from 250K (`CLAIM_MIN`) up to about 367K (`CLAIM_BELOW`), and only with a 1M compact window (the recount is of sessions that ran close to
970K), does it add that a new conversation is
usually cheaper by the author's recount; outside that range it makes no cost claim. With a 200K window the Stop hook's 250K
rule never fires, so the gauge's % is the only size signal there. If the user asks whether to hand off, the gauge's
line is the number to use; the decision stays theirs. Off: `BATON_GAUGE=off`.

## Promotion stops at a proposal

The value of a decision record is not "what was decided" but **"why, and what was rejected"**. The rejected
alternatives and the reasons exist only in the head of the person who decided; they cannot be worked out backwards
from the handoff. Filled in by guessing, the most important line is false when someone reads it six months later.
That is why the skill does not add entries on its own judgment, but does not stop you from writing down what the
owner says.

The `- 관련:` (related) line is where the decision connects to the concept map — the `/ontology` skill reads it and
works out which concepts need a re-check. Its format: other projects as `[[name]]` and direction / concepts it
changes / evidence paths, or `없음` (none). When you are not sure a candidate is the same judgment as an earlier one,
raise it anyway; the owner can reject it.

## Where HANDOFF ends and DECISIONS begins

| | HANDOFF.md | DECISIONS.md |
|---|---|---|
| Lifetime | Useless once this piece of work is done | Still answers "why?" six months later |
| Copies | Latest one only, overwritten | Accumulates, never deleted |
| About | How far we got | Why we chose this path |
| Written by | The agent | **The owner** |

When in doubt, there is one test. **Will this sentence still be true next week?**
If yes, DECISIONS; if not, HANDOFF.

## Limits (honestly)

- The promotion review is implemented as `promote.sh` and was checked by running it on two repositories.
  **On 2026-09-15 the counting unit changed from commits to days** — counting by commit mistook same-day copies for
  repetition, and 7 of 8 items in the docs repository were false. Now it is 1 in the docs repository and 9 in the game
  repository. **The judgment of "so what should be promoted" has never been run end to end, and it has never been
  verified by calling it as a skill.**
- **Automatic reversal detection failed.** We confirmed that string counting cannot catch it and took it out of the
  signals. Raise one only when the owner points it out.
- **The dropped signal works only when the handoff section headings stay the same across versions.** In the game
  repository, 5 of the last 8 versions had a different section layout and could not be counted (the script prints
  that). In repositories whose layout changes often, the denominator of this signal is small.
- **The threshold of 3 versions was set from the distribution of one repository.** Whether other repositories split
  at the same point is not known yet. If there are more than 15 candidates, consider raising the threshold.
- In a repository where git does not track the handoff, the promotion review does not work at all. As checked on
  2026-09-14, `HANDOFF.md` was untracked in one of the three target projects (the app repository) and in one other
  repository. `git add` comes first.
- Deciding "is this the same judgment" is a judgment of meaning, not string matching, so it can miss things.
  What it misses shows up again in the next version, so this is not fatal, but if you are not sure, raise it as a
  candidate and let the owner reject it. Leaving one out costs more.
- The step 1 block shows the state when the skill loaded. If the skill was loaded long before the write and files
  changed since, that state is old; the "Facts already confirmed" rule covers it (check again, or write `[?]`).
- If the `Write` fails (the file was not read, it changed since it was read, or the write was refused), the gated
  command in the same response still runs: it commits the working-tree `HANDOFF.md` as it is, if that passes the
  check. The commit line alone does not show that the new content was saved; the `Write` result does.
