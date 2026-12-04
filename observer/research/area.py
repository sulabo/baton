#!/usr/bin/env python3
"""면적 진단: 한도 사용이 어디서 쌓이는지 나눠 본다. 판정에는 쓰지 않는다(docs/research/LOOP_PLAN.md "진단 — 2026-12-04 면적" 절).

  area.py [--since YYYY-MM-DD] [--until YYYY-MM-DD]

한도 사용 ≈ 호출마다 맥락 크기의 합. 그래서 맥락에 들어온 토큰은 그 뒤 남은 호출 수만큼 다시 읽힌다(면적 = 토큰 × 남은 호출 수).
세션 고르기·맥락·탐색 정의는 explore_cost와 같다. 맥락이 직전의 절반 아래로 떨어지면 압축으로 보고 구간을 나눈다.
근사: 맥락이 늘어난 만큼을 직전 호출의 몫으로 돌린다(도구 결과와 그 사이 사람 글·훅 주입이 섞인다).
"""
import argparse, collections, glob, os, statistics, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explore_cost as ec
import usage_week

START, SUMMARY = "고정 시작 맥락", "압축 뒤 남은 요약"
TALK, EDIT, AGENT, SKILL, EXPLORE, MCP, RUN, OTHER = ("대화(사람 글·훅 주입·답글)", "파일 수정", "서브에이전트 결과", "스킬 불러오기",
                                                      "탐색(읽기·검색)", "MCP 도구", "실행(테스트·git·빌드)", "그 밖 도구")
BIG = 10000  # 한 번에 이만큼 넘게 늘린 호출을 "큰 호출"로 센다


def category(tools):
    """호출 하나의 범주. 여러 도구가 섞이면 위에서부터 먼저 맞는 것."""
    if not tools: return TALK
    names = [str(n) for n, _ in tools]
    if any(n in ec.EDIT for n in names): return EDIT
    if any(n in ("Agent", "Task") for n in names): return AGENT
    if "Skill" in names: return SKILL
    if all(ec.is_explore(*t) for t in tools): return EXPLORE
    if any(n.startswith("mcp__") for n in names): return MCP
    if "Bash" in names: return RUN
    return OTHER


def segments(ctxs):
    """압축으로 나눈 구간 [(시작, 끝), …]. 끝은 포함하지 않는다."""
    out, start = [], 0
    for i in range(1, len(ctxs)):
        if ctxs[i] < ctxs[i - 1] * 0.5:
            out.append((start, i)); start = i
    out.append((start, len(ctxs)))
    return out


def breakdown(rows):
    """세션 하나(ec.calls 결과)의 면적. area 합 = 맥락 합 − 맥락이 줄어든 만큼의 면적(줄어든 것은 0으로 센다)."""
    r = {"area": collections.Counter(), "tokens": collections.Counter(), "big": 0, "pre": 0, "post": 0, "reads": 0, "rereads": 0}
    edited, seen = False, set()
    for k, (a, b) in enumerate(segments([c for c, _ in rows])):
        r["area"][START if k == 0 else SUMMARY] += rows[a][0] * (b - a)
        for i in range(a, b):
            c = category(rows[i][1])
            for n, inp in rows[i][1]:
                fp = usage_week.obj(inp).get("file_path") if n == "Read" else None
                if fp:
                    r["reads"] += 1; r["rereads"] += fp in seen; seen.add(fp)
            if i + 1 < b:
                d = max(0, rows[i + 1][0] - rows[i][0]); w = d * (b - i - 1)
                r["area"][c] += w; r["tokens"][c] += d
                if d >= BIG: r["big"] += w
                if c == EXPLORE: r["post" if edited else "pre"] += w
            if c == EDIT: edited = True
    return r


def subagents(session_file):
    """그 세션이 부른 서브에이전트마다 (기본 맥락, 호출 수, 맥락 합). 기록은 <세션>/subagents/agent-*.jsonl."""
    out = []
    for f in sorted(glob.glob(os.path.join(glob.escape(session_file[:-len(".jsonl")]), "subagents", "agent-*.jsonl"))):
        rows = ec.calls(f, side=True)
        if rows:
            out.append((rows[0][0], len(rows), sum(c for c, _ in rows)))
    return out


def sub_report(subs, main_total):
    if not subs:
        return ["  서브에이전트 0개 — 기록이 없거나 부르지 않았다"]
    total = sum(s[2] for s in subs); base = sum(s[0] * s[1] for s in subs)
    return [f"  서브에이전트 {len(subs)}개 · 기본 맥락 중앙값 {statistics.median(s[0] for s in subs):,.0f} · 호출 수 중앙값 {statistics.median(s[1] for s in subs):g}",
            f"  서브에이전트 맥락 합 {total / 1e6:,.0f}M = 본선 {main_total / 1e6:,.0f}M의 {total / (main_total or 1) * 100:.0f}% · 그중 기본 맥락을 다시 읽은 몫 {base / total * 100:.0f}%"]


def report(parts):
    """breakdown 결과 여러 개를 합쳐 글 줄 목록으로."""
    if not parts:
        return ["세션 0개 — 0이 아니라 셀 것이 없다"]
    area, tok = collections.Counter(), collections.Counter()
    for p in parts:
        area.update(p["area"]); tok.update(p["tokens"])
    S = sum(area.values()) or 1
    tot = lambda k: sum(p[k] for p in parts)
    out = [f"  {k:<24} 면적 {v / S * 100:5.1f}%   들어온 토큰 {tok[k] / 1e6:6.1f}M" for k, v in area.most_common()]
    out.append(f"  한 번에 {BIG:,} 토큰 넘게 늘린 호출의 몫 {tot('big') / S * 100:.1f}%")
    out.append(f"  탐색: 첫 수정 전 {tot('pre') / S * 100:.1f}% · 첫 수정 뒤 {tot('post') / S * 100:.1f}%")
    reads = tot("reads")
    out.append(f"  Read {reads:,}번 중 같은 세션에서 같은 파일 다시 읽기 {tot('rereads'):,}번" + (f" ({tot('rereads') / reads * 100:.0f}%)" if reads else ""))
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-04")
    p.add_argument("--until")
    a = p.parse_args(argv)
    sessions, _ = usage_week.collect("*", date.fromisoformat(a.since))
    until = date.fromisoformat(a.until) if a.until else None
    parts, lens, subs, main_total = [], [], [], 0
    for s in sessions:
        if until and s.get("start") and s["start"].date() > until: continue
        rows = ec.calls(s["file"])
        if not rows or len(rows) < 2: continue
        parts.append(breakdown(rows)); lens.append(len(rows))
        main_total += sum(c for c, _ in rows); subs += subagents(s["file"])
    print(f"[MEASURED·근사] 면적 진단(판정에 안 씀) · {a.since}~{a.until or '오늘'} · 메인 스레드만")
    if lens:
        print(f"  세션 {len(lens)}개 · 호출 {sum(lens):,} · 호출 수 중앙값 {statistics.median(lens):g}")
    print("\n".join(report(parts)))
    print("  — 위 표는 본선만이다. 서브에이전트는 따로(모델이 달라 한도 무게가 다를 수 있다):")
    print("\n".join(sub_report(subs, main_total)))


if __name__ == "__main__":
    main(sys.argv[1:])
