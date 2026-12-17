#!/usr/bin/env python3
"""헛탐색 비용: 세션마다 첫 파일 수정 전까지 탐색 도구가 맥락에 더한 토큰. 정의는 docs/research/LOOP_PLAN.md
"사전 등록 — 2026-12-04 헛탐색 비용" 절(계산 전에 적은 기준 — 여기서 바꾸지 않는다).

  explore_cost.py [--since YYYY-MM-DD] [--until YYYY-MM-DD]

세션 고르기는 usage_week.collect와 같다(대화형 메인 스레드, 실험 폴더·sdk 제외). 맥락 = 호출의 input+cache 합(usage_week.TOKEN_KEYS).
탐색 호출 = 도구가 전부 탐색인 호출. 탐색 토큰 = 그 호출 뒤 다음 호출 맥락이 늘어난 만큼(양수만, 09-30 귀속과 같은 근사).
"""
import argparse, os, statistics, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_week

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lib"))
from explore import EDIT, is_explore  # noqa: E402 — 정찰 알림 훅과 같은 판정(lib/explore.py)


def calls(path, side=False):
    """메인 스레드 호출을 순서대로 [(맥락 토큰, [(도구 이름, 입력), …]), …]. 못 읽으면 None. side=True면 서브에이전트 기록 파일을 읽는다.
    돌려준 입력은 usage_week.records의 캐시와 같은 객체다 — 고치지 않는다."""
    order, ctx, tools = [], {}, {}
    try:
        for d in usage_week.records(path):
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


def by_repo(rows):
    """[(저장소 이름, (탐색 호출 수, 탐색 토큰)), …] → 저장소별 요약 줄. 중앙값이 저장소 섞임 때문에 움직였는지 본다."""
    groups = {}
    for repo, r in rows:
        groups.setdefault(repo, []).append(r)
    return [f"{repo}: {summary(groups[repo])}" for repo in sorted(groups)]


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-04")
    p.add_argument("--until")
    p.add_argument("--by-repo", action="store_true", help="지도 있는 저장소를 저장소별로도 나눠 적는다(저장소 이름이 찍힌다 — 공개 글에 옮기지 않는다)")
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
            mapped.append((os.path.basename(s["cwd"].rstrip("/")), r))
    print(f"[MEASURED·근사] 첫 파일 수정 전 탐색 · {a.since}~{a.until or '오늘'} · 메인 스레드만")
    print("  지도 있는 저장소(주 지표):", summary([r for _, r in mapped]))
    if a.by_repo:
        for line in by_repo(mapped):
            print("    ", line)
    print("  전체 저장소:", summary(every))


if __name__ == "__main__":
    main(sys.argv[1:])
