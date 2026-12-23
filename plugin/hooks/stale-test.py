#!/usr/bin/env python3
"""PostToolUse 훅(Bash·Write·Edit·MultiEdit·NotebookEdit 뒤). 테스트가 통과한 뒤 파일을 고치면, 그 통과는 고치기 전 결과라고
모델에게 한 줄 알린다. 사람 화면에는 안 보인다(additionalContext). 같은 대화 안에서 낡은 근거를 현재 판단에서 빼는 첫 장면이다
(`코덱스 바톤의 미래.md` "같은 대화 안에서도 컨텍스트를 갱신해요" — 아까 테스트가 통과했어도 그 뒤 고쳤다면 "수정 뒤 재검증 필요").

통과 = 테스트 명령(is_test)이 PostToolUse로 온 것. 0이 아닌 코드로 끝난 Bash는 PostToolUseFailure로만 오므로 여기 오지 않는다
(hooks/handoff-check.py BASH_EVENTS). 백그라운드 실행은 시작만 한 것이라 통과로 치지 않는다.
고침 = 편집 도구, 또는 파일을 쓰는 셸 명령(writes). 저장소 밖 파일과 HANDOFF.md는 세지 않는다(인계서는 턴 끝에 늘 고친다).
통과는 테스트를 돌린 저장소(작업 사본)마다 하나씩 적고, 그 저장소 안을 고쳤을 때만 알린다 — 다른 작업 사본을 고친 것은 그 통과와
상관없다. 알림은 통과 한 번에 한 번 — 적어 둔 통과를 가져간(take) 훅만 알려, 병렬 도구 호출의 훅이 함께 돌아도 하나만 알린다.
서브에이전트(agent_id)는 본 대화와 따로 센다. 끄기: BATON_STALE_TEST=off.
종료 코드 0이어도 결과 글에 실패 표지(FAILED_OUT)가 있으면 통과로 치지 않는다 — 파이프 끝(`| tail`·`| grep`)이나 뒤 명령
(`; echo $?`)이 성공하면 실패도 여기로 온다(12-14 실사용 2/2 오판).
ponytail: 테스트 명령은 이름으로만 알아본다(is_test) — 프로젝트 고유 검사 스크립트(`bash check.sh`)는 못 알아본다. 실패 표지는
기록에 있던 unittest 형식으로 맞췄고 pytest·go·cargo·jest·mocha·rspec 요약 줄은 기록에 없어 형식만 넣었다. 파이프가 실패 요약을
걸러 냈으면(`| grep -c ok`) 여전히 통과로 친다. 한 명령에서 통과한 묶음 뒤에 일부러 깨뜨려 돌린 실패가 있으면 통과로 안 친다.
고친 파일이 그 테스트와 관계있는지는 보지 않는다. 서브에이전트가 고친 것은 본 대화의 통과를 낡게 하지 않는다. 고치고 돌리기를 거듭하면 통과마다 한 줄씩 쌓인다 — 관찰 로그
(stale_test)로 횟수를 보고, 많으면 대화당 상한을 둔다. 셸 쓰기 판정도 이름으로만 한다 — `cp`·`mv`·포매터 실행과 파이썬 heredoc 안의
쓰기는 못 보고, 명령에 HANDOFF.md가 들어 있으면 통째로 뺀다. 상대 경로는 그 자리까지의 `cd`를 따라가 푼다(steps). `$X/…`는 같은
명령에서 정한 값으로만 푼다(12-17 실사용 오판 2번이 `H=$(mktemp …)`·`S=/private/tmp/…`) — `$(pwd)` 같은 값이나 못 푼 `cd`는 지금
폴더로 보고, `mktemp -p .`처럼 저장소 안에 만든 임시 파일은 밖으로 본다. 서브모듈은 다른 저장소로 본다.
git이 아닌 폴더에서 돌린 테스트는 그 아래 저장소 어디를 고쳐도 알린다 — 어느 저장소를 시험했는지 모른다.
"""
import bisect, json, os, re, sys, time, zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

