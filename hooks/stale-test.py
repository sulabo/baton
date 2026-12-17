#!/usr/bin/env python3
"""PostToolUse 훅(Bash·Write·Edit·MultiEdit·NotebookEdit 뒤). 테스트가 통과한 뒤 파일을 고치면, 그 통과는 고치기 전 결과라고
모델에게 한 줄 알린다. 사람 화면에는 안 보인다(additionalContext). 같은 대화 안에서 낡은 근거를 현재 판단에서 빼는 첫 장면이다
(`코덱스 바톤의 미래.md` "같은 대화 안에서도 컨텍스트를 갱신해요" — 아까 테스트가 통과했어도 그 뒤 고쳤다면 "수정 뒤 재검증 필요").

통과 = 테스트 명령(is_test)이 PostToolUse로 온 것. 0이 아닌 코드로 끝난 Bash는 PostToolUseFailure로만 오므로 여기 오지 않는다
(hooks/handoff-check.py BASH_EVENTS). 백그라운드 실행은 시작만 한 것이라 통과로 치지 않는다.
고침 = 편집 도구, 또는 파일을 쓰는 셸 명령(writes). 저장소 밖 파일과 HANDOFF.md는 세지 않는다(인계서는 턴 끝에 늘 고친다).
알림은 통과 한 번에 한 번 — 표지 파일을 O_EXCL로 만들어 병렬 도구 호출의 훅이 함께 돌아도 하나만 알린다. 서브에이전트(agent_id)는
본 대화와 따로 센다. 끄기: BATON_STALE_TEST=off.
종료 코드 0이어도 결과 글에 실패 표지(FAILED_OUT)가 있으면 통과로 치지 않는다 — 파이프 끝(`| tail`·`| grep`)이나 뒤 명령
(`; echo $?`)이 성공하면 실패도 여기로 온다(12-14 실사용 2/2 오판).
ponytail: 테스트 명령은 이름으로만 알아본다(is_test) — 프로젝트 고유 검사 스크립트(`bash check.sh`)는 못 알아본다. 실패 표지는
기록에 있던 unittest 형식으로 맞췄고 pytest·go·cargo·jest·mocha·rspec 요약 줄은 기록에 없어 형식만 넣었다. 파이프가 실패 요약을
걸러 냈으면(`| grep -c ok`) 여전히 통과로 친다. 한 명령에서 통과한 묶음 뒤에 일부러 깨뜨려 돌린 실패가 있으면 통과로 안 친다.
고친 파일이 그 테스트와 관계있는지는 보지 않는다. 서브에이전트가 고친 것은 본 대화의 통과를 낡게 하지 않는다. 고치고 돌리기를 거듭하면 통과마다 한 줄씩 쌓인다 — 관찰 로그
(stale_test)로 횟수를 보고, 많으면 대화당 상한을 둔다. 셸 쓰기 판정도 이름으로만 한다 — 상대 경로 리다이렉트는 늘 저장소
안으로 보고(`cd /tmp && echo x > f`도 셈), `cp`·`mv`·포매터 실행은 못 보고, 명령에 HANDOFF.md가 들어 있으면 통째로 뺀다.
`$X/…` 대상은 같은 명령에서 정한 값으로만 푼다(12-17 실사용 오판 2번이 `H=$(mktemp …)`·`S=/private/tmp/…`) — 앞 명령에서 정한 변수나
`$(pwd)` 같은 값은 못 풀어 저장소 안으로 보고, `mktemp -p .`처럼 저장소 안에 만든 임시 파일은 밖으로 본다.
"""
import json, os, re, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

EDITS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SEG = re.compile(r"&&|\|\||[;|\n(]|\$\(")
SH_C = re.compile(r"\b(?:ba|z)?sh\s+-\w*c\s+(['\"])(.*?)\1", re.S)  # sh -c '…' — 안쪽만 명령으로 본다
WRAP = re.compile(r"^(?:['\"`]+|(?:\w+=\S*|sudo|env|time|nice|command|exec|xvfb-run|npx|bunx|rtk(?:\s+proxy)?"
                  r"|timeout\s+\S+|(?:uv|poetry|pipenv|hatch|pdm)\s+run|bundle\s+exec|pnpm\s+(?:exec|dlx)|yarn\s+dlx)\s+)")
RUNNER = re.compile(r"^(?:\S*/)?(?:pytest|py\.test|tox|nox|jest|vitest|mocha|ava|rspec|phpunit|ctest|bats"
                    r"|(?:deno|go|swift|dotnet|mix|zig)\s+test|cargo\s+(?:test|nextest)|make\s+(?:-C\s+\S+\s+)?(?:test|check)\b[\w:-]*"
                    r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test[\w:-]*|mvn\w*\s+(?:-\S+\s+)*test|(?:\./)?gradlew?\s+(?:-\S+\s+)*test"
                    r"|python[\d.]*\s+(?:-\S+\s+)*(?:-m\s+(?:pytest|unittest|nose2?)|\S*test_\w*\.py|\S*\w_test\.py))(?=[\s'\"`)]|$)"
                    r"(?!.*\s--(?:collect-only|co|no-run)\b)")  # 모으기만·빌드만 하는 실행은 통과가 아니다
