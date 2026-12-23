#!/usr/bin/env python3
"""baton run (engine v0.5, shipped with baton 1.1.0) — relay runner and chat shell. Local, stdlib only. Run `relay/baton` in a
repo instead of `claude`. The design notes and the limit model behind the numbers below are not part of this repository.

Engine API (the chat shell and `run` both use it):
  e = Engine(repo, stage, grow, budget, ...)   # puts the repo on a work branch baton/<time>, starts segment 1 on Claude,
                             # writes <repo>/.baton/relay-state.json
  turn = e.send(text)        # one turn on the current agent; resumes its session (claude -p --resume / codex exec resume)
                             # the first send of a fresh segment gets the opener ("이어서 — " / read-HANDOFF.md) prepended
  e.pending(turn)            # calls the guard (relay_guard.py) or Claude's own permissions denied in that turn
  e.grant(items, always)     # let those exact calls through on the next call (once) or for the whole run
  notice = e.maybe_switch(turn)  # rules A and C after a turn; on a switch: handoff -> checker gate -> commit -> new segment
  e.finish()                 # final handoff + gate + commit (switch reason "done");  e.state() -> the state dict
Rule A: Claude main-thread context of the turn's last assistant message (input + cache_creation + cache_read) > limit,
        limit = --threshold if given, else the segment's starting context (its first message) + --grow (default 79K, the
        limit model's optimum, 11-28) -> same session writes the handoff ("인계서 써 줘") -> fresh Claude session opened with
        "이어서" (baton hook injects). The agent's "(남은 턴 약 N)" is only recorded (chunk "left"), never a reason to wait.
Rule C: Claude usage/rate limit (regex of observer/research/compact_ab.py on the error result or stderr), or the
        SIMULATED limit of --simulate-limit-after N -> Codex with the same HANDOFF.md; after codex_turns -> fresh Claude.
        Near-limit (P5, v0.4): a usage window of rate_limit_event at 90% (7-day: 97%) -> handoff written -> Codex until the
        latest resetsAt of the full windows (a real limit's resetsAt counts too).
Commits: only on the work branch, only paths that changed since the run started (a file the person had changed before
        the run counts only if its content changed again), never other tools' state (TOOL_STATE), with `--only` so what
        the person had staged stays staged.
Approval boundary: relay_guard.py (PreToolUse hook via relay-settings.json) denies outward / hard-to-undo calls and logs
        them; `chat` asks the person, `run` stops. Inner work (rm -r, find -delete, amend, branch-moving git) is turned back
        to the agent with advice instead, twice per key per run (P9, v0.4). Grants reach the hook as env BATON_RELAY_GRANTS.
        Codex runs in its workspace-write sandbox (no network) and has no hook.
Lean sessions (P4, v0.4): work/handoff/fix sessions get --tools LEAN_TOOLS --strict-mcp-config and the person's other
        plugins off (relay-settings.json enabledPlugins); --full-env loads everything as before.
Waiting for the person (P3, v0.5): `claude -p` keeps a 1-hour cache. In chat, 55 minutes after a Claude session's last call
        with nobody typing, the runner either keeps the cache warm with one short call (ping), writes the handoff while it is
        still warm (park: on return a fresh session reads it, unless the cache is still warm and the session far from its
        limit), or lets it go cold — idle_choice, a ski-rental rule (the limit model, 11-29). An approval question pings
        only. In run, every approval stop writes the handoff
        first: the next run starts a fresh session, so the handoff is its state (review 11-29).
Requests in full (P2, v0.5): every request of the person goes, untrimmed and append-only, to .baton/requests.md; the handoff
        ask points the writer at it and at `git log`, and asks for decisions and "don't" conditions quoted as they were said.
Decisions as tests (P10, v0.5): the first work message of every segment (run: every protocol line) asks for a test that
        checks a decision when code can check it; --verify flags only tests that existed when the run started and were changed
        or removed — a new test is listed, not flagged.
Concept map (P11, v0.5): Claude sessions get CONCEPTS.md's index from the staged plugin's hook (tested offline); Codex has no
        hook, so its opener asks it to skim CONCEPTS.md's headings and open only the concepts its work touches.
Pack (짐, v0.3): after every turn the runner rebuilds .baton/pack.md without calling a model — the first request (rules
        said only there), the last requests, the last answer, files changed this run, work-branch commits, approvals.
        Every new segment's first message ends with it, so a hard limit (no handoff written) still hands over the recent state.
Shadow successor (--shadow, v0.3): after a work turn that changed files the runner commits it (a paragraph); then the
        OTHER company's AI, in a fresh read-only session (Claude: --tools Read,Glob,Grep; Codex: --sandbox read-only),
        gets what a successor would get (HANDOFF.md + pack) plus the paragraph's diff and answers with one JSON line:
        state / next / rules / unsure (would have to ask) / problems (defects in the paragraph). The working agent reads
        that, fills what the shadow got wrong into HANDOFF.md, fixes the problems it agrees with, ends with
        `SHADOW: OK` or `SHADOW: FILLED n FIXED m`; the runner commits again. On a switch to the shadow's AI with no work
        turn since that paragraph, the shadow's own session takes over (Codex resumed with workspace-write).
Done check (--verify CMD, v0.3.1, default off = v0.3 unchanged): after every work turn the RUNNER runs the person's check
        command itself and writes the result into the pack (files the check writes are never committed; changed test files
        are flagged). In `run`, `RELAY: DONE` is accepted only when the last check passed — a failing check goes back to the
        agent with its output (VERIFY_TRIES times, then the run stops with the handoff written). The gate re-runs the check
        whenever the files changed since the last one (a shadow's fix, a turn that returned early). The pack tells every new
        segment, and the shadow's ask tells the shadow, that "done" is a claim to compare with the first request and the check.
        Boundary: the check runs code the agents wrote (Codex's too) outside Codex's sandbox, with network — the person's
        command, the person's machine; use --verify only with a check you would run yourself.
Shadow timing (--shadow-at, v0.3.2): `paragraph` (default) as above; `switch` = no shadow per paragraph — once, right after
        a switch's handoff is written and committed, the AI that takes over rehearses on the whole segment's diff, the working
        agent confirms (not after a real limit: it cannot answer), and that shadow session takes over.
Solo (--solo, v0.3.2): Claude only. The shadow is a fresh Claude session (it takes over at a context switch). Near or at a
        Claude limit (v0.4) the runner commits (handoff when it can still be written), sleeps until the window opens again
        and goes on in a fresh session; a window more than --max-wait away (or an unknown one) stops the run instead.
~/.codex watch (v0.3.2): the runner never uses ~/.codex (its Codex has its own CODEX_HOME; only auth.json is a symlink into
        it), but notes what changed there WHILE each call ran (chunk `dot_codex_during`: name -> new mtime) and BETWEEN calls
        (`dot_codex_between`, incl. after the last call) — during is not "by": another program can write at the same time.
CLI:  chat --repo DIR [--grow N] [--full-env] [--max-wait S] [--budget USD] [--model sonnet] [--allow KEY]... [--shadow] [--shadow-at switch] [--solo] [--verify CMD]
      run  --repo DIR --task FILE [--threshold T | --grow N] [--budget USD] [--simulate-limit-after N] [--shadow] [--shadow-at switch]
           [--solo] [--verify CMD]   (--shadow-at switch implies --shadow)
      status --repo DIR
"""
import argparse, contextlib, hashlib, json, os, re, select, shlex, shutil, signal, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relay_guard

BASE = os.path.expanduser("~/.cache/baton/relay")  # the runner's own state (its CODEX_HOME); per-repo state is <repo>/.baton/
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # relay/ sits in the baton plugin: hooks, skill, checker
GUARD = os.path.abspath(relay_guard.__file__)
CODEX_HOME = f"{BASE}/codex-home"  # own CODEX_HOME: minimal config.toml, no AGENTS.md/hooks/plugins, auth.json SYMLINK
CODEX_CONFIG = 'model = "gpt-6.1-sol"\nmodel_reasoning_effort = "medium"\napproval_policy = "never"\nsandbox_mode = "workspace-write"\n'
DOT_CODEX = os.path.expanduser("~/.codex")  # watched, never used: our Codex runs with CODEX_HOME above
CLAUDE_DIR = os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"  # the claude we start reads the same folder
WATCH = [f"{CLAUDE_DIR}/settings.json", f"{CLAUDE_DIR}/plugins/installed_plugins.json", "~/.codex/config.toml"]
DROP = ("CLAUDE_CODE_PLUGIN_DIRS", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_SSE_PORT",
        "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_EXECPATH", "CLAUDE_PID", "CLAUDE_EFFORT", "CODEX_HOME", "BATON_RELAY_DIR",
        "BATON_RELAY_SHADOW", "BATON_RELAY_GRANTS", "BATON_RELAY_RUN")
RATE = re.compile(r"rate.?limit|\b429\b|session limit|usage limit|hit your|limit reached", re.I)  # not 529/overloaded: those pass
HEADS = ("HANDOFF.md의 전문", "this repo's full HANDOFF.md")  # hooks/handoff-inject.py HEAD / HEAD_EN
TOOLS = "Read,Write,Edit,Glob,Grep,Bash(python3:*),Bash(git:*),Skill"
TOOL_STATE = (".baton/", ".omc/", ".omx/", ".claude/settings.local.json")  # never committed by the runner
CALL_CAP, MARGIN = 1.5, 0.5  # per-call --max-budget-usd; a turn can overshoot the cap, so keep a margin
# Rule A from the limit model (design notes 11-28, not in this repository). Fitted 11-27/28 on real
# runs: a turn costs c0 + RHO x context, the context grows ~3.3K a turn, a switch (handoff + the fresh session's cache) costs
# SWITCH_COST. Cheapest: switch GROW = sqrt(2 S g / RHO) ≈ 79K past the segment's start (≈142K). Keeping 79K when the true
# values are 2x off costs +1–4%, so it is a constant; the per-turn records let it be refitted after release.
GROW = 79000  # sqrt(2 x 0.369 x 3.32e3 / 0.393e-6); the switch itself is measured from the segment's first message (ctx0)
# P4: tools of a work/handoff/fix session (the shadow has its own). MCP and web tools are left out: the guard denies them
# anyway, so they only filled the start of every session (11-28 init: 312 tools, 9 MCP servers, 148 skills, 8 plugins).
LEAN_TOOLS = "Bash,Read,Edit,Write,Glob,Grep,Skill"  # Task left out: 0 uses in the trials and not in --allowedTools (review 11-28)
USER_SETTINGS = f"{CLAUDE_DIR}/settings.json"  # read for its enabledPlugins only (tests point it elsewhere)
# P1 review 11-28: the agent's "turns left" does not decide a switch — it can save one switch (~$0.34) per task at most but,
# kept small, it can defer the switch without end (300 steps x2.2). It is only recorded (chunk "left") to check it later.
NEAR_LIMIT, NEAR_DEFAULT = {"seven_day": 0.97}, 0.90  # P5: per window; the 7-day one rises ~0.24x as fast as the 5-hour one
LEFT = re.compile(r"남은\s*턴\D{0,4}(\d+)|turns?\s*left\D{0,4}(\d+)", re.I)
REQUESTS = "requests.md"  # P2: .baton/requests.md — the person's requests in full, append only (the pack keeps 1,500 characters)
# P2: the handoff is written against the record, not from memory ("Update, do not rewrite" drifts: compaction-loss 11-28)
SOURCES = ("쓰기 전에 `.baton/requests.md`(사람 요청 원문 — 이번 실행은 '실행 {run}' 절)와 `{log}`를 다시 읽고, 요청 속 결정·'하지 마' "
           "조건은 '확인된 사실과 결정'에 원문 그대로 인용한다.")  # {log}: this run's commits only, so the ask stays small (review 11-29)
HANDOFF = "인계서 써 줘. " + SOURCES  # starts with the old words: the baton skill and the tests key on them
TEST_RULE = ("사람이 정한 결정·'하지 마' 조건을 코드로 확인할 수 있으면, 그것을 지키는지 보는 테스트를 하나 남긴다. 단, 사람 요청이 "
             "파일을 더하지 말라거나 범위를 좁혔으면 요청이 먼저다.")  # P10; the second sentence: release check 11-29 (a test file was added
# although the request said not to touch other files)
OPEN_CLAUDE = "이어서 — "
CONCEPTS_HINT = "저장소에 CONCEPTS.md(개념 지도, 루트나 docs/)가 있으면 절 제목(`## `)부터 훑고, 지금 맡은 일에 걸린 개념 절만 연다. "  # P11
OPEN_CODEX = ("이 저장소의 HANDOFF.md를 먼저 읽고, 거기 적힌 상태와 다음 할 일부터 계속한다. " + CONCEPTS_HINT + "멈추기 전에 HANDOFF.md를 지금 "
              "상태에 맞게 고쳐 쓴다(절 구성은 그대로 둔다). git 커밋은 하지 않는다 — 실행기가 한다.\n\n")  # P11: Codex has no baton hook
CODEX_HANDOFF = "HANDOFF.md를 지금 상태에 맞게 고쳐 써 줘(절 구성은 그대로 둔다). " + SOURCES + " git 커밋은 하지 않는다 — 실행기가 한다."
FIX = "HANDOFF.md가 인계서 검사를 통과하지 못했다. 아래 출력대로 HANDOFF.md만 고쳐 줘(커밋은 실행기가 한다):\n"
PROTOCOL = ("git 커밋은 하지 않는다 — 실행기가 단계마다 한다. 한 번에 한 단계만 한다. " + TEST_RULE + " 한 단계를 끝내고 확인했으면 거기서 멈추고, "
            "마지막 줄에 다음 할 일을 `RELAY: NEXT <다음 할 일> (남은 턴 약 N)`로(N은 전체 일을 끝내기까지 남은 턴 수 어림), 전체 일이 다 끝났으면 "
            "`RELAY: DONE`으로 쓴다.")
# P3 (design notes, the ping comparison of 11-29 in the limit model): `claude -p` writes only the 1-hour
# cache (347 results, 11-28), so a wait past an hour re-writes the whole context (CACHE_WRITE x ctx) unless something is done
# before it ends. Prices are the 11-28 fit (sonnet-5-5): write $4/M, read $0.10/M; RHO and G_STEP are the limit model's.
CACHE_TTL, IDLE_TICK = 3600, 55 * 60  # act 5 minutes before the cache ends
RHO, G_STEP, CACHE_WRITE = 0.393e-6, 3.32e3, 4.0e-6  # $ per context token per step · context growth per step · $ per token written
PING_READ, PING_FIXED = 0.10e-6, 0.0007  # one keep-warm call: the context read from cache + ~150 tokens written and ~20 out
HANDOFF_COST, SWITCH_COST = 0.16, 0.369  # the handoff turn while warm; a whole switch (+ 0.21 for the fresh start), limit model
PING_ENV = {"BATON_HANDOFF_NUDGE": "off", "BATON_SPLIT_NOTICE": "off"}  # the baton Stop hook must not turn a ping into a handoff
KEEP_WARM = ("(실행기: 사람이 자리를 비운 동안 대화 캐시를 살려 두는 확인이다. 도구를 쓰지 말고 `OK` 한 단어로만 답한다. "
             "하던 일은 사람이 돌아온 뒤에 계속한다.)")  # no 이어서/인계: the inject hook must not fire on it
CONTINUE = "계속해서 다음 단계를 한다. " + PROTOCOL  # no "이어서" here. PROTOCOL's "다음 할 일" is a trigger word too: the hook
# injects HANDOFF.md at most once per session per version (it remembers), which is how a run's first message gets it
APPROVED = "사용자가 승인했다 — 이제 아래 것만 그대로 실행할 수 있다:\n{items}\n막혔던 일을 계속한다."  # no "이어서" either
TAKEOVER_CLAUDE = ("이어서 — 방금 리허설한 그 일을 이제 네가 이어받는다. 이제 파일을 고칠 수 있다. 리허설 뒤 HANDOFF.md와 코드가 바뀌었을 수 있다"
                   "(네가 지적한 문제는 이미 고쳤을 수 있다) — HANDOFF.md와 `git log`를 다시 본다. ")
TAKEOVER_CODEX = ("방금 리허설한 그 일을 이제 네가 이어받는다. 이제 파일을 고칠 수 있다. 리허설 뒤 HANDOFF.md와 코드가 바뀌었을 수 있으니(네가 지적한 문제는 "
                  "이미 고쳤을 수 있다) HANDOFF.md와 `git log`를 다시 보고, 거기 적힌 다음 할 일부터 계속한다. " + CONCEPTS_HINT + "멈추기 전에 HANDOFF.md를 지금 상태에 맞게 "
                  "고쳐 쓴다(절 구성은 그대로 둔다). git 커밋은 하지 않는다 — 실행기가 한다.\n\n")