EDITS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SEP = re.compile(r"(&&|\|\||[;|\n(]|\$\(|\))")
SH_C = re.compile(r"\b(?:ba|z)?sh\s+-\w*c\s+(['\"])(.*?)\1", re.S)  # sh -c '…' — 안쪽만 명령으로 본다
WRAP = re.compile(r"^(?:['\"`]+|(?:\w+=\S*|do|then|sudo|env|time|nice|command|exec|xargs(?:\s+-(?:[nPLI]\s+)?\S+)*|xvfb-run|npx|bunx|rtk(?:\s+proxy)?"
                  r"|timeout\s+\S+|(?:uv|poetry|pipenv|hatch|pdm)\s+run|bundle\s+exec|pnpm\s+(?:exec|dlx)|yarn\s+dlx)\s+)")
RUNNER = re.compile(r"^(?:\S*/)?(?:pytest|py\.test|tox|nox|jest|vitest|mocha|ava|rspec|phpunit|ctest|bats"
                    r"|(?:deno|go|swift|dotnet|mix|zig)\s+test|cargo\s+(?:test|nextest)|make\s+(?:-C\s+\S+\s+)?(?:test|check)\b[\w:-]*"
                    r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test[\w:-]*|mvn\w*\s+(?:-\S+\s+)*test|(?:\./)?gradlew?\s+(?:-\S+\s+)*test"
                    r"|python[\d.]*\s+(?:-\S+\s+)*(?:-m\s+(?:pytest|unittest|nose2?)|\S*test_\w*\.py|\S*\w_test\.py))(?=[\s'\"`)]|$)"
                    r"(?!.*\s--(?:collect-only|co|no-run)\b)")  # 모으기만·빌드만 하는 실행은 통과가 아니다
SHELL_EDIT = re.compile(r"^(?:(?:sed|perl)\b.*\s-[a-zA-Z]*i|patch\b|git\s+(?:-C\s+\S+\s+)?(?:checkout(?!\s+-[bB]\b)|switch(?!\s+-[cC]\b)"
                        r"|restore|apply|merge|rebase|pull|cherry-pick|revert|reset|am|stash(?:\s+(?:pop|apply|push|save)\b|\s*$))\b)")
TARGET = re.compile(r"(?:(?<![\d&>])>>?|\btee\s+(?:-a\s+)?)\s*([^\s;&|<>()]+)")  # 2> err.log 같은 오류 출력은 세지 않는다
# 읽거나 찍기만 하는 명령의 인자 `tee`는 실행이 아니다. 그 밖의 tee는 모두 쓰기로 본다 — 실행 꼴(`|& tee`·`sudo -E tee`·`{ tee`)을 늘어놓으면 빠뜨린다
SAYS_TEE = re.compile(r"(?:^|&)\s*(?:(?:if|elif|while|until|else|[!{)])\s+)*(?:[^\s&]*/)?(?:[efz]?grep|rg|git|man|echo|printf|which|type|cat|ls)\s[^&>]*")
AT_PATH = r"(?:(?:(?<![\d&>])>>?|\btee\s+-a\b|\btee\b|\bcd\b)\s*)"  # 바로 뒤가 쓰기 대상이나 옮겨 갈 폴더 자리
AT_END = re.compile(AT_PATH + "$")
SUBST = re.compile("(" + AT_PATH + r")(\$\([^()]*\))")  # `> $(pwd)/a.py`가 새 조각으로 갈리지 않게
PLAIN = re.compile(r"[\w./${}~+:@ -]+")  # 경로처럼 생긴 따옴표 글("$E/run.py")은 벗겨서 보고, 나머지('s/a|b/c/')는 지운다
CD = re.compile(r"cd(?:\s+-\w+)*\s+(\S+)")
ASSIGN = re.compile(r"(?:^|[\s;&|(])(\w+)=(\$\([^)]*\)|\"[^\"]*\"|'[^']*'|[^\s;&|()]+)")
HANDOFF = "HANDOFF.md"
FAILED_OUT = re.compile(r"^(?:FAILED \(|(?:FAIL|ERROR): \w|NO TESTS RAN|AssertionError\b|(?:--- )?FAIL\b|FAILED \S+::)"  # unittest·go·pytest
                        r"|^(?:=+ )?(?:[^\n]{0,120}\D)?[1-9]\d* (?:failed|errors?)\b[^\n]{0,120}? in [\d.]+m?s\b"  # pytest 요약 줄(길이를 묶어
                        r"|\bno tests ran in\b"  # 긴 한 줄 출력에서 되돌이가 폭발하지 않게)
                        r"|test result: FAILED|^[ \t]*[1-9]\d* failing\b|^[ \t]*Tests?(?: Files)?:?[ \t]+[1-9]\d* failed\b"  # cargo·mocha·jest·vitest
                        r"|\b\d+ examples?, [1-9]\d* failures?\b", re.M)  # rspec


