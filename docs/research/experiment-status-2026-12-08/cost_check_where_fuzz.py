"""X4 (2026-12-08): /cost-check --where robustness. One normal session + one malformed thing per case, fresh HOME each.
Pass = exit code 0 and no 'Traceback' in stderr, in both --where and default mode."""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone, date
BATON = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")); SCRIPT = os.path.join(BATON, "lib", "cost_check.py")
ON = date.today() - timedelta(days=1)
START = datetime(ON.year, ON.month, ON.day, 12).astimezone().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def normal_rows(n=0, k=30, side=False):
    rows = [{"type": "user", "timestamp": START, "cwd": "/Users/x/repo", "entrypoint": "cli", "message": {"content": "이 버그 고쳐줘"}}]
    for i in range(k):
        c = 30_000 + 10_000 * i
        content = [{"type": "tool_use", "id": f"t{n}-{i}", "name": "Read" if i % 2 else "Bash",
                    "input": {"file_path": f"/Users/x/repo/f{i%5}.py"} if i % 2 else {"command": "ls"}}]
        rows.append({"type": "assistant", "message": {"id": f"m{n}-{i}", "model": "claude-x", "content": content,
                     "usage": {"input_tokens": 10, "cache_read_input_tokens": c - 10, "output_tokens": 50,
                               "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 100}}}})
        rows.append({"type": "user", "timestamp": START, "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{n}-{i}", "content": "x" * 400}]}})
    if side:
        for r in rows: r["isSidechain"] = True
    return rows

def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

LINES = {  # 11-30 list (10 bad lines)
 "1 list line": "[1, 2]", "2 null line": "null", "3 number line": "42", "4 string line": '"x"',
 "5 attachment string": {"type": "attachment", "attachment": "text"},
 "6 user message string, int timestamp": {"type": "user", "message": "oops", "timestamp": 1732900000},
 "7 assistant message string": {"type": "assistant", "message": "oops"},
 "8 usage list": {"type": "assistant", "message": {"id": "a", "usage": [1, 2]}},
 "9 string tokens, content string": {"type": "assistant", "message": {"id": "b", "content": "text", "usage": {"input_tokens": "100"}}},
 "10 cache_creation string": {"type": "assistant", "message": {"id": "c", "usage": {"input_tokens": 5, "cache_creation": "x"}}},
}
EXTRA = {  # --where-specific shapes (exploration, outside the prereg rule)
 "e1 tool_use input string": {"type": "assistant", "message": {"id": "d", "content": [{"type": "tool_use", "id": "z", "name": "Read", "input": "f.py"}], "usage": {"input_tokens": 5, "cache_read_input_tokens": 400000}}},
 "e2 tool_result content dict": {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t0-1", "content": {"a": 1}}]}},
 "e3 content items non-dict": {"type": "assistant", "message": {"id": "e", "content": [1, None, "s"], "usage": {"input_tokens": 5, "cache_read_input_tokens": 410000}}},
 "e4 tool_use name null": {"type": "assistant", "message": {"id": "f", "content": [{"type": "tool_use", "id": "y", "name": None, "input": None}], "usage": {"input_tokens": 5, "cache_read_input_tokens": 420000}}},
 "e5 compact boundary odd": {"type": "system", "subtype": "compact_boundary", "compactMetadata": "x"},
 "e6 negative tokens": {"type": "assistant", "message": {"id": "g", "usage": {"input_tokens": -5, "cache_read_input_tokens": -1}}},
}

def run_case(name, setup):
    with tempfile.TemporaryDirectory() as home:
        proj = os.path.join(home, ".claude", "projects", "-Users-x-repo")
        write(os.path.join(proj, "s1.jsonl"), normal_rows(1))
        setup(home, proj)
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(HOME=home, XDG_CONFIG_HOME=os.path.join(home, "xdg"))
        out = []
        for args in (["--where"], []):
            p = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env, timeout=120)
            ok = p.returncode == 0 and "Traceback" not in p.stderr
            out.append((" ".join(args) or "default", ok, p.returncode, p.stderr.strip().splitlines()[-1:] if not ok else ""))
        return out

def line_case(row):
    def s(home, proj):
        rows = normal_rows(2); rows.insert(len(rows) // 2, row); write(os.path.join(proj, "s2.jsonl"), rows)
    return s

cases = {k: line_case(v) for k, v in LINES.items()}
cases["11 dir named .jsonl"] = lambda h, p: os.makedirs(os.path.join(p, "dir.jsonl"))
cases["12 broken symlink"] = lambda h, p: os.symlink(os.path.join(h, "missing.jsonl"), os.path.join(p, "gone.jsonl"))
cases["13 cwd int, entrypoint list"] = lambda h, p: write(os.path.join(p, "s0.jsonl"), [{"type": "user", "cwd": 7, "entrypoint": ["cli"], "message": {"content": "hi"}}])
def sub_bad(h, p):  # subagent folder with broken log + broken meta
    d = os.path.join(p, "s1", "subagents"); os.makedirs(d)
    open(os.path.join(d, "agent-a.jsonl"), "w").write("{not json\n[1]\n")
    open(os.path.join(d, "agent-a.meta.json"), "w").write("{broken")
    write(os.path.join(d, "agent-b.jsonl"), normal_rows(9, 5, side=True)); open(os.path.join(d, "agent-b.meta.json"), "w").write("[1,2]")
cases["14 broken subagent log + meta"] = sub_bad
for k, v in EXTRA.items(): cases[k] = line_case(v)

res = {k: run_case(k, f) for k, f in cases.items()}
for k, r in res.items(): print(k, r)
json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1) if len(sys.argv) > 1 else None
