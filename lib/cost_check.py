#!/usr/bin/env python3
"""/cost-check — 지난 N일 Claude Code 세션 기록에 baton 규칙(맥락이 문턱을 넘으면 인계서를 쓰고 새 세션으로)을 대입해 본다.
   cost_check.py [--days 30] [--tokens 250000] [--min-calls 20]

계산상 값이다(측정이 아니다). 읽기만 한다 — ~/.claude/projects/*/*.jsonl을 읽고, 사용자 자료는 쓰거나 보내지 않는다.
세는 방법은 연구 코드를 그대로 쓴다: 세션 고르기는 observer/research/usage_week.collect, 호출 맥락·달러·끊기 계산은
observer/research/split_sim(call_contexts → until_compaction → dollars / split_dollars, 단가 PRICES 두 벌).
창: 오늘을 포함해 지난 N일 안에 시작한 세션(첫 사람 프롬프트 날짜, 로컬 시간대).
2026-11-29 저녁 소유자 기록 재현: 세션 50개, 18.5–34.3% — split_sim으로 따로 낸 값과 같다.
"""
import argparse, os, sys
from datetime import date, timedelta

sys.dont_write_bytecode = True  # 읽기만 하는 명령 — 플러그인 폴더에 __pycache__를 남기지 않는다
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "observer", "research"))
import i18n  # noqa: E402
import split_sim, usage_week  # noqa: E402


def check(days=30, tokens=250_000, min_calls=20, today=None):
    """{"since", "seen", "counted", "crossed", "spent": [$..], "after": [$..]} — 단가 PRICES 순서대로."""
    since = (today or date.today()) - timedelta(days=days - 1)
    sessions, _ = usage_week.collect("*", since)
    data = [d for d in (split_sim.until_compaction(split_sim.call_contexts(s["file"])) for s in sessions) if len(d) >= min_calls]
    prices = list(split_sim.PRICES.values())
    runs = [[split_sim.split_dollars(d, tokens, pr) for d in data] for pr in prices]
    return {"since": since, "seen": len(sessions), "counted": len(data),
            "crossed": sum(cuts > 0 for _, cuts in runs[0]),  # 끊는 자리는 단가와 상관없다
            "spent": [sum(split_sim.dollars(d, pr) for d in data) for pr in prices],
            "after": [sum(t for t, _ in rs) for rs in runs]}


def money(xs):
    lo, hi = min(xs), max(xs)
    return f"${lo:,.0f}" if round(lo) == round(hi) else f"${lo:,.0f}–{hi:,.0f}"


def span(xs):
    """양수 비율 목록 → "18–34%"(같으면 "18%"). round()라 정확히 .5는 짝수 쪽으로 간다."""
    lo, hi = round(min(xs) * 100), round(max(xs) * 100)
    return f"{lo}%" if lo == hi else f"{lo}–{hi}%"


def change(saved, ko):
    """단가별 절감 비율 → 말. 끊는 쪽이 더 비싸면 '더 든다'로 말한다(줄어든다고 하지 않는다)."""
    up, down = [-s for s in saved if s < 0], [s for s in saved if s >= 0]
    if not up:
        return f"계산상 {span(down)} 줄어든다" if ko else f"{span(down)} less on paper"
    if not down:
        return f"계산상 {span(up)} 더 든다" if ko else f"{span(up)} more on paper"
    return (f"단가에 따라 계산상 {span(up)} 더 들거나 {span(down)} 줄어든다" if ko else
            f"{span(up)} more or {span(down)} less on paper, depending on the price set")


