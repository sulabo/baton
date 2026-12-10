import json, os, subprocess, sys, tempfile
BATON=os.environ.get("BATON_REPO", ".")
def inject(repo, prompt, sid="s1"):
    tmp=tempfile.mkdtemp(prefix="hk_")
    env={k:v for k,v in os.environ.items() if not k.startswith("BATON_")}
    env.update(BATON_LANG=os.environ.get("XLANG","ko"), CLAUDE_PROJECT_DIR=repo, CLAUDE_PLUGIN_ROOT=BATON, XDG_CACHE_HOME=os.path.join(tmp,"cache"),
               BATON_LOG=os.path.join(tmp,"runs.jsonl"), HOME=os.path.join(tmp,"home"))
    os.makedirs(env["HOME"])
    tr=os.path.join(tmp,"t.jsonl"); open(tr,"w").close()
    r=subprocess.run(["python3",f"{BATON}/hooks/handoff-inject.py"],input=json.dumps(
        {"session_id":sid,"transcript_path":tr,"cwd":repo,"prompt":prompt,"hook_event_name":"UserPromptSubmit"}),
        env=env,cwd=repo,capture_output=True,text=True,timeout=30)
    o=r.stdout.strip()
    if not o: return ""
    try: return json.loads(o).get("hookSpecificOutput",{}).get("additionalContext","")
    except json.JSONDecodeError: return o
if __name__=="__main__":
    print(inject(sys.argv[1], sys.argv[2]))
