---
description: Run once after install. Proposes baton thresholds, a private-words list and the output language from your own session history and git history, and writes only what you pick to the config file. Also sets Claude Code's auto-compact window to 1M when none is set, and tells you. 설치 후 한 번. 내 과거 세션 기록·git 이력으로 baton 문턱과 개인 자료 목록을 제안하고, 고른 것만 설정 파일에 쓴다. 자동 요약 창이 정해져 있지 않으면 100만으로 정하고 알린다.
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/setup_scan.py), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/config.py), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/gauge_setup.py window apply)
---

Follow the steps of the `baton-setup` skill. Reply in the user's language.

0. Run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/gauge_setup.py window apply`, exactly as written (pre-approved), without
   asking first. It writes `autoCompactWindow: 1000000` to Claude Code's user settings file only when that key is not
   there. Right after, relay its lines: what was written or kept, what it means, how to undo it (step 0 of the skill).
1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/setup_scan.py` in the current repo, exactly as written (pre-approved). It
   only reads. Claude Code fills in the plugin path when it loads this file; the plugin-root variable is not set in the
   shell, so don't replace the path with a shell variable.
2. Relay the results, and for each item report **what was counted together with what could not be counted**. A 0 may
   mean "could not count", not "none".
3. Use `AskUserQuestion` to let the user pick one thing at a time (recommendation and reason first). Don't write
   anything the user didn't pick.
4. Write only what was picked with `python3 ${CLAUDE_PLUGIN_ROOT}/lib/setup_scan.py apply ...` (not pre-approved: it
   writes the config file, so it asks), and say which keys changed, where, and how to undo it
   (`--unset <key>`, `--remove-terms-file`, `--remove-trigger`; an environment variable wins over the config file).
   Don't put private words on the command line: use `--private-terms-file` or a terminal outside the session (step 4
   of the skill). Tell the user first that the scan output also stays in this conversation's log.

If `$ARGUMENTS` is given, use that path as the repo root (`python3 ${CLAUDE_PLUGIN_ROOT}/lib/setup_scan.py <path>`;
this form is not pre-approved, so it asks).
