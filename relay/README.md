# Relay engine: quick start

[한국어](README.ko.md) · Full guide: [docs/GUIDE.md](../docs/GUIDE.md#relay-engine)

`relay/baton` is a chat you run in a repo instead of `claude`. When the context gets heavy it has Claude write the handoff and opens a fresh session from it. When Claude hits a usage limit it hands the same handoff to Codex, and later goes back to a fresh Claude session. You keep typing into one chat.

## 1. What you need

- `git`, `python3` 3.9 or later, and the `claude` CLI, logged in.
- Codex is optional (`codex login` first). Without it, the relay runs on Claude only (the same as `--solo`) and waits for the usage window instead.
- A git repo. Your branch is left alone: commits go to a new branch `baton/<time>`.

## 2. Start

```bash
git clone https://github.com/sulabo/baton ~/baton-relay
cd path/to/your-repo
~/baton-relay/relay/baton
```

Type as you would in `claude`. `/status` shows the state and the spend, `/exit` writes a last handoff and ends, Ctrl-C ends without one.

## 3. See a hand-over without waiting for a real limit

```bash
~/baton-relay/relay/baton --simulate-limit-after 2 --budget 2
```

After your second request the chat acts as if Claude had hit its usage limit. Claude writes `HANDOFF.md`, the runner checks and commits it, and a line starting with `↻` says it moved to Codex. Your next request goes to Codex, which starts from the same `HANDOFF.md`; the one after that goes back to a fresh Claude session. You don't need to be near a real limit. This needs Codex logged in, and the Claude calls are real: `--budget` caps what they cost.

## 4. What it asks you first

Anything that leaves your machine or is hard to undo (push, network, deploys, writes outside the repo or to its Claude settings) stops the turn and asks: `y` this once, `a` for the rest of the run, `n` no.

## 5. When you are done

The last line prints the work branch and, when you started on a branch, the `git merge` line to take it. `python3 ~/baton-relay/relay/baton_run.py status --repo .` shows what the last run did. All options: `~/baton-relay/relay/baton -h`.

The chat speaks English when baton's language is English (`BATON_LANG`, the settings file, or your locale); set `BATON_LANG=ko` for Korean.
