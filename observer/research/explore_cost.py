#!/usr/bin/env python3
"""헛탐색 비용: 세션마다 첫 파일 수정 전까지 탐색 도구가 맥락에 더한 토큰. 정의는 docs/research/LOOP_PLAN.md
"사전 등록 — 2026-12-04 헛탐색 비용" 절(계산 전에 적은 기준 — 여기서 바꾸지 않는다).

  explore_cost.py [--since YYYY-MM-DD] [--until YYYY-MM-DD]

세션 고르기는 usage_week.collect와 같다(대화형 메인 스레드, 실험 폴더·sdk 제외). 맥락 = 호출의 input+cache 합(usage_week.TOKEN_KEYS).
탐색 호출 = 도구가 전부 탐색인 호출. 탐색 토큰 = 그 호출 뒤 다음 호출 맥락이 늘어난 만큼(양수만, 09-30 귀속과 같은 근사).
"""
import argparse, json, os, re, statistics, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_week

EDIT = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ = {"Read", "Grep", "Glob", "LS"}
CMD = re.compile(r"^(?:rtk\s+(?:proxy\s+)?)?(?:/usr/bin/|/bin/)?(?:cat|sed|head|tail|less|grep|rg|find|ls|tree|wc|nl|awk"
                 r"|git\s+(?:log|show|diff|status|grep|ls-files|blame))\b")
NEUTRAL = re.compile(r"^(?:cd|echo)\b")  # 자리 옮기기·구분선 출력은 탐색을 막지도 더하지도 않는다
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")  # grep "a|b" 의 | 와 > 는 명령이 아니다
FD = re.compile(r"\d?>&\d|\d>\s*/dev/null|(?<![\d>])>\s*/dev/null")  # 2>&1 · 2>/dev/null · >/dev/null 은 파일에 쓰지 않는다
WRITES = re.compile(r">|\bsed\s+-i\b|-exec\b|-delete\b")  # 리다이렉트·제자리 고치기·find로 실행하기는 읽기가 아니다


def is_explore(name, inp):
    if name in READ:
        return True
    if name != "Bash":
        return False
    cmd = FD.sub(" ", QUOTED.sub("''", str(usage_week.obj(inp).get("command", ""))))
    if not cmd.strip() or WRITES.search(cmd):
        return False
    parts = [p.strip() for p in re.split(r"&&|\|\||[;|\n]", cmd) if p.strip()]
    return all(NEUTRAL.match(p) or CMD.match(p) for p in parts)


def calls(path, side=False):
    """메인 스레드 호출을 순서대로 [(맥락 토큰, [(도구 이름, 입력), …]), …]. 못 읽으면 None. side=True면 서브에이전트 기록 파일을 읽는다."""
    order, ctx, tools = [], {}, {}
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for ln in fh:
                try: d = json.loads(ln)
                except json.JSONDecodeError: continue
                if not isinstance(d, dict) or bool(d.get("isSidechain")) != side or d.get("type") != "assistant": continue
                m = usage_week.obj(d.get("message"))
                if m.get("model") == "<synthetic>": continue
                mid = m.get("id") or d.get("uuid")
                if mid not in ctx:
                    order.append(mid)
                    u = usage_week.obj(m.get("usage"))
                    ctx[mid] = sum(usage_week.tokens(u.get(k)) for k in usage_week.TOKEN_KEYS)
                    tools[mid] = []
                content = m.get("content")
                for b in content if isinstance(content, list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        tools[mid].append((b.get("name"), b.get("input")))
    except OSError:
        return None
    return [(ctx[m], tools[m]) for m in order]


def segment(path):
    """(탐색 호출 수, 탐색 토큰). 파일을 고친 적 없는 세션은 None."""
    rows = calls(path)
    if rows is None:
        return None
    n = toks = 0
    for i, (ctx, tools) in enumerate(rows):
        if any(name in EDIT for name, _ in tools):
            return n, toks
        if tools and all(is_explore(*t) for t in tools):
            n += 1
            if i + 1 < len(rows):
                toks += max(0, rows[i + 1][0] - ctx)
    return None


def summary(rows):
    if not rows:
        return "세션 0개 — 0이 아니라 셀 것이 없다"
    t = [r[1] for r in rows]; c = [r[0] for r in rows]
    return (f"세션 {len(rows)}개 · 탐색 토큰 중앙값 {statistics.median(t):,.0f} · 탐색 호출 중앙값 {statistics.median(c):g}"
            f" · 탐색 10개 이상 {sum(x >= 10 for x in c)}/{len(rows)}")


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-04")
    p.add_argument("--until")
    a = p.parse_args(argv)
    sessions, _ = usage_week.collect("*", date.fromisoformat(a.since))
    until = date.fromisoformat(a.until) if a.until else None
    mapped, every = [], []
    for s in sessions:
        if until and s.get("start") and s["start"].date() > until: continue
        r = segment(s["file"])
        if r is None: continue
        every.append(r)
        if s.get("cwd") and os.path.isfile(os.path.join(s["cwd"], "CONCEPTS.md")):
            mapped.append(r)
    print(f"[MEASURED·근사] 첫 파일 수정 전 탐색 · {a.since}~{a.until or '오늘'} · 메인 스레드만")
    print("  지도 있는 저장소(주 지표):", summary(mapped))
    print("  전체 저장소:", summary(every))


if __name__ == "__main__":
    main(sys.argv[1:])