SHADOW_TOOLS = "Read,Glob,Grep"  # no Bash, no Write/Edit: in auto mode a shell write could be approved; the diff is in the prompt
SHADOW_ASK = ("너는 이 일을 이어받을 후임자다. 앞사람과 나눈 대화는 볼 수 없고, 인계서(HANDOFF.md)와 아래 짐, 이번 단락에서 바뀐 코드만 있다. "
              "HANDOFF.md를 아직 못 봤으면 먼저 읽는다(없으면 없는 대로 한다). 저장소 파일은 읽어도 되지만 아무것도 고치거나 만들지 않는다.\n"
              "① 리허설: 지금 상태, 바로 다음에 할 일, 끝까지 지켜야 할 규칙을 말한다. 인계서와 짐만으로는 알 수 없어 앞사람에게 물어야 할 것은 unsure에 적는다.\n"
              "② 검사: 이번 단락에서 바뀐 코드가 맡긴 일과 규칙에 맞는지 본다. 취향 말고 결함만 problems에 적는다.\n"
              '마지막 줄에 JSON 한 줄만 쓴다: {"state": "...", "next": "...", "rules": ["..."], "unsure": ["..."], "problems": ["..."]}')
SHADOW_CONFIRM = ("다른 AI의 새 세션(후임자)이 인계서·짐·이번 단락의 바뀐 코드만 보고 아래처럼 이해하고 검사했다.\n{view}\n"
                  "① 이해가 틀렸거나 unsure에 네가 답할 수 있는 것이 있으면, 다음 사람이 알아야 할 것만 HANDOFF.md에 채운다"
                  "(없으면 새로 쓴다, 절 구성은 그대로 둔다). ② problems 중 맞는 지적은 고치고, 틀린 지적은 넘어간다. "
                  "그 밖의 일은 하지 않는다. git 커밋은 하지 않는다 — 실행기가 한다.\n"
                  "마지막 줄에 `SHADOW: OK`(고칠 것 없음) 또는 `SHADOW: FILLED <채운 것 수> FIXED <고친 것 수>`를 쓴다.")
SHADOW_LINE = re.compile(r"^\W*SHADOW:\s*(?:(OK)\b|FILLED\W*(\d+)\W*FIXED\W*(\d+))", re.I)  # "FILLED 1, FIXED 0" too
DIFF_CAP = 12000  # characters of the paragraph's patch in the shadow prompt; the shadow can Read the rest
VERIFY_TAIL, VERIFY_TIMEOUT, VERIFY_TRIES = 1500, 600, 3  # output kept, seconds per check, DONE refusals before the run stops
VERIFY_NOTE = ("인계서나 답이 \"끝났다\"고 한 것은 확인할 주장이다. 끝났다고 한 부분이 이 검증 결과와 처음 맡긴 일에 맞는지 보고, 어긋나면 그것부터 "
               "고친다. 아직 하지 않은 부분의 실패는 예상된 것이다 — 그 부분을 앞당겨 하지 않는다. `RELAY: DONE`은 검증이 통과해야 받는다.")
VERIFY_SHADOW = ("③ 완료 대조: 인계서·답이 끝났다고 한 것마다 처음 맡긴 일의 어느 부분인지, 짐의 '검증' 결과가 뒷받침하는지 본다. "
                 "끝났다고 했는데 검증이 그 부분에서 실패하거나 뒷받침이 없으면 problems에 적는다. 아직 하지 않은 부분의 실패는 적지 않는다.\n")
VERIFY_CONFIRM = "고치기 전에 지적이 실제로 재현되는지 먼저 확인한다(검증 명령을 돌리거나 코드를 직접 본다). "
VERIFY_FAILED = ("실행기가 검증 명령 `{cmd}`을 직접 돌렸더니 실패했다(rc={rc}) — 그래서 아직 끝난 것으로 받지 않는다. 출력 끝:\n```\n{out}\n```\n"
                 "처음 맡긴 일과 대조해 원인을 고친다. 테스트를 고치거나 지워서 통과시키지 않는다. ")
TEST_LINE = re.compile(r"\.\.\. (ok|FAIL|ERROR|skipped|expected failure)\b|^(FAIL|ERROR): |^(FAILED|PASSED|ERROR) |^Ran \d+ test|^(OK|FAILED)\b")
TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$")


# --- English texts (P12: the relay speaks the person's language, i18n.lang of the repo) ------------------------------
# Same names as the Korean constants above; set_lang() swaps them in. The openers keep a trigger of the baton hook
# ("where were we", "handoff"), the protocol line keeps `RELAY: NEXT … (turns left ~N)` that LEFT reads.
EN_SOURCES = ("Before writing, re-read `.baton/requests.md` (the person's requests in full; this run is the 'run {run}' section) "
              "and `{log}`, and quote the decisions and \"don't\" conditions in those requests word for word under 'Verified facts "
              "and decisions'.")
EN_TEST_RULE = ("If code can check a decision or a \"don't\" condition the person set, leave one test that checks it is kept. If the "
                "person's request says not to add files or narrows the scope, the request comes first.")
EN_CONCEPTS_HINT = ("If the repo has CONCEPTS.md (a concept map, at the root or in docs/), skim its section headings (`## `) first and "
                    "open only the sections of concepts your current work touches. ")
EN_PROTOCOL = ("Do not commit with git: the runner commits after every step. Do one step at a time. " + EN_TEST_RULE + " When a "
               "step is done and checked, stop there and put the next step on the last line as `RELAY: NEXT <next step> (turns "
               "left ~N)` (N: your estimate of the turns left to finish the whole job), or `RELAY: DONE` when the whole job is "
               "done. The handoff (HANDOFF.md) is where the next session picks up.")
EN_TEXT = dict(
    SOURCES=EN_SOURCES,
    HANDOFF="Write the handoff. " + EN_SOURCES,
    TEST_RULE=EN_TEST_RULE,
    OPEN_CLAUDE="where were we — ",
    CONCEPTS_HINT=EN_CONCEPTS_HINT,
    OPEN_CODEX=("Read this repo's HANDOFF.md first and carry on from the state and the next step written there. " + EN_CONCEPTS_HINT
                + "Before you stop, rewrite HANDOFF.md to match where things stand now (keep its sections). Do not commit with git: "
                "the runner does.\n\n"),
    CODEX_HANDOFF=("Rewrite HANDOFF.md to match where things stand now (keep its sections). " + EN_SOURCES + " Do not commit with "
                   "git: the runner does."),
    FIX="HANDOFF.md did not pass the handoff check. Fix only HANDOFF.md as the output below says (the runner commits):\n",
    PROTOCOL=EN_PROTOCOL,
    KEEP_WARM=("(Runner: a check that keeps the conversation cache warm while the person is away. Use no tools and answer with "
               "the one word `OK`. The work goes on when the person is back.)"),
    CONTINUE="Go on with the next step. " + EN_PROTOCOL,
    APPROVED="The person approved: you may now run exactly these and nothing else:\n{items}\nGo on with the work that was blocked.",
    TAKEOVER_CLAUDE=("where were we — you now take over the work you just rehearsed. You can change files now. HANDOFF.md and the "
                     "code may have changed since the rehearsal (the problems you found may be fixed already): read HANDOFF.md and "
                     "`git log` again. "),
    TAKEOVER_CODEX=("You now take over the work you just rehearsed. You can change files now. HANDOFF.md and the code may have changed "
                    "since the rehearsal (the problems you found may be fixed already), so read HANDOFF.md and `git log` again and "
                    "carry on from the next step written there. " + EN_CONCEPTS_HINT + "Before you stop, rewrite HANDOFF.md to "
                    "match where things stand now (keep its sections). Do not commit with git: the runner does.\n\n"),
    SHADOW_ASK=("You are the successor who will take over this work. You cannot see the conversation with the one before you; you "
                "have only the handoff (HANDOFF.md), the pack below and the code changed in this paragraph. If you have not read "
                "HANDOFF.md yet, read it first (if there is none, go on without it). You may read the repo's files but change or "
                "create nothing.\n"
                "1. Rehearsal: say the current state, the very next step and the rules to keep to the end. Put what the handoff and "
                "the pack cannot tell you, and you would have to ask the one before you, in unsure.\n"
                "2. Check: see whether the code changed in this paragraph fits the job and the rules. Put defects only, not taste, "
                "in problems.\n"
                'On the last line write one JSON line only: {"state": "...", "next": "...", "rules": ["..."], "unsure": ["..."], '
                '"problems": ["..."]}'),
    SHADOW_CONFIRM=("A fresh session of the other AI (the successor) saw only the handoff, the pack and the code changed in this "
                    "paragraph, and understood and checked it like this.\n{view}\n"
                    "1. If it got something wrong, or you can answer something in unsure, put only what the next person needs to "
                    "know into HANDOFF.md (write it if there is none; keep its sections). 2. Fix the problems that are right and "
                    "skip the ones that are wrong. Do nothing else. Do not commit with git: the runner does.\n"
                    "On the last line write `SHADOW: OK` (nothing to fix) or `SHADOW: FILLED <number filled> FIXED <number fixed>`."),
    VERIFY_NOTE=("What the handoff or an answer calls \"done\" is a claim to check. See whether the parts called done match this "
                 "check's result and the job first given, and fix a mismatch first. Failures in parts not done yet are expected: "
                 "do not pull those parts forward. `RELAY: DONE` is accepted only when the check passes."),
    VERIFY_SHADOW=("3. Done check: for each thing the handoff or an answer calls done, see which part of the job first given it is "
                   "and whether the pack's 'Check' result backs it. Put it in problems when it is called done but the check fails "
                   "there or nothing backs it. Do not list failures in parts not done yet.\n"),
    VERIFY_CONFIRM="Before fixing, make sure the problem really shows (run the check command or read the code yourself). ",
    VERIFY_FAILED=("The runner ran the check command `{cmd}` itself and it failed (rc={rc}), so this is not accepted as done yet. "
                   "End of the output:\n```\n{out}\n```\nFix the cause, comparing with the job first given. Do not pass by changing "
                   "or deleting tests. "),
)
# the phrases the shadow code swaps in its asks: (paragraph, segment, other AI, same AI, last-line marker)
SWAPS = dict(ko=("이번 단락", "이번 구간", "다른 AI의 새 세션", "같은 AI의 새 세션", "마지막 줄에 JSON", "② problems", "② "),
             en=("this paragraph", "this segment", "A fresh session of the other AI", "A fresh session of the same AI",
                 "On the last line write one JSON", "2. Fix the problems", "2. "))
LANG = "ko"
KO_TEXT = {n: globals()[n] for n in EN_TEXT}


def set_lang(lang):
    """Swap the model-facing texts above and the screen language (L) to "en" or "ko"; the guard follows (relay_guard.LANG)."""
    global LANG
    LANG = "en" if lang == "en" else "ko"
    globals().update(EN_TEXT if LANG == "en" else KO_TEXT)
    relay_guard.LANG = LANG


def L(ko, en):
    """The screen and model text in the run's language."""
    return en if LANG == "en" else ko


class Stop(Exception):
    pass


class BudgetStop(Stop):  # no money left for another work turn; the handoff reserve is still there for /exit
    pass


class CallFailed(Stop):  # one call gave no result (crash, kill, timeout): chat goes on, run retries once
    pass


class ApprovalStop(Stop):  # run: an outward call waits for the person — the handoff is written before stopping (P3)
    pass


class Ended(KeyboardInterrupt):  # the terminal closed (SIGHUP) or SIGTERM: a Ctrl-C that ends the whole run, not one request
    pass


ENDS = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)


def end_on_signals():
    """SIGHUP and SIGTERM end the run the way Ctrl-C does: child stopped, work committed, state written."""
    def end(*_):
        for s in ENDS:  # a closing terminal sends a second one: it must not cut the commit short
            signal.signal(s, signal.SIG_IGN)
        raise Ended
    for s in (signal.SIGHUP, signal.SIGTERM):
        if signal.getsignal(s) != signal.SIG_IGN:  # nohup: keep running
            signal.signal(s, end)


@contextlib.contextmanager
def unbroken():
    """Ctrl-C, SIGHUP and SIGTERM wait until this is done, for the git started in it too (one killed halfway leaves index.lock)."""
    old = signal.pthread_sigmask(signal.SIG_BLOCK, ENDS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)  # a signal that came meanwhile is raised here


now = time.time  # P3's clock (the tests set it)


def idle_choice(ctx, limit, spent, park=True, span=GROW):
    """P3 at a timer tick (the cache still warm): "ping" keeps it, "park" writes the handoff now, None lets it go cold.
    park=False (an approval question is open: no switch in the middle of it): the only way to give the cache up is cold.
    Ski rental (the limit model, 11-29): keep paying for pings while what they cost stays under the price of giving the warm
    cache up — the cheaper of switching now (switch_regret) and re-writing the cache when the person is back (CACHE_WRITE x
    ctx). In steady state, and without knowing when the person comes back, this pays at most twice the best choice (a chat that
    ends soon after the return can still pay the switch it never needed). Over the 11-28 fit, with the default 79K span:
    140K of a 142K limit parks at once, 120K after ~2 pings, 95K after ~12; below ~74K it goes cold."""
    switch_now, cold = switch_regret(ctx, limit, span) if park else float("inf"), CACHE_WRITE * ctx
    if spent + PING_READ * ctx + PING_FIXED <= min(switch_now, cold):
        return "ping"
    return "park" if switch_now <= cold else None


def switch_regret(ctx, limit, span=GROW):
    """P3: what switching at ctx costs over carrying on to the limit, steady state (the switch itself is paid either way):
    m·S/M − RHO·G_STEP·m(M − m)/2, never below 0, for m = (limit − ctx)/G_STEP steps left of a segment M = span/G_STEP steps
    long. At the default span (the optimum: S = RHO·G_STEP·M²/2) it is RHO·G_STEP·m²/2, within $0.005 of the simulation's
    average (review 11-29; m(m+1)/2 before). A segment longer than the optimum (a big --grow) makes switching early cheap."""
    M, m = span / G_STEP, max(0.0, (limit - ctx) / G_STEP)
    return max(0.0, m * SWITCH_COST / M - RHO * G_STEP * m * (M - m) / 2) if M > 0 else 0.0


def repo_lang(repo):
    """P12: "ko" or "en" for the repo, by baton's own rule (lib/i18n.py: BATON_LANG, the config, the locale)."""
    sys.path.insert(0, os.path.join(PLUGIN_ROOT, "lib"))
    try:
        import i18n
        return i18n.lang(repo)
    except Exception:  # an odd config or a plugin without lib/: the old behaviour
        return "ko"
    finally:
        sys.path.remove(os.path.join(PLUGIN_ROOT, "lib"))


def wait_input(prompt, timeout=None):
    """input(), except on a terminal it gives up after timeout seconds (None: as long as it takes) and returns None.
    ponytail: piped input gets no timer; a machine asleep stops this clock but not the wall clock — Engine.on_idle checks."""
    if timeout is None or not sys.stdin.isatty():
        return input(prompt)
    print(prompt, end="", flush=True)
    if select.select([sys.stdin], [], [], timeout)[0]:
        return input()
    print(flush=True)
    return None


def sha(p):
    p = os.path.expanduser(p)
    return file_sha(p) if os.path.exists(p) else None


def file_sha(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return "unreadable"


REPO_CFG = relay_guard.CLAUDE_CFG  # the repo's Claude settings: a change during a run stops it (they can turn the guard off)


def repo_cfg(repo):
    """Hashes of the repo's Claude settings files (a folder: every file under it), None where missing."""
    out = {}
    for x in REPO_CFG:
        p = os.path.join(repo, x)
        if os.path.isdir(p):
            out[x] = sorted((os.path.relpath(os.path.join(d, n), p), file_sha(os.path.join(d, n))) for d, _, ns in os.walk(p) for n in ns)
        else:
            out[x] = file_sha(p) if os.path.isfile(p) else None
    return out


def read(p, **kw):
    with open(p, **kw) as f:
        return f.read()


def write_json(path, obj, **kw):
    t = path + ".tmp"
    with open(t, "w") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(t, path)


def env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in DROP}
    e.update(DISABLE_AUTOUPDATER="1", BATON_OBSERVE="off", PYTHONDONTWRITEBYTECODE="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
             BATON_LANG=LANG, **extra)  # P12: the child's hooks and the guard speak the run's language
    return e


