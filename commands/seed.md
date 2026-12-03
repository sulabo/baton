---
description: Drafts HANDOFF.md from the local git record (branch, last commits, uncommitted changes, recently changed files) so the first handoff is not a blank page. Local git only, no network; writes only when HANDOFF.md is missing. 로컬 git 기록으로 HANDOFF.md 초안을 만든다. 브랜치·최근 커밋·커밋하지 않은 변경·최근에 바뀐 파일을 읽고, 확인한 값은 [V], 짐작한 줄은 [?]로 표시한다. 네트워크 요청 없이 로컬 git만 읽고, HANDOFF.md가 없을 때만 쓴다.
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/seed.py), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/seed.py *), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/handoff_check.py *)
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/lib/seed.py` exactly in this form (pre-approved, local git only). Claude Code fills
in the plugin path when it loads this file; don't replace it with a shell variable.

Reply in the user's language. The script prints in English or Korean (`BATON_LANG`, then the system locale).

1. Pass the result on as it is: what it wrote, the one-line basis, and the check result. Say plainly that this is a
   **draft**: every `[?]` line is a guess made from the git record and the user should check it before anyone relies on
   it. Korean: "HANDOFF.md 초안을 만들었어요. `[?]`로 적힌 줄은 git 기록에서 짐작한 값이라, 직접 확인해 `[V]`로 바꿔 주세요."
2. If it says HANDOFF.md already exists, nothing was written and the file is untouched. Don't run `--force` on your
   own: ask first, because it replaces the file. `--print` shows the draft without writing anything.
3. Stop there. Don't edit the draft, fill in the `[?]` lines, or commit it for the user. When they ask, the `handoff`
   skill writes and commits the real thing through its check gate.