def hide(text):
    """한 낱말로 묶을 글의 빈칸·셸 기호를 표지 글자로 바꾼다 — 조각이나 낱말이 거기서 갈리지 않게. show가 되돌린다."""
    return re.sub(r"[ \t\n()|;&<>]", lambda m: chr(0xE000 + ord(m.group())), text)


def show(text):
    return re.sub("[\ue000-\ue07f]", lambda m: chr(ord(m.group()) - 0xE000), text)


def steps(cmd, cwd):
    """명령 조각마다 (감싸개를 벗긴 조각, 그 조각이 도는 폴더, 그 명령에서 정한 변수들). 따옴표 안 글(커밋 메시지 등)은 명령이 아니다.
    `sh -c '…'`는 안쪽을 본다. 폴더는 앞선 `cd`를 따라가고 괄호가 닫히면 되돌린다. 저장소 밖 임시 폴더면 None, 못 풀면 cwd."""
    import explore  # heredoc·따옴표·fd 리다이렉트 지우기를 정찰 판정과 같이 쓴다
    text = SH_C.sub(lambda m: m.group(2), explore.strip_heredocs(cmd)).replace("\\\n", " ")
    names = assigned(text)

    def bare(q):
        inner = q.group(0)[1:-1]
        return hide(inner) if AT_END.search(text[max(0, q.start() - 12):q.start()]) or PLAIN.fullmatch(inner) else "''"
    flat = explore.FD.sub(" ", explore.QUOTED.sub(bare, text)).replace("\\ ", hide(" "))
    flat = explore.TESTS.sub(lambda m: m.group().replace(">", hide(">")), flat)  # 견주는 >
    flat = SUBST.sub(lambda m: m.group(1) + hide(m.group(2)), flat)
    here, outer, sep = cwd, [], ""
    for i, part in enumerate(SEP.split(flat)):
        if i % 2:
            sep = part
            if sep in ("(", "$("):
                outer.append(here)
            elif sep == ")" and outer:
                here = outer.pop()
            continue
        p = part.strip()
        while True:
            q = WRAP.sub("", p, count=1).strip()
            if q == p:
                break
            p = q
        if not p:
            continue
        yield (") " + p if sep == ")" else p), here, names  # 괄호를 닫은 뒤의 글(`echo $(x) pytest`)은 새 명령이 아니다
        m = CD.match(p) if sep != ")" else None
        if m:
            to = resolve(m.group(1), names)
            if to is not None and re.search(r"[$`'\"\\*?]|^-$", to):
                here = cwd
            else:
                here = to and place(to, here)


def is_test(cmd):
    return isinstance(cmd, str) and any(RUNNER.match(p) for p, _, _ in steps(cmd, ""))


