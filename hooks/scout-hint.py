#!/usr/bin/env python3
"""PostToolUse 훅(Read·Grep·Glob·LS·Bash 뒤). 본 대화 맥락이 크고 탐색이 길게 이어지면, 남은 찾기를 정찰 에이전트(baton:scout)에
맡길 수 있다고 모델에게 한 줄 알린다. 사람 화면에는 안 보인다(additionalContext).

근거: DECISIONS.md 2026-12-05 "정찰 서브에이전트는 조건부로" — 정찰로 옮길 수 있는 탐색은 후하게 잡아도 본선의 4~7%이고,
본선 맥락이 약 20만 이상이고 탐색이 다섯 번 넘게 이어질 때만 이득이 남는다(docs/research/LOOP_PLAN.md "정찰 서브에이전트는 언제 이득인가").
  BATON_SCOUT_TOKENS  본선 맥락 문턱(기본 200000)        BATON_SCOUT_STREAK  이어진 탐색 호출 수 문턱(기본 5, 이 수를 넘으면)
  BATON_SCOUT_HINT    off면 끈다
이어진 탐색 구간마다 한 번(구간을 연 끊는 호출의 id로 기억 — 그 호출이 기록 끝 8MB 안에 없으면 알리지 않는다),
대화마다 많아야 MAX_PER_SESSION번. 표지 파일은 O_EXCL로 만들어 병렬 도구 호출의 훅이 함께 돌아도 하나만 알린다. 서브에이전트 안의 호출(입력의 agent_id)은 세지 않는다 — 정찰이
정찰을 부르지 않게. 기록을 못 읽거나 상태를 못 쓰면 알리지 않는다(한 번만이라는 약속을 못 지키면 아예 안 낸다).
"""
import json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

TOOLS = {"Read", "Grep", "Glob", "LS", "Bash"}
DEFAULT_TOKENS, DEFAULT_STREAK = 200_000, 5
MAX_PER_SESSION = 3


def number(name, repo, default):
    """설정값을 정수로. 진단이 "쓰이지 않는다"고 하는 값(lib/config.py invalid)이면 기본값."""
    import config
    raw = config.get(name, repo)
    try:
        return default if config.invalid(name, raw, "en") else int(raw)
    except ValueError:  # int()가 거절하는 아주 긴 숫자
        return default


def message(lang, n, ctx):
    man = round(ctx / 10_000)
    if lang == "ko":
        return (f"[baton] 탐색 호출이 {n}번 이어졌고 본 대화 맥락이 약 {man}만 토큰이다. 남은 찾기는 정찰 에이전트(baton:scout — "
                f"읽기 전용, 짧은 답)에게 맡기면 본 대화에는 '경로:줄' 답만 남는다. 고칠 파일을 이미 알면 그대로 진행해도 된다.")
    return (f"[baton] {n} exploring calls in a row, and the main conversation holds about {ctx // 1000}K tokens. The rest of the "
            f"search can go to the scout agent (baton:scout — read-only, short answer), so only its 'path:line' answer stays here. "
            f"If you already know which files to change, go on as you are.")


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or data.get("tool_name") not in TOOLS or data.get("agent_id"):
        return
    import explore, runlog
    if not explore.is_explore(data.get("tool_name"), data.get("tool_input")):
        return
    seen = runlog.session_dir("scout", data.get("session_id"))
    path = data.get("transcript_path")
    if not seen or not isinstance(path, str):
        return
    rows = explore.tail_calls(path)
    n, start, ctx = explore.streak(rows)
    if n and not start:  # 구간이 꼬리보다 길다 — 넓혀 한 번 더 읽는다
        n, start, ctx = explore.streak(explore.tail_calls(path, explore.WIDE_BYTES))
    if not n or not start:
        return
    import config, reporoot  # 기록으로 걸러진 뒤에만 — 설정을 읽으면 git을 부를 수 있다
    repo = reporoot.of(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())  # rules.repo_root와 같다 — rules는 개념 지도 모듈까지 불러온다
    if config.off("BATON_SCOUT_HINT", repo):
        return
    tokens = number("BATON_SCOUT_TOKENS", repo, DEFAULT_TOKENS)
    need = number("BATON_SCOUT_STREAK", repo, DEFAULT_STREAK)
    if n <= need or ctx < tokens:
        return
    key = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(start))[:120]
    try:
        os.makedirs(seen, mode=0o700, exist_ok=True)
        if len(os.listdir(seen)) >= MAX_PER_SESSION:
            return
        os.close(os.open(os.path.join(seen, key), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:  # 이미 있음(같은 구간·병렬 호출) 또는 못 씀 — 알리지 않는다
        return
    import i18n
    lang = i18n.lang(repo)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message(lang, n, ctx)}},
                     ensure_ascii=False))
    runlog.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "scout_hint",
                   "session_id": data.get("session_id"), "streak": n, "ctx": ctx})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
