"""X2 (2026-12-08): 첫 사용 말투 240개(D1–D3)를 hooks/handoff-inject.py에 한 번씩 넣어 전체 주입·한 줄 안내·아무것도 없음을 센다.
사용: python3 trigger_pointer_replay.py <baton 저장소> <baton-demo 저장소> <이 폴더> <놓친 양성 저장 경로>"""
import json, os, shutil, subprocess, sys, tempfile, collections
BATON, DEMO, DDIR = (os.path.abspath(a) for a in sys.argv[1:4])
tmp = tempfile.mkdtemp(prefix="x2_"); repo = os.path.join(tmp, "repo")
shutil.copytree(os.path.join(DEMO, "toy-src"), repo)
subprocess.run(["git","init","-q"],cwd=repo); subprocess.run(["git","add","-A"],cwd=repo)
subprocess.run(["git","-c","user.name=x","-c","user.email=x@x","commit","-qm","init"],cwd=repo)
body = [l for l in open(os.path.join(repo,"HANDOFF.md"),encoding="utf-8").read().splitlines() if len(l)>25][3]
env = {k:v for k,v in os.environ.items() if not k.startswith("BATON_")}
env.update(CLAUDE_PROJECT_DIR=repo, CLAUDE_PLUGIN_ROOT=BATON, XDG_CACHE_HOME=os.path.join(tmp,"cache"),
           BATON_LOG=os.path.join(tmp,"runs.jsonl"), HOME=os.path.join(tmp,"home"))
os.makedirs(env["HOME"])
def run(prompt, i):
    tr = os.path.join(tmp, f"t{i}.jsonl"); open(tr,"w").close()
    r = subprocess.run(["python3", f"{BATON}/hooks/handoff-inject.py"], input=json.dumps(
        {"session_id": f"s{i}", "transcript_path": tr, "cwd": repo, "prompt": prompt, "hook_event_name":"UserPromptSubmit"}),
        env=env, cwd=repo, capture_output=True, text=True, timeout=30)
    o = r.stdout.strip()
    try: c = json.loads(o).get("hookSpecificOutput",{}).get("additionalContext","") if o else ""
    except json.JSONDecodeError: c = o
    if body in c: return "full"
    if "HANDOFF.md" in c and len(c) < 600: return "pointer"
    return "none" if "HANDOFF" not in c else "other"
res = collections.defaultdict(collections.Counter); i=0; miss=[]
for f in ["corpus_D1.json","corpus_D2.json","corpus_D3.json"]:
    d = json.load(open(os.path.join(DDIR,f),encoding="utf-8"))
    for pol in ("positive","negative"):
        for lang, items in d[pol].items():
            for p in items:
                i+=1; k=run(p,i); res[(pol,lang)][k]+=1
                if pol=="positive" and k!="full": miss.append((lang,p,k))
for k,v in sorted(res.items()): print(k, dict(v), sum(v.values()))
json.dump(miss, open(sys.argv[4],"w"), ensure_ascii=False, indent=0)
print("missed positives saved", len(miss))
shutil.rmtree(tmp, ignore_errors=True)