def codex_snapshot():
    """mtimes of ~/.codex's top level and of its tmp/ — cheap, and enough to tell which call (or none) touched it."""
    out = {}

    def scan(path, prefix=""):
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:  # an entry that vanishes between readdir and stat (a lock, a temp file) is skipped, not the rest
                        out[prefix + e.name] = e.stat(follow_symlinks=False).st_mtime_ns
                        if not prefix and e.name == "tmp" and e.is_dir(follow_symlinks=False):
                            scan(e.path, "tmp/")
                    except OSError:
                        pass
        except OSError:
            pass
    scan(DOT_CODEX)
    # ponytail: top level + tmp/ only — new files deeper (sessions/, log/, sqlite/) show only as their folder's mtime
    return out


def k(n):
    return f"{n / 1000:.1f}K".replace(".0K", "K")  # one decimal: "51.2K > 51.0K", not "51K > 51K"


def hook_text(d):
    out = (d.get("stdout") or "") + (d.get("output") or "")
    try:
        out += ((json.loads(d.get("stdout") or "") or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""
    except (ValueError, AttributeError):
        pass
    return out


def stream(cmd, cwd, log, environ, on_line, timeout=1800):
    """Run cmd, write stdout to log line by line and hand each parsed JSON line to on_line. Returns (rc, stderr tail)."""
    with open(log, "w") as fo, open(log + ".err", "w") as fe:
        try:
            p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=fe, env=environ, text=True)
        except OSError as x:  # e.g. codex not installed
            raise CallFailed(f"could not start {cmd[0]}: {x}")
        timer = threading.Timer(timeout, p.kill)
        timer.start()
        try:
            for ln in p.stdout:
                fo.write(ln)
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                on_line(d)
            rc = p.wait()
        finally:
            timer.cancel()
            if p.poll() is None:  # Ctrl-C or an error while reading: do not leave the child running
                p.kill()
                p.wait()
            p.stdout.close()
    return rc, read(log + ".err", errors="replace")[-2000:]


class Engine:
    def __init__(self, repo, stage=PLUGIN_ROOT, grow=GROW, budget=10.0, model="sonnet", max_turns=30,
                 simulate_limit_after=None, codex_turns=1, on_event=None, threshold=None, allow=(), call_cap=CALL_CAP,
                 retry_after=1800, shadow=False, verify=None, shadow_at="paragraph", solo=False, effort=None, full_env=False,
                 max_wait=6 * 3600):
        top = subprocess.run(["git", "-C", os.path.abspath(repo), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if top.returncode:
            raise Stop(f"not a git repository: {os.path.abspath(repo)}")
        self.repo, self.stage = top.stdout.strip(), os.path.abspath(stage)  # the top, also when started in a subfolder
        set_lang(repo_lang(self.repo))  # P12: before any text is built
        self.grow, self.threshold, self.budget, self.model, self.max_turns = grow, threshold, budget, model, max_turns
        self.sim_after, self.codex_turns, self.on_event = simulate_limit_after, codex_turns, on_event or (lambda d, s, kind: None)
        self.call_cap, self.retry_after, self.shadow, self.verify = call_cap, retry_after, shadow, verify
        self.shadow_at, self.solo, self.effort = shadow_at, solo, effort  # effort: claude --effort for every call  # solo: Claude only — the shadow is a fresh Claude, a limit waits for the window
        self.full_env, self.max_wait, self.sleep = full_env, max_wait, time.sleep
        self.person_lib = os.path.join(self.stage, "lib")  # baton 1.0.4 lib/person.py (tests point it at a fake)  # P4: lean child sessions unless full_env; P5: solo waits ≤ max_wait
        self._codex_seen = codex_snapshot()
        self.kind = "work"
        if not shutil.which("claude"):
            raise Stop("claude not found on PATH")
        self.start_notes = []  # lines for the screen, printed once by chat and run
        if not solo and not shutil.which("codex"):
            self.solo = True
            self.start_notes.append(L("codex가 없어 Claude만 씀(--solo와 같음): 한도에 닿으면 창이 열릴 때까지 기다림",
                                      "no codex found, so Claude only (the same as --solo): at a usage limit it waits for the window"))
        self.checker = f"{self.stage}/lib/handoff_check.py"
        if not os.path.exists(self.checker):
            raise Stop(f"no checker at {self.checker} (--stage must be a baton plugin folder)")
        self.dir = f"{self.repo}/.baton"
        self.run_id = time.strftime("%Y%m%d-%H%M%S")
        self.logdir = f"{self.dir}/relay-logs/{self.run_id}"
        os.makedirs(self.logdir, exist_ok=True)
        excl = os.path.join(self.repo, self.git("rev-parse", "--git-path", "info/exclude"))  # works in linked worktrees too
        os.makedirs(os.path.dirname(excl), exist_ok=True)  # our own state dir only; other tools' state is filtered at commit time
        if ".baton/" not in (read(excl).split() if os.path.exists(excl) else []):
            with open(excl, "a") as f:
                f.write("\n.baton/\n")
        self.settings = f"{self.dir}/relay-settings.json"
        self._save_settings()
        self.grants_path, self.denials_path = f"{self.dir}/relay-grants.json", f"{self.dir}/relay-denials.jsonl"
        self.grants = {"once": [], "always": list(allow)}
        self._save_grants()
        self.claude_bin = os.path.realpath(shutil.which("claude"))  # `claude` may be a shell function: use the binary
        self.path = f"{self.dir}/relay-state.json"
        old = {}
        if os.path.exists(self.path):  # keep the previous run's state next to its logs
            try:
                with open(self.path) as f:
                    old = json.load(f)
            except ValueError:
                pass
            if old.get("run_id") and os.path.isdir(f"{self.dir}/relay-logs/{old['run_id']}"):
                os.replace(self.path, f"{self.dir}/relay-logs/{old['run_id']}/relay-state.json")
        cur = self.git("symbolic-ref", "--short", "-q", "HEAD") or self.git("rev-parse", "--short", "HEAD") or "(no commit)"
        branch = cur if cur.startswith("baton/") else f"baton/{self.run_id}"
        base = (old.get("base_branch") if old.get("branch") == cur else None) or "(unknown)" if cur.startswith("baton/") else cur
        if branch != cur:  # never commit on the person's branch; the working tree comes along unchanged
            # switch, not checkout -b: checkout drops a merge in progress without a word, switch refuses
            r = subprocess.run(["git", "-C", self.repo, "-c", "core.hooksPath=/dev/null", "switch", "-q", "-c", branch], capture_output=True, text=True)
            if r.returncode:
                why = next((x for x in r.stderr.splitlines() if x.startswith("fatal:")), r.stderr.strip()[-200:])  # not git's `--quit` hint: it drops the merge
                raise Stop(f"could not create work branch {branch}: {why}" + (" (finish or abort it first)" if "cannot switch branch while" in why else ""))
        self.user_dirty = self._dirty()  # the person's uncommitted files when the run started: not ours unless changed again
        dirty = sorted(p for p in self.user_dirty if not p.startswith(TOOL_STATE))
        if dirty:
            more = L(f" 외 {len(dirty) - 5}개", f" and {len(dirty) - 5} more") if len(dirty) > 5 else ""
            self.start_notes.append(
                L("⚠ 시작 전부터 커밋 안 된 파일은 커밋하지 않음(AI가 이제부터 고치면 담김): ",
                  "⚠ Uncommitted before the start, so not committed (unless the AI changes them from now on): ")
                + ", ".join(dirty[:5]) + more
                + (L(" — 지난 실행이 갑자기 꺼져서, 그때 AI가 쓰던 것일 수 있음", " (the last run was cut off, so these may be what its AI was writing)")
                   if old.get("status") == "running" else ""))
        self.cfg0 = repo_cfg(self.repo)
        self.st = dict(repo=self.repo, run_id=self.run_id, started=time.strftime("%Y-%m-%dT%H:%M:%S"), status="running",
                       threshold=threshold, grow=grow, budget=budget, call_cap=call_cap, model=model, limited_at=None,
                       retry_after=retry_after, simulate_limit_after=simulate_limit_after, sim_fired=False,
                       base_branch=base, branch=branch, user_dirty_at_start=sorted(self.user_dirty), claude_work_chunks=0,
                       hashes_before={p: sha(p) for p in WATCH}, notices=[], approvals=[], segments=[],
                       totals=dict(claude_usd=0.0, codex_tokens={}, switches=0),
                       shadow=shadow, requests=[], last_answer="", shadows=[], shadow_last=None,
                       start_sha=self.head(), verify=verify, verifies=[], verify_last=None, verify_rejects=0,
                       shadow_at=shadow_at, solo=self.solo, dot_codex_between=[], model_effort=[model, effort],
                       full_env=full_env, claude_ready_at=None, turned_back=[])
        self.pack_path = f"{self.dir}/pack.md"
        self._new_segment("claude")

    # --- state -------------------------------------------------------------------------------------------------------
    def state(self):
        return self.st

    def save(self):
        write_json(self.path, self.st, indent=1)

    def seg(self):
        return self.st["segments"][-1]

    def git(self, *a):
        return subprocess.run(["git", "-C", self.repo, "-c", "core.quotepath=false", *a], capture_output=True, text=True,
                              errors="replace").stdout.strip()  # a diff can hold any bytes

    def limit(self, s=None):
        s = s or self.seg()
        return self.threshold or ((s.get("base_ctx") or 0) + self.grow)

    def _new_segment(self, agent):
        segs = self.st["segments"]
        sh = self.st["shadow_last"]  # the shadow of the last paragraph, if no work turn came after it
        heir = sh if sh and sh["agent"] == agent and sh.get("session") else None
        segs.append(dict(n=len(segs) + 1, agent=agent, session=heir and heir["session"], session_cost=heir["session_cost"] if heir else 0.0,
                         opener=bool(segs), takeover=heir and heir["session"], chunks=[], paragraphs=0,
                         start_sha=self.head(), cost=0.0, codex_tokens={}, max_ctx=0, base_ctx=None,
                         switch=None, switch_detail=None, handoff=None, check=None, commit=None, files=[], committed=[],
                         left=[], mixed=[], handoff_hash0=self._fhash("HANDOFF.md")))
        self.st["shadow_last"] = None
        self.save()

    # --- one turn ------------------------------------------------------------------------------------------------------
    def send(self, text, kind="work"):
        s = self.seg()
        if s.get("takeover") and s["session"] == s["takeover"] and s["chunks"] and all(c.get("interrupted") for c in s["chunks"]):
            # the shadow's session already failed once here (an error result too, e.g. a refused resume): try a fresh session
            s["takeover_lost"], s["session"], s["takeover"], s["opener"], s["session_cost"] = s["takeover"], None, None, True, 0.0
        opened = s["opener"]
        if kind == "work" and TEST_RULE not in text and not any(c.get("kind") == "work" and not c.get("interrupted") for c in s["chunks"]):
            text += L("\n\n(실행기 규칙) ", "\n\n(Runner rule) ") + TEST_RULE  # P10: chat sends the person's words bare; run's protocol line has it already
        if opened:  # a fresh segment (or a shadow taking over): the opener first, the pack last
            heads = (TAKEOVER_CLAUDE, TAKEOVER_CODEX) if s.get("takeover") else (OPEN_CLAUDE, OPEN_CODEX)
            text, s["opener"] = heads[s["agent"] != "claude"] + text + "\n\n" + self.pack(), False
        self.kind = kind
        if kind == "work":
            self.work_base = self.head()  # the paragraph's base: also right when the agent commits by itself
            self._idle_done(s)  # P3: new work — the next wait starts from nothing
        try:
            turn = self._claude(s, text, kind) if s["agent"] == "claude" else self._codex(s, text, kind)
        except (KeyboardInterrupt, Stop) as x:
            if isinstance(x, (KeyboardInterrupt, CallFailed)):
                s["chunks"].append(dict(kind=kind, agent=s["agent"], interrupted=True, failed=isinstance(x, CallFailed), ctx=0))
            # nothing started (no session, or still only the shadow's), or the session was lost (_claude set it back):
            # the next message still needs the opener
            s["opener"] = s["opener"] or (opened and (not s["session"] or s["session"] == s.get("takeover")))
            if kind == "work" and (self._mine() or self.head() != self.work_base):
                self.st["shadow_last"] = None  # the failed turn changed (or committed) files the shadow never saw
            self.save()
            raise
        answer = turn.pop("answer", "")
        s["chunks"].append(turn)
        s["max_ctx"] = max(s["max_ctx"], turn.get("ctx") or 0)
        if s["base_ctx"] is None and turn.get("ctx0"):
            s["base_ctx"] = turn["ctx0"]
        if kind == "work":
            if not (turn["limited"] and not turn["simulated"]):
                self.st["last_answer"] = answer[-1500:]
            if not (turn["limited"] and not turn["simulated"]) or self._mine() or self.head() != self.work_base:
                self.st["shadow_last"] = None  # work after the last shadow's rehearsal (a limit hits mid-turn): it is stale
        self.save()
        self.pack()
        return turn

    def head(self):
        return self.git("rev-parse", "-q", "--verify", "HEAD") or None  # plain `rev-parse HEAD` prints "HEAD" in an empty repo

    # --- pack (짐) ----------------------------------------------------------------------------------------------------
    def note_request(self, text):
        """The person's request (or the run's task): the first one is kept for good — rules said only there — plus the last 5,
        each cut to 1,500 characters for the pack; in full and append-only in .baton/requests.md (P2: the handoff quotes it).
        ponytail: requests.md is never rotated — it is the person's typing, small next to the code; a long-lived repo could keep
        only the runs since the handoff's date."""
        if text == CONTINUE or text.startswith(VERIFY_FAILED[:12]):  # the runner's own messages are not the person's requests
            return
        text = text.replace("\n\n" + PROTOCOL, "")
        with open(f"{self.dir}/{REQUESTS}", "a") as f:
            f.write(f"## {time.strftime('%Y-%m-%d %H:%M')} · " + L(f"실행 {self.run_id} · 구간 {self.seg()['n']}",
                                                               f"run {self.run_id} · segment {self.seg()['n']}") + f"\n\n{text}\n\n")
        r = self.st["requests"]
        r.append(text[:1500])
        if len(r) > 6:
            del r[1:-5]
        self.save()

    def _changed(self):
        """{path: hash} changed since the run started, the person's untouched files and other tools' state left out. A file that
        could not be read at the start stays the person's: nobody can tell whether it changed."""
        return {p: h for p, h in self._dirty().items() if self.user_dirty.get(p) not in (h, "unreadable") and not p.startswith(TOOL_STATE)}

    def _mine(self):
        """The changed paths git can commit: a file it cannot read, or a git repo inside this one, would fail the whole commit
        or go in as an empty link."""
        return sorted(p for p, h in self._changed().items() if h != "unreadable" and not (h == "dir" and self._inner_repo(p)))

    def _inner_repo(self, p):
        """Another git repo at p with nothing to commit here — a submodule whose own HEAD moved is a normal change."""
        return os.path.lexists(os.path.join(self.repo, p, ".git")) and not self.git(
            "diff", "--name-only", "--diff-filter=M", "--ignore-submodules=dirty", "HEAD", "--", f":(literal){p.rstrip('/')}")

    def pack(self):
        """Rebuild .baton/pack.md from what the runner knows (no model call) and return it."""
        st, q = self.st, lambda x: "  > " + x.strip().replace("\n", "\n  > ")
        start = st["start_sha"]
        done = self.git("diff", "--name-only", f"{start}..HEAD").splitlines() if start else self.git("ls-files").splitlines()
        log = self.git("log", "--format=%h %s", "-5", f"{start}..HEAD" if start else "HEAD").splitlines()
        req = st["requests"]
        waiting = [a for a in st["approvals"] if a.get("granted") in (None, False)][-5:]
        none = L("없음", "none")
        lines = [L(f"## 짐 — 실행기가 턴마다 쌓은 기록(모델이 쓰지 않음, {time.strftime('%Y-%m-%d %H:%M')})",
                   f"## Pack — what the runner recorded turn by turn (no model wrote it, {time.strftime('%Y-%m-%d %H:%M')})")]
        if req:
            lines += [L("- 처음 맡긴 일:", "- The job first given:"), q(req[0])]
        if len(req) > 1:
            lines += [L("- 그 뒤 요청(오래된 것부터):", "- Requests since (oldest first):")] + [q(x[:300]) for x in req[1:]]
        if st["last_answer"]:
            lines += [L("- 마지막 답의 끝부분:", "- The end of the last answer:"), q(st["last_answer"][-800:])]
        lines.append(L("- 이번 실행에서 커밋된 파일: ", "- Files committed in this run: ") + (', '.join(done[:30]) or none)
                     + (L(f" 외 {len(done) - 30}개", f" and {len(done) - 30} more") if len(done) > 30 else ""))
        left = self._mine()
        lines.append(L("- 아직 커밋 안 된 파일: ", "- Files not committed yet: ") + (', '.join(left[:30]) or none))
        lines.append(L(f"- 작업 가지 {st['branch']} 최근 커밋: ", f"- Latest commits on the work branch {st['branch']}: ") + ("; ".join(log) or none))
        if waiting:
            lines.append(L("- 사람 승인을 기다리거나 거절된 것: ", "- Waiting for the person's approval or refused: ") + "; ".join(
                f"{a.get('what') or a.get('key')} ({L('거절', 'refused') if a.get('granted') is False else L('대기', 'waiting')})"
                for a in waiting))
        if self.verify:
            v = st.get("verify_last")
            when = {"fix": L("그림자 지적을 고친 뒤", "after fixing the shadow's findings"),
                    "gate": L("끝났다는 말을 받기 전", "before accepting \"done\"")}.get((v or {}).get("trigger"),
                                                                                    L("마지막 작업 턴 뒤", "after the last work turn"))
            res = L("아직 안 돌림", "not run yet") if not v else \
                (L("통과", "passed") if v["ok"] else L(f"실패(rc={v['rc']})", f"failed (rc={v['rc']})")) + f" · {v['at']} {when}"
            lines.append(L("- 검증(실행기가 직접 돌림): ", "- Check (the runner ran it itself): ") + f"`{self.verify}` → {res}")
            if v and v.get("summary"):
                lines.append(q("\n".join(v["summary"][:25])))
            if v and not v["ok"]:
                lines.append(q(v["out"][-600:] or L("(출력 없음)", "(no output)")))
            wrote = sorted({x for r in st["verifies"] for x in r.get("wrote") or []})  # over the whole run: a re-run sees no new write
            if wrote:
                lines.append(L("- 검증 명령이 만든·바꾼 파일(커밋하지 않음): ", "- Files the check made or changed (not committed): ") + ", ".join(wrote[:10]))
            if v and v["tests_changed"]:
                lines.append(L("- ⚠ 이번 실행에서 고치거나 지운 기존 테스트 파일: ", "- ⚠ Existing test files changed or deleted in this run: ")
                             + ", ".join(v["tests_changed"][:10]))
            if v and v.get("tests_added"):  # P10: a decision written as a check is what we asked for, not a warning
                lines.append(L("- 이번 실행에서 새로 더한 테스트 파일: ", "- Test files added in this run: ") + ", ".join(v["tests_added"][:10]))
            lines.append("- " + VERIFY_NOTE)
        text = "\n".join(lines) + "\n"
        with open(self.pack_path, "w") as f:
            f.write(text)
        return text

    def run_verify(self, trigger="work"):
        """--verify: the runner itself runs the person's check command — its result, not an agent's word, says the work holds.
        ponytail: runs after every work turn (cheap for unit tests); a slow suite would want "only when files changed"."""
        t0, pre, mine0 = time.time(), self._dirty(), set(self._mine())
        p = subprocess.Popen(self.verify, shell=True, cwd=self.repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", env=env(), start_new_session=True)  # own group

        def end():
            try:
                os.killpg(p.pid, signal.SIGKILL)  # the whole group: a test runner's children too
            except OSError:  # gone already
                pass
        try:
            out, rc = p.communicate(timeout=VERIFY_TIMEOUT)[0], p.returncode
        except KeyboardInterrupt:  # its own session: a Ctrl-C at the terminal does not reach it
            end()
            raise
        except subprocess.TimeoutExpired:
            end()
            try:
                got = p.communicate(timeout=10)[0] or ""
            except subprocess.TimeoutExpired:  # a grandchild that left the group still holds the pipe: stop waiting
                got = ""
                p.stdout.close()
            out, rc = got + L(f"\n{VERIFY_TIMEOUT}초 안에 끝나지 않음", f"\ndid not finish in {VERIFY_TIMEOUT} seconds"), "timeout"
        out, post = (out or "").strip(), self._dirty()
        # what the check wrote is not the agent's work — but a file the agent had changed stays the agent's (a formatter)
        # ponytail: a check that rewrites COMMITTED files leaves those rewrites uncommitted (shown in the pack as "wrote")
        wrote = sorted(p for p in set(pre) | set(post) if pre.get(p) != post.get(p) and not p.startswith(TOOL_STATE) and p not in mine0)
        self.user_dirty.update({p: post.get(p, "gone") for p in wrote})  # what the check wrote is not the agent's work
        mine = self._mine()

        def since(base):  # test paths changed since base, committed or not; --no-renames: a renamed test shows its old path
            got = self.git("diff", "--no-renames", "--name-only", f"{base}..HEAD").splitlines() if base else self.git("ls-files").splitlines()
            return {p for p in got + mine if TEST_PATH.search(p)}

        def existed(base, ps):  # P10: which of ps were in the tree at base (no tree read without a test path)
            return set(self.git("ls-tree", "-r", "--name-only", base).splitlines()) & ps if base and ps else set()
        run0, seg0 = self.st["start_sha"], self.seg()["start_sha"]
        tests = since(run0)
        flagged = existed(run0, tests)
        if seg0 and seg0 != run0:  # review 11-29: a test an earlier segment added is the next segment's to keep, not to weaken
            flagged |= existed(seg0, since(seg0))
        added = {p for p in tests - flagged if os.path.lexists(os.path.join(self.repo, p))}
        v = dict(rc=rc, ok=rc == 0, out=out[-VERIFY_TAIL:], seconds=round(time.time() - t0), head=self.head(), at=time.strftime("%H:%M"),
                 tests_changed=sorted(flagged), tests_added=sorted(added), wrote=wrote[:20], tree=self._tree(),
                 summary=[ln for ln in out.splitlines() if TEST_LINE.search(ln)][:40], trigger=trigger,
                 seg=self.seg()["n"], chunk=len(self.seg()["chunks"]) - 1)  # work: after that turn · fix: confirm's fixes · gate: DONE
        self.st["verify_last"] = v
        self.st["verifies"].append(dict(v, out=v["out"][-300:]))
        self.save()
        self.pack()
        return v

    def _tree(self):
        """A content id of the working tree (tracked + untracked, ignored left out) — the same before and after a commit, so
        the DONE gate can tell whether the files changed since the last check."""
        e = dict(os.environ, GIT_INDEX_FILE=f"{self.dir}/verify-index")
        g = lambda *a: subprocess.run(["git", "-C", self.repo, *a], env=e, capture_output=True, text=True)
        r = g("read-tree", "HEAD") if self.head() else g("read-tree", "--empty")
        a = g("add", "-A")
        w = g("write-tree")
        return w.stdout.strip() if not (r.returncode or a.returncode or w.returncode) else None  # None: unknown, so "changed"

    def _log(self, s, kind):
        return f"{self.logdir}/s{s['n']}-{len(s['chunks']) + 1}-{s['agent']}-{kind}.jsonl"

    def _claude(self, s, text, kind, only=None):
        """One `claude -p` call. only: the shadow's tool set (--tools: nothing else exists in that session)."""
        tot = self.st["totals"]
        moved = [x for x, v in repo_cfg(self.repo).items() if v != self.cfg0.get(x)]
        if moved:  # backstop for the guard, which only reads command words: these load into the next `claude -p`
            raise Stop(L(f"저장소의 Claude 설정이 실행 중에 바뀌었다({', '.join(moved)}) — 훅·권한·env를 바꿀 수 있어 다음 호출 전에 멈춘다. "
                         "확인하고 되돌린 뒤 다시 시작한다",
                         f"the repo's Claude settings changed during the run ({', '.join(moved)}); they can change hooks, permissions "
                         "and env, so the run stops before the next call. Check them, undo the change and start again"))
        reserve = (self.call_cap + MARGIN) if kind not in ("handoff", "fix") else 0.0  # leave one call for the handoff
        if tot["claude_usd"] + self.call_cap + reserve > self.budget:
            raise BudgetStop(f"budget: spent ${tot['claude_usd']:.3f} + call cap {self.call_cap}"
                       f"{f' + handoff reserve {reserve}' if reserve else ''} > ${self.budget}")
        parent = s["session_cost"]  # a resumed session reports cumulative cost (compact_ab probe, 11-23)
        cap = self.call_cap + parent
        self._save_grants()  # from memory, every call: an edited grants or settings file does not count
        self._save_settings()
        granted = self.grants["once"] + self.grants["always"]
        extra = [g[5:] for g in granted if g.startswith("Bash:") and not set("(),") & set(g[5:])]  # ponytail: ( ) , break a rule
        tools = only or ",".join([TOOLS] + [f"Bash({c}),Bash(rtk {c})" for c in extra] + [g[5:] for g in granted if g.startswith("Tool:")]
                                 + [f"Edit(/{g[6:]})" for g in granted if g.startswith("Write:/")])
        cmd = [self.claude_bin, "-p", text, "--plugin-dir", self.stage, "--settings", self.settings, "--model", self.model,
               "--output-format", "stream-json", "--verbose", "--include-hook-events", "--max-budget-usd", f"{cap:.2f}",
               "--max-turns", "1" if kind == "ping" else str(self.max_turns), "--permission-prompts", "none", "--allowedTools", tools] + \
            (["--tools", only, "--strict-mcp-config"] if only else [] if self.full_env else
             ["--tools", ",".join([LEAN_TOOLS] + [g[5:] for g in granted if g.startswith("Tool:") and not g.startswith("Tool:mcp__")]),
              "--strict-mcp-config"]) + \
            (["--resume", s["session"]] if s["session"] else []) + (["--effort", self.effort] if self.effort else [])
        t = dict(kind=kind, agent="claude", ctx=0, turns=0, inject=False, tools=[], result=None, rate={})
        seen = set()

        def on_line(d):
            self.on_event(d, s, kind)
            typ = d.get("type")
            if typ == "system" and d.get("subtype") == "init":
                t["env"] = {x: len(d.get(x) or []) for x in ("tools", "skills", "mcp_servers", "plugins", "agents")}  # P4: what it loaded
                # the person's own plugins only: the staged baton (@inline), Claude Code's built-ins and claude.ai-synced ones load
                # anyway (release check 11-29: 6 loaded, all of the person's turned off). ponytail: synced plugins are not turned off.
                theirs = sorted(str(p.get("source") or p.get("name")) for p in d.get("plugins") or [] if isinstance(p, dict)
                                and not str(p.get("source") or "").endswith(("@inline", "@builtin", "@synced")) and p.get("name") != "baton")
                t["env"]["own_plugins"] = theirs
                if not self.full_env and not only and (t["env"]["mcp_servers"] or theirs) and not self.st.get("lean_warned"):
                    self.st["lean_warned"] = True
                    self.st["notices"].append(L(f"⚠ 가벼운 세션이 적용되지 않음: MCP 서버 {t['env']['mcp_servers']}개, 직접 설치한 플러그인 "
                                                f"{len(theirs)}개가 실림(--full-env 없이): {', '.join(theirs[:3])}",
                                                f"⚠ lean session not applied: {t['env']['mcp_servers']} MCP servers and {len(theirs)} "
                                                f"plugins you installed loaded (without --full-env): {', '.join(theirs[:3])}"))
                if not s["session"]:
                    s["session"] = d.get("session_id")  # known before the result, so a Ctrl-C keeps the session
            elif typ == "system" and d.get("subtype") == "hook_response" and d.get("hook_event") == "UserPromptSubmit":
                t["inject"] |= any(h in hook_text(d) for h in HEADS)
            elif typ == "assistant" and not d.get("parent_tool_use_id"):
                m = d.get("message") or {}
                u = m.get("usage") or {}
                t["ctx"] = sum(u.get(x) or 0 for x in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                t.setdefault("ctx0", t["ctx"])  # first message of the call: the session's starting context
                if m.get("id") not in seen:
                    seen.add(m.get("id"))
                    t["turns"] += 1
                for c in m.get("content") or []:
                    if c.get("type") == "tool_use":
                        i = c.get("input") or {}
                        t["tools"].append(f"{c['name']}:{str(i.get('command') or i.get('file_path') or i.get('skill') or '')[:100]}")
            elif typ == "rate_limit_event":  # P5: the last one of the call wins; every window (five_hour, seven_day, …)
                wins = (d.get("rate_limit_info") or {}).get("unifiedWindows") or {}
                t["rate"] = {n: dict(u=w.get("utilization"), at=w.get("resetsAt")) for n, w in wins.items()
                             if isinstance(w, dict) and isinstance(w.get("utilization"), (int, float))}
            elif typ == "result":
                t["result"] = d

        mark = os.path.getsize(self.denials_path) if os.path.exists(self.denials_path) else 0
        t0, dc = time.time(), self._codex_before()
        try:
            rc, err = stream(cmd, self.repo, self._log(s, kind), env(BATON_RELAY_DIR=self.dir, BATON_RELAY_GRANTS=json.dumps(granted),
                                                                     BATON_RELAY_RUN=self.run_id, **({"BATON_RELAY_SHADOW": "1"} if only else {}),
                                                                     **(PING_ENV if kind == "ping" else {})), on_line)
        except KeyboardInterrupt:  # unknown spend: charge one call's cap; a later result of this session corrects it
            if s["session"]:
                s["session_cost"] = parent + self.call_cap
            s["cost"] = round(s["cost"] + self.call_cap, 4)
            tot["claude_usd"] = round(tot["claude_usd"] + self.call_cap, 4)
            self.save()
            raise
        finally:
            if self.grants["once"]:
                self.grants["once"] = []
                self._save_grants()
        t["dot_codex_during"] = self._codex_after(dc)
        r = t.pop("result") or {}
        if r:
            s["last_call"] = now()  # P3: a call that got a result read (and so refreshed) the session's cache
        total = r.get("total_cost_usd")
        charged = (total - parent) if total is not None else self.call_cap  # unknown spend: charge one call's cap
        s["session_cost"] = total if total is not None else parent + self.call_cap
        s["session"] = r.get("session_id") or s["session"]
        s["cost"] = round(s["cost"] + charged, 4)
        tot["claude_usd"] = round(tot["claude_usd"] + charged, 4)
        limited = bool(RATE.search(err)) if not r else bool(r.get("is_error") and RATE.search(str(r.get("result") or "")))
        lost_heir = rc and not r and s.get("takeover") and s["session"] == s["takeover"] and not s["chunks"]
        if rc and not r and ("No conversation found" in err or lost_heir):  # a lost session, or a shadow session that would not resume
            if lost_heir:
                s["takeover_lost"] = s["takeover"]
            s["session"], s["session_cost"], s["opener"], s["takeover"] = None, 0.0, True, None  # the session never got saved: start fresh, opener back (in send)
        if not limited and ((rc and not r) or (r.get("is_error") and r.get("subtype") not in ("error_max_turns", "error_max_budget_usd"))):
            raise CallFailed(f"claude call failed rc={rc}: {(str(r.get('result') or '') or err)[-300:]}")  # 529, crash, kill, timeout
        simulated = False
        if kind == "work":
            self.st["claude_work_chunks"] += 1
            simulated = bool(self.sim_after) and not self.st["sim_fired"] and self.st["claude_work_chunks"] >= self.sim_after
        t.update(rc=rc, session=s["session"], seconds=round(time.time() - t0), cost=round(charged, 4), subtype=r.get("subtype"),
                 limited=limited or simulated, simulated=simulated, approvals=self._denials_since(mark, r),
                 text=str(r.get("result") or "")[-400:], answer=str(r.get("result") or "")[-4000:], err=err[-300:] if rc else "")
        t["left"] = remaining(t)  # P1: recorded only, to check the agent's estimates after release
        return t

    def _codex_before(self):
        """~/.codex (the person's Codex home, never ours) before a call; a change since the last call happened outside any call."""
        snap = codex_snapshot()
        moved = {k: snap.get(k) for k in sorted(set(snap) | set(self._codex_seen)) if snap.get(k) != self._codex_seen.get(k)}
        if moved:
            self.st["dot_codex_between"].append(dict(at=time.strftime("%H:%M:%S"), changed=dict(list(moved.items())[:20])))
        return snap

    def _codex_after(self, before):
        """What changed in ~/.codex WHILE the call ran (not necessarily BY it): name -> new mtime (ns, None = gone)."""
        self._codex_seen = codex_snapshot()
        return dict(list({k: self._codex_seen.get(k) for k in sorted(set(before) | set(self._codex_seen))
                          if before.get(k) != self._codex_seen.get(k)}.items())[:20])

    def _denials_since(self, mark, result):
        """Guard denials logged during this call, plus Claude's own permission denials that the guard did not log."""
        out, back = [], set()
        if os.path.exists(self.denials_path):
            with open(self.denials_path, "rb") as f:
                f.seek(mark)
                for ln in f.read().decode(errors="replace").splitlines():
                    try:
                        x = json.loads(ln)
                    except ValueError:
                        continue
                    if x.get("kind") == "inner" and self._inner_key(x.get("key")):  # P9: turned back with advice, nobody is asked
                        back.add(x.get("key"))
                    else:  # an outward denial, or a log row that claims "inner" for one: the person is asked
                        out.append(dict({k: v for k, v in x.items() if k != "kind"}, source="guard"))
        self.st.setdefault("turned_back", []).extend(sorted(k for k in back if k))
        for d in result.get("permission_denials") or []:
            i = d.get("tool_input") or {}
            key = relay_guard.key_of(d.get("tool_name") or "", i)  # `rtk …` and the plain form are one key
            if key in back or relay_guard.why_blocked(d.get("tool_name") or "", i, self.repo) == relay_guard.SWEEP:
                continue  # the guard turned it back to the agent with advice (a sweeping `git add -A`, P9 inner): nobody is asked
            out.append(dict(tool=d.get("tool_name"), key=key, what=str(i.get("command") or i.get("file_path") or "")[:300],
                            why=L("Claude 권한 설정이 막음", "blocked by Claude's permission settings"), source="claude"))
        seen, uniq = set(), []
        for x in out:
            if x["key"] not in seen:
                seen.add(x["key"])
                uniq.append(x)
        return uniq

    def _inner_key(self, key):
        """The runner's own judgment of a logged key (the log is a file): only a Bash command the guard calls inner."""
        key = str(key or "")
        return key.startswith("Bash:") and relay_guard.inner(relay_guard.why_blocked("Bash", {"command": key[5:]}, self.repo))

    def claude_cooling(self):
        """Claude was limited lately (fixed wait) or a usage window is not open again yet (P5)."""
        return bool(self.st["limited_at"] and time.time() - self.st["limited_at"] < self.retry_after) or \
            (self.st.get("claude_ready_at") or 0) > time.time()

    def _rest(self, at, why):
        """--solo: sleep until the usage window opens again, saying so first (P5)."""
        until = at + 60
        self.st["sleeping_until"] = until
        self.save()
        at = time.strftime('%m-%d %H:%M', time.localtime(until))
        print(L(f"  · Claude {why} — {at}까지 쉰다(Ctrl-C로 끝낸다)", f"  · Claude {why}: resting until {at} (Ctrl-C ends it)"), flush=True)
        try:
            self.sleep(max(0, until - time.time()))
        finally:  # also on Ctrl-C: a stopped run is not sleeping
            self.st["sleeping_until"] = None
            self.save()

    def _ai_wrote_handoff(self):
        """baton 1.0.4: Codex runs without baton's hooks, so after each Codex call the runner records HANDOFF.md as the AI's version
        itself (the staged plugin's lib/person.py). Otherwise the next Claude segment's first prompt takes Codex's edit for a person's
        and stops warning about the lines Codex dropped. Best effort, in a child process (the runner never imports the stage's lib):
        an older stage without person.py, or any error, is ignored — then the plugin behaves as before."""
        p = os.path.join(self.repo, "HANDOFF.md")
        if not os.path.isfile(p):
            return
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import handoff_check, person; t = handoff_check.read(sys.argv[2]); "
                "person.saved_by_ai(sys.argv[2], t, handoff_check.drop_items(t))")
        try:
            subprocess.run([sys.executable, "-c", code, self.person_lib, p], capture_output=True, timeout=20, env=env())
        except (OSError, subprocess.SubprocessError):
            pass

    def _codex(self, s, text, kind, sandbox="workspace-write"):
        """One `codex exec` call. A resumed thread gets workspace-write again: a shadow (read-only) that takes over can write."""
        os.makedirs(CODEX_HOME, exist_ok=True)
        cfg, auth = f"{CODEX_HOME}/config.toml", f"{CODEX_HOME}/auth.json"
        if not os.path.exists(cfg):
            with open(cfg, "w") as f:
                f.write(CODEX_CONFIG)
        if not os.path.lexists(auth):
            os.symlink(os.path.expanduser("~/.codex/auth.json"), auth)  # symlink, never a copy of credentials
        # (a) `-c projects."<repo>".trust_level="trusted"` was tried 11-27: codex still persisted a trust entry into
        # $CODEX_HOME/config.toml. So (b): the entry lands in our own CODEX_HOME, never in ~/.codex.
        heir = s["session"] and s["session"] == s.get("takeover")  # only a read-only shadow thread needs its sandbox changed
        cmd = ["codex", "exec"] + (["resume", s["session"]] + (["-c", f'sandbox_mode="{sandbox}"'] if heir else []) if s["session"] else []) + ["--json"]
        cmd += [text] if s["session"] else ["-C", self.repo, "--sandbox", sandbox, text]
        t = dict(kind=kind, agent="codex", ctx=None, tools=[], usage={}, text="", answer="", errors=[], approvals=[])

        def on_line(d):
            self.on_event(d, s, kind)
            it = d.get("item") or {}
            if d.get("type") == "thread.started":
                s["session"] = d.get("thread_id")
            elif d.get("type") == "item.completed" and it.get("type") == "command_execution":
                t["tools"].append(f"cmd:{str(it.get('command'))[:100]} -> {it.get('exit_code')}")
            elif d.get("type") == "item.completed" and it.get("type") == "file_change":
                t["tools"] += [f"{c.get('kind')}:{c.get('path')}" for c in it.get("changes") or []]
            elif d.get("type") == "item.completed" and it.get("type") == "agent_message":
                t["text"], t["answer"] = str(it.get("text"))[-400:], str(it.get("text"))[-4000:]
            elif d.get("type") == "turn.completed":
                for x, v in (d.get("usage") or {}).items():
                    t["usage"][x] = t["usage"].get(x, 0) + (v or 0)
            elif d.get("type") in ("error", "turn.failed"):
                t["errors"].append(str(d.get("message") or d.get("error"))[:300])

        before, t0, dc = sha(cfg), time.time(), self._codex_before()
        rc, err = stream(cmd, self.repo, self._log(s, kind), env(CODEX_HOME=CODEX_HOME), on_line)
        t["dot_codex_during"] = self._codex_after(dc)
        self._ai_wrote_handoff()  # before a failure is raised: a failed call may still have written
        for x, v in t["usage"].items():
            s["codex_tokens"][x] = s["codex_tokens"].get(x, 0) + v
            self.st["totals"]["codex_tokens"][x] = self.st["totals"]["codex_tokens"].get(x, 0) + v
        t.update(rc=rc, session=s["session"], seconds=round(time.time() - t0), limited=bool(rc and RATE.search(" ".join(t["errors"]) + err)),
                 simulated=False, own_config_unchanged=before == sha(cfg), auth_is_symlink=os.path.islink(auth), err=err[-300:] if rc else "")
        if rc and not t["limited"]:
            if heir and not s["chunks"]:  # the shadow's read-only thread could not be resumed for writing: the retry starts fresh
                s["takeover_lost"], s["session"], s["takeover"], s["opener"] = s["takeover"], None, None, True
            raise CallFailed(f"codex exec failed rc={rc}: {(t['errors'] or [err])[-1][-300:]}")
        return t

    # --- approvals -----------------------------------------------------------------------------------------------------
    def pending(self, turn):
        return turn.get("approvals") or []

    def grant(self, items, always=False):
        keys = [x["key"] for x in items]
        self.grants["always" if always else "once"] += [x for x in keys if x not in self.grants["always"]]
        self._save_grants()
        self.st["approvals"] += [dict(x, granted="always" if always else "once") for x in items]
        self.save()

    def refuse(self, items):
        self.st["approvals"] += [dict(x, granted=False) for x in items]
        self.save()

    def _save_grants(self):
        write_json(self.grants_path, self.grants)

    def _save_settings(self):  # the staged plugin only; no auto-memory as a second carrier; the guard
        off = {"baton@baton": False}
        if not self.full_env:  # P4: the person's other plugins (skills, agents, hooks) only fill the start of every session
            off.update({p: False for p in user_plugins()})
        write_json(self.settings, {"enabledPlugins": off, "autoMemoryEnabled": False,
                                   "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [
                                       {"type": "command", "command": f"{shlex.quote(sys.executable)} {shlex.quote(GUARD)}", "timeout": 10}]}]}})

    # --- switching -----------------------------------------------------------------------------------------------------
    def maybe_switch(self, turn):
        s = self.seg()
        reopen = None
        if s["agent"] == "claude" and turn["limited"] and not turn["simulated"]:
            self.st["limited_at"] = time.time()
            ats = [w.get("at") for w in (turn.get("rate") or {}).values() if (w.get("u") or 0) >= 0.99 and w.get("at")]
            if ats:  # P5: the full window says when it opens again
                reopen = self.st["claude_ready_at"] = max(max(ats), time.time() + 60)
        if s["agent"] == "claude" and turn["limited"] and self.solo:
            if not reopen or reopen - time.time() + 60 > self.max_wait:
                self._stop(L(f"Claude {'모의 ' if turn['simulated'] else ''}한도 — 한 회사 모드라 넘길 AI가 없다(짐과 한 일은 커밋해 둔다)",
                             f"Claude {'simulated ' if turn['simulated'] else ''}limit: solo mode has no other AI to hand over to "
                             "(the pack and the work are committed)"))
            n = self._switch("limit", L("Claude 한도 — 창이 다시 열리면 새 세션", "Claude limit: a fresh session when the window opens again"),
                             "claude")  # no handoff: it cannot write one
            self._rest(reopen, L("한도", "limit"))
            return n
        if s["agent"] == "claude" and turn["limited"]:
            n = self._switch("simulated-limit" if turn["simulated"] else "limit",
                             L(f"Claude {'모의 ' if turn['simulated'] else ''}한도(일 {self.st['claude_work_chunks']}번째 뒤)",
                               f"Claude {'simulated ' if turn['simulated'] else ''}limit (after work turn {self.st['claude_work_chunks']})"),
                             "codex")
            if turn["simulated"]:
                self.st["sim_fired"] = True  # not before: a failed handoff call retries the work turn, and it must switch again
                self.save()
            return n
        hot = near_limit(turn) if s["agent"] == "claude" else None
        if hot:  # P5: a usage window ≥ 90% — hand over now, while this agent can still write the handoff
            name, used, at = hot
            # no resetsAt: the old fixed wait; a reset already past (or a fast clock): a minute, so it cannot bounce every turn
            at = max(at or time.time() + self.retry_after, time.time() + 60)
            self.st["claude_ready_at"] = at
            if not self.solo:
                return self._switch("near-limit", f"Claude {name} {used:.0%}", "codex")
            far = at - time.time() + 60 > self.max_wait
            n = self._switch("near-limit", f"Claude {name} {used:.0%} — " + (L("멈춤", "stopping") if far else
                                                                          L("창이 열리면 새 세션", "a fresh session when the window opens")), "claude")
            if far:
                hrs, cap = (at - time.time()) / 3600, self.max_wait / 3600
                raise Stop(L(f"Claude {name} {used:.0%}: 창이 {hrs:.1f}시간 뒤에 열린다 — 기다림 상한 {cap:.0f}시간을 넘어 인계서를 남기고 멈춘다",
                             f"Claude {name} {used:.0%}: the window opens in {hrs:.1f} hours, past the {cap:.0f}-hour wait cap, so "
                             "the run leaves the handoff and stops"))
            self._rest(at, f"{name} {used:.0%}")  # after a long wait the cache is gone: the new segment is a fresh session
            return n
        if s["agent"] == "claude" and turn["ctx"] > self.limit(s):
            return self._switch("context", L("맥락", "context") + f" {k(turn['ctx'])} > {k(self.limit(s))}", "claude")
        if s["agent"] == "codex" and turn["limited"]:
            raise Stop("codex hit a limit too")
        if s["agent"] == "codex" and self.claude_cooling():
            return None  # a real limit or a usage window not open yet: stay on Codex instead of asking a limited Claude
        if s["agent"] == "codex" and sum(c["kind"] == "work" for c in s["chunks"]) >= self.codex_turns:
            sim = any(x["switch"] == "simulated-limit" for x in self.st["segments"])
            return self._switch("back", L("Claude를 다시 쓸 수 있음", "Claude is available again")
                                + (L(" — 모의 한도 끝", ": simulated limit over") if sim else ""), "claude")
        return None

    def codex_down(self, why):
        """A call to Codex failed. Once: None — it may pass, so the request is sent again. Twice in a row, or no codex to start:
        it cannot be used (not logged in, broken), so from here the run is Claude only, as with --solo: a fresh Claude segment,
        after a rest when Claude's window is not open yet. Returns the switch notice."""
        s = self.seg()
        if s["agent"] != "codex" or (shutil.which("codex") and not all(c.get("failed") for c in ([{}] + s["chunks"])[-2:])):
            return None
        self.solo = self.st["solo"] = True
        why, at = " ".join(str(why).split())[:160], None
        if self.claude_cooling():
            at = max(self.st.get("claude_ready_at") or 0, (self.st["limited_at"] or 0) + self.retry_after)
            if at - time.time() + 60 > self.max_wait:
                self._stop(L(f"Claude는 한도이고 Codex는 쓸 수 없다({why}) — 창이 열리는 때가 기다림 상한보다 멀다",
                             f"Claude is at its limit and Codex cannot be used ({why}); the window opens later than the wait cap"))
        n = self._switch("codex-down", L(f"Codex를 쓸 수 없어 이제부터 Claude만 씀: {why}", f"Codex cannot be used, Claude only from here: {why}"), "claude")
        if at:
            self._rest(at, L("한도이고 Codex는 쓸 수 없음", "at its limit and Codex cannot be used"))
        return n

    def work_turns(self):
        return sum(c["kind"] == "work" for c in self.seg()["chunks"])

    # --- waiting for the person (P3) -----------------------------------------------------------------------------------
    def idle_wait(self):
        """Chat: seconds until the next timer action while nobody types, or None (no timer) — only a live Claude session, and
        only until the wait is decided (parked or let go cold). Counted from the session's last call: any call refreshed its
        cache. last_call is set by Claude calls only, and a segment's first call is a work turn. ponytail: Codex segments get no
        timer (another cache rule; the design leaves them out)."""
        s, w = self.seg(), self.seg().get("idle") or {}
        if not s["session"] or not s.get("last_call") or w.get("state"):  # no session: a lost one must not become a ping's
            return None
        return max(0.0, s["last_call"] + IDLE_TICK - now())

    def span(self, s):
        """P3: the segment's length in context (its limit minus its start) — switch_regret's M."""
        return self.limit(s) - (s.get("base_ctx") or 0)

    def parked(self):
        return (self.seg().get("idle") or {}).get("state") == "parked"

    def on_idle(self, park=True):
        """The timer ran out: one keep-warm call, or the handoff while the cache is warm (park), or nothing — idle_choice.
        park=False while an approval question waits. Returns a line for the screen."""
        s = self.seg()
        if not s.get("idle"):  # _idle_done leaves None: a second wait in the segment starts its own record (review 11-29 HIGH)
            s["idle"] = dict(pings=0, spent=0.0, state=None, since=s["last_call"])
        w = s["idle"]
        ctx = next((c["ctx"] for c in reversed(s["chunks"]) if c.get("ctx")), 0)
        mins = f"{(now() - w['since']) / 60:.0f}"
        away = L(f"자리 비움 {mins}분", f"away {mins} min")
        if now() - s["last_call"] >= CACHE_TTL - 60:  # the machine slept through the timer: the cache is gone already
            w["state"] = "cold"
            self.save()
            return away + L(" — 캐시가 이미 식었다(컴퓨터가 잠들었던 듯). 돌아오면 이 세션을 다시 읽는다",
                            ": the cache is cold already (the computer seems to have slept). On your return this session is read again")
        choice = idle_choice(ctx, self.limit(s), w["spent"], park, self.span(s))
        try:
            if choice == "ping":
                t = self.send(KEEP_WARM, kind="ping")
                w["pings"], w["spent"] = w["pings"] + 1, round(w["spent"] + t["cost"], 4)
                missed = t["cost"] > 3 * (PING_READ * ctx + PING_FIXED) + 0.01  # it re-wrote the cache: pings would not hold it
                if t["limited"]:
                    self.st["limited_at"] = time.time()  # the shadow and the way back from Codex know (maybe_switch never saw it)
                if missed or t["limited"]:
                    w["state"] = "cold"
                self.save()
                return away + L(f" — 캐시 유지 확인 {w['pings']}번째(${t['cost']:.3f})", f": keep-warm check {w['pings']} (${t['cost']:.3f})") + \
                    (L(" · 캐시가 살아 있지 않았다 — 더 하지 않는다", " · the cache was not warm: no more checks") if missed else
                     L(" · Claude 한도 — 더 하지 않는다", " · Claude limit: no more checks") if t["limited"] else "")
            if choice == "park":
                s["switch"], s["switch_detail"] = "park", L(f"자리 비움, 맥락 {k(ctx)}", f"away, context {k(ctx)}")
                self._handoff(s)
                if "agent limited" in (s["handoff"] or ""):  # review 11-29: it could not write one — nothing is parked
                    s["switch"] = s["switch_detail"] = None
                    w["state"] = "cold"
                    self.save()
                    return away + L(" — Claude 한도라 인계서를 쓰지 못했다. 돌아오면 다음 요청에서 넘긴다",
                                    ": Claude is at its limit, so no handoff was written. It hands over at your next request")
                if not self._gate(s, "park", keep_going=True):  # no stop while the person is away
                    s["switch"] = s["switch_detail"] = None
                    w["state"] = "cold"
                    self.save()
                    return away + L(" — 인계서가 검사를 통과하지 못했다(한 일은 커밋함). 다음 갈아타기에서 다시 고친다",
                                    ": the handoff did not pass its check (the work is committed). The next switch fixes it")
                w["state"], w["ctx"] = "parked", ctx
                self.save()
                return away + L(f" — 캐시가 식기 전에 인계서를 써 둠({s['commit'][:7]}). 돌아오면 이 인계서로 이어 간다",
                                f": wrote the handoff before the cache went cold ({s['commit'][:7]}). On your return it carries on from it")
        except (CallFailed, BudgetStop) as x:
            if choice == "park":
                s["switch"] = s["switch_detail"] = None
            w["state"] = "cold"
            self.save()
            return away + L(f" — {'캐시 유지 확인이' if choice == 'ping' else '인계서 쓰기가'} 안 됐다({str(x)[:80]}). 더 하지 않는다",
                            f": the {'keep-warm check' if choice == 'ping' else 'handoff'} failed ({str(x)[:80]}). Nothing more is tried")
        except KeyboardInterrupt:  # nothing half-parked is left behind; a finished park stays (re-review 11-29 L4)
            if w["state"] != "parked":
                if choice == "park":
                    s["switch"] = s["switch_detail"] = None
                w["state"] = "cold"
            self.save()
            raise
        w["state"] = "cold"
        self.save()
        return away + L(f" — 맥락 {k(ctx)}은 돌아와 다시 읽는 쪽이 더 싸다. 그대로 둔다",
                        f": at context {k(ctx)} reading it again on your return is cheaper. Left as it is")

    def _idle_done(self, s):
        """A wait is over (the person's next work turn, or back()): keep its record, so the next wait counts afresh."""
        w = s.get("idle")
        if w:
            self.st.setdefault("idles", []).append(dict(w, seg=s["n"], back_after=round(now() - w["since"])))
            s["idle"] = None

    def back(self):
        """Chat, the person typed again after a park. The handoff is paid for already, so a fresh segment (it reads the handoff)
        costs what switching now gives up minus that turn; the old session costs nothing while warm, a re-write once cold.
        Within the hour the old session goes on only when it is far from the limit. Returns the switch notice or None."""
        s = self.seg()
        w = s.get("idle")
        if not w or w["state"] != "parked":
            return None  # pings or a wait let go cold: the old session goes on (send records the wait)
        self._idle_done(s)
        if now() - s["last_call"] < CACHE_TTL - 60 and switch_regret(w["ctx"], self.limit(s), self.span(s)) >= HANDOFF_COST:
            s["switch"] = s["switch_detail"] = None  # still warm, far from the limit: this session goes on
            self.save()
            return None
        note, stop = None, None
        if self.shadow and self.shadow_at == "switch":  # one rehearsal per switch (review 11-29); rehearsal only, no confirm turn
            try:
                note = self._rehearse(s, "claude", s["start_sha"], "switch", None, confirm=False,
                                      alone=L("자리 비움 뒤라", "after the person was away:"))
            except KeyboardInterrupt as x:  # re-review 11-29 L1: the handoff is written — switch anyway, then stop the request
                note, stop = L("그림자 후임자 멈춤(Ctrl-C)", "shadow successor stopped (Ctrl-C)"), x
        self.st["totals"]["switches"] += 1
        mins = f"{(now() - w['since']) / 60:.0f}"
        notice = L(f"↻ 새 세션 (자리 비움 {mins}분 · 맥락 {k(w['ctx'])}) · 인계서 {s['commit'][:7]}",
                   f"↻ fresh session (away {mins} min · context {k(w['ctx'])}) · handoff {s['commit'][:7]}") + \
            (f" · {note}" if note else "")
        self.st["notices"].append(notice)
        self._new_segment("claude")
        if stop:
            raise stop
        return notice

    # --- shadow successor ----------------------------------------------------------------------------------------------
    def paragraph(self, turn):
        """After a work turn: commit what it changed (one paragraph); with --shadow (at paragraph), the shadow rehearses the
        takeover and checks the paragraph, the working agent fills / fixes, the runner commits again. Returns a note or None."""
        if not self.shadow or self.shadow_at != "paragraph" or turn["kind"] != "work" or (turn["limited"] and not turn["simulated"]):
            return None
        s = self.seg()
        base = getattr(self, "work_base", None) or s["start_sha"]  # HEAD before the turn (None: the repo had no commit yet)
        n = s["paragraphs"] + 1
        if not self._commit(s, f"paragraph {n}") and self.head() == base:
            return None  # nothing changed (and the agent did not commit by itself): no paragraph, no shadow
        s["paragraphs"] = n
        return self._rehearse(s, self._other(s["agent"]), base, n, turn)

    def _other(self, agent):
        return "claude" if self.solo else ("codex" if agent == "claude" else "claude")

    def _rehearse(self, s, other, base, label, turn, confirm=True, alone=None):
        """The shadow: `other` in a fresh read-only session gets what a successor would get (HANDOFF.md + pack) plus the diff
        since `base`, rehearses and checks; then (confirm) the working agent fills / fixes and the runner commits."""
        diff = (self.git("diff", "--stat", f"{base}..HEAD") + "\n\n" + self.git("diff", f"{base}..HEAD")) if base else self.git("show", "HEAD")
        alone = alone or L("일하던 AI는 한도라", "the working AI is at its limit:")
        sw = SWAPS[LANG]  # paragraph, segment, other AI, same AI, last-line marker, the confirm's step 2 and its number
        diff = diff if len(diff) <= DIFF_CAP else diff[:DIFF_CAP] + L(f"\n… (잘림: 전체 {len(diff):,}자, 나머지는 파일을 직접 읽는다)",
                                                                      f"\n… (cut: {len(diff):,} characters in all, read the files for the rest)")
        tag = f"paragraph {label}" if label != "switch" else "switch"
        p = dict(n=f"{s['n']}p{label}" if label != "switch" else f"{s['n']}sw", agent=other, session=None, session_cost=0.0, chunks=[],
                 cost=0.0, codex_tokens={})
        rec = dict(segment=s["n"], paragraph=label, by=other, head=self.git("rev-parse", "HEAD"), files=self._commit_files(base))
        self.st["shadows"].append(rec)
        if other == "claude" and self.claude_cooling():  # the same wait rule C uses before going back (P5 near-limit too)
            rec.update(verdict="skipped", why="Claude is at its usage limit")
            self.save()
            return L("그림자 후임자 건너뜀(Claude 한도)", "shadow successor skipped (Claude limit)")
        self.on_event({"type": "baton", "note": L(f"그림자 후임자({other.capitalize()})가 이어받기 리허설·검사 중…",
                                                  f"shadow successor ({other.capitalize()}) rehearsing the takeover and checking…")}, s, "shadow")
        head = SHADOW_ASK.replace(sw[4], VERIFY_SHADOW + sw[4]) if self.verify else SHADOW_ASK
        what = L("이번 단락에서 바뀐 코드", "Code changed in this paragraph") if label != "switch" else \
            L("이번 구간에서 바뀐 코드", "Code changed in this segment")
        if label == "switch":
            head = head.replace(sw[0], sw[1])
        ask = head + "\n\n" + self.pack() + f"\n## {what}\n```diff\n" + diff + "\n```\n"
        t0, pre = time.time(), self._dirty()
        try:
            r = self._claude(p, ask, "shadow", only=SHADOW_TOOLS) if other == "claude" else self._codex(p, ask, "shadow", sandbox="read-only")
        except (CallFailed, BudgetStop) as x:
            rec.update(verdict="skipped", why=str(x)[:200])
            self.save()
            return L("그림자 후임자 건너뜀", "shadow successor skipped") + f"({str(x)[:80]})"
        finally:  # the shadow must only read: anything it changed is recorded and never committed as the agent's work
            post = self._dirty()
            wrote = sorted(q for q in set(pre) | set(post) if pre.get(q) != post.get(q) and not q.startswith(TOOL_STATE))
            if wrote:
                rec["wrote"] = wrote
                self.user_dirty.update({q: post.get(q, "gone") for q in wrote})
                self.on_event({"type": "baton", "note": L("⚠ 그림자 후임자가 파일을 바꿈(커밋하지 않음): ",
                                                          "⚠ the shadow successor changed files (not committed): ")
                               + ', '.join(wrote[:5])}, s, "shadow")
        rec.update(session=p["session"], seconds=round(time.time() - t0), cost=r.get("cost"), tokens=r.get("usage"),
                   inject=r.get("inject"), view=parse_shadow(r.get("answer") or ""), dot_codex_during=r.get("dot_codex_during"))
        if r["limited"] and other == "claude":
            self.st["limited_at"] = time.time()  # the next Claude call (shadow or work) should not walk into the same limit
        if r["limited"] or not rec["view"]:
            rec.update(verdict="skipped", why="limited" if r["limited"] else "no JSON line: " + (r.get("text") or "")[-120:])
            self.save()
            return L(f"그림자 후임자 건너뜀({'한도' if r['limited'] else '답 형식이 틀림'})",
                     f"shadow successor skipped ({'limit' if r['limited'] else 'answer not in the asked form'})")
        heir = dict(agent=other, session=p["session"], session_cost=p["session_cost"], segment=s["n"], paragraph=label)
        if not confirm:  # the working agent cannot answer (a real limit at a switch): the rehearsal alone hands over
            rec.update(verdict="rehearsed", filled=0, fixed=0, fix_files=[], confirm_limited=False)
            self.st["shadow_last"] = heir
            self.save()
            return L(f"그림자 후임자({other.capitalize()}): 리허설만({alone} 확인 턴 없음)",
                     f"shadow successor ({other.capitalize()}): rehearsal only ({alone} no confirm turn)")
        h0 = self._fhash("HANDOFF.md")
        try:
            confirm_ask = SHADOW_CONFIRM.replace(sw[5], sw[6] + VERIFY_CONFIRM + sw[5][len(sw[6]):]) if self.verify else SHADOW_CONFIRM
            if other == s["agent"]:  # solo, or a context switch Claude -> Claude
                confirm_ask = confirm_ask.replace(sw[2], sw[3])
            if label == "switch":
                confirm_ask = confirm_ask.replace(sw[0], sw[1])
            c = self.send(confirm_ask.format(view=json.dumps(rec["view"], ensure_ascii=False, indent=1)), kind="confirm")
        except (CallFailed, BudgetStop) as x:
            rec.update(verdict="unconfirmed", why=str(x)[:200])
            if label == "switch":  # the rehearsal still holds; what the failed confirm turn changed is committed as such
                self.st["shadow_last"] = heir
                rec["fix_files"] = sorted(set(self._commit(s, f"{tag} (shadow {other}, unconfirmed)")) - {"HANDOFF.md"})
            self.save()
            return L("그림자 후임자 답을 확인하지 못함", "could not confirm the shadow successor's answer") + f"({str(x)[:80]})"
        m = next((SHADOW_LINE.match(ln) for ln in reversed((c.get("text") or "").strip().splitlines()) if SHADOW_LINE.match(ln)), None)
        rec.update(confirm_cost=c.get("cost"), confirm_tokens=c.get("usage"), handoff_changed=self._fhash("HANDOFF.md") != h0,
                   verdict="ok" if m and m.group(1) else "filled" if m else "unclear",
                   filled=int(m.group(2)) if m and m.group(2) else 0, fixed=int(m.group(3)) if m and m.group(3) else 0)
        if rec["handoff_changed"]:
            rc, out = self._check()
            rec["check"] = dict(rc=rc, out=out[-300:])  # a failing check is not fixed here: the switch gate asks for the fix
        blocked = self.pending(c)  # outward calls the confirm turn wanted: never asked here, so they wait for the person
        if blocked:
            rec["approvals"] = [x["key"] for x in blocked]
            self.st["approvals"] += [dict(x, granted=None, during="shadow confirm") for x in blocked]
        rec["fix_files"] = sorted(set(self._commit(s, f"{tag} (shadow {other})")) - {"HANDOFF.md"})
        rec["fill_commit"] = bool(rec["fix_files"]) or rec["handoff_changed"]
        if self.verify and rec["fix_files"]:
            rec["verify_after_fix"] = self.run_verify("fix")["ok"]  # the pack and the DONE gate see the fixed files
        rec["confirm_limited"] = bool(c["limited"])  # its rehearsal still holds (no work since): it stays the heir
        if c["limited"] and s["agent"] == "claude":  # a real limit in the confirm turn: switch now, as rule C would next turn
            self.st["limited_at"] = time.time()
            if turn is not None:
                turn["limited"] = turn["limited_in_confirm"] = True
        self.st["shadow_last"] = heir
        self.save()
        self.pack()
        probs = len(rec["view"].get("problems") or [])
        return (L(f"그림자 후임자({other.capitalize()}): ", f"shadow successor ({other.capitalize()}): ")
                + (L("바로 이어받을 수 있음", "can take over as is") if rec["verdict"] == "ok" else
                   L(f"인계서에 {rec['filled']}개 채움 · 지적 {probs}개 중 {rec['fixed']}개 고침",
                     f"filled {rec['filled']} in the handoff · fixed {rec['fixed']} of {probs} findings") if rec["verdict"] == "filled"
                   else L("확인 줄 없음", "no confirm line"))
                + (L(" · 인계서 검사 실패", " · handoff check failed") if (rec.get("check") or {}).get("rc") else "")
                + (L(" · 고친 파일 ", " · fixed files ") + ', '.join(rec['fix_files'][:5]) if rec["fix_files"] else "")
                + (L(f" · ⏸ 확인 턴이 막힌 일 {len(blocked)}개(승인 대기로 기록): ",
                     f" · ⏸ {len(blocked)} blocked in the confirm turn (recorded as waiting for approval): ") + blocked[0]['what'][:60]
                   if blocked else "")
                + (L(" · Claude 한도 — 갈아탐", " · Claude limit: switching") if rec["confirm_limited"] and s["agent"] == "claude" else "")
                + (L(f" · ⚠ 후임자가 바꾼 파일 {len(rec['wrote'])}개는 커밋 안 함", f" · ⚠ {len(rec['wrote'])} files the successor changed are not committed")
                   if rec.get("wrote") else ""))

    def _commit_files(self, base):
        return (self.git("diff", "--name-only", f"{base}..HEAD") if base else self.git("show", "--name-only", "--format=", "HEAD")).splitlines()

    def finish(self):
        s = self.seg()
        s["switch"], s["switch_detail"] = "done", L("끝", "done")
        self._handoff(s)
        self._gate(s, "done")
        self.st["status"] = "done"
        self.save()
        return L(f"✓ 끝 · 인계서 {s['commit'][:7]} · 가지 {self.st['branch']}", f"✓ done · handoff {s['commit'][:7]} · branch {self.st['branch']}")

    def _switch(self, reason, detail, to):
        s = self.seg()
        s["switch"], s["switch_detail"] = reason, detail
        self._handoff(s)
        self._gate(s, to)
        note = None
        if self.shadow and self.shadow_at == "switch":  # (a Claude shadow is skipped while Claude cools down: _rehearse)  # one rehearsal per switch, by the AI that takes over next
            gate_sha = s["commit"]
            # no confirm turn when the working agent is at a real limit (it could not write the handoff either)
            note = self._rehearse(s, to, s["start_sha"], "switch", None, confirm="agent limited" not in (s["handoff"] or ""))
            self.on_event({"type": "baton", "note": note}, s, "shadow")
            rec = self.st["shadows"][-1]
            if (rec.get("check") or {}).get("rc"):  # the confirm turn broke the handoff check, and there is no later gate
                if rec.get("confirm_limited"):  # and it hit a limit: nobody can fix it — the handoff that passed goes back
                    self.git("checkout", gate_sha, "--", "HANDOFF.md")
                    self._commit(s, "switch (handoff restored: the confirm turn broke it and hit a limit)")
                    rec["handoff_restored"] = True
                else:
                    first = dict(s["check"])
                    self._gate(s, to)
                    s["check_after_shadow"], s["check"] = s["check"], first
        self.st["totals"]["switches"] += 1
        where = L("새 세션", "fresh session") if to == s["agent"] else \
            {"codex": L("Codex로", "to Codex"), "claude": L("Claude로", "to Claude")}[to]
        notice = f"↻ {where} ({detail}) · " + L("인계서", "handoff") + f" {s['commit'][:7]}" + (f" · {note}" if note else "") + \
            (L(f" · 실행 전에 고쳐 둔 파일 {len(s['mixed'])}개도 담김: ", f" · also holds {len(s['mixed'])} files changed before the run: ")
             + ', '.join(s['mixed'][:3]) if s["mixed"] else "")
        self.st["notices"].append(notice)
        self._new_segment(to)
        return notice

    def _handoff(self, s):
        self.on_event({"type": "baton", "note": L("인계서 쓰는 중…", "writing the handoff…")}, s, "handoff")
        if s["switch"] in ("limit", "codex-down"):  # an agent that cannot be called can't write it: carry the previous HANDOFF.md
            s["handoff"] = "previous HANDOFF.md (agent limited, could not write)"
            return
        if s["agent"] == "codex" and self._fhash("HANDOFF.md") != s["handoff_hash0"]:
            s["handoff"] = "updated by codex during the segment"
            return
        start = self.st["start_sha"]
        log = f"git log --oneline {start[:12]}..HEAD" if start else "git log --oneline"
        t = self.send((HANDOFF if s["agent"] == "claude" else CODEX_HANDOFF).format(run=self.run_id, log=log), kind="handoff")
        real_limit = t["limited"] and not t["simulated"]
        if real_limit and s["agent"] == "claude":
            self.st["limited_at"] = time.time()
        s["handoff"] = "previous HANDOFF.md (agent limited, could not write)" if real_limit else f"written by {s['agent']} on request"

    def _check(self):
        if not os.path.exists(f"{self.repo}/HANDOFF.md"):
            return 1, "HANDOFF.md missing"
        r = subprocess.run([sys.executable, self.checker, "HANDOFF.md"], cwd=self.repo, capture_output=True, text=True, env=env())
        return r.returncode, (r.stdout + r.stderr).strip()

    def _fhash(self, p):
        f = os.path.join(self.repo, p)
        if os.path.islink(f):
            return "link:" + os.readlink(f)
        if os.path.isfile(f):
            return file_sha(f)
        return "dir" if os.path.isdir(f) else "gone"

    def _dirty(self):
        """{path: content hash} of every path git status reports (untracked files one by one, both sides of a rename)."""
        raw = subprocess.run(["git", "-C", self.repo, "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                             capture_output=True, text=True).stdout
        parts, out, i = raw.split("\0"), {}, 0
        while i < len(parts):
            e, i = parts[i], i + 1
            if len(e) < 4:
                continue
            out[e[3:]] = self._fhash(e[3:])
            if (e[0] in "RC" or e[1] in "RC") and i < len(parts):  # index or worktree-only rename: the next field is the source
                out[parts[i]], i = self._fhash(parts[i]), i + 1
        return out

    def _gate(self, s, nxt, keep_going=False):
        """Check the handoff, ask for one fix, commit. A check that still fails stops the run — or, keep_going (a park while the
        person is away), returns False after committing: the next switch's gate asks again. True when it passed."""
        rc, out = self._check()
        s["check"] = dict(rc=rc, out=out[-500:], fix_asked=False)
        if rc and "agent limited" in (s["handoff"] or ""):
            s["check"]["carried"] = True  # nobody can fix it now: commit the work and let the next agent start from the request
        elif rc:
            s["check"]["fix_asked"] = True
            try:
                self.send(FIX + out[-1500:], kind="fix")
            except Stop as x:
                if keep_going and not isinstance(x, (CallFailed, BudgetStop)):
                    raise  # re-review 11-29 L8: a hard stop (repo settings changed) is not "the check failed"
                self._commit(s, nxt)
                if keep_going:
                    return False
                self._stop(f"handoff check failed and the fix call could not run: {x}")
            rc, out = self._check()
            s["check"].update(first_rc=s["check"]["rc"], first_out=s["check"]["out"], rc=rc, out=out[-500:])
            if rc:
                self._commit(s, nxt)
                if keep_going:
                    return False
                self._stop(f"handoff check still fails after one fix: {out[-200:]}")
        self._commit(s, nxt)
        return True

    @unbroken()
    def _commit(self, s, nxt, record=True):
        """Commit, on the work branch, only what changed since the run started — see the module docstring."""
        # ponytail: "changed since the run started" also catches edits the person makes in an editor during the run; upgrade
        # path: intersect with the agent's own touched paths (tool events) once Bash-created files can be attributed.
        mine = self._mine()
        told = self.st.setdefault("not_committed", [])
        new = sorted(set(self._changed()) - set(mine) - set(told))
        if new:  # once per path: it is in the working tree only, and a merge of the work branch will not bring it
            told += new
            with contextlib.suppress(OSError):  # a closed terminal must not stop the commit below
                print(L("  · 커밋하지 않음(안에 따로 있는 git 저장소이거나 읽을 수 없는 파일, 작업 폴더에는 그대로 있음): ",
                        "  · not committed (a git repo inside this one, or a file that cannot be read; still in the working tree): ")
                      + ", ".join(new[:5]), flush=True)
        here = [p for p in mine if os.path.lexists(os.path.join(self.repo, p))]
        gone = [p for p in mine if p not in here]
        in_head = lambda p: subprocess.run(["git", "-C", self.repo, "cat-file", "-e", f"HEAD:{p}"], capture_output=True).returncode == 0
        paths = here + [p for p in gone if in_head(p)]  # staged-then-deleted (AD) paths leave nothing to commit

        def git_paths(args, ps):  # literal paths through a NUL file: no glob magic, no argument-length limit
            return subprocess.run(["git", "-C", self.repo, "--literal-pathspecs", *args, "--pathspec-from-file=-", "--pathspec-file-nul"],
                                  input="\0".join(ps) + "\0", capture_output=True, text=True)
        head = self.git("symbolic-ref", "-q", "HEAD")
        if head != f"refs/heads/{self.st['branch']}":  # someone switched branches (another terminal, the agent): never commit there
            self._stop(f"HEAD left the work branch {self.st['branch']} (now {head or 'detached'}): nothing committed")
        if not paths and (not record or s.get("commit")):
            return []  # nothing new (e.g. salvage after the gate committed): keep the segment's record
        steps = ([("add", git_paths(["add", "-A"], here))] if here else []) + \
            ([("rm --cached", git_paths(["rm", "-q", "--cached", "--ignore-unmatch"], gone))] if gone else []) + \
            ([("commit", git_paths(["-c", "core.hooksPath=/dev/null", "commit", "-q", "--no-verify", "--only", "-m",
                                    f"baton relay: segment {s['n']} ({s['agent']}) → {nxt}"], paths))] if paths else [])
        # core.hooksPath=/dev/null: the person's git hooks (commit-msg, prepare-commit-msg, post-commit) are for their commits
        bad = [(n, r) for n, r in steps if r.returncode]
        if bad:
            s["commit_error"] = "; ".join(f"{n} rc={r.returncode}: {r.stderr.strip()[-200:]}" for n, r in bad)
            self._stop(f"commit failed: {s['commit_error']}")
        s["committed"] = sorted(set(s["committed"]) | set(paths))
        s["mixed"] = sorted(set(s["mixed"]) | {p for p in paths if p in self.user_dirty})
        for p in mine:
            self.user_dirty.pop(p, None)
        s["left"] = sorted(set(self._dirty()))
        s["commit"] = self.git("rev-parse", "HEAD")
        s["files"] = self.git("diff", "--name-only", s["start_sha"], "HEAD").splitlines() if s["start_sha"] else \
            self.git("ls-files").splitlines()
        self.save()
        return paths

    @unbroken()
    def salvage(self):
        """After a stop: commit the segment's work without a handoff, so nothing done is left only in the working tree."""
        s = self.seg()
        try:
            got = self._commit(s, "stopped", record=False)
        except Stop as x:
            s["salvage_error"] = str(x)
            self.save()
            return []
        s["salvaged"] = got
        self.save()
        return got

    def _stop(self, why):
        self.st["status"] = f"stopped: {why}"
        self.save()
        raise Stop(why)


# --- terminal view -----------------------------------------------------------------------------------------------------
DIM, RESET = ("\033[2m", "\033[0m") if sys.stdout.isatty() else ("", "")


def dim(x):
    return f"{DIM}{x}{RESET}"


def view(d, s, kind):
    """Live chat view: the main thread's text and one line per tool call; handoff and fix turns stay quiet."""
    if d.get("type") == "baton":
        print(dim(f"  · {d['note']}"), flush=True)
        return
    if kind != "work":
        return
    if d.get("type") == "assistant" and not d.get("parent_tool_use_id"):
        for c in (d.get("message") or {}).get("content") or []:
            if c.get("type") == "text" and c.get("text", "").strip():
                print(c["text"].strip(), flush=True)
            elif c.get("type") == "tool_use":
                i = c.get("input") or {}
                print(dim(f"  · {c['name']} {str(i.get('command') or i.get('file_path') or i.get('pattern') or i.get('skill') or '')[:90]}"), flush=True)
    it = d.get("item") or {}
    if d.get("type") == "item.completed":
        if it.get("type") == "agent_message":
            print(str(it.get("text") or "").strip(), flush=True)
        elif it.get("type") == "command_execution":
            print(dim(f"  · $ {str(it.get('command'))[:90]}"), flush=True)
        elif it.get("type") == "file_change":
            print(dim(L("  · 고침 ", "  · changed ") + ", ".join(str(c.get("path")) for c in it.get("changes") or [])), flush=True)


def footer(e, t):
    s = e.seg()
    if s["agent"] == "claude":
        return dim(L(f"  · Claude 맥락 {k(t['ctx'])} / 새 세션 문턱 {k(e.limit(s))} · 이번 ${t['cost']:.2f} · 누적 ${e.st['totals']['claude_usd']:.2f}",
                     f"  · Claude context {k(t['ctx'])} / fresh-session line {k(e.limit(s))} · this ${t['cost']:.2f} · total "
                     f"${e.st['totals']['claude_usd']:.2f}")
                   + ("" if t.get("subtype") in (None, "success") else f" · {t['subtype']}"))
    return dim(L("  · Codex 입력 토큰 ", "  · Codex input tokens ") + f"{t['usage'].get('input_tokens', 0):,}")


def ask(prompt, answers=("y", "n", "a"), e=None):
    """An approval question. With the engine, P3's timer runs while it waits — pings only: no switch in the middle of it."""
    while True:
        try:
            a = wait_input(prompt, e and e.idle_wait())
        except EOFError:
            return "n"
        if a is None:
            try:
                print(dim("  · " + e.on_idle(park=False)), flush=True)
            except Ended:
                raise
            except KeyboardInterrupt:
                print(dim(L("\n  (자리 비움 처리를 멈춤)", "\n  (stopped the away handling)")))
            continue
        if e:
            e._idle_done(e.seg())  # re-review 11-29 L5: the person answered — the next wait counts afresh
        a = a.strip().lower()
        return a if a in answers else "n"


# --- CLI ---------------------------------------------------------------------------------------------------------------
def make_engine(a, on_event=None):
    return Engine(a.repo, a.stage, a.grow, a.budget, a.model, a.max_turns, a.simulate_limit_after, a.codex_turns,
                  on_event=on_event, threshold=a.threshold, allow=a.allow, call_cap=a.call_cap, retry_after=a.claude_retry_after,
                  shadow=a.shadow or a.shadow_at == "switch", verify=a.verify, shadow_at=a.shadow_at, solo=a.solo, effort=a.effort,
                  full_env=a.full_env, max_wait=a.max_wait)


def parse_shadow(text):
    """The shadow's last JSON object with a "state" key (fences and prose around it allowed), trimmed; None if there is none."""
    dec, i = json.JSONDecoder(), len(text)
    while True:
        i = text.rfind("{", 0, i)
        if i < 0:
            return None
        try:
            d, _ = dec.raw_decode(text, i)
        except ValueError:
            continue
        if isinstance(d, dict) and "state" in d:
            cut = lambda x: str(x)[:300]
            return {key: [cut(x) for x in v[:8]] if isinstance(v, list) else cut(v)
                    for key, v in d.items() if key in ("state", "next", "rules", "unsure", "problems")}


def user_plugins():
    """Plugins the person turned on in their own Claude settings (P4 turns them off in the runner's sessions only)."""
    try:
        with open(os.path.expanduser(USER_SETTINGS)) as f:
            on = json.load(f).get("enabledPlugins") or {}
    except (OSError, ValueError, AttributeError):
        return []
    return sorted(p for p, v in on.items() if v and p != "baton@baton") if isinstance(on, dict) else []


def is_done(t):
    """Run mode: the agent's last line says `RELAY: DONE` (not a mention of it earlier in the text)."""
    last = (t.get("text") or "").strip().splitlines()[-1:]
    return not t["limited"] and bool(last) and bool(re.match(r"^\W*RELAY:\s*DONE\b", last[0]))


def remaining(t):
    """Run mode: the agent's own estimate of turns left, from `RELAY: NEXT … (남은 턴 약 N)` on its last line; None if absent."""
    last = (t.get("text") or "").strip().splitlines()[-1:]
    if not last or not re.match(r"^\W*RELAY:\s*NEXT\b", last[0]):
        return None
    m = LEFT.findall(last[0])
    return int(m[-1][0] or m[-1][1]) if m else None  # the last match: "남은 턴 3개 정리 (남은 턴 약 20)" is 20


def near_limit(t):
    """P5: (fullest window, its utilization, the LATEST resetsAt among the windows at or over their threshold) from this
    call's last rate_limit_event, else None. Waiting only for the sooner window would come back to the other one and switch
    again (review 11-28). Both windows count: on 11-28 the 7-day one was at 69% while the 5-hour one was at 5%."""
    hot = [(name, w["u"], w.get("at")) for name, w in (t.get("rate") or {}).items()
           if (w.get("u") or 0) >= NEAR_LIMIT.get(name, NEAR_DEFAULT)]
    if not hot:
        return None
    name, used, _ = max(hot, key=lambda x: x[1])
    ats = [x[2] for x in hot if x[2]]
    return name, used, max(ats) if ats else None


def end_note(e, why=None):
    """After a stop or Ctrl-C: commit what was done, say where it is."""
    got = e.salvage()
    if why:
        e.st["status"] = e.st["status"] if e.st["status"].startswith("stopped") else f"stopped: {why}"
    s = e.seg()
    if s.get("salvage_error"):
        return L(f"한 일을 커밋하지 못함({s['salvage_error'][:120]}) — 작업 트리에 그대로 있음",
                 f"could not commit the work ({s['salvage_error'][:120]}); it is still in the working tree")
    n = len(s.get("committed") or [])
    return (L(f"이번 구간 커밋 {n}개 파일(방금 {len(got)}개)", f"committed {n} files in this segment ({len(got)} just now)") if n
            else L("커밋할 것 없음", "nothing to commit")) + L(" · 인계서는 새로 쓰지 않음", " · no new handoff written")


def finish_or_note(e, why):
    """Run mode out of budget or chunks: the reserve is for this — try the handoff first, then just commit."""
    try:
        return e.finish() + L(f" (멈춘 이유: {why})", f" (stopped because: {why})")
    except Stop as x:
        return end_note(e, f"{why}; finish failed: {x}")


def chat(a):
    """`baton` in a repo: one conversation that keeps going — fresh sessions and other AIs happen behind it."""
    e = make_engine(a, on_event=view)
    st = e.state()
    rule = L(f"맥락 {k(e.threshold)} 넘으면", f"past context {k(e.threshold)}") if e.threshold else \
        L(f"시작 맥락 + {k(e.grow)} 넘으면", f"past the starting context + {k(e.grow)}")
    print(dim(L(f"baton · {st['repo']} · 작업 가지 {st['branch']} (원래 {st['base_branch']}) · Claude {st['model']} · "
                f"새 세션: {rule} · 예산 ${st['budget']}",
                f"baton · {st['repo']} · work branch {st['branch']} (from {st['base_branch']}) · Claude {st['model']} · "
                f"fresh session: {rule} · budget ${st['budget']}")))
    print(dim(L("끝낼 때 /exit(인계서를 남김) · 상태 /status · 인계서 없이 끝내기 Ctrl-C",
                "/exit to end (leaves the handoff) · /status · Ctrl-C ends without a handoff")))
    for x in e.start_notes:
        print(x, flush=True)
    code = 0
    try:
        while True:
            try:
                line = wait_input("› ", e.idle_wait())
            except EOFError:
                line = "/exit"
            if line is None:  # P3: nobody typed for 55 minutes
                try:
                    print(dim("  · " + e.on_idle()), flush=True)
                except Ended:
                    raise
                except KeyboardInterrupt:  # the person is back mid-call: the wait ends, the chat goes on
                    print(dim(L("\n  (자리 비움 처리를 멈춤)", "\n  (stopped the away handling)")))
                continue
            line = line.strip()
            if not line:
                continue
            if line == "/status":
                print_status(e.state())
                continue
            if line in ("/exit", "/quit"):
                if e.work_turns() and not e.parked():  # a park's handoff is written and committed already
                    print(e.finish())
                else:
                    e.st["status"] = "done"
                    e.save()
                break
            try:
                n = e.back()
                if n:
                    print(n, flush=True)
                turn_loop(e, line, True, lambda e, t: print(footer(e, t)))
            except Ended:
                raise
            except KeyboardInterrupt:
                print(dim(L("\n  (이번 요청을 멈춤 — 한 번 더 Ctrl-C면 끝)", "\n  (stopped this request; Ctrl-C again ends)")))
            except CallFailed as x:
                print(dim(L(f"  호출이 결과 없이 끝났습니다({str(x)[:120]}). 다시 말해 주세요.",
                            f"  The call ended with no result ({str(x)[:120]}). Please say it again.")))
            except BudgetStop as x:
                room = e.st["totals"]["claude_usd"] + e.call_cap <= e.budget
                print(L(f"예산이 다 됐습니다({x}). ", f"The budget is used up ({x}). ")
                      + (L("/exit로 인계서를 남기고 끝내세요(인계서 몫은 남겨 둠).", "End with /exit to leave the handoff (its share is kept).")
                         if room else L("인계서를 쓸 몫도 없습니다. /exit하면 한 일만 커밋합니다.",
                                        "There is no share left for the handoff either. /exit commits the work only.")))
    except KeyboardInterrupt:
        e.st["status"] = "interrupted"
        print(dim(L("\n인계서 없이 끝냄 · ", "\nended without a handoff · ") + end_note(e)))
    except Stop as x:
        print(L(f"멈춤: {x}", f"stopped: {x}"))
        print(dim("  " + end_note(e, x)))
        code = 1
    except Exception as x:  # a bug: still commit what was done, then show the traceback
        print(dim(L("오류", "error") + f"({type(x).__name__}) · " + end_note(e, x)))
        raise
    finally:
        close(e)
    st = e.state()
    # a real branch only: not "(unknown)", a commit (started detached), or the unborn branch of an empty repo
    known = st["base_branch"] != st["branch"] and e.git("rev-parse", "-q", "--verify", f"refs/heads/{st['base_branch']}")
    print(dim(f"Claude ${st['totals']['claude_usd']:.2f} · " + L(f"갈아타기 {st['totals']['switches']}번 · 가지 {st['branch']}",
                                                               f"switches {st['totals']['switches']} · branch {st['branch']}")
              + (L(" — 합치려면 ", " — to merge: ") + f"git switch {st['base_branch']} && git merge {st['branch']}" if known else "")))
    return code


def turn_loop(e, text, chat_mode, show, final=lambda t: False):
    """One request: the turn, approvals (chat asks, run stops unless final), the paragraph (commit + shadow with --shadow),
    then rule A/C unless final(t)."""
    e.note_request(text)

    def send(text):
        try:
            return e.send(text)
        except CallFailed as x:
            n = e.codex_down(x)
            if not n:
                raise
            print(n, flush=True)  # the request got no answer: the same request goes to Claude
            return e.send(text)
    t = send(text)
    while True:
        show(e, t)
        if t["limited"] and not t["simulated"] and e.seg()["agent"] == "claude":
            print(e.maybe_switch(t), flush=True)  # the request got no answer: give the same request to the next agent
            t = send(text)
            continue
        items = e.pending(t)
        if items and t["kind"] == "work":
            for x in items:
                print(L("⏸ 승인 필요 — ", "⏸ approval needed — ") + f"{x['why']}: {x['what'] or x['tool']}", flush=True)
            if not chat_mode:
                if final(t):  # the work is done; what it wanted to do outward waits for the person
                    e.st["approvals"] += [dict(x, granted=None) for x in items]
                    break  # its check and its paragraph (shadow) still come
                e.st["approvals"] += [dict(x, granted=None) for x in items]
                # P3 (review 11-29): the next run starts a fresh session — the handoff written now is its state; run() writes it
                raise ApprovalStop(f"approval needed ({len(items)}): " + "; ".join(x["key"][:80] for x in items))
            a = ask(L("  허락할까요? y 이번만 · a 이번 실행 내내 · n 거절 › ", "  Allow it? y this once · a for this whole run · n refuse › "), e=e)
            if a in ("y", "a"):
                e.grant(items, always=a == "a")
                t = e.send(APPROVED.format(items="\n".join(f"- {x['tool']}: `{x['what']}`" for x in items)))
                continue
            e.refuse(items)
            print(dim(L("  거절했습니다. 다음 지시를 입력하세요.", "  Refused. Type your next instruction.")))
        break
    if e.verify and t["kind"] == "work" and not (t["limited"] and not t["simulated"]):
        v = e.run_verify()  # before the paragraph: the shadow and the DONE gate both read this result
        if not v["ok"]:
            print(dim(L("  · 검증 실패", "  · check failed") + f"(rc={v['rc']}): {(v['out'].splitlines() or [''])[-1][:100]}"), flush=True)
    note = e.paragraph(t)  # before the switch: the shadow checks this paragraph and may be the one who takes over
    if note:
        print(dim("  · " + note), flush=True)
    if final(t):
        return t
    n = e.maybe_switch(t)
    if n:
        print(n, flush=True)
    return t


def run(a):
    try:
        task = read(a.task).strip()  # before the engine: it moves the repo to a work branch
    except (OSError, ValueError) as x:  # ValueError: not UTF-8
        raise Stop(f"could not read the task file {a.task}: {x}")
    e = make_engine(a)
    text = task + "\n\n" + PROTOCOL  # after the engine: it sets the language of PROTOCOL
    for x in e.start_notes:
        print(x, flush=True)
    try:
        retried = False
        for _ in range(a.max_chunks):
            try:
                t = turn_loop(e, text, False, run_line, is_done)
            except CallFailed as x:
                if retried:
                    raise
                print(f"call failed, one retry in 30s: {str(x)[:160]}", flush=True)
                retried = True
                time.sleep(30)
                continue
            retried = False
            v = None
            if e.verify and is_done(t):  # the gate's own check of the files as they are now (fail closed: no result, no DONE)
                v, tree = e.st["verify_last"], e._tree()
                if not v or tree is None or v.get("tree") != tree:
                    v = e.run_verify("gate")
            if v and not v["ok"]:  # the agent says done, the runner's own check says no
                if e.st["verify_rejects"] >= VERIFY_TRIES:
                    print(finish_or_note(e, f"verify still fails after {VERIFY_TRIES} retries"), flush=True)
                    e.st["status"] = f"stopped: verify still fails after {VERIFY_TRIES} retries (handoff written)" \
                        if e.st["status"] == "done" else e.st["status"]
                    break
                e.st["verify_rejects"] += 1
                print(L(f"✗ 검증 실패(rc={v['rc']}) — RELAY: DONE을 받지 않음", f"✗ check failed (rc={v['rc']}): RELAY: DONE not accepted")
                      + f" ({e.st['verify_rejects']}/{VERIFY_TRIES})", flush=True)
                text = VERIFY_FAILED.format(cmd=e.verify, rc=v["rc"], out=v["out"][-1200:]) + PROTOCOL
                continue
            if is_done(t):
                print(e.finish(), flush=True)
                break
            text = CONTINUE
        else:
            print(finish_or_note(e, f"max chunks {a.max_chunks} reached"), flush=True)
            e.st["status"] = f"stopped: max chunks {a.max_chunks} reached (handoff written)" if e.st["status"] == "done" else e.st["status"]
    except (BudgetStop, ApprovalStop) as x:
        print(f"STOP: {x} · {finish_or_note(e, x)}", flush=True)
        st = e.st["status"]  # re-review 11-29 L6: the reason stays even when the handoff failed its check
        e.st["status"] = f"stopped: {x} (handoff written)" if st == "done" else st if str(x) in st else f"stopped: {x} ({st})"
    except Stop as x:
        print(f"STOP: {x} · {end_note(e, x)}", flush=True)
    except KeyboardInterrupt:
        e.st["status"] = "interrupted"
        print(f"\ninterrupted · {end_note(e)}", flush=True)
    except Exception as x:
        print(f"error ({type(x).__name__}) · {end_note(e, x)}", flush=True)
        raise
    finally:
        close(e)
        print_status(e.state())
    return 0 if e.st["status"] == "done" else 1


def run_line(e, t):
    s = e.seg()
    print(f"[s{s['n']} {s['agent']}] chunk {len(s['chunks'])}: ctx {k(t['ctx']) if t['ctx'] else '-'}"
          f" {'$%.3f' % t['cost'] if 'cost' in t else 'tok ' + str(t['usage'].get('input_tokens'))}"
          f"{' SIMULATED-LIMIT' if t['simulated'] else ' LIMIT' if t['limited'] else ''}", flush=True)


def close(e):
    e._codex_before()  # a change after the last call is "between" too
    e.st["hashes_after"] = {p: sha(p) for p in WATCH}
    e.st["hashes_same"] = e.st["hashes_after"] == e.st["hashes_before"]
    e.st["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    e.save()


def print_status(st):
    tot = st["totals"]
    print(f"status: {st['status']} · branch {st.get('branch')} · claude ${tot['claude_usd']:.3f} of ${st['budget']}"
          f" · codex tokens {tot['codex_tokens'] or '-'} · switches {tot['switches']}")
    for s in st["segments"]:
        cost = f"${s['cost']:.3f}" if s["agent"] == "claude" else f"tok in {s['codex_tokens'].get('input_tokens', 0)}"
        print(f"  s{s['n']} {s['agent']:6} chunks {len(s['chunks'])} max ctx {k(s['max_ctx']) if s['max_ctx'] else '-'} {cost}"
              f" · {s.get('switch_detail') or s['switch'] or 'current'} · check {(s['check'] or {}).get('rc', '-')}"
              f" · {(s['commit'] or '-')[:7]}" + (f" · committed {len(s['committed'])}" if s.get("commit") else "")
              + (" · taken over from its shadow" if s.get("takeover") else ""))
    sh = st.get("shadows") or []
    if sh:
        n = lambda v: sum(x.get("verdict") == v for x in sh)
        usd = sum((x.get("cost") or 0) for x in sh if x["by"] == "claude") + sum((x.get("confirm_cost") or 0) for x in sh)
        tok = sum(((x.get("tokens") or {}).get("input_tokens") or 0) for x in sh if x["by"] == "codex")
        print(f"  shadow: {len(sh)} {'rehearsals at switches' if st.get('shadow_at') == 'switch' else 'paragraphs'} · ok {n('ok')} · filled {n('filled')} (handoff +{sum(x.get('filled') or 0 for x in sh)})"
              f" · fixed {sum(x.get('fixed') or 0 for x in sh)} · skipped {n('skipped')} · unclear {n('unclear') + n('unconfirmed')}"
              f" · claude ${usd:.3f} (shadow + confirm) · codex shadow tokens in {tok:,}")
    if st.get("solo") or st.get("shadow_at") == "switch":
        print(f"  mode: {'solo (Claude only)' if st.get('solo') else 'claude+codex'} · shadow at {st.get('shadow_at')}")
    if st.get("dot_codex_between"):
        print(f"  ~/.codex changed between calls {len(st['dot_codex_between'])}x: {st['dot_codex_between'][-1]}")
    vs = st.get("verifies") or []
    if st.get("verify"):
        print(f"  verify: {len(vs)} runs · pass {sum(x['ok'] for x in vs)} · fail {sum(not x['ok'] for x in vs)}"
              f" · refused DONE {st.get('verify_rejects', 0)} · last {'-' if not vs else 'pass' if vs[-1]['ok'] else 'fail'}"
              + (f" · ⚠ test files changed: {', '.join(vs[-1]['tests_changed'][:5])}" if vs and vs[-1]["tests_changed"] else ""))
    back = sorted(set(st.get("turned_back") or []))
    if back:  # P9: what the guard turned back to the agent without asking the person
        print(f"  turned back without asking ({len(back)}): " + "; ".join(x[:80] for x in back[:5]))
    waits = (st.get("idles") or []) + [x["idle"] for x in st["segments"] if x.get("idle")]
    if waits:  # P3: chat waits past 55 minutes
        print(f"  waits past 55 min: {len(waits)} · keep-warm pings {sum(x['pings'] for x in waits)} (${sum(x['spent'] for x in waits):.3f})"
              f" · parked {sum(x['state'] == 'parked' for x in waits)} · let go cold {sum(x['state'] == 'cold' for x in waits)}")
    if st.get("sleeping_until"):
        print(f"  sleeping until {time.strftime('%m-%d %H:%M', time.localtime(st['sleeping_until']))} (a usage window opens again)")


def status(a):
    top = subprocess.run(["git", "-C", os.path.abspath(a.repo), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    p = f"{top.stdout.strip() or os.path.abspath(a.repo)}/.baton/relay-state.json"
    if not os.path.exists(p):
        print("no relay state")
        return 1
    with open(p) as f:
        print_status(json.load(f))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="baton_run.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "chat"):
        r = sub.add_parser(name)
        r.add_argument("--repo", default=os.getcwd() if name == "chat" else None, required=name == "run")
        if name == "run":
            r.add_argument("--task", required=True)
            r.add_argument("--max-chunks", type=int, default=16)
        r.add_argument("--threshold", type=int, help="fixed context limit for rule A (default: segment start + --grow)")
        r.add_argument("--grow", type=int, default=GROW, help=f"rule A: switch this far past the segment's start (default {GROW}, the limit model's optimum)")
        r.add_argument("--full-env", action="store_true", help="load the person's MCP servers, other plugins and all tools in the runner's sessions too (default: lean)")
        r.add_argument("--max-wait", type=int, default=6 * 3600, help="--solo: longest sleep (s) for a usage window to open again; longer -> handoff and stop")
        r.add_argument("--budget", type=float, default=10.0)
        r.add_argument("--simulate-limit-after", type=int)
        r.add_argument("--model", default="sonnet")
        r.add_argument("--stage", default=PLUGIN_ROOT, help="baton plugin folder the sessions load (default: the one relay/ is in)")
        r.add_argument("--max-turns", type=int, default=30 if name == "run" else 60)
        r.add_argument("--codex-turns", type=int, default=1)
        r.add_argument("--allow", action="append", default=[], help="pre-granted guard key, e.g. 'Bash:npm install'")
        r.add_argument("--call-cap", type=float, default=CALL_CAP, help="max USD per Claude call (also the handoff reserve)")
        r.add_argument("--claude-retry-after", type=int, default=1800, help="seconds on Codex after a real Claude limit")
        r.add_argument("--shadow", action="store_true", help="after each paragraph the other company's AI rehearses the takeover")
        r.add_argument("--shadow-at", choices=("paragraph", "switch"), default="paragraph",
                       help="when the shadow rehearses: after every paragraph, or once right before each switch")
        r.add_argument("--effort", help="claude --effort level for every Claude call (e.g. low, medium, high)")
        r.add_argument("--solo", action="store_true", help="Claude only: the shadow is a fresh Claude session, and a limit waits for the window (up to --max-wait)")
        r.add_argument("--verify", metavar="CMD", help="check command the runner itself runs after each work turn; "
                                                       "`RELAY: DONE` counts only when it passes")
    sub.add_parser("status").add_argument("--repo", default=os.getcwd())
    a = p.parse_args(argv)
    try:
        return {"run": run, "chat": chat, "status": status}[a.cmd](a)
    except Stop as x:  # before the engine existed (not a git repo, no stage …)
        print(f"STOP: {x}")
        return 1


if __name__ == "__main__":
    end_on_signals()
    sys.exit(main())
