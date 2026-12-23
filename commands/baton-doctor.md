---
description: Checks whether this plugin is ready to run in this repo. 이 플러그인이 이 저장소에서 돌 준비가 됐는지 점검한다.
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/config.py), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/lib/reporoot.py)
---

Check the following in order, and for **each one that fails, write one line on what to do about it**. Reply in the
user's language.

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/lib/reporoot.py                    # the folder where the hooks look for the handoff and the map: <root> below
git -C "<root>" rev-parse --show-toplevel                        # is it in a git repo
find "<root>" -maxdepth 2 -name CONCEPTS.md                      # is there a concept map
grep -c -E '^- \*\*(메타|Meta)\*\*:' <that file>                 # does it have metadata lines (none: freshness can't be computed)
git -C "<root>" ls-files HANDOFF.md                              # is the handoff tracked (no output: not tracked, no promotion review)
ls "<root>/DECISIONS.md"                                         # is there a decision log
python3 ${CLAUDE_PLUGIN_ROOT}/lib/config.py                      # was /baton-setup run, can the config file be read, output language
ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/skills/{handoff,driftmap,baton-setup,relay,ontology} 2>/dev/null   # personal skills with the plugin's skill names, old one (ontology) included
```

Run the `reporoot.py` and `config.py` lines exactly as written (pre-approved, read only). Claude Code fills in the plugin path when it
loads this file; the plugin-root variable is not set in the shell, so don't replace the path with a shell variable.
Don't answer each item only with works / doesn't work. When something doesn't work, write **what it stops from
working**.
If the `skills/` line prints a folder, warn about it: the plugin's skills are named `handoff`, `driftmap`,
`baton-setup` and `relay` (`driftmap` was `ontology` before), and a personal skill with one of these names can hide the plugin's one, so "write a handoff" or "build a concept
map" runs that personal copy (often an older one) instead. Recommend moving the folder out of `skills/` (for example to
`~/.claude/skills-backup/`); don't move it yourself. No output means none of those folders exists.
No config file means the thresholds are the author's defaults (recommend `/baton-setup`). If it exists but can't be
read, the hooks run without it: have the user fix or delete it.
Report the output language and where it came from, as the last line of `config.py` prints it: the `BATON_LANG`
environment variable, `BATON_LANG` in the config file, the locale (`LC_ALL`, `LC_MESSAGES`, `LANG`), the macOS
language list (`AppleLanguages`, only when no locale variable is set), or the default (English). To change it, set `BATON_LANG` to `ko`, `en` or `auto`, as an environment variable or with
`/baton-setup` (`python3 ${CLAUDE_PLUGIN_ROOT}/lib/setup_scan.py apply --global --set BATON_LANG=…`, which asks before
it writes).