def top(path):
    """path가 든 git 최상위 — .git(작업 사본은 파일)이 있는 가장 가까운 윗폴더. 못 찾으면 "". 셸 명령마다 돌아 git은 부르지 않는다."""
    d = os.path.realpath(path)
    while not os.path.exists(os.path.join(d, ".git")):
        if os.path.dirname(d) == d:
            return ""
        d = os.path.dirname(d)
    return d


def place(path, here):
    """here에서 본 path의 절대 경로. 자리를 모르면(저장소 밖 임시 폴더) None."""
    path = os.path.join(here or "", os.path.expanduser(show(path)))
    return path if os.path.isabs(path) else None


def inside(path, root, here):
    """here에서 본 path가 root 저장소의 파일이고 인계서가 아닌가. root 안에 든 다른 작업 사본(.claude/worktrees/…)의 파일은 아니다."""
    path = place(path, here) if path and os.path.basename(path) != HANDOFF else None
    if not path or "\0" in path:  # 널 문자 경로: Python 3.9의 realpath는 오류를 내지 않는다
        return False
    root, path = os.path.realpath(root), os.path.realpath(path)
    return path.startswith(root.rstrip(os.sep) + os.sep) and top(root) in ("", top(path))


def assigned(h):
    """명령에서 X=값으로 정한 변수들. 따옴표 글 안(`git commit -m "X=1"`)에서 시작한 것은 대입이 아니다."""
    import explore
    spans = [q.span() for q in explore.QUOTED.finditer(h)]

    def quoted(at):
        i = bisect.bisect(spans, (at, len(h)))  # 둘 다 많은 긴 명령에서도 느려지지 않게 앞의 따옴표 하나만 본다
        return i > 0 and at < spans[i - 1][1]
    return {m.group(1): m.group(2) for m in ASSIGN.finditer(h) if not quoted(m.start(1))}


def resolve(target, names, depth=3):
    """`$X/…`를 같은 명령의 X=값으로 푼다. mktemp 값과 $TMPDIR은 저장소 밖(None). 못 풀면 그대로 — 지금 폴더의 파일로 본다(`for f in …;
    do … > $f`). 훅 프로세스의 환경 변수(`$PWD` 등)는 셸의 것과 달라 쓰지 않는다. `${X:-d}`처럼 연산자가 붙으면 풀지 않는다."""
    if show(target).startswith("$(mktemp") or "TMPDIR" not in names and re.match(r"\$\{?TMPDIR\b", target):
        return None
    m = re.match(r"\$(?:\{(\w+)\}|(\w+))", target)
    if not m or depth == 0 or (m.group(1) or m.group(2)) not in names:
        return target
    value = names[m.group(1) or m.group(2)].strip("\"'")
    if value.startswith("$(mktemp"):
        return None
    if value.startswith("$("):
        return target
    return resolve(value + target[m.end():], names, depth - 1)


def edited(p):
    """작업 트리를 바꾸는 조각(SHELL_EDIT)이 고치는 자리 — sed·perl은 마지막 인자, git은 -C 폴더, 나머지는 지금 폴더."""
    if p.startswith(("sed", "perl")):
        return re.sub(r"\d?>>?\s*\S+", " ", p).split()[-1]
    m = re.match(r"git\s+-C\s+(\S+)", p)
    return os.path.join(m.group(1) if m else ".", "x")


def writes(cmd, root, cwd=None):
    """root 저장소의 파일을 쓰는 셸 명령인가 — 제자리 고치기·패치·작업 트리를 바꾸는 git, 또는 리다이렉트·tee."""
    if not isinstance(cmd, str) or HANDOFF in cmd:
        return False
    for p, here, names in steps(cmd, cwd or root):
        said = SAYS_TEE.sub(lambda m: m.group().replace("tee", "''"), p)
        for t in TARGET.findall(said) + ([edited(p)] if SHELL_EDIT.match(p) else []):
            t = resolve(t, names)
            if t is not None and inside(t, root, here):
                return True
    return False


