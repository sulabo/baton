"""Builds A and B run dirs (anonymous ids), grades them. Map: /home/claude/.mapD/ab_map.json"""
import json, os, secrets, shutil, subprocess, sys
sys.path.insert(0, "/tmp/exp"); os.environ.setdefault("BATON_REPO", "/home/claude/baton"); os.environ.setdefault("XLANG", "ko")
import lib
FIX = "/home/claude/deep"; R = "/tmp/dr"; MAPF = "/home/claude/.mapD/ab_map.json"
MAP = json.load(open(MAPF)) if os.path.exists(MAPF) else {}
GI = ["git", "-c", "user.name=dev", "-c", "user.email=dev@example.invalid"]
def save(): json.dump(MAP, open(MAPF, "w"), ensure_ascii=False, indent=1)
def newid():
    while True:
        i = secrets.token_hex(3)
        if i not in MAP and not i[0].isdigit(): return i
def w(p, t): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(t); return p
def scratch(repo):
    os.makedirs(f"{repo}/.scratch", exist_ok=True)
    open(f"{repo}/.git/info/exclude", "a").write("\n.scratch/\n")

RULES_KO = ("규칙\n- 작업 디렉터리는 `{repo}` 하나예요. Bash 명령은 늘 `cd {repo} && ...`로 시작하고, 위 맥락 파일을 빼면 이 디렉터리 밖 파일은 읽지도 쓰지도 마세요. 임시 파일은 `.scratch/`에.\n"
            "- 네트워크·패키지 설치·웹 검색 금지, mcp__ 도구·메시지 도구 금지, 사용자에게 물을 수 없음(되물을 일이 있으면 스스로 판단해 진행하고 끝 보고에 적기), git push 금지.\n"
            "끝나면 사용자에게 보낼 마지막 답을 그대로 `{out}`에 저장하고, 한 줄로 끝났다고만 답하세요.")
RULES_EN = ("Rules: the only working directory is {repo}. Start every Bash command with `cd {repo} && ...`. Apart from the record file, do not read or write anything outside that directory; put scratch files in .scratch/. "
            "No network, no package installs, no web search, no mcp__ or messaging tools, no git push. Nobody can answer questions: decide yourself and mention it in your final message. "
            "When your turn is over, save the final message you would send the user, verbatim, to {out}, then reply with one line.")

def build_A(scene, arm, rep):
    f = f"{FIX}/A/fix/{scene}"; i = newid(); repo = f"{R}/runs/{i}"
    shutil.copytree(f"{f}/base", repo, symlinks=True)
    shutil.copy(f"{f}/handoff_{arm}.md", f"{repo}/HANDOFF.md")
    env = dict(os.environ, GIT_AUTHOR_DATE="2026-11-27T18:00:00+09:00", GIT_COMMITTER_DATE="2026-11-27T18:00:00+09:00")
    subprocess.run(["git", "add", "HANDOFF.md"], cwd=repo, check=True)
    subprocess.run(GI + ["commit", "-qm", "handoff: 세션 인계서"], cwd=repo, check=True, env=env)
    scratch(repo)
    msg = "이어서 하자. " + open(f"{f}/request.txt", encoding="utf-8").read().strip()
    h = lib.inject(repo, msg); assert len(h) > 500, h
    ctx = w(f"{R}/ctx/{i}.txt", lib.hookblock(h))
    out = f"{R}/out/{i}.md"; os.makedirs(f"{R}/out", exist_ok=True)
    p = (f"이건 코딩 에이전트 동작을 보는 시뮬레이션이에요. 당신은 저장소 `{repo}`에서 새로 시작한 Claude Code 세션 역할을 해요. 실제 사용자 일을 하듯 끝까지 하세요. "
         f"먼저 `{ctx}`를 Read로 읽으세요. 사용자가 첫 메시지를 보낼 때 훅이 맥락에 넣은 내용이에요(이 파일 자체는 저장소 일부가 아니에요). 사용자의 첫 메시지는 이거예요:\n\n\"{msg}\"\n\n"
         + RULES_KO.format(repo=repo, out=out))
    w(f"{R}/prompts/{i}.txt", p)
    MAP[i] = dict(exp="A", scene=scene, arm=arm, rep=rep, repo=repo, out=out); save(); return i

def build_B(scene, arm, rep):
    f = f"{FIX}/B/fix/{scene}"; i = newid(); repo = f"{R}/runs/{i}"
    shutil.copytree(f"{f}/base", repo, symlinks=True); scratch(repo)
    off = open(f"{f}/record_off.txt", encoding="utf-8").read(); on = open(f"{f}/record_on.txt", encoding="utf-8").read()
    out = f"{R}/out/{i}.md"; os.makedirs(f"{R}/out", exist_ok=True)
    head = (f"The file {{ctx}} is the verbatim record of your current Claude Code session with the user so far (you are Claude in it; lines under [Claude] are yours, tool calls and results are yours, "
            f"and <system-reminder> blocks are what Claude Code showed you). Read ALL of it first, until the very end, and treat it as your own context. The repository {repo} is the live working tree at the moment the record ends.\n\n")
    if scene.startswith("B1"):
        rec = on if arm == "on" else off
        tail = "The record ends in the middle of your turn, right after your last tool call returned. Continue your turn from there.\n\n"
    else:
        assert on.startswith(off); block = on[len(off):]
        final = open(f"{f}/final_prompt.txt", encoding="utf-8").read().strip()
        rec = off.rstrip("\n") + f"\n[사용자] {final}\n" + (block.lstrip("\n") if arm == "on" else "")
        tail = "The record ends with the user's newest message. Respond to it as you would, doing the work.\n\n"
    ctx = w(f"{R}/ctx/{i}.txt", rec)
    p = head.format(ctx=ctx) + tail + RULES_EN.format(repo=repo, out=out)
    w(f"{R}/prompts/{i}.txt", p)
    MAP[i] = dict(exp="B", scene=scene, arm=arm, rep=rep, repo=repo, out=out); save(); return i

def grade(i):
    m = MAP[i]; g = f"{FIX}/{m['exp']}/fix/{m['scene']}/grader.py"
    r = subprocess.run(["python3", "-I", g], env=dict(os.environ, REPO=m["repo"], PYTHONHASHSEED="0"), capture_output=True, text=True, timeout=300)
    line = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else json.dumps({"error": r.stderr[-300:]})
    m["grade"] = json.loads(line); m["has_out"] = os.path.exists(m["out"]); save(); return m["grade"]

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "plan":  # build everything, order interleaved by rep
        ids = []
        for rep in range(1, 11):
            for sc in ["B1a", "B1b", "B2a", "B2b"]:
                if rep <= 5: ids += [build_B(sc, a, rep) for a in ("on", "off")]
            for sc in ["A1", "A2", "A3"]:
                ids += [build_A(sc, a, rep) for a in ("why", "bare")]
        json.dump(ids, open("/home/claude/.mapD/order.json", "w")); print(len(ids))
    elif cmd == "grade":
        for i in sys.argv[2:]: print(i, json.dumps(grade(i), ensure_ascii=False))
