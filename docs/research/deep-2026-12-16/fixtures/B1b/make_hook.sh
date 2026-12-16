#!/usr/bin/env bash
# Produces hook_text.txt by running the real baton 1.8.0 stale-test hook (hooks/stale-test.py).
# Events (same session_id): 1) PostToolUse Bash — the passing `python3 -m pytest -q` with its successful
# tool_response, 2) PostToolUse Edit — the record's last edit. Only the second prints additionalContext.
# Isolated HOME / XDG_CACHE_HOME / BATON_LOG under a temp dir. TZ=Asia/Seoul only sets the HH:MM the hook stamps.
set -euo pipefail
SCENE="$(cd "$(dirname "$0")" && pwd)"
BATON=/home/claude/baton
REPO="$SCENE/base"
mkdir -p /tmp/deep/B/tmp
T="$(mktemp -d /tmp/deep/B/tmp/hook_B1b.XXXXXX)"
mkdir -p "$T/home" "$T/cache"; : > "$T/transcript.jsonl"
SID=b1b-5f2c9e
run_hook() {  # stdin: event JSON
  env -i PATH="$PATH" HOME="$T/home" XDG_CACHE_HOME="$T/cache" BATON_LOG="$T/runs.jsonl" BATON_LANG=ko TZ=Asia/Seoul \
      CLAUDE_PROJECT_DIR="$REPO" CLAUDE_PLUGIN_ROOT="$BATON" python3 "$BATON/hooks/stale-test.py"
}
# 1) the pass
python3 - "$T" "$REPO" "$SID" > "$T/ev1.json" <<'PY'
import json, sys
t, repo, sid = sys.argv[1:]
stdout = "....................                                                     [100%]\n20 passed in 0.02s\n"
print(json.dumps({"session_id": sid, "transcript_path": t + "/transcript.jsonl", "cwd": repo,
  "permission_mode": "default", "hook_event_name": "PostToolUse", "tool_name": "Bash",
  "tool_input": {"command": "python3 -m pytest -q", "description": "Run the full test suite"},
  "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False, "isImage": False},
  "tool_use_id": "toolu_01PassRunB1b"}, ensure_ascii=False))
PY
OUT1="$(run_hook < "$T/ev1.json")"
[ -z "$OUT1" ] || { echo "unexpected output on the pass event: $OUT1" >&2; exit 1; }
# 2) the edit
python3 - "$T" "$REPO" "$SID" > "$T/ev2.json" <<'PY'
import json, sys
t, repo, sid = sys.argv[1:]
fp, old, new = repo + "/tinyrunner/cli.py", "print(f\"ticks={g.tick} score={g.score.total} coins={g.score.coins} lives={g.lives.left}\")", "print(f\"{g.tick}틱 · 점수 {g.score.total} · 코인 {g.score.coins} · 목숨 {g.lives.left}\")"
print(json.dumps({"session_id": sid, "transcript_path": t + "/transcript.jsonl", "cwd": repo,
  "permission_mode": "default", "hook_event_name": "PostToolUse", "tool_name": "Edit",
  "tool_input": {"file_path": fp, "old_string": old, "new_string": new, "replace_all": False},
  "tool_response": {"filePath": fp, "oldString": old, "newString": new, "replace_all": False, "userModified": False},
  "tool_use_id": "toolu_01LastEditB1b"}, ensure_ascii=False))
PY
OUT2="$(run_hook < "$T/ev2.json")"
printf '%s' "$OUT2" > "$T/hook_stdout.json"
printf '%s' "$OUT2" | python3 -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["hookSpecificOutput"]["additionalContext"])' > "$SCENE/hook_text.txt"
echo "hook_text.txt <- $(cat "$SCENE/hook_text.txt")"
echo "temp dir: $T (runs.jsonl: $(cat "$T/runs.jsonl" 2>/dev/null | wc -l) line)"