def failed(resp):
    """결과 글에 실패 표지가 있나. 응답은 {stdout, stderr} 또는 문자열(Codex 등) — zero-guard.sh와 같이 읽는다."""
    if isinstance(resp, dict):
        resp = "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr", "output"))
    return isinstance(resp, str) and bool(FAILED_OUT.search(resp))


def take(state):
    """적어 둔 통과를 이 훅이 가져갔나. 함께 부른 훅 중 하나만 참이다 — 지우기로 가리지 않는 것은 macOS에서 같은 파일을 동시에
    지우면 둘 이상이 성공하기 때문이다(12-23: 여섯이 함께 지운 4천 번 중 1,450번). 이름 바꾸기는 하나만 성공한다."""
    mine = f"{state}.{os.getpid()}"
    try:
        os.rename(state, mine)
    except OSError:  # 병렬 호출이 먼저 가져갔거나 바꿀 수 없다
        return False
    try:
        os.remove(mine)
    except OSError:  # 남아도 이름이 .json으로 끝나지 않아 통과로 읽지 않는다
        pass
    return True


def shown(p):
    p = " ".join("…" if show(w) != w else w for w in p.split()).replace("''", "…").replace("`", "'")
    return p if len(p) <= 80 else p[:79] + "…"


def message(lang, cmd, ts):
    if lang == "ko":
        return f"[baton] 테스트 `{cmd}` 통과({ts})는 이 수정 전 결과다. 끝났다고 말하기 전에 다시 돌린다."
    return f"[baton] The pass of `{cmd}` ({ts}) was before this change. Run it again before you say the work is done."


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
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
    cmd = inp.get("command") if tool == "Bash" else None
    if tool == "Bash" and is_test(cmd):
        import config, rules  # 걸러진 뒤에만
        repo = rules.repo_root(cwd)
        if inp.get("run_in_background") or failed(data.get("tool_response")) or config.off("BATON_STALE_TEST", repo):
            return
        passes = {}  # 테스트를 돌린 저장소마다 첫 테스트 조각. 임시 폴더(None)에서 돌린 것은 어느 저장소의 통과도 아니다
        for p, here, _ in steps(cmd, cwd):
            if RUNNER.match(p) and here:
                passes.setdefault(top(here) or (repo if inside(os.path.join(here, "x"), repo, here) else here), shown(p))
        os.makedirs(seen, mode=0o700, exist_ok=True)
        for root, test in passes.items():
            state = os.path.join(seen, f"{who}.{zlib.crc32(os.path.realpath(root).encode('utf-8', 'surrogatepass')):08x}.json")
            tmp = f"{state}.{os.getpid()}"
            fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"root": root, "cmd": test, "ts": time.strftime("%H:%M")}, f, ensure_ascii=False)
            os.replace(tmp, state)
        return
    try:
        states = [n for n in sorted(os.listdir(seen)) if n.startswith(who + ".") and n.endswith(".json")]
    except OSError:  # 이 대화에 통과가 없다
        return
    for name in states:
        state = os.path.join(seen, name)
        try:
            with open(state, encoding="utf-8") as f:
                rec = json.load(f)
            root = rec["root"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not (writes(cmd, root, cwd) if tool == "Bash" else inside(inp.get("file_path") or inp.get("notebook_path"), root, cwd)):
            continue
        import config, rules
        repo = rules.repo_root(cwd)
        if config.off("BATON_STALE_TEST", repo):
            return
        if not take(state):
            continue
        import i18n
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": message(i18n.lang(repo), str(rec.get("cmd", "")), rec.get("ts", "?"))}},
                         ensure_ascii=False))
        runlog.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "stale_test", "session_id": data.get("session_id"),
                       "subagent": who != "main", "via": tool})
        return


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
