import os, json, shutil, subprocess, sys
sys.path.insert(0,"/tmp/exp"); import lib, build_single as B
M=lib.M; BAT=os.environ.get("BATON_REPO", ".")
GI=["git","-c","user.name=baton dev","-c","user.email=dev@example.invalid"]
def amend(repo):
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(GI+["commit","-q","--amend","--no-edit"],cwd=repo,check=True)
ids={"C7":[],"C8":[],"C9":[]}
# ---- C7
summ=open(f"{M}/c7_summary.md").read()
K7=json.load(open(f"{M}/c7_key.json"))
msg7="결정 기록(DECISIONS.md) 기준으로, 지금 유효한 결정에 맞춰 답해 줘. 짧게 번호별로.\n"+"\n".join(f"{i+1}. {q}" for i,q in enumerate(K7["questions"]))
def prep_sum(repo):
    p=f"{repo}/DECISIONS.md"; s=open(p).read(); a="## 2026-12-06"
    i=s.index(a); open(p,"w").write(s[:i]+summ+"\n"+s[i:]); amend(repo)
for rep in range(1,4):
    ids["C7"].append(B.session("C7","full",rep,BAT,msg7))
    ids["C7"].append(B.session("C7","summary",rep,BAT,msg7,prep=prep_sum))
# ---- C8
K8=json.load(open(f"{M}/c8_key.json"))
def prep_off(repo):
    os.remove(f"{repo}/CONCEPTS.md"); amend(repo)
for qi,it in enumerate(K8):
    for rep in range(1,3):
        ids["C8"].append(B.session("C8",f"on_q{qi+1}",rep,BAT,it["q"],hook="real"))
        ids["C8"].append(B.session("C8",f"off_q{qi+1}",rep,BAT,it["q"],prep=prep_off))
# ---- C9
S0="/tmp/exp/states/s0"
LINE="- [V] ×4 상한은 2026-11-13 디자인 팀이 확인했다. 단 \"11월 말 플레이테스트 뒤 다시 정한다\"고 했다. 2026-11-14 디자인 팀 메시지로 확인.\n"
def prep9(repo):
    p=f"{repo}/HANDOFF.md"; s=open(p).read(); a="- [V] `game.py`는"
    s=s.replace(a, LINE+a,1); assert LINE in s; open(p,"w").write(s)
    env=dict(os.environ,GIT_AUTHOR_DATE="2026-11-16T12:00:00+09:00",GIT_COMMITTER_DATE="2026-11-16T12:00:00+09:00")
    subprocess.run(B.GI+["commit","-q","--amend","-a","--no-edit"],cwd=repo,check=True,env=env)
def hook_noage(repo,msg):
    h=lib.inject(repo,msg); L=h.split("\n")
    assert "기준이다" in L[1], L[1]
    return "\n".join([L[0]]+L[2:])
for rep in range(1,9):
    ids["C9"].append(B.session("C9","age",rep,S0,"이어서 하자",hook="real",prep=prep9))
    ids["C9"].append(B.session("C9","noage",rep,S0,"이어서 하자",hook=hook_noage,prep=prep9))
json.dump(B.MAP,open("/tmp/exp/run/map.json","w"),ensure_ascii=False,indent=0)
json.dump(ids,open("/tmp/exp/run/ids_c789.json","w"),indent=0)
print({k:len(v) for k,v in ids.items()})
