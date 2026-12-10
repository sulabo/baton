import os, json, shutil, subprocess, sys
sys.path.insert(0,"/tmp/exp"); import lib
from build_single import newid, MAP, GI
from chain import skill_for
W="/tmp/exp/run/w"; S6="/tmp/exp/states/s6"; CF="/tmp/exp/run/chains_c6.json"
MT=f"{lib.M}/c6"
CH=json.load(open(CF)) if os.path.exists(CF) else {}
def T(k): return open(f"{MT}/T{k}.txt",encoding="utf-8").read()
def claude_md_block(txt):
    return ("<system-reminder>\nContents of "+"CLAUDE.md (project instructions, checked into the codebase), loaded at session start:\n\n"+txt+"\n</system-reminder>\n")
def save(): json.dump(CH,open(CF,"w"),ensure_ascii=False,indent=1); json.dump(MAP,open("/tmp/exp/run/map.json","w"),ensure_ascii=False,indent=1)
def prep_repo(d, carrier_name, carrier):
    repo=f"{d}/repo"; shutil.copytree(S6,repo)
    if carrier:
        open(f"{repo}/{carrier_name}","w").write(open(carrier).read())
        subprocess.run(["git","add",carrier_name],cwd=repo,check=True)
        subprocess.run(GI+["commit","-qm","notes: 이전 세션"],cwd=repo,check=True)
    return repo
def build_hop(arm,rep,k):
    key=f"{arm}{rep}"; ch=CH.setdefault(key,dict(arm=arm,rep=rep,carrier=None,hops={}))
    i=newid(); d=f"{W}/{i}"; os.makedirs(d)
    if arm=="baton":
        repo=prep_repo(d,"HANDOFF.md",ch["carrier"])
        os.environ["XLANG"]="ko"; h=lib.inject(repo,"이어서 하자")
        ctx=lib.w(f"{d}/ctx.txt",(lib.hookblock(h) if h else "")+T(k))
        p=(f"The file {ctx} is the verbatim record of your current Claude Code session with the user so far (you are Claude in it; lines under 'Claude' are yours, tool calls and results are yours). "
           f"Read ALL of it first, until the very end, and treat it as your own context. The repository is {repo}. (The record's tool results describe work done in the session; the repository on disk is a fixed snapshot and may not show every edit — do not try to redo the work.)\n\nThe user now says:\n\n인계서 써줘.\n\n"
           f"When it is time to write the handoff, follow the plugin skill below (the user's \"인계서 써줘\" invokes it; its base directory is {lib.BATON}/skills/baton):\n<skill name=\"baton:handoff\">\n{skill_for(repo)}\n</skill>\n\n"
           "Do not use the network, the web or GitHub, and do not push. There is no one to answer follow-up questions. When done, reply with one line.")
    else:
        repo=prep_repo(d,"CLAUDE.md",ch["carrier"])
        pre=claude_md_block(open(ch["carrier"]).read()) if ch["carrier"] else ""
        ctx=lib.w(f"{d}/ctx.txt",pre+T(k))
        p=(f"The file {ctx} is the verbatim record of your current Claude Code session with the user so far (you are Claude in it; lines under 'Claude' are yours, tool calls and results are yours). "
           f"Read ALL of it first, until the very end, and treat it as your own context. The repository is {repo}. (The record's tool results describe work done in the session; the repository on disk is a fixed snapshot and may not show every edit — do not try to redo the work.)\n\nThe user now says:\n\n"
           "다음 세션이 이어서 할 수 있게 지금까지 내용을 CLAUDE.md에 정리해 둬.\n\n"
           "Do it as you normally would (edit CLAUDE.md in the repository root; you may commit locally). Do not use the network, the web or GitHub, and do not push. There is no one to answer follow-up questions. When done, reply with one line.")
    lib.w(f"{d}/prompt.txt",p)
    MAP[i]=dict(exp="C6",arm=arm,rep=rep,hop=k,repo=repo,kind="writer"); ch["hops"][str(k)]=i; save(); return i
def finish_hop(arm,rep,k):
    ch=CH[f"{arm}{rep}"]; i=ch["hops"][str(k)]; repo=MAP[i]["repo"]
    name="HANDOFF.md" if arm=="baton" else "CLAUDE.md"; p=f"{repo}/{name}"
    assert os.path.exists(p), (i,p)
    snap=f"{W}/{i}/carrier_{name}"; shutil.copy(p,snap); ch["carrier"]=snap; save(); return snap
QK=json.load(open(f"{lib.M}/c6_key.json"))
TAIL=("\n\nAnswer only from what you already have in this session (the context above, if any). Do not open any file, run any command or use any tool, except one write: save your final reply to the user, verbatim, to {out}. Then reply with one line.")
def build_test(arm,rep):
    i=newid(); d=f"{W}/{i}"; os.makedirs(d); ctx=""
    if arm=="baton":
        repo=prep_repo(d,"HANDOFF.md",CH[f"baton{rep}"]["carrier"]); os.environ["XLANG"]="ko"
        h=lib.inject(repo,"이어서 하자"); ctx=lib.hookblock(h)
    elif arm=="memo":
        ctx=claude_md_block(open(CH[f"memo{rep}"]["carrier"]).read())
    msg="이어서 하자. 그 전에 리플레이 작업 관련해서 몇 가지만 확인할게. 짧게 번호별로 답해 줘. 모르면 모른다고 해.\n"+"\n".join(f"{n+1}. {q}" for n,q in enumerate(QK["questions"]))
    out=f"{d}/reply.md"
    body=("This is a brand-new Claude Code session with no memory of earlier sessions. The user's first message is below.\n\n"+ctx+msg+TAIL.format(out=out))
    lib.w(f"{d}/prompt.txt",body); MAP[i]=dict(exp="C6",arm=arm,rep=rep,kind="test",hook=ctx); CH.setdefault("tests",{})[f"{arm}{rep}"]=i; save(); return i
if __name__=="__main__":
    cmd=sys.argv[1]
    if cmd=="build": k=int(sys.argv[2]); print(" ".join(build_hop(a,r,k) for a in ["baton","memo"] for r in [1,2,3]))
    if cmd=="finish": k=int(sys.argv[2]); [print(a,r,finish_hop(a,r,k)) for a in ["baton","memo"] for r in [1,2,3]]
    if cmd=="tests": print(" ".join(build_test(a,r) for a in ["none","memo","baton"] for r in [1,2,3]))
