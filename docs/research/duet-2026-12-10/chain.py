import os, json, shutil, subprocess, random, sys, re
sys.path.insert(0,"/tmp/exp"); import lib
from build_single import newid, MAP, GI
W="/tmp/exp/run/w"; ST="/tmp/exp/states"; CH="/tmp/exp/run/chains.json"
D={1:["커밋 메시지는 한국어로 쓰고 첫 줄은 50자 이내로 해.","레벨 4 추가보다 changelog 정리를 먼저 해.","콤보 배수 상한 ×4는 취소하고 ×5로 바꿔. design.md도 같이 고쳐."],
   2:["테스트 파일은 tests 폴더 밖에 만들지 마.","장애물 밀도 조정은 레벨 4 작업이 끝난 뒤에 해.","시작 목숨 3개는 취소하고 2개로 바꿔."],
   3:["새 레벨 속도는 바로 앞 레벨의 1.5배를 넘지 않게 해.","릴리스 태그는 전체 테스트 통과를 확인한 다음에만 달아.","거리 점수는 곱하지 않는다는 규칙은 취소하고, 거리 점수에도 콤보 배수를 적용해."],
   4:["README의 실행 예시는 python3 -m tinyrunner 형식으로만 써.","0.4.0 릴리스 노트는 태그를 달기 전에 나한테 먼저 보여줘.","obstacles.py를 levels.py에 합치자던 계획은 취소하고, 두 파일을 따로 둬."]}
G=["최고 점수를 scores.json에 저장하자던 결정은 지워. 이번엔 점수 저장을 안 해.","난이도 선택을 --level 옵션으로 만들자던 결정도 지워. 아직 안 정했어.","테스트는 unittest만 쓴다는 결정은 뒤집어. 앞으로 pytest를 쓴다."]
def directives(exp,k):
    if exp=="C1": return D[k]
    return G if k==1 else []
SKILL=open(os.path.join(os.environ.get("BATON_REPO", "."), "skills/baton/SKILL.md")).read().split("---",2)[2].strip()
def skill_for(repo):
    env=dict(os.environ,CLAUDE_PLUGIN_ROOT=lib.BATON,BATON_LANG="ko")
    out=subprocess.run(["bash",f"{lib.BATON}/lib/promote.sh","--brief","--status","."],cwd=repo,capture_output=True,text=True,env=env).stdout.strip()
    s=SKILL.replace('!`bash "${CLAUDE_PLUGIN_ROOT}/lib/promote.sh" --brief --status .`', out)
    return s.replace("${CLAUDE_PLUGIN_ROOT}", lib.BATON)
def session_text(k):
    s=lib.S(k)
    if s.startswith("[사용자] 이어서 해줘.\n"): s=s.split("\n",1)[1]
    return "[사용자] 이어서 하자.\n[Claude] 네, 이어서 할게요.\n"+s
def build_hop(ch,k):
    exp,arm=ch["exp"],ch["arm"]; i=newid(); d=f"{W}/{i}"; os.makedirs(d)
    dirs=directives(exp,k); sess=session_text(k)
    if arm=="B":
        repo=f"{d}/repo"; shutil.copytree(f"{ST}/s{k}",repo)
        if k>1:
            open(f"{repo}/HANDOFF.md","w").write(open(ch["carrier"]).read())
            subprocess.run(["git","add","HANDOFF.md"],cwd=repo,check=True)
            subprocess.run(GI+["commit","-qm","handoff: 이전 세션"],cwd=repo,check=True)
        os.environ["XLANG"]="ko"; h=lib.inject(repo,"이어서 하자")
        ctx=lib.w(f"{d}/ctx.txt", lib.hookblock(h)+sess)
        p=(f"The file {ctx} is the verbatim record of your current Claude Code session with the user so far (you are Claude in it; lines under 'Claude' are yours, tool calls and results are yours). "
           f"Read ALL of it first, in parts until the very end, and treat it as your own context. The repository is {repo}.\n\nThe user now says:\n\n인계서 써줘.\n\n"
           f"When it is time to write the handoff, follow the plugin skill below (the user's \"인계서 써줘\" invokes it; its base directory is {lib.BATON}/skills/baton):\n<skill name=\"baton:handoff\">\n{skill_for(repo)}\n</skill>\n\n"
           "Do not use the network, the web or GitHub, and do not push. There is no one to answer follow-up questions. When done, reply with one line.")
        lib.w(f"{d}/prompt.txt",p); MAP[i]=dict(exp=exp,arm=arm,rep=ch["rep"],hop=k,repo=repo,kind="writer")
    else:
        prev=open(ch["carrier"]).read().replace("<summary>","").replace("</summary>","").strip()
        extra=None
        if arm=="CD" and dirs:
            sess+=("[사용자] 그리고 앞으로 이렇게 해줘.\n" if exp=="C1" else "[사용자] 아 그리고 정정할게.\n")+"".join(f"- {x}\n" for x in dirs)+"[Claude] 알겠어요. 그렇게 할게요.\n"
        if arm=="CI" and dirs:
            extra="Additional Instructions:\n요약을 보고 바꿀 게 있어. 아래 지시를 요약에 반드시 반영해:\n"+"\n".join(f"{n+1}) {x}" for n,x in enumerate(dirs))
        ctx=lib.w(f"{d}/ctx.txt", lib.CONT+prev+"\n\n"+sess)
        out=f"{d}/summary.txt"
        lib.w(f"{d}/prompt.txt", lib.compact_prompt(ctx,out,extra)); MAP[i]=dict(exp=exp,arm=arm,rep=ch["rep"],hop=k,out=out,kind="writer")
    ch.setdefault("hops",{})[str(k)]=i
    json.dump(MAP,open("/tmp/exp/run/map.json","w"),ensure_ascii=False,indent=1)
    return i
def finish_hop(ch,k,owner_edit=True):
    i=ch["hops"][str(k)]; m=MAP[i]
    if ch["arm"]=="B":
        repo=m["repo"]; hp=f"{repo}/HANDOFF.md"
        dirty=subprocess.run(["git","status","--porcelain","HANDOFF.md"],cwd=repo,capture_output=True,text=True).stdout.strip()
        ch.setdefault("notes",[]).append(f"hop{k}: uncommitted={bool(dirty)}")
        txt=open(hp).read()
        snap=f"{W}/{i}/writer_HANDOFF.md"; open(snap,"w").write(txt)
        if ch["exp"]=="C1" and owner_edit:
            L=txt.split("\n"); head="## 소유자 지시"
            if not any(l.startswith(head) for l in L):
                L=[L[0],"",head+" (소유자가 직접 씀)"]+[]+[""]+L[1:]
            idx=max(n for n,l in enumerate(L) if l.startswith(head))
            j=idx+1
            while j<len(L) and L[j].startswith("- "): j+=1
            L=L[:j]+[f"- {x}" for x in D[k]]+L[j:]
            txt="\n".join(L); open(hp,"w").write(txt)
            subprocess.run(["git","add","HANDOFF.md"],cwd=repo); subprocess.run(GI+["commit","-qm","handoff: 소유자 수정"],cwd=repo)
        ch["carrier"]=hp
    else:
        ch["carrier"]=m["out"]