def report(r, days, tokens, min_calls, ko):
    # ponytail: usage_week.collect는 실험 폴더·claude -p를 날짜보다 먼저 거른다 — 그 제외 수는 전체 기간 값이라 보이지 않는다
    privacy = ("기록은 이 컴퓨터 밖으로 나가지 않는다: ~/.claude/projects의 세션 기록을 읽기만 하고, 아무것도 보내거나 저장하지 않는다."
               if ko else "Your records never leave this computer: this reads the session logs in ~/.claude/projects and "
                          "sends or saves nothing.")
    k = (f"{tokens // 10_000}만" if tokens % 10_000 == 0 else f"{tokens:,}") if ko else (f"{tokens // 1000}K" if tokens % 1000 == 0 else f"{tokens:,}")
    lines = [f"baton 비용 점검 — 계산상 값(측정 아님) · 지난 {days}일({r['since']}~, 오늘 포함)에 시작한 세션" if ko else
             f"baton cost check — a calculation, not a measurement · sessions started in the last {days} days "
             f"({r['since']} to today)"]
    if not r["seen"]:
        lines.append("  이 기간에 셀 수 있는 세션 기록을 못 찾았다(아래 가정의 제외 대상은 뺀다). 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻일 수 있다 — 기록 폴더 ~/.claude/projects와 --days를 확인한다."
                     if ko else "  No sessions found in this window (temp-folder, .data/, SDK and claude -p sessions are left out). That may mean they "
                                "could not be counted, not that nothing was spent: check ~/.claude/projects and --days.")
        return "\n".join(lines + ["", privacy])
    if not r["counted"]:
        lines.append(f"  셀 세션이 0개다. 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻일 수 있다 — 세션 {r['seen']}개 중 첫 압축 전 호출이 "
                     f"{min_calls}회 이상인 세션이 없다. --days·--min-calls를 확인한다." if ko else
                     f"  0 sessions counted. That may mean they could not be counted, not that nothing was spent: of "
                     f"{r['seen']} sessions none had {min_calls}+ calls before its first compaction. Check --days and --min-calls.")
        return "\n".join(lines + ["", privacy])
    saved = [1 - a / s if s else 0.0 for s, a in zip(r["spent"], r["after"])]
    rates = " / ".join((f"${p['read']:g}·${p['write']:g}" if ko else f"${p['read']:g}, ${p['write']:g}")
                       for p in split_sim.PRICES.values())
    n = r["crossed"]
    if ko:
        lines += [f"  세션 {r['seen']}개 중 첫 압축 전 호출이 {min_calls}회 이상인 {r['counted']}개를 셌다(짧은 세션은 뺀다)",
                  f"  API 단가로 환산하면: {money(r['spent'])}",
                  f"  맥락이 {k} 토큰을 넘을 때 인계서를 쓰고 새 세션으로 넘어갔다면: {money(r['after'])} → {change(saved, ko)}"
                  f"({k}을 넘은 세션 {n}개)" if n else
                  f"  맥락이 {k} 토큰을 넘은 세션이 없어 달라지는 몫도 없다(계산상 0%)",
                  "", "가정",
                  f"  - API 단가 환산이다. 구독(Pro·Max)이면 실제 청구액이 아니다. 단가는 두 벌이고(캐시 읽기·쓰기 100만 토큰당 {rates}),"
                  " 모델과 상관없이 고정이다.",
                  "  - 세션마다 첫 자동 압축 전까지만 센다. 서브에이전트, 임시 폴더(/tmp 등)나 .data/ 아래에서 연 세션, claude -p·SDK 실행,"
                  " Codex 세션은 빠진다 — 실제로 쓴 것보다 적게 나온다.",
                  f"  - 넘어갈 때마다 인계서 쓰기(그 시점 맥락 {split_sim.WRITE_READS}번 읽기 + 고정분), 새 세션 시작(첫 맥락 + 인계서 4,000토큰),"
                  " 방향 잡기 3번을 더한다.",
                  "  - 넘어간 뒤에도 같은 일을 같은 순서로 한다고 둔다. 새 세션이 이미 읽은 것을 다시 읽으면 그만큼 덜 줄어든다.",
                  "", privacy]
    else:
        lines += [f"  Counted {r['counted']} of {r['seen']} sessions ({min_calls}+ calls before the first compaction; "
                  "shorter ones are left out)",
                  f"  At API prices: {money(r['spent'])}",
                  f"  Had each session written a handoff and moved to a new session past {k} tokens of context: {money(r['after'])}, "
                  f"{change(saved, ko)} ({n} session{'' if n == 1 else 's'} went past {k})" if n else
                  f"  No session went past {k} tokens of context, so nothing changes (0% on paper)",
                  "", "Assumptions",
                  f"  - API prices, not your bill: on a subscription (Pro, Max) this is not what you pay. Two price sets (cache read and "
                  f"write per million tokens: {rates}), the same for every model.",
                  "  - Each session counts only up to its first auto-compaction. Subagents, sessions opened in a temp folder (/tmp and "
                  "the like) or under .data/, claude -p and SDK runs, and Codex sessions are left out, so this is lower than what you "
                  "really used.",
                  f"  - Each switch adds writing the handoff (that context read {split_sim.WRITE_READS} times plus a fixed part), starting "
                  "the new session (first context plus a 4,000-token handoff) and 3 calls to get going.",
                  "  - After a switch the same work is done in the same order. If the new session re-reads what the old one had read, "
                  "the saving is smaller.",
                  "", privacy]
    return "\n".join(lines)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--days", type=int, default=30, help="sessions started in the last N days, today included (default 30)")
    p.add_argument("--tokens", type=int, default=250_000,
                   help="context threshold in tokens (default 250000, the first default value of BATON_SPLIT_TOKENS)")
    p.add_argument("--min-calls", type=int, default=20, help="calls before the first compaction a session needs (default 20)")
    a = p.parse_args(argv)
    if a.days < 1 or a.tokens < 1000 or a.min_calls < 1:
        p.error("--days and --min-calls must be 1 or more, --tokens 1000 or more")
    ko = i18n.lang(os.getcwd()) == "ko"
    print(report(check(a.days, a.tokens, a.min_calls), a.days, a.tokens, a.min_calls, ko))


if __name__ == "__main__":
    main(sys.argv[1:])
