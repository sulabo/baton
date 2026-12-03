---
description: Turns on the context gauge, a status line that shows how full this conversation's context is and, as an estimate, how many fewer tokens each call would read if you handed off now. Shows the exact setting first and writes ~/.claude/settings.json (or the one in CLAUDE_CONFIG_DIR) only after you say yes, wrapping any status line you already have. 맥락 게이지(상태 줄)를 켠다. 지금 대화의 맥락이 창의 몇 %인지와, 지금 넘기면 호출마다 덜 읽을 토큰 추정을 보인다. 쓸 설정을 먼저 보여 주고, 예라고 하면 그때만 ~/.claude/settings.json(CLAUDE_CONFIG_DIR를 정했으면 그 폴더의 것)에 쓴다(이미 있는 상태 줄은 감싼다).
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/gauge_setup.py)
---

Reply in the user's language. The script prints in English or Korean (`BATON_LANG`, then the system locale).

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/gauge_setup.py` exactly in this form (pre-approved, read only). Claude Code
   fills in the plugin path when it loads this file; don't replace it with a shell variable.
2. Pass on what it printed: the settings file, the current `statusLine`, and the exact `statusLine` it would write
   (as a code block, unchanged). If it wraps an existing status line, say so: their command runs first, the gauge
   shows on the next line. Pass on any note that a project's settings set `statusLine` too.
   If it says the gauge is already on, or that the current status line can't be wrapped, stop there (for the latter,
   give the command it printed so the user can combine it by hand).
3. Ask with `AskUserQuestion` whether to write it into the settings file it printed (`~/.claude/settings.json`, or the one in `CLAUDE_CONFIG_DIR`): "Write it" or "Not now". Say what
   the gauge shows: the context in tokens and, when Claude Code compacts before the model's window is full (1M models
   compact at about 367K by default since 2.1.334), about how much room is left before that; otherwise the context as a
   % of the window; and, once the conversation has
   grown 24K tokens past its first call, about how many fewer tokens each call would read after a handoff now. It is an
   estimate per call, not money saved.
4. Only if the user picked "Write it", run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/gauge_setup.py apply` (not pre-approved:
   it writes the user's settings, so it asks). Then pass on its result, the undo line and the off switch
   (`BATON_GAUGE=off`). To undo, set only `statusLine` back to the original value the undo line shows (or delete it
   if there was none); don't suggest copying `settings.json.baton-bak` back, which would also undo other settings
   changed since. If they picked anything else, write nothing and say how to do it later (`/baton-gauge`).
5. Stop there. Don't edit `settings.json` any other way, and don't change any other setting.