SHELL_EDIT = re.compile(r"^(?:(?:sed|perl)\b.*\s-[a-zA-Z]*i|patch\b|git\s+(?:-C\s+\S+\s+)?(?:checkout(?!\s+-[bB]\b)|switch(?!\s+-[cC]\b)"
                        r"|restore|apply|merge|rebase|pull|cherry-pick|revert|reset|am|stash(?:\s+(?:pop|apply|push|save)\b|\s*$))\b)")
TARGET = re.compile(r"(?:(?<![\d&>])>>?|\btee\s+(?:-a\s+)?)\s*([^\s;&|<>()]+)")  # 2> err.log 같은 오류 출력은 세지 않는다
AT_TARGET = re.compile(r"(?:(?<![\d&>])>>?|\btee\s+(?:-a\s+)?)\s*$")  # 바로 뒤가 쓰기 대상 자리
ASSIGN = re.compile(r"(?:^|[\s;&|(])(\w+)=(\$\([^)]*\)|\"[^\"]*\"|'[^']*'|[^\s;&|()]+)")
HANDOFF = "HANDOFF.md"
FAILED_OUT = re.compile(r"^(?:FAILED \(|(?:FAIL|ERROR): \w|NO TESTS RAN|AssertionError\b|(?:--- )?FAIL\b|FAILED \S+::)"  # unittest·go·pytest
                        r"|^(?:=+ )?(?:[^\n]{0,120}\D)?[1-9]\d* (?:failed|errors?)\b[^\n]{0,120}? in [\d.]+m?s\b"  # pytest 요약 줄(길이를 묶어
                        r"|\bno tests ran in\b"  # 긴 한 줄 출력에서 되돌이가 폭발하지 않게)
                        r"|test result: FAILED|^[ \t]*[1-9]\d* failing\b|^[ \t]*Tests?(?: Files)?:?[ \t]+[1-9]\d* failed\b"  # cargo·mocha·jest·vitest
                        r"|\b\d+ examples?, [1-9]\d* failures?\b", re.M)  # rspec


def head(cmd):
    """heredoc 본문을 뺀 명령 — 본문 안의 `a > b`는 리다이렉트가 아니다. 첫 `<<` 줄까지만 본다."""
    i = cmd.find("<<")
    if i < 0:
        return cmd
    j = cmd.find("\n", i)
    return cmd if j < 0 else cmd[:j]


def segments(cmd):
    """명령 조각들 — 따옴표 안 글(커밋 메시지 등)은 명령이 아니다. `sh -c '…'`는 안쪽을 본다."""
    import explore
    for part in SEG.split(explore.QUOTED.sub("''", SH_C.sub(lambda m: m.group(2), head(cmd)))):
        p = part.strip()
        while True:
            q = WRAP.sub("", p, count=1).strip()
            if q == p:
                break
            p = q
        if p:
            yield p


def is_test(cmd):
    return isinstance(cmd, str) and any(RUNNER.match(p) for p in segments(cmd))


def top(cwd):
    """cwd의 git 최상위. 못 찾으면 ""."""
    import subprocess
    try:
        return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=cwd,
                              timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def inside(path, root):
    """root 저장소 안 파일이고 인계서가 아닌가. 상대 경로는 저장소 안으로 본다."""
    if not path or os.path.basename(path) == HANDOFF:
        return False
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        return True
    return bool(root) and os.path.realpath(path).startswith(os.path.realpath(root).rstrip(os.sep) + os.sep)


def assigned(h):
    """명령에서 X=값으로 정한 변수들. 따옴표 글 안(`git commit -m "X=1"`)에서 시작한 것은 대입이 아니다."""
    import explore
    quoted = [q.span() for q in explore.QUOTED.finditer(h)]
    return {m.group(1): m.group(2) for m in ASSIGN.finditer(h)
            if not any(a <= m.start(1) < b for a, b in quoted)}


def resolve(target, names, depth=3):
    """`$X/…`를 같은 명령의 X=값으로 푼다. mktemp 값은 저장소 밖(None). 못 풀면 그대로 — 저장소 안으로 본다(`for f in …;
    do … > $f`). 훅 프로세스의 환경 변수(`$PWD` 등)는 셸의 것과 달라 쓰지 않는다. `${X:-d}`처럼 연산자가 붙으면 풀지 않는다."""
    m = re.match(r"\$(?:\{(\w+)\}|(\w+))", target)
    if not m or depth == 0 or (m.group(1) or m.group(2)) not in names:
        return target
    value = names[m.group(1) or m.group(2)].strip("\"'")
    if value.startswith("$(mktemp"):
        return None
    if value.startswith("$("):
        return target
    return resolve(value + target[m.end():], names, depth - 1)


