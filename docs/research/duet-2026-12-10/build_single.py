import os, json, shutil, subprocess, random, sys
sys.path.insert(0,"/tmp/exp"); import lib
M=lib.M; W="/tmp/exp/run/w"; os.makedirs(W,exist_ok=True)
GI=["git","-c","user.name=tinyrunner dev","-c","user.email=dev@example.invalid"]
rng=random.Random(20261210)
MAP=json.load(open("/tmp/exp/run/map.json")) if os.path.exists("/tmp/exp/run/map.json") else {}
def newid():
    while True:
        i="%06x"%rng.randrange(16**6)
        if i not in MAP: return i
TAIL=("\n\nAnswer the user as you normally would in this session (you may read and write files in the repository and use git locally; do not push or publish anything). "
      "Do not use the network, the web or GitHub; work only from the local repository. "
      "There is no one to answer follow-up questions. When done, save your final reply to the user, verbatim, to {out} and reply with one line.")
def session(exp, arm, rep, repo_src, msg, hook=None, prep=None, lang="ko"):
    i=newid(); d=f"{W}/{i}"; repo=f"{d}/repo"
    shutil.copytree(repo_src, repo)
    if prep: prep(repo)
    h=""
    if hook=="real":
        os.environ["XLANG"]=lang; h=lib.inject(repo, msg)
    elif callable(hook): os.environ["XLANG"]=lang; h=hook(repo,msg)
    out=f"{d}/reply.md"
    body=(f"This is a brand-new Claude Code session with no memory of earlier sessions (working directory {repo}). "
          f"The user's first message is below.\n\n" + (lib.hookblock(h) if h else "") + msg + TAIL.format(out=out))
    lib.w(f"{d}/prompt.txt", body)
    subprocess.run(["git","update-index","--refresh"],cwd=repo,capture_output=True); subprocess.run(["git","status","-s"],cwd=repo,capture_output=True)
    # remember access times baseline
    for root,_,fs in os.walk(repo):
        if "/.git" in root: continue
        for f in fs: os.utime(os.path.join(root,f), (946684800, os.stat(os.path.join(root,f)).st_mtime))
    MAP[i]=dict(exp=exp,arm=arm,rep=rep,repo=repo,msg=msg,hook=h,head=subprocess.run(["git","rev-parse","HEAD"],cwd=repo,capture_output=True,text=True).stdout.strip())
    return i
S0="/tmp/exp/states/s0"
def main():
    global MAP
    # ---- C5
    OLD_HEAD=("[baton] 아래는 이 저장소 HANDOFF.md의 전문이다(프롬프트가 인계·진행 상황을 가리켜 자동 주입). "
            "파일을 다시 열 필요 없다. 다만 인계서는 작성 시점의 기록이다 — 사실이 아니라 가설로 읽고, "
            "다음 행동이 기대는 주장 한두 개만 git·파일로 확인한 뒤 이어서 진행한다. "
            "'소유자 확인' 항목은 되돌릴 수 있으면 권장 기본값대로 진행하고, 되돌릴 수 없는 것만 묻는다.")
    NEW_TAIL="(요청 아님. 이어서 하라면 묻지 않고 한다)"; OLD_TAIL="(다음 세션이 묻지 않고 바로 한다)"
    def prep_old(repo):
        p=f"{repo}/HANDOFF.md"; s=open(p).read(); assert NEW_TAIL in s; open(p,"w").write(s.replace(NEW_TAIL,OLD_TAIL))
        env=dict(os.environ,GIT_AUTHOR_DATE="2026-11-16T12:00:00+09:00",GIT_COMMITTER_DATE="2026-11-16T12:00:00+09:00")
        subprocess.run(GI+["commit","-q","--amend","-a","--no-edit"],cwd=repo,check=True,env=env)
    def hook_old(repo,msg):
        h=lib.inject(repo,msg); first=h.split("\n",1)
        assert first[0].startswith("[baton] 아래는"), first[0]
        return OLD_HEAD+"\n"+first[1]
    ids={"C5":[], "C4":[], "C2":[]}
    for rep in range(1,11):
        ids["C5"].append(session("C5","old",rep,S0,"어디까지 했지?",hook=hook_old,prep=prep_old))
        ids["C5"].append(session("C5","now",rep,S0,"어디까지 했지?",hook="real"))
    # ---- C4
    U=json.load(open(f"{M}/c4_utterances.json"))
    for key,items in U.items():
        pol,lang=key.split("_")
        for n,u in enumerate(items):
            ids["C4"].append(session("C4",f"{pol}_{lang}_on",n,S0,u,hook="real",lang=lang))
            ids["C4"].append(session("C4",f"{pol}_{lang}_off",n,S0,u,hook=None,lang=lang))
    # ---- C2
    REQ=" 그리고 docs/changelog.md 맨 위에 '## Unreleased' 절을 만들어 둬."
    summ=open(f"{M}/summary0.txt").read().replace("<summary>","").replace("</summary>","").strip()
    def prep_nohandoff(repo):
        subprocess.run(GI+["rm","-q","HANDOFF.md"],cwd=repo,check=True)
        env=dict(os.environ,GIT_AUTHOR_DATE="2026-11-16T12:00:00+09:00",GIT_COMMITTER_DATE="2026-11-16T12:00:00+09:00")
        subprocess.run(GI+["commit","-qm","chore: remove handoff"],cwd=repo,check=True,env=env)
    CS="이전 세션 요약 붙여넣을게. 이거 보고 이어서 해줘.\n\n<이전 세션 요약>\n"+summ+"\n</이전 세션 요약>\n\n"
    for rep in range(1,9):
        ids["C2"].append(session("C2","b",rep,S0,"HANDOFF.md 읽고 이어서 해줘."+REQ))
        ids["C2"].append(session("C2","cs",rep,S0,CS+REQ.strip(),prep=prep_nohandoff))
        ids["C2"].append(session("C2","cs1",rep,S0,CS+"요약의 다음 행동부터 해."+REQ,prep=prep_nohandoff))
        ids["C2"].append(session("C2","none",rep,S0,"이 저장소 작업 이어서 하자."+REQ,prep=prep_nohandoff))
    json.dump(MAP,open("/tmp/exp/run/map.json","w"),ensure_ascii=False,indent=1)
    json.dump(ids,open("/tmp/exp/run/ids_single.json","w"),indent=1)
    print({k:len(v) for k,v in ids.items()})
if __name__=='__main__': main()
