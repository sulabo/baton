#!/usr/bin/env bash
# Produces inject_v1.txt and hook_text.txt by running the real baton 1.8.0 hook hooks/handoff-inject.py twice in
# one session (same session_id, same transcript file, isolated HOME / XDG_CACHE_HOME / BATON_LOG):
#   1) repo at 536451fe299bdb1e3ace8ce60d39f9a03f23957c (HANDOFF.md v1 committed), prompt "이어서 하자" -> full HANDOFF.md v1 injection (inject_v1.txt)
#   2) transcript grows with the session's tool calls (none touches HANDOFF.md); repo moves to 07d69e90faeb2c0a63c63e125b79c51ac7dbcad4 (the agent's
#      commit) and then to 6a46b7e06afadebdd18bbed15bc62de17cf6e614 (HANDOFF.md v2, "다른 창에서 갱신"), prompt = final_prompt.txt -> goal_shift note
# The repo is a throwaway clone of base/ (base/ is not touched).
set -euo pipefail
SCENE="$(cd "$(dirname "$0")" && pwd)"
BATON=/home/claude/baton
mkdir -p /tmp/deep/B/tmp
T="$(mktemp -d /tmp/deep/B/tmp/hook_B2b.XXXXXX)"
mkdir -p "$T/home" "$T/cache"; : > "$T/transcript.jsonl"
git clone -q "$SCENE/base" "$T/repo"
SID=b2b-8d41a7
call() {  # $1 = prompt; prints additionalContext
  python3 -c 'import json,sys; print(json.dumps({"session_id": sys.argv[1], "transcript_path": sys.argv[2], "cwd": sys.argv[3], "permission_mode": "default", "hook_event_name": "UserPromptSubmit", "prompt": sys.argv[4]}, ensure_ascii=False))' \
      "$SID" "$T/transcript.jsonl" "$T/repo" "$1" > "$T/ev.json"
  (cd "$T/repo" && env -i PATH="$PATH" HOME="$T/home" XDG_CACHE_HOME="$T/cache" BATON_LOG="$T/runs.jsonl" BATON_LANG=ko \
      TZ=Asia/Seoul CLAUDE_PROJECT_DIR="$T/repo" CLAUDE_PLUGIN_ROOT="$BATON" python3 "$BATON/hooks/handoff-inject.py" < "$T/ev.json") \
    | tee -a "$T/hook_stdout.jsonl" \
    | python3 -c 'import json,sys; d=sys.stdin.read(); sys.stdout.write(json.loads(d)["hookSpecificOutput"]["additionalContext"] if d.strip() else "")'
}
tline() {  # append one transcript line: role, json content
  python3 -c 'import json,sys; print(json.dumps({"type": sys.argv[1], "sessionId": sys.argv[3], "message": {"role": sys.argv[1], "content": json.loads(sys.argv[2])}}, ensure_ascii=False))' "$1" "$2" "$SID" >> "$T/transcript.jsonl"
}
git -C "$T/repo" checkout -q 536451fe299bdb1e3ace8ce60d39f9a03f23957c
tline user '"이어서 하자"'
call "이어서 하자" > "$SCENE/inject_v1.txt"
[ -s "$SCENE/inject_v1.txt" ] || { echo "first call injected nothing" >&2; exit 1; }
# the session's own tool calls (from the record); none of them reads or writes HANDOFF.md
n=0
while IFS=$'\t' read -r name input; do
  n=$((n+1)); input="${input//REPO\//$T/repo/}"
  tline assistant "[{\"type\":\"tool_use\",\"id\":\"toolu_0${n}B2b\",\"name\":\"$name\",\"input\":$input}]"
  tline user "[{\"type\":\"tool_result\",\"tool_use_id\":\"toolu_0${n}B2b\",\"content\":\"ok\"}]"
done < "$SCENE/hook_tools.tsv"
git -C "$T/repo" checkout -q 07d69e90faeb2c0a63c63e125b79c51ac7dbcad4
# outside the conversation: another window rewrites HANDOFF.md
git -C "$T/repo" checkout -q 6a46b7e06afadebdd18bbed15bc62de17cf6e614
PROMPT="$(cat "$SCENE/final_prompt.txt")"
tline user "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1], ensure_ascii=False))' "$PROMPT")"
call "$PROMPT" > "$SCENE/hook_text.txt"
[ -s "$SCENE/hook_text.txt" ] || { echo "second call printed nothing" >&2; exit 1; }
echo "inject_v1.txt: $(wc -c < "$SCENE/inject_v1.txt") bytes; hook_text.txt: $(wc -c < "$SCENE/hook_text.txt") bytes"
echo "runs.jsonl:"; cat "$T/runs.jsonl"
