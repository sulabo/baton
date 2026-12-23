<p align="center">
  <img src="docs/assets/readme-banner.png" width="800" alt="baton — Stop your AI agent from re-reading your project every new session.">
</p>

<p align="center">
  <a href="https://sulabo.github.io/baton/">Homepage</a>
  ·
  <a href="docs/GUIDE.md">Guide</a>
  ·
  <a href="README.ko.md">한국어</a>
  ·
  <a href="CHANGELOG.md">Changelog (Korean)</a>
</p>

<p align="center">
  <a href="https://github.com/sulabo/baton/actions/workflows/ci.yml"><img src="https://github.com/sulabo/baton/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/sulabo/baton/releases"><img src="https://img.shields.io/github/v/release/sulabo/baton?include_prereleases" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

baton is a checked session handoff for Claude Code and Codex. When you want to move on to a new session, you leave a one-page handoff: a file you can read and edit, checked as it is saved. Ask the new session to pick up where you left off, and the agent starts from that page instead of re-reading your project.

Inside Claude Code (you need `git` and `python3`; for Codex, [see below](#install-in-detail)):

```
/plugin marketplace add sulabo/baton
/plugin install baton@baton
```

Then:

1. Run `/baton-doctor` in a new session to check that the repo is ready.
2. No handoff yet? Run `/seed` to draft one from the git record (branch, recent commits, uncommitted changes). Lines it guesses carry `[?]`.
3. Finish some work and say "write a handoff". Commit `HANDOFF.md`.
4. In the next session, ask "where were we?".

> Version `1.12.0`. Every number below comes from one person's use.

<p align="center">
  <img src="docs/assets/how-it-works.png" width="100%" alt="How it works. 1: In session 1 you finish some work and say “write a handoff”. 2: HANDOFF.md, one page you can read and edit, checked when saved. 3: In session 2 you ask “where were we?” and the page goes in once. 4: The agent starts at the next step, not by searching for where it left off. Result: sessions that re-opened HANDOFF.md in their first 5 model calls went from 41 of 42 before install to 3 of 11 after, in the author's real-use sessions that began with a progress question.">
</p>

## What changed with baton

| What we measured | Result | Conditions |
|---|---|---|
| Agent re-reads `HANDOFF.md` in its first 5 model calls after a progress question | **41 of 42** sessions before install → **3 of 11** after | Real use, author's sessions, 2026-08-31 to 10-04 vs 10-19 to 11-20. Some read only part of it (3 of 41 before, 2 of 3 after). Eleven sessions show a direction, not a size |
| Progress question, handoff injected | **43–54% fewer** input tokens, median turns **5–6 → 3** | Snapshot runs, not real use: 3 repos, 3–5 runs per condition, same prompt within each repo |
| No handoff vs a summary card vs the whole handoff | Re-read `HANDOFF.md`: no handoff and the cards (2.8–4.1 KB) **5 of 5** runs each, whole page **0 of 5**. Average session cost (API-price equivalent): no handoff **$1.00**, cards **$0.88–1.05**, whole page **$0.68** | Snapshot runs, 1 repo, 5 runs per condition, September 2026, capped at 6 turns; the whole-page and card runs came after the baseline instead of alternating with it. This is why baton injects the whole page, not a summary |
| `/compact` vs a handoff at a task boundary | Baton repo only (corrected 2026-11-25). Correct: `/compact` **5 of 5**. Handoff **2 of 5** in round 1 → **5 of 5** in round 2, after the handoff fix. Cost in round 2: the handoff cost **1.7×** as much (median, with the prompt cache counted as warm; **1.2×** on the raw reported cost) | Scripted long session (about 240K tokens), 1 repo, 5 runs per arm, 2026-11-24. Round 2 reran only the handoff arm against round 1's `/compact` runs. A second repo was dropped: its build had written a `HANDOFF.md`, so its `/compact` runs also received the handoff. The pre-registered rule needs 2 repos, so it gives no verdict (**inconclusive**). [Details](docs/research/compact-vs-handoff.md#correction-2026-11-25) |
| `/compact` vs a handoff, the next day, on a different task | Correct: `/compact` **5 of 6**, handoff **4 of 6**. Cost: against compacting the next morning, **no difference detected** (the handoff cost **0.86×** as much, median; the pre-registered rule needs a 15% gap); against compacting at the end of the day, `/compact` was cheaper (the handoff cost **1.32×**) | Round 3, 2026-11-25: the same scripted long sessions (about 220–240K tokens), 2 repos, 3 runs per arm. The handoff's cost counts the prompt cache as warm when it was written at the boundary; the next day starts with it expired. In one repo a run with neither also passed (once on its own, once after reading the old conversation's saved log), so that repo's correctness doesn't separate the two. Both handoff misses had the rule in the handoff but followed the prompt's instruction instead. [Details](docs/research/compact-vs-handoff-r3.md#results-2026-11-25) |
| Writing one handoff, 1.0.3 vs 1.0.1 | Calls **5 → 3** and **6 → 4**. Median cost **$0.670 → $0.625** and **$0.570 → $0.541**, **5–7% lower**, short of the pre-registered 10%, so **not claimed as cheaper**. Re-reading cost less; output (probably hidden thinking; not measured) cost more | Scripted 220–245K-token sessions, 2 repos × 5 writes, 2026-11-26, prompt cache counted as warm. Facts kept in 9 of 10 handoffs, as with 1.0.1 |
| Unrelated task, handoff loaded | about **11% more** input tokens | Snapshot runs, 1 repo, 5 runs. This is why the handoff goes in only when you ask |
| Tokens in real use | **not lower yet**. First-call context rose from 61–71K to 77–87K (weekly medians) | The fixed context of other plugins grew in the same period. The usage log (2026-10-04 to 11-19) showed the same handoff injected again and again; the once-per-session fix isn't measured yet |

**Not shown yet.** That the age line keeps an agent from trusting a stale handoff (in one test case, agents checked git on their own in 9 of 9 sessions). That the concept map pays for its upkeep (a deficit on a 4-week average even with an upper-bound estimate of the gain; verdict on hold). That starting fresh saves money in real use. And from outside: an ETH Zurich study found that repository context files such as `AGENTS.md` did not generally improve success rates while raising inference cost by over 20% on average ([arXiv 2602.11988](https://arxiv.org/abs/2602.11988)). That is one more reason to keep a handoff short and load it only when asked.

All our numbers come from the author's own repositories. Sources and commands: [docs/research/LOOP_PLAN.md](docs/research/LOOP_PLAN.md) and [docs/research/round2-E-ab.md](docs/research/round2-E-ab.md).

## Your data stays on your machine

- **Your handoff is a file in your repo.** `HANDOFF.md` and `CONCEPTS.md` are plain files you commit, read, and edit.
- **The hooks are local scripts.** They are Python, shell and TypeScript scripts on your machine, and a search of the scripts found no network calls (not a runtime trace).
- **The log holds no prompts.** They keep a small log under `~/.cache/baton` that never stores prompt text.
- **Secrets are checked on save.** `lib/handoff_check.py` runs when the handoff is saved and catches secrets, home-folder paths, and the private words you pick.

| What never leaves | Where it stays |
|---|---|
| `HANDOFF.md`, `CONCEPTS.md` | In your repo, as files you commit |
| Hooks and their log | On your machine, under `~/.cache/baton`; the log has no prompt text |
| Secrets and home paths | Caught by `lib/handoff_check.py` before the handoff is saved |

The [relay engine](#relay-engine-one-conversation-across-fresh-sessions) is the exception: it runs `claude` and `codex`, which call their models, and it keeps your requests and each call's output under `<repo>/.baton/` and Codex's session logs under `~/.cache/baton/relay/codex-home/`.

## Why baton?

- **A one-page handoff, written when a piece of work ends.** Once 3 or more files were edited in a session since the last handoff, baton asks the agent to update `HANDOFF.md` before it answers your next prompt, and to tell you in one line at the end of that answer (Claude Code, once per session). You can still say "write a handoff" at any time. It is a plain file you can read and edit.
  - That update is a draft: saved, not committed. Edit or delete lines in `HANDOFF.md`, then say "confirm the handoff" and the agent commits it as it is, without rewriting your edits (`BATON_HANDOFF_DRAFT=off` drops this note).
- **Checked when saved.** A hook checks length, required sections, secrets, home-folder paths, and the private words you pick, and hands any problem back to the agent (Claude Code; on Codex the skill runs the checker). It also warns when lines from the last committed version are gone, such as a failed approach or a decision.
- **Loaded once, with its age.** Ask "where were we?" in the next session. The handoff goes in once per session (only the changed lines if the file changed since, and the whole handoff again if the conversation was compacted), and the whole handoff comes with a line saying how old it is and how many commits came after it. Up to 3 entries you marked "(must read)" come next, in one line of their own.
- **A handoff before the context balloons.** When the context of a model call passes 250K tokens, and again at 450K (defaults), the agent saves a handoff before it answers the next prompt, after a turn that did work since the last one (edits, file-writing commands, or edits made by a delegated agent), and tells you (Claude Code only). At 250K it adds that, by a recount of the author's sessions, from this size on a new conversation is usually cheaper. At 450K it makes no cost claim: the recount compared moving on only with continuing uncut, not with automatic summarizing. The thresholds come from a recount of 50 of the author's sessions that includes the cost of writing the handoff, so they are an estimate from one person's sessions. Those sessions had a 1M-token context window. On a 200K window the conversation is compacted before 250K, so the rule doesn't fire. With Claude Code's default settings (2.1.334 on), a 1M-window model is auto-compacted at about 367K, so only the 250K notice fires and it says the summary is coming; 450K fires only if you set the auto-compact window back to 1M. You can lower `BATON_SPLIT_TOKENS`, but whether starting fresh is cheaper at that size wasn't measured (in the 1M-window sessions, 150K was usually a loss).
- **One choice to continue in a new conversation.** When the context has grown, baton asks once whether to move on. Say yes and it saves the handoff, clears the conversation and picks the work up in a new one. If you don't choose it, nothing is cleared (Claude Code in a terminal only). [Guide](docs/GUIDE.md#continue-in-a-new-conversation-with-one-choice)
- **Long tasks as a relay.** Say "run this as a relay" and the conversation only plans and checks: each chunk of the task goes to a fresh subagent that reads `HANDOFF.md`, does that chunk, proves it with a check command and updates the handoff. The conversation runs each check again before it believes a "done", and stops on a blocked worker, the same failure twice, or 8 legs. How much it saves hasn't been measured. [Guide](docs/GUIDE.md#long-tasks-a-relay-of-fresh-subagents)
- **A concept map that knows what changed.** `CONCEPTS.md` ties each concept to its decision, code, and docs. `/drift` shows which concepts need a re-check: files changed since the last check, or no check recorded.

## Why it matters

In a long piece of work with an AI agent you end up picking one of three. Keep going, and the same work uses more of your limit. Open a new conversation, and you explain where you stopped all over again. Wait for the automatic summary, and it shortens the conversation without asking what to keep. baton leaves one page before you move on, a page you can read and edit.

- **Context keeps growing inside a session.** In 60 of the author's sessions (20+ model calls, main thread only, 2026-08-31 to 09-30), the median context per model call went from about **67K tokens** at the 1st call to **192K** at the 50th and **289K** at the 100th. About half of that growth followed Bash commands (growth attributed to the tool call just before).
- **Most of the cost comes late.** In the same sessions, **most of the cost** (weighted by API prices) came from calls made after the context had passed 2× its size at the first call.
- **Longer input, worse answers.** In Chroma's test on long chat histories, models from the Claude, GPT, Gemini and Qwen families all showed "significantly higher performance on focused prompts compared to full prompts": about 300 tokens of relevant history versus the full ~113K ([Context Rot, 2025](https://www.trychroma.com/research/context-rot)).
- **Anthropic's own guidance points to fresh starts.** Claude Code's guide suggests `/clear` between unrelated tasks, because every request sends the whole conversation ([Best practices](https://code.claude.com/docs/en/best-practices)). Anthropic's long-running harness for Sonnet 4.5 cleared the context and started a fresh agent with a structured handoff, since compaction "doesn't give the agent a clean slate". With Opus 4.5 it dropped those resets ([Harness design, 2026](https://www.anthropic.com/research/harness-design-long-running-apps)).

## Install in detail

<details>
<summary><strong>Alternative:</strong> paste this prompt to your agent after installing</summary>

```md
baton is installed in this repo. Build a concept map for this repo with the driftmap skill (CONCEPTS.md).
When we finish today's work, write a handoff (HANDOFF.md) so the next session can pick up from it.
```

</details>

<details>
<summary><strong>Codex</strong> (0.155+)</summary>

```bash
codex plugin marketplace add sulabo/baton
codex plugin add baton@baton
```

Codex runs plugin hooks only after you mark them as trusted. It has no slash commands, so ask for the skills instead (`/baton-doctor` isn't available there). The context-growth notice, the handoff auto-write and nudge, and the save-time check don't run on Codex.

</details>

Messages are in Korean when your system locale is Korean, and in English otherwise. Set `BATON_LANG` to `en` or `ko` to choose ([Language](docs/GUIDE.md#language)).

## Relay engine: one conversation across fresh sessions

New in 1.1.0. `relay/baton` is a chat you run in a repo instead of `claude`. When the context gets heavy, it has Claude write the handoff and opens a fresh session that starts from it. When Claude hits a usage limit, it hands the same handoff to Codex and later goes back to a fresh Claude session. You keep typing into the same chat.

You need `git`, `python3` 3.9 or later, and the `claude` CLI. Codex is optional (log in with `codex login` first). Without it, the relay runs on Claude alone.

```bash
git clone https://github.com/sulabo/baton ~/baton-relay
cd path/to/your-repo
~/baton-relay/relay/baton          # Claude only even with Codex installed: add --solo
```

One-screen walk-through, including a hand-over you can trigger without a real limit: [relay quick start](relay/README.md).

- **Your branch stays as it is.** Commits go to a new work branch `baton/<time>`. Merge it yourself when you are happy with it.
- **It asks before anything leaves your machine or is hard to undo:** push, network, deploys, writes outside the repo, edits to the repo's Claude settings. Clean-up inside the repo, such as `rm -r`, is handed back to the agent with a note to do the work another way, without asking you (the third time for the same command, it asks).
- **It stops at a budget.** `--budget` defaults to $10 of Claude cost, as the Claude CLI reports it. `/status` shows what it spent. `/exit` writes a last handoff before it ends.
- **What it keeps:** your requests word for word and each call's raw output under `<repo>/.baton/` (kept out of git), and Codex's settings and session logs under `~/.cache/baton/relay/codex-home/`.

Limits: the approval check reads command words only, so a script that reaches the network gets through. The Codex sessions it opens run without hooks, so Codex's sandbox (no network) is the only boundary there. The handoff can be committed both by the baton skill inside the session and by the runner. Its messages and the lines it sends to the model follow the same language setting as the rest of baton (`BATON_LANG` or your locale). How much it saves in real use has not been measured yet. Details: [guide](docs/GUIDE.md#relay-engine).

## Cost check: what your last 30 days would have cost

New in 1.1.1. `/cost-check` reads your Claude Code session logs from the last 30 days and works out what they cost at API prices, and how much less (or more) on paper had each session moved to a fresh one past 250K tokens of context. It prints its assumptions with the result, and your records never leave your computer. On the author's last 30 days: 50 sessions, $459 at API prices; recalculated on 2026-11-30, about 15% less on paper at the prices Claude Code is billed with output counted, up to about 25% in theory (every cache write billed at the 5-minute price, output left out). These sessions are from before Claude Code 2.1.334, when 1M-token conversations auto-compacted near 970K. With the 2.1.334 default (auto-compact at about 367K), the same calculation comes out much smaller. `/cost-check --where` shows where your limit goes instead of the cost: the three things that filled the context most, what subagents used on top, and how often a file was read again. It is an estimate from your own records. Without the plugin: clone this repo and run `python3 lib/cost_check.py`. Details: [guide](docs/GUIDE.md#cost-check-your-last-30-days-with-the-rule-applied).

## Context gauge: how full this conversation is

`/baton-gauge` adds one line to Claude Code's status line. It shows the setting first and writes `~/.claude/settings.json` (or `settings.json` in `CLAUDE_CONFIG_DIR`, if you set it) only after you say yes. A status line you already have stays, with the gauge on the next line.

| It shows | Example | How |
|---|---|---|
| Context, and the room left before auto-compact | `context 310K tokens · ~57K until auto-compact` | Since Claude Code 2.1.334, 1M-window models compact at about 367K tokens by default, so the gauge shows tokens and the room left (estimated as the compact window − 33K) instead of a % of 1M. It reads `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, then `autoCompactWindow` in your settings, not `/autocompact` |
| Context, as a share of this session's window | `context 31% (310K/1M tokens)` | When the compact window is the model's own (200K windows, or 1M set back to 1M). On a 200K window the 250K notice never fires (the conversation is compacted first), so this is the signal there |
| Tokens each call would read less after a handoff now | `~236K fewer tokens per call (est.)` | Context now minus (the first call's context + 4K for the handoff). Until the context is 24K past the first call, it says there is nothing to gain yet |
| The cost line | `a new conversation is usually cheaper from this size` | Only from 250K up to about 367K (where default settings would summarize) and only with a 1M compact window, by the same recount of the author's sessions as the notice (those sessions ran close to 970K, not compacting at 367K) |

It is an estimate of tokens re-read per call, not money saved: writing the handoff and the new session's first calls are not subtracted. Turn it off with `BATON_GAUGE=off`. Details: [guide](docs/GUIDE.md#context-gauge-how-full-this-conversation-is).

## When not to use it

- **You keep one long conversation going.** `/compact` and `/resume` are built for that; baton is for starting a new session.
- **You want recall without writing anything.** Try [claude-mem](https://github.com/thedotmack/claude-mem), which records sessions automatically.
- **You rarely commit.** The handoff still loads, but its age line and `/drift` count committed history only.

## Documentation

How the handoff and the concept map work, every command, tuning to your own history, a comparison with other tools, privacy, limitations, and the FAQ: [docs/GUIDE.md](docs/GUIDE.md).

## Contributing

Bug reports and pull requests are welcome. Open an [issue](https://github.com/sulabo/baton/issues) first for anything large, and please don't post secrets or security problems in a public issue.

## Contact

Would you use a team version? Give [issue #52](https://github.com/sulabo/baton/issues/52) a 👍 or say what you'd need there. Questions, feedback, or want to try `/cost-check` with your team? Email [msw0922@gmail.com](mailto:msw0922@gmail.com) or open an [issue](https://github.com/sulabo/baton/issues).

## Which agent do you use baton with?

If you use baton, one line is enough: Claude Code, Codex, or both? Answer on [issue #52](https://github.com/sulabo/baton/issues/52) or open a [new issue](https://github.com/sulabo/baton/issues/new). It is the best signal for where the next version should go.

## License

[MIT](LICENSE)
