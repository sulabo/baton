---
description: Works out, from your last 30 days of Claude Code sessions, what they cost at API prices and how much less (or more) they would have cost had baton's rule moved them to a fresh session. With --where it shows where the limit goes instead. A calculation, reads only. 지난 30일 세션 기록에 baton 규칙을 대입해, API 단가로 얼마였고 계산상 얼마나 줄어드는지(또는 더 드는지) 보인다. --where를 붙이면 한도를 어디에 쓰는지 보인다. 읽기만 한다.
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/cost_check.py), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/cost_check.py *)
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/cost_check.py` exactly in this form (pre-approved, read only). Claude Code fills in
the plugin path when it loads this file; don't replace it with a shell variable. If `$ARGUMENTS` is given, append it
(`--days N`, `--tokens N`, `--min-calls N`, `--where`).

With `--where` the script prints a different report: where the limit goes (what filled the context most, what is carried from the start by source, what the command calls added, subagents and what they carry from the start,
files read again, how the limit weight splits by token kind (cache reads, cache writes, output, the share of output you never see, what a token written into a file costs), how much lighter relay legs were than doing the same work in the main thread, what is listed at the start but was never called, the size of each plugin or MCP server beside how often it was called, text that hooks keep adding, and a few suggestions the script prints itself). Pass it on as it is, with its assumptions block and the line saying the records never leave this
computer. Call it an estimate, not a measurement (the limit weight split and the relay leg comparison are calculated from assumed ratios, not measured), and don't turn it into advice the script did not print: 0 calls is not a reason to tell the user to turn something off. Rules 1 and 2
below are for the cost report; 3 and 4 hold for both.

Reply in the user's language. The script prints in English or Korean (`BATON_LANG`, then the system locale).

1. Pass the result on as it is, **with the one line to share (공유용 한 줄 / To share) word for word, the assumptions block, the line saying the records never leave this
   computer, and the next-step line after it** (install, or the team-version issue). Don't drop the assumptions to make
   it shorter, and don't add to the next-step line.
2. Call it what the script calls it: a calculation, not a measurement. Keep the script's direction: "less on paper" or
   "more on paper" (계산상 줄어든다 / 더 든다). Never say "baton saved" or "you will save".
3. If it counted 0 sessions, that is "could not count", not "nothing was spent": point to the folder and the options it
   names.
4. Stop there. Don't run other commands or change any setting.
