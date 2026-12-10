#!/usr/bin/env python3
"""인계서 다시 쓰기: 인계서를 쓰는 턴마다 HANDOFF.md를 몇 번 고치고, 그중 상한(줄·글자) 초과 알림이 몇 번 끼었나.
정의(계산 전에 적음, 2026-12-11 — 결과를 보고 바꾸지 않는다):

  handoff_rewrites.py [--since YYYY-MM-DD] [--until YYYY-MM-DD]

- 세션 고르기는 usage_week.collect와 같다(대화형 메인 스레드, 실험 폴더·sdk 제외). 서브에이전트가 쓴 것은 안 센다(메인 화면에 안 보인다).
- 턴 = 사람 프롬프트 또는 "Stop hook feedback:" 메시지부터 다음 그런 메시지 전까지. 뒤쪽이면 'Stop 턴'(답을 다 쓴 뒤 훅이 연 턴).
- 인계서 쓰기 = Edit·Write·MultiEdit의 대상 파일 이름이 HANDOFF로 시작하고 .md로 끝남, 또는 Bash 명령이 HANDOFF*.md를 말하고
  쓰기 흔적(>, write, sed -i, open(…'w'))이 있음.
- 크기 알림 = 훅 첨부(attachment) 글에 "[baton]"과 상한 초과 문구("상한 …자를 넘는다"·"상한 …줄을 넘는다"·영어 "over the")가 있음.
- 보고: 인계서를 쓴 턴 수, 턴당 쓰기 횟수 분포, 크기 알림이 낀 턴과 그 턴의 쓰기 횟수, Stop 턴 비율.
"""
import argparse, json, os, re, statistics, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_week
from usage_week import obj, human_text, NOT_HUMAN

EDIT = {"Edit", "Write", "MultiEdit"}
STOP = "Stop hook feedback"
BASH_HANDOFF = re.compile(r"HANDOFF[\w-]*\.md")
BASH_WRITE = re.compile(r">|\bwrite|\bsed\s+-i\b|open\([^)]*['\"][wa]['\"]")
SIZE = re.compile(r"상한 [\d,]+(자|줄)을? 넘는다|상한 [\d,]+(자|줄)를 넘는다|over the [\d,]+-(char|line) limit")


def is_handoff_write(name, inp):
    inp = obj(inp)
    if name in EDIT:
        b = os.path.basename(str(inp.get("file_path", "")))
        return b.startswith("HANDOFF") and b.endswith(".md")
    if name == "Bash":
        c = str(inp.get("command", ""))
        return bool(BASH_HANDOFF.search(c) and BASH_WRITE.search(c))
    return False


def turns(path):
    """[{'stop': bool, 'writes': int, 'size': int}, …] — 인계서를 쓴 턴만. 못 읽으면 None."""
    out, cur = [], None
    try:
        rows = usage_week.records(path)
    except OSError:
        return None
    for d in rows:
        if not isinstance(d, dict) or d.get("isSidechain"):
            continue
        if d.get("type") == "user" and not d.get("isCompactSummary"):
            t = human_text(obj(d.get("message")).get("content"))
            stop = bool(t) and t.startswith(STOP)  # Stop 피드백은 isMeta로 기록된다
            if t and (stop or not d.get("isMeta")) and not t.startswith("<") and not t.startswith(NOT_HUMAN):
                cur = {"stop": stop, "writes": 0, "size": 0}; out.append(cur)
            continue
        if cur is None:
            continue
        if d.get("type") == "attachment":
            s = json.dumps(d.get("attachment"), ensure_ascii=False)
            if "[baton]" in s and SIZE.search(s):
                cur["size"] += 1
            continue
        if d.get("type") != "assistant":
            continue
        content = obj(d.get("message")).get("content")
        for b in content if isinstance(content, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and is_handoff_write(b.get("name"), b.get("input")):
                cur["writes"] += 1
    return [t for t in out if t["writes"]]


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-11")
    p.add_argument("--until")
    a = p.parse_args(argv)
    sessions, _ = usage_week.collect("*", date.fromisoformat(a.since), until=date.fromisoformat(a.until) if a.until else None)
    rows = [t for s in sessions for t in (turns(s["file"]) or [])]
    if not rows:
        print("인계서를 쓴 턴 0개 — 0이 아니라 셀 것이 없다"); return
    w = [t["writes"] for t in rows]
    sized = [t for t in rows if t["size"]]
    print(f"세션 {len(sessions)}개 · 인계서를 쓴 턴 {len(rows)}개 · 쓰기 {sum(w)}번")
    print(f"턴당 쓰기: 중앙값 {statistics.median(w):g} · 평균 {statistics.mean(w):.1f} · 1번 {sum(x == 1 for x in w)} · 2번 {sum(x == 2 for x in w)}"
          f" · 3번 이상 {sum(x >= 3 for x in w)} · 최대 {max(w)}")
    print(f"크기 알림이 낀 턴 {len(sized)}개 · 그 턴의 쓰기 {sum(t['writes'] for t in sized)}번"
          + (f"(중앙값 {statistics.median([t['writes'] for t in sized]):g})" if sized else "")
          + f" · 안 낀 턴 쓰기 중앙값 {statistics.median([t['writes'] for t in rows if not t['size']] or [0]):g}")
    stop = [t for t in rows if t["stop"]]
    print(f"Stop 턴(답 뒤 훅이 연 턴) {len(stop)}개 · 그 턴의 쓰기 {sum(t['writes'] for t in stop)}번"
          + (f"(중앙값 {statistics.median([t['writes'] for t in stop]):g})" if stop else ""))
    extra = sum(x - 1 for x in w)
    print(f"첫 쓰기 뒤 다시 쓴 횟수 {extra}번 · 그중 크기 알림이 낀 턴의 몫 {sum(t['writes'] - 1 for t in sized)}번")


if __name__ == "__main__":
    main(sys.argv[1:])