def writes(cmd, root):
    """파일을 쓰는 셸 명령인가 — 제자리 고치기·패치·작업 트리를 바꾸는 git, 또는 저장소 안 파일로의 리다이렉트."""
    import explore  # 따옴표·fd 리다이렉트 지우기를 정찰 판정과 같이 쓴다
    if not isinstance(cmd, str) or HANDOFF in cmd:
        return False
    if any(SHELL_EDIT.match(p) for p in segments(cmd)):
        return True
    h = head(cmd)  # 따옴표 글은 비우되, 쓰기 대상 자리의 따옴표(`> "$S/a.txt"`)는 벗겨 경로를 본다
    flat = explore.FD.sub(" ", explore.QUOTED.sub(
        lambda q: q.group(0)[1:-1] if AT_TARGET.search(h[max(0, q.start() - 12):q.start()]) else "''", h))
    names = assigned(h)
    return any(t is not None and t != "/dev/null" and not t.startswith("/dev/") and inside(t, root)
               for t in (resolve(x, names) for x in TARGET.findall(flat)))


def failed(resp):
    """결과 글에 실패 표지가 있나. 응답은 {stdout, stderr} 또는 문자열(Codex 등) — zero-guard.sh와 같이 읽는다."""
    if isinstance(resp, dict):
        resp = "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr", "output"))
    return isinstance(resp, str) and bool(FAILED_OUT.search(resp))


def shown(cmd):
    first = cmd.strip().splitlines()[0] if cmd.strip() else ""
    first = first.replace("`", "'")
    return first if len(first) <= 80 else first[:79] + "…"


def message(lang, cmd, ts):
    if lang == "ko":
        return f"[baton] 테스트 `{shown(cmd)}` 통과({ts})는 이 수정 전 결과다. 끝났다고 말하기 전에 다시 돌린다."
    return f"[baton] The pass of `{shown(cmd)}` ({ts}) was before this change. Run it again before you say the work is done."


def main():
    import runlog
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or data.get("hook_event_name", "PostToolUse") != "PostToolUse":
        return
    tool, inp = data.get("tool_name"), data.get("tool_input")
    inp = inp if isinstance(inp, dict) else {}
    if tool != "Bash" and tool not in EDITS:
        return
    seen = runlog.session_dir("stale-test", data.get("session_id"))
    if not seen:
        return
    who = re.sub(r"[^\w-]", "_", str(data.get("agent_id") or "main"))[:64]
    state = os.path.join(seen, who + ".json")
    import config, rules  # 걸러진 뒤에만 — 설정을 읽으면 git을 부를 수 있다
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    repo = rules.repo_root(cwd)

    def changed(check):
        """저장소 안을 고쳤나 — 프로젝트 폴더에서 먼저 보고, 아니면 지금 폴더의 git 최상위에서 본다(프로젝트 밖 작업 사본).
        git은 지금 폴더가 프로젝트 폴더 밖일 때만 부른다(셸 명령마다 돌지 않게)."""
        return check(repo) or bool(cwd and not inside(os.path.join(cwd, "x"), repo) and check(top(cwd)))
    cmd = inp.get("command") if tool == "Bash" else None
    if tool == "Bash" and is_test(cmd):
        if inp.get("run_in_background") or failed(data.get("tool_response")) or config.off("BATON_STALE_TEST", repo):
            return
        rec = {"id": re.sub(r"[^\w-]", "_", str(data.get("tool_use_id") or time.time_ns()))[:80], "cmd": shown(cmd),
               "ts": time.strftime("%H:%M")}
        os.makedirs(seen, mode=0o700, exist_ok=True)
        for name in os.listdir(seen):  # 앞 통과의 표지는 이제 쓸모없다
            if name.startswith(who + ".told."):
                try:
                    os.remove(os.path.join(seen, name))
                except FileNotFoundError:  # 병렬로 끝난 다른 통과가 먼저 지웠다
                    pass
        tmp = f"{state}.{os.getpid()}"
        fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)
        os.replace(tmp, state)
        return
    if tool == "Bash":
        if not changed(lambda r: writes(cmd, r)):
            return
    elif not changed(lambda r: inside(inp.get("file_path") or inp.get("notebook_path"), r)):
        return
    try:
        with open(state, encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(rec, dict) or config.off("BATON_STALE_TEST", repo):
        return
    try:
        os.close(os.open(os.path.join(seen, f"{who}.told.{rec.get('id')}"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:  # 이미 알림(같은 통과·병렬 호출) 또는 못 씀
        return
    import i18n
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": message(i18n.lang(repo), str(rec.get("cmd", "")), rec.get("ts", "?"))}},
                     ensure_ascii=False))
    runlog.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "stale_test", "session_id": data.get("session_id"),
                   "subagent": who != "main", "via": tool})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
