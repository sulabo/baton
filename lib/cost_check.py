#!/usr/bin/env python3
"""/cost-check — 지난 N일 Claude Code 세션 기록에 baton 규칙(맥락이 문턱을 넘으면 인계서를 쓰고 새 세션으로)을 대입해 본다.
   cost_check.py [--days 30] [--tokens 250000] [--min-calls 20]
   cost_check.py --where [--days 30]   한도가 어디서 쌓이는지(면적 진단, observer/research/area.py)만 보인다

계산상 값이다(측정이 아니다). 읽기만 한다 — ~/.claude/projects/*/*.jsonl을 읽고, 사용자 자료는 쓰거나 보내지 않는다.
세는 방법은 연구 코드를 그대로 쓴다: 세션 고르기는 observer/research/usage_week.collect, 호출 맥락·달러·끊기 계산은
observer/research/split_sim(until_compaction → dollars / split_dollars). 단가는 split_sim.PRICES가 아니라 청구 단가다(아래 LIST):
  보통 = Opus 5.5 정가, 캐시 쓰기는 기록에 남은 5분·1시간 비율대로, 출력 토큰을 양쪽에 같이 더한다.
  이론상 최대 = 캐시 쓰기를 모두 5분 단가로, 출력은 뺀다(어떤 청구에서도 이보다 많이 줄지 않는 쪽).
창: 오늘을 포함해 지난 N일 안에 시작한 세션(첫 사람 프롬프트 날짜, 로컬 시간대).
2026-11-30 재계산: 11-29 소유자 결과(세션 50개, 옛 단가 두 벌 18.5–34.3%)를 청구 단가로 역산하면 보통 약 15%, 이론상 최대 약 25%.
옛 단가 두 벌 중 하나(0.396·4.95)는 어떤 정가와도 맞지 않았고, 둘 다 출력을 뺐다.
"""
import argparse, collections, glob, json, os, re, statistics, sys
from datetime import date, timedelta

sys.dont_write_bytecode = True  # 읽기만 하는 명령 — 플러그인 폴더에 __pycache__를 남기지 않는다
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "observer", "research"))
import i18n  # noqa: E402
import split_sim, usage_week  # noqa: E402


LIST = {"read": 0.20, "write_5m": 5.00, "write_1h": 8.00, "output": 20.00}  # $/MTok, Opus 5.5 정가(2026-11 기준)


# ponytail: 모델 단가 비(opus 5 · sonnet 3 · haiku 1)는 가정이다 — 실제 단가가 아니라 한도에서의 무게를 가르는 어림. 모르는 모델과 fable은 opus와 같게 둔다.
MODEL_RATIO = (("haiku", 1), ("sonnet", 3), ("opus", 5))
MODEL_RATIO_DEFAULT = 5


def model_ratio(model):
    name = (model or "").lower()
    return next((r for k, r in MODEL_RATIO if k in name), MODEL_RATIO_DEFAULT)


def model_family(model):
    name = (model or "").lower()
    return next((k for k, _ in MODEL_RATIO if k in name), model or "?")


def call_usage(path):
    """메인 스레드 API 호출마다 (맥락, 출력, 5분 쓰기, 1시간 쓰기). 거르는 법은 split_sim.call_contexts와 같다(맥락 목록이 같다).
    한 호출이 내용 블록마다 한 줄씩 남으면 출력은 가장 큰 값을 쓴다(앞 줄은 덜 센 중간값이다)."""
    out, idx = [], {}
    obj, num = usage_week.obj, usage_week.tokens
    try:
        fh = open(path, encoding="utf-8", errors="ignore")
    except OSError:
        return out
    with fh:
        for ln in fh:
            try: d = json.loads(ln)
            except json.JSONDecodeError: continue
            if not isinstance(d, dict) or d.get("isSidechain") or d.get("type") != "assistant": continue
            m = obj(d.get("message"))
            if m.get("model") == "<synthetic>": continue
            u = obj(m.get("usage"))
            o = num(u.get("output_tokens"))
            mid = m.get("id") if isinstance(m.get("id"), (str, int)) else None
            if mid in idx:
                i = idx[mid]; out[i] = (out[i][0], max(out[i][1], o), out[i][2], out[i][3])
                continue
            ctx = sum(num(u.get(k)) for k in usage_week.TOKEN_KEYS)
            if ctx <= 0: continue
            cc = obj(u.get("cache_creation"))
            idx[mid] = len(out)
            out.append((ctx, o, num(cc.get("ephemeral_5m_input_tokens")), num(cc.get("ephemeral_1h_input_tokens"))))
    return out


def check(days=30, tokens=250_000, min_calls=20, today=None):
    """{"since", "seen", "counted", "crossed", "share_1h", "spent": [$보통, $최대], "after": [$보통, $최대]}.
    share_1h: 셀 호출의 캐시 쓰기 중 1시간 몫(기록에 나뉜 값이 없으면 None — 1시간으로 친다, Claude Code가 쓰는 쪽)."""
    since = (today or date.today()) - timedelta(days=days - 1)
    sessions, _ = usage_week.collect("*", since)
    data, output, w5, w1 = [], 0, 0, 0
    for s in sessions:
        calls = call_usage(s["file"])
        ctxs = split_sim.until_compaction([c[0] for c in calls])
        if len(ctxs) < min_calls: continue
        data.append(ctxs)
        for _, o, a, b in calls[:len(ctxs)]:
            output += o; w5 += a; w1 += b
    share_1h = w1 / (w1 + w5) if w1 + w5 else None
    write = LIST["write_1h"] if share_1h is None else share_1h * LIST["write_1h"] + (1 - share_1h) * LIST["write_5m"]
    billed, top = {"read": LIST["read"], "write": write}, {"read": LIST["read"], "write": LIST["write_5m"]}
    out_dollars = output * LIST["output"] / 1e6  # 넘어가도 출력은 같다고 본다 — 인계서 쓰기 출력은 split_sim 고정분에 들어 있다
    runs = [[split_sim.split_dollars(d, tokens, pr) for d in data] for pr in (billed, top)]
    return {"since": since, "seen": len(sessions), "counted": len(data), "share_1h": share_1h,
            "crossed": sum(cuts > 0 for _, cuts in runs[0]),  # 끊는 자리는 단가와 상관없다
            "spent": [sum(split_sim.dollars(d, billed) for d in data) + out_dollars, sum(split_sim.dollars(d, top) for d in data)],
            "after": [sum(t for t, _ in runs[0]) + out_dollars, sum(t for t, _ in runs[1])]}


TEAM_ISSUE = "https://github.com/sulabo/baton/issues/52"
REPO = "github.com/sulabo/baton"


def installed(here=HERE):
    """플러그인으로 설치돼 돌고 있는가(Claude Code·Codex는 플러그인을 ~/.claude/plugins(CLAUDE_CONFIG_DIR를 정했으면 그 아래)·~/.codex/plugins 아래에 둔다). 저장소 클론이면 False."""
    parts = os.path.normpath(here).split(os.sep)
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    if cfg and os.path.realpath(here).startswith(os.path.join(os.path.realpath(cfg), "plugins") + os.sep):
        return True
    return "plugins" in parts and any(p in (".claude", ".codex") for p in parts)


def next_step(ko, is_installed):
    """결과를 낸 실행의 맨 끝 한 줄 — 다음 단계 안내. 가격은 말하지 않는다. 오류·0건 출력에는 붙이지 않는다(2026-11-30 소유자 결정)."""
    if is_installed:
        return (f"팀 버전을 쓰고 싶으면 이슈 #52에 👍를 남겨 주세요: {TEAM_ISSUE}" if ko else
                f"Would you use a team version? Give issue #52 a 👍: {TEAM_ISSUE}")
    return ("이 규칙을 쓰려면 Claude Code에서 /plugin marketplace add sulabo/baton, 이어서 /plugin install baton@baton. "
            f"팀 버전을 쓰고 싶으면 이슈 #52에 👍: {TEAM_ISSUE}" if ko else
            "To use this rule, install baton in Claude Code: /plugin marketplace add sulabo/baton, then /plugin install baton@baton. "
            f"Would you use a team version? Give issue #52 a 👍: {TEAM_ISSUE}")


def many(n, word):
    """영어 단수·복수."""
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def money(x):
    return f"${x:,.0f}"


def change(saved, ko):
    """절감 비율 → 말. 끊는 쪽이 더 비싸면 '더 든다'로 말한다(줄어든다고 하지 않는다). round()라 정확히 .5는 짝수 쪽."""
    pct = round(abs(saved) * 100)
    if saved < 0:
        return f"계산상 {pct}% 더 든다" if ko else f"{pct}% more on paper"
    return f"계산상 {pct}% 줄어든다" if ko else f"{pct}% less on paper"


def share_line(r, days, k, saved, ko):
    """캡처해서 올리기 좋은 한 줄. 금액은 넣지 않는다(개인 지출이라 올리기 꺼린다) — 세션 수와 비율, '계산'이라는 말만."""
    if ko:
        return (f"공유용 한 줄: 지난 {days}일 Claude Code 세션 {r['counted']}개 중 {r['crossed']}개가 맥락 {k} 토큰을 넘었다. "
                f"그때 새 세션으로 넘어갔다면 API 단가로 {change(saved, ko)}(측정 아님). baton /cost-check · {REPO}")
    return (f"To share: {r['crossed']} of {many(r['counted'], 'Claude Code session')} in the last {days} days went past {k} tokens of "
            f"context. Moving to a fresh session there comes to {change(saved, ko)} at API prices (a calculation, not a "
            f"measurement). baton /cost-check · {REPO}")


def report(r, days, tokens, min_calls, ko, is_installed=None):
    # ponytail: usage_week.collect는 실험 폴더·claude -p를 날짜보다 먼저 거른다 — 그 제외 수는 전체 기간 값이라 보이지 않는다
    privacy = (f"기록은 이 컴퓨터 밖으로 나가지 않는다: {usage_week.projects_shown()}의 세션 기록을 읽기만 하고, 아무것도 보내거나 저장하지 않는다."
               if ko else f"Your records never leave this computer: this reads the session logs in {usage_week.projects_shown()} and "
                          "sends or saves nothing.")
    k = (f"{tokens // 10_000}만" if tokens % 10_000 == 0 else f"{tokens:,}") if ko else (f"{tokens // 1000}K" if tokens % 1000 == 0 else f"{tokens:,}")
    lines = [f"baton 비용 점검 — 계산상 값(측정 아님) · 지난 {days}일({r['since']}~, 오늘 포함)에 시작한 세션" if ko else
             f"baton cost check — a calculation, not a measurement · sessions started in the last {days} days "
             f"({r['since']} to today)"]
    if not r["seen"]:
        lines.append(f"  이 기간에 셀 수 있는 세션 기록을 못 찾았다(아래 가정의 제외 대상은 뺀다). 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻일 수 있다 — 기록 폴더 {usage_week.projects_shown()}와 --days를 확인한다."
                     if ko else "  No sessions found in this window (temp-folder, .data/, SDK and claude -p sessions are left out). That may mean they "
                                f"could not be counted, not that nothing was spent: check {usage_week.projects_shown()} and --days.")
        return "\n".join(lines + ["", privacy])
    if not r["counted"]:
        lines.append(f"  셀 세션이 0개다. 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻일 수 있다 — 세션 {r['seen']}개 중 첫 압축 전 호출이 "
                     f"{min_calls}회 이상인 세션이 없다. --days·--min-calls를 확인한다." if ko else
                     f"  0 sessions counted. That may mean they could not be counted, not that nothing was spent: of "
                     f"{many(r['seen'], 'session')} none had {min_calls}+ calls before its first compaction. Check --days and --min-calls.")
        return "\n".join(lines + ["", privacy])
    saved = [1 - a / s if s else 0.0 for s, a in zip(r["spent"], r["after"])]
    n, sh = r["crossed"], r["share_1h"]
    p = LIST
    if ko:
        mix = "기록에 5분·1시간 구분이 없어 1시간으로 쳤다" if sh is None else f"이 기간 캐시 쓰기의 {round(sh * 100)}%가 1시간"
        lines += [f"  세션 {r['seen']}개 중 첫 압축 전 호출이 {min_calls}회 이상인 {r['counted']}개를 셌다(짧은 세션은 뺀다)",
                  f"  API 단가로 환산하면: {money(r['spent'][0])}(출력 포함)",
                  f"  맥락이 {k} 토큰을 넘을 때 인계서를 쓰고 새 세션으로 넘어갔다면: {money(r['after'][0])} → {change(saved[0], ko)}"
                  f"({k}을 넘은 세션 {n}개)" if n else
                  f"  맥락이 {k} 토큰을 넘은 세션이 없어 달라지는 몫도 없다(계산상 0%)"]
        if n:
            lines.append(f"  이론상 최대: 캐시 쓰기가 모두 5분 단가이고 출력을 빼면 {change(saved[1], ko)}")
            lines += ["", share_line(r, days, k, saved[0], ko)]
        lines += ["", "가정",
                  f"  - API 단가 환산이다. 구독(Pro·Max)이면 실제 청구액이 아니다. 단가는 Opus 5.5 정가(100만 토큰당 캐시 읽기 ${p['read']:g},"
                  f" 캐시 쓰기 5분 ${p['write_5m']:g}·1시간 ${p['write_1h']:g}, 출력 ${p['output']:g})이고 모델과 상관없이 같다."
                  f" 캐시 쓰기는 기록대로 나눠 친다({mix}).",
                  "  - 출력 토큰은 넘어가도 같다고 보고 양쪽에 같이 더한다(인계서를 쓰는 출력은 아래 고정분에 들어 있다).",
                  "  - 세션마다 첫 자동 압축 전까지만 센다. 서브에이전트, 임시 폴더(/tmp 등)나 .data/ 아래에서 연 세션, claude -p·SDK 실행,"
                  " Codex 세션은 빠진다 — 실제로 쓴 것보다 적게 나온다.",
                  f"  - 넘어갈 때마다 인계서 쓰기(그 시점 맥락 {split_sim.WRITE_READS}번 읽기 + 고정분), 새 세션 시작(첫 맥락 + 인계서 4,000토큰),"
                  " 방향 잡기 3번을 더한다.",
                  "  - 넘어간 뒤에도 같은 일을 같은 순서로 한다고 둔다. 새 세션이 이미 읽은 것을 다시 읽으면 그만큼 덜 줄어든다.",
                  "", privacy]
    else:
        mix = ("no 5-minute/1-hour split in the logs, so all counted as 1-hour" if sh is None else
               f"{round(sh * 100)}% of cache writes in this window were 1-hour")
        lines += [f"  Counted {r['counted']} of {many(r['seen'], 'session')} ({min_calls}+ calls before the first compaction; "
                  "shorter ones are left out)",
                  f"  At API prices: {money(r['spent'][0])} (output included)",
                  f"  Had each session written a handoff and moved to a new session past {k} tokens of context: {money(r['after'][0])}, "
                  f"{change(saved[0], ko)} ({n} session{'' if n == 1 else 's'} went past {k})" if n else
                  f"  No session went past {k} tokens of context, so nothing changes (0% on paper)"]
        if n:
            lines.append(f"  In theory, at most: {change(saved[1], ko)} if every cache write were billed at the 5-minute price "
                         "and output left out")
            lines += ["", share_line(r, days, k, saved[0], ko)]
        lines += ["", "Assumptions",
                  f"  - API prices, not your bill: on a subscription (Pro, Max) this is not what you pay. Opus 5.5 list prices per million "
                  f"tokens (cache read ${p['read']:g}, cache write ${p['write_5m']:g} for 5 minutes or ${p['write_1h']:g} for 1 hour, "
                  f"output ${p['output']:g}), the same for every model. Cache writes are priced as the logs split them ({mix}).",
                  "  - Output tokens are taken to be the same after a switch and added to both sides (writing the handoff is in the "
                  "fixed part below).",
                  "  - Each session counts only up to its first auto-compaction. Subagents, sessions opened in a temp folder (/tmp and "
                  "the like) or under .data/, claude -p and SDK runs, and Codex sessions are left out, so this is lower than what you "
                  "really used.",
                  f"  - Each switch adds writing the handoff (that context read {split_sim.WRITE_READS} times plus a fixed part), starting "
                  "the new session (first context plus a 4,000-token handoff) and 3 calls to get going.",
                  "  - After a switch the same work is done in the same order. If the new session re-reads what the old one had read, "
                  "the saving is smaller.",
                  "", privacy]
    lines.append(next_step(ko, installed() if is_installed is None else is_installed))
    return "\n".join(lines)


WHERE_TOP = 3
RUN_TOP = 5
SUB_TOP = 5
IDLE_TOP = 5   # 안 부른 것을 묶음·이름으로 보일 개수
BUNDLE_TOP = 3  # 묶음별 크기·횟수를 안 부른 것과 부른 것에서 큰 순으로 각각 이만큼
IDLE_RECENT = 5  # 목록은 가장 최근 세션 이만큼의 것을 합친다 — 세션 하나만 보면 다른 폴더의 세션(에이전트·MCP 구성이 다르다)이 걸린다
HOOK_HEAD_SHOW = 24  # 훅 글 첫머리를 보일 글자 수. 경로는 가리고, 비밀값·개인 자료 단어가 있으면 첫머리를 보이지 않는다
HOOK_TOP = 3
# 제안 줄을 낼 문턱. ponytail: 한 사람 기록을 보고 정한 기본값이다 — 다른 사람 기록에서 제안이 너무 자주·드물게 나오면 조정한다
ADVISE_IDLE_SKILLS = 10  # 안 부른 스킬이 이만큼 이상일 때
ADVISE_HOOK_TIMES = 20   # 같은 훅 글이 이만큼 이상 들어왔을 때
ADVISE_INST = 0.03       # 지침 파일이 그 세션들 맥락 합에서 이만큼 이상일 때


def where_labels(ko):
    """area 범주 → 보일 이름. 한국어는 여기 없는 범주면 area의 이름을 그대로 쓴다."""
    import area  # --where에서만 부른다 — 연구 코드가 깨져도 비용 보고는 돌게
    if ko:
        return {area.START: "고정 시작 맥락(시스템 지침·도구 목록·첫 주입)", area.TALK: "대화(사람 글·훅 주입·답글)",
                area.RUN: "실행(명령을 쓰고 출력을 받는 호출)"}
    return {area.START: "fixed starting context (system prompt, tool list, first injections)",
            area.SUMMARY: "summaries left after compaction", area.TALK: "conversation (your messages, hook text, replies)",
            area.EDIT: "file edits", area.AGENT: "subagent answers", area.SKILL: "loading skills",
            area.EXPLORE: "exploring (reading and searching)", area.MCP: "MCP tools",
            area.RUN: "running commands (writing them and reading the output)", area.OTHER: "other tools",
            area.S_INST: "instruction files (CLAUDE.md and the like)", area.S_MEM: "memory index", area.S_SKILL: "skill list",
            area.S_AGENT: "agent list", area.S_MCP: "MCP server instructions", area.S_TOOLS: "list of tools loaded on demand",
            area.S_HOOK: "text hooks add at the start", area.S_HOOK1: "text hooks add to the first request", area.S_SYS: "system prompt", area.S_BUILTIN: "built-in tool definitions",
            area.S_MCPTOOL: "MCP tool definitions", area.S_REST: "the rest (the first request and whatever the record does not separate)",
            area.R_OUT: "command output", area.R_CMD: "commands the AI wrote (scripts included)",
            area.R_SAY: "other text the AI wrote (thinking, replies)", area.R_IN: "text that came in between (hooks, your messages)",
            area.R_REST: "not separated", area.NO_KIND: "kind not recorded"}


def bundle_rows(now, size, calls_of):
    """실린 것을 끌 수 있는 묶음으로 모은 줄 [(묶음, 어림 토큰 또는 None, 부른 횟수, {종류: 실린 수})]. 0번 부른 것 먼저, 그 안에서 큰 순.
    크기를 못 나눈 이름이 하나라도 있으면 그 묶음의 토큰은 None(0이 아니다)."""
    import area
    tok, rows = collections.Counter(), {}
    for (k, n, _), v in size.items(): tok[k, n] += v
    for k, names in now.items():
        for n in names:
            r = rows.setdefault(area.bundle(k, n), [0, 0, collections.Counter()])
            r[0] = None if r[0] is None or (k, n) not in tok else r[0] + tok[k, n]
            r[1] += calls_of[k, n]; r[2][k] += 1
    return sorted(((g, *r) for g, r in rows.items()), key=lambda r: (r[2] > 0, -(r[1] or 0), r[0]))


def where(days=30, today=None):
    """한도가 어디서 쌓이나: {"since", "seen", "counted", "calls", "top": [(범주, 몫)], "subs": (개수, 본선 대비 몫, 시작 맥락 중앙값,
    호출 수 중앙값) 또는 None, "reads", "rereads", "partial",
    "start": (나눈 세션 수, 시작 맥락 중앙값, [(출처, 그 세션들 맥락 합에서의 몫)]) 또는 None,
    "run": (나눈 세션 수, [(내역, 그 세션들 맥락 합에서의 몫)], [(명령 종류, 그 출력의 몫)] 큰 순 RUN_TOP개, 명령 종류 수) 또는 None —
    실행 범주 호출이 늘린 맥락의 내역(area.run_parts),
    "sub_start": (출처별로 나눈 서브에이전트 수, [(출처, 그 서브에이전트들 맥락 합에서의 몫)], [(종류, 개수, 시작 맥락 중앙값, 서브에이전트 전체
    맥락 합에서의 몫)] 큰 순 SUB_TOP개, 종류 수) 또는 None — 나눈 수가 0이면 출처 목록은 비고, 0이 아니라 못 나눈 것이다}. 시작 맥락 출처의 몫 = 그 출처 토큰 × 세션 호출 수 (압축 뒤에도 다시 붙으므로 — 그래서 첫 압축 전만 세는 "고정 시작 맥락"보다 크다). 첫 요청에 붙은 훅 글과 못 가른 것(area.S_ONCE)은 첫 압축 전 호출 수만. 몫 = 그 범주가 늘린 맥락 × 남은 호출 수 ÷ 본선 맥락 합(area.breakdown)."""
    import area, explore_cost
    since = (today or date.today()) - timedelta(days=days - 1)
    sessions, _ = usage_week.collect("*", since)
    parts, subs, calls, total = [], [], 0, 0
    lists, loaded, events, hooks = [], set(), set(), {}  # (시작 시각, 그 세션의 목록, 크기·별칭), 불러 둔 기록이 있는 스킬, 기간 안의 호출(복사된 줄은 하나로), 훅이 넣은 글
    st, st_first, st_total = {}, [], 0
    wt, wparts, wmodels, wseen = collections.Counter(), collections.Counter(), collections.Counter(), False  # 한도 무게 나누기
    lg_n, lg_models, lg_w, lg_main = 0, collections.Counter(), 0.0, 0.0  # 릴레이 다리 비교
    rp, rk, rn, r_total = collections.Counter(), collections.Counter(), 0, 0
    for s in sessions:
        rows = explore_cost.calls(s["file"])
        u = area.usage(s["file"])  # 호출이 하나뿐인 세션에서 부른 것도 부른 것이다 — 아래 건너뛰기보다 먼저 센다
        if u:
            if any(u[0].values()) and s["start"]: lists.append((s["start"], u[0], area.carried(s["file"])))
            loaded |= u[1]["skill"]
            for k, (n, t) in u[2].items():
                e = hooks.setdefault(k, [0, 0]); e[0] += n; e[1] += t
        mains = area.weights(s["file"])
        events.update(area.file_calls(s["file"]))
        side = os.path.join(glob.escape(s["file"][:-len(".jsonl")]), "subagents")
        for f in glob.glob(os.path.join(side, "workflows", "*", "*.jsonl")): events.update(area.file_calls(f))
        for f in [s["file"]] + sorted(glob.glob(os.path.join(side, "*.jsonl"))):
            x = mains if f == s["file"] else area.weights(f)
            if f != s["file"]: events.update(area.file_calls(f))  # weights가 방금 파싱한 것을 다시 쓴다
            if x:
                wseen = True; wt.update(x["tokens"]); wparts.update(x["out_parts"]); wmodels.update(x["models"])
        main_ratio = model_ratio(collections.Counter(mains["models"]).most_common(1)[0][0]) if mains and mains["models"] else MODEL_RATIO_DEFAULT
        for lg in area.relay_legs(s["file"]):
            lg_n += 1; lg_models[model_family(lg["model"])] += 1
            lg_w += lg["leg_w"] * model_ratio(lg["model"]); lg_main += lg["main_w"] * main_ratio
        if not rows or len(rows) < 2: continue  # 호출 하나로는 무엇이 맥락을 늘렸는지 볼 수 없다
        parts.append(area.breakdown(rows)); calls += len(rows); total += sum(c for c, _ in rows)
        r = area.run_parts(s["file"], rows)
        if r:
            rp += r[0]; rk += r[1]; rn += 1; r_total += sum(c for c, _ in rows)
        sp = area.start_parts(s["file"], rows[0][0])
        subs += area.subagents(s["file"])  # 다른 파일을 읽는다 — 같은 파일 읽기(calls·run_parts·start_parts)를 이어 붙여 한 번만 파싱되게 맨 뒤에
        if sp:
            a0, b0 = area.segments([c for c, _ in rows])[0]; first_seg = b0 - a0
            st_first.append(rows[0][0]); st_total += sum(c for c, _ in rows)
            for k, v in sp.items():
                st[k] = st.get(k, 0) + v * (first_seg if k in area.S_ONCE else len(rows))
    shares = {}
    for p in parts:
        for k, v in p["area"].items():
            shares[k] = shares.get(k, 0) + v
    top = sorted(((k, v / total) for k, v in shares.items() if k != area.SHRINK and v > 0), key=lambda kv: -kv[1])[:WHERE_TOP] if total else []
    sub = (len(subs), sum(x[2] for x in subs) / total, statistics.median(x[0] for x in subs),
           statistics.median(x[1] for x in subs)) if subs and total else None
    sub_start = None
    if sub:
        split = [x for x in subs if x[4]]; split_total = sum(x[2] for x in split); src, kinds = collections.Counter(), {}
        for x in split: src.update(x[4])
        for x in subs: kinds.setdefault(x[3], []).append(x)
        all_total = sum(x[2] for x in subs) or 1
        sub_start = (len(split) if split_total else 0,
                     sorted(((k, v / split_total) for k, v in src.items()), key=lambda kv: (kv[0] == area.S_REST, -kv[1])) if split_total else [],
                     sorted(((k, len(v), statistics.median(x[0] for x in v), sum(x[2] for x in v) / all_total) for k, v in kinds.items()),
                            key=lambda r: (-r[3], r[0]))[:SUB_TOP], len(kinds))
    tot = lambda k: sum(p[k] for p in parts)
    start = (len(st_first), statistics.median(st_first),
             sorted(((k, v / st_total) for k, v in st.items()), key=lambda kv: (kv[0] == area.S_REST, -kv[1]))) if st_total else None
    run = (rn, sorted(((k, v / r_total) for k, v in rp.items() if v > 0), key=lambda kv: (kv[0] == area.R_REST, -kv[1])),
           [(k, v / r_total) for k, v in rk.most_common(RUN_TOP) if v > 0], sum(v > 0 for v in rk.values())) if r_total and sum(rp.values()) > 0 else None
    idle = None
    if lists:  # 지금 실리는 것만 본다 — 기간 중에 이미 끈 스킬을 "안 부른 것"으로 다시 꺼내지 않게
        recent = sorted(lists, key=lambda x: x[0])[-IDLE_RECENT:]
        now = {k: set().union(*(u[k] for _, u, _ in recent)) for k in area.USE_KINDS}
        heavy, alias, tails = {}, {}, {}
        for _, _, (sz, al) in recent:  # 같은 이름은 그 이름이 실린 가장 최근 세션의 크기 — 세션끼리 조각을 섞으면 부푼다
            newer = {k[:2] for k in sz}
            heavy = {**{k: v for k, v in heavy.items() if k[:2] not in newer}, **sz}; alias.update(al)
        for n in now["skill"]: tails.setdefault(n.split(":")[-1], []).append(n)
        for t, ns in tails.items():  # 앞의 "플러그인:"을 떼고 부른 것 — 가리키는 스킬이 하나일 때만
            if t not in now["skill"] and len(ns) == 1: alias.setdefault(t, ns[0])
        calls_of = collections.Counter((k, alias.get(n, n) if k == "skill" else n) for k, n, _ in events)
        for n in {alias.get(n, n) for n in loaded}: calls_of["skill", n] = calls_of["skill", n] or 1  # 불러 둔 기록만 있으면 적어도 한 번
        gone = {k: sorted(n for n in v if not calls_of[k, n]) for k, v in now.items()}
        groups = collections.Counter(x.split(":", 1)[0] if ":" in x else "" for x in gone["skill"])
        size = collections.Counter(x.split(":", 1)[0] if ":" in x else "" for x in now["skill"])
        idle = {"skill": (len(now["skill"]), len(gone["skill"]), [(g, n, size[g]) for g, n in groups.most_common(IDLE_TOP)]),
                "agent": (len(now["agent"]), gone["agent"]), "mcp": (len(now["mcp"]), gone["mcp"]), "sessions": len(recent),
                "bundles": bundle_rows(now, heavy, calls_of)}
    again = {k: v for k, v in hooks.items() if v[0] > 1}  # 한 번 들어온 글은 반복이 아니다
    hook_top = [(k[0], k[1], n, t / n) for k, (n, t) in sorted(again.items(), key=lambda kv: (-kv[1][1], kv[0]))][:HOOK_TOP]
    weights = {"tokens": dict(wt), "out_parts": dict(wparts), "models": wmodels} if wseen and sum(wt.values()) else None
    legs = {"n": lg_n, "models": lg_models, "leg_w": lg_w, "main_w": lg_main} if lg_n else None
    return {"weights": weights, "legs": legs, "idle": idle, "hooks": hook_top, "hook_max": max((v[0] for v in again.values()), default=0), "run": run, "start": start, "sub_start": sub_start, "since": since, "seen": len(sessions), "counted": len(parts), "calls": calls, "top": top, "subs": sub,
            "reads": tot("reads"), "rereads": tot("rereads"), "partial": tot("partial")}


def idle_lines(w, ko):
    """--where 보고의 "실리는데 안 부른 것"·"훅이 반복해 넣은 글"·제안 줄. 목록 기록이 없고 반복된 훅 글도 없으면 빈 목록."""
    import area
    idle, hooks, out, tips = w.get("idle"), w.get("hooks") or [], [], []
    home, terms = os.path.expanduser("~"), ()
    try:
        import config, handoff_check
        terms = config.terms("private_terms")
    except Exception:
        handoff_check = None

    def head(text):
        """보일 첫머리 — 경로는 …로 가린다. 비밀값·개인 자료 목록 단어가 있거나 검사기를 못 부르면 보이지 않는다(다른 프로젝트의 글일 수 있다)."""
        if handoff_check is None or handoff_check.leaks(text.replace(home, "~"), terms):
            return ""
        return re.sub(r"(~|/)[^\s\"']*", "…", text.replace(home, "~"))[:HOOK_HEAD_SHOW].rstrip()
    names = lambda xs: ", ".join(xs[:IDLE_TOP]) + ((f" 외 {len(xs) - IDLE_TOP}" if ko else f" and {len(xs) - IDLE_TOP} more") if len(xs) > IDLE_TOP else "")
    if idle:
        (sn, sg, groups), (an, ag), (mn, mg) = idle["skill"], idle["agent"], idle["mcp"]
        ns = idle["sessions"]
        out.append(f"  실리는데 안 부른 것: 가장 최근 세션 {ns}개의 목록에 있는데, 이 기간에 한 번도 부르지 않았다(서브에이전트가 부른 것까지 셈)" if ko else
                   f"  Listed but never called: on the list in the {ns} most recent session{'' if ns == 1 else 's'}, and not called once in this window, by you, the main thread or a subagent")
        if sn:
            bunch = " · ".join(f"{g or ('묶음 없음' if ko else 'no plugin')} {n}/{t}" for g, n, t in groups)
            out.append((f"    - 스킬: 목록 {sn}개 중 {sg}개" + (f" — 묶음별(안 부른 수/실린 수) {bunch}" if sg else "")) if ko else
                       (f"    - Skills: {sg} of {sn} listed" + (f"; by plugin (not called/listed): {bunch.replace(' · ', ', ')}" if sg else "")))
        if an:
            out.append((f"    - 에이전트 종류(기본 제공 제외): 목록 {an}종 중 {len(ag)}종" + (f" — {names(ag)}" if ag else "")) if ko else
                       (f"    - Agent kinds (built-in ones left out): {len(ag)} of {an} listed" + (f": {names(ag)}" if ag else "")))
        if mn:
            out.append((f"    - MCP 서버: {mn}개 중 {len(mg)}개" + (f" — {names(mg)}" if mg else "")) if ko else
                       (f"    - MCP servers: {len(mg)} of {mn}" + (f": {names(mg)}" if mg else "")))
        every = idle.get("bundles") or []
        rows = [r for r in every if not r[2]][:BUNDLE_TOP] + [r for r in every if r[2]][:BUNDLE_TOP]
        if rows:
            unit = {"skill": ("스킬", "skill"), "agent": ("에이전트", "agent"), "mcp": ("MCP", "MCP server")}
            out.append("    플러그인·MCP 서버별 크기와 부른 횟수(안 부른 것과 부른 것에서 큰 순으로 셋씩). 끄면 시작 맥락에서 많아야 이만큼 빠진다(계산)" if ko else
                       "    Size and calls by plugin or MCP server (the three largest never called, then the three largest called). Turning one off takes at most this much out of the starting context (calculated)")
            for g, t, n, c in rows:
                has = " · ".join(f"{unit[k][0]} {c[k]}" for k in area.USE_KINDS if c[k]) if ko else ", ".join(many(c[k], unit[k][1]) for k in area.USE_KINDS if c[k])
                out.append(f"    - {g or '플러그인에 속하지 않은 것(하나씩 끈다)'}: {'크기 못 나눔' if t is None else f'약 {t:,.0f}토큰'} · {n:,}번 ({has})" if ko else
                           f"    - {g or 'not in a plugin (turned off one by one)'}: {'size could not be split' if t is None else f'about {t:,.0f} tokens'}, {many(n, 'call')} ({has})")
            if len(every) > len(rows):
                out.append(f"    작은 {len(every) - len(rows)}개는 줄였다" if ko else f"    {len(every) - len(rows)} smaller ones not shown")
        if sg >= ADVISE_IDLE_SKILLS:
            tips.append("안 부른 스킬 묶음은 그 플러그인을 끄거나 스킬을 지우면 시작 맥락에서 빠진다. 서브에이전트도 같은 목록을 안고 시작한다." if ko else
                        "Skills you never call leave the starting context when you turn their plugin off or remove them. Subagents start with the same list.")
    elif w.get("counted"):
        out.append("  실리는데 안 부른 것: 목록 기록이 있는 세션이 없어 세지 못했다(없다는 뜻이 아니다)." if ko else
                   "  Listed but never called: no session kept a record of its lists, so this could not be counted (that does not mean there is nothing).")
    if hooks:
        out.append("  훅이 반복해 넣은 글(같은 훅·같은 첫머리끼리 묶음, 큰 순)" if ko else
                   "  Text that hooks put in again and again (grouped by hook and opening words, largest first)")
        quoted = lambda h: ' "%s"' % h if h else ""  # f-string 식 안에 역슬래시를 쓰면 Python 3.11까지는 문법 오류다
        shown = [(name + quoted(head(h)), n, each) for name, h, n, each in hooks]
        out += [(f"    - {label} {n:,}번 · 한 번에 약 {each:,.0f}토큰" if ko else
                 f"    - {label} {n:,} times, about {each:,.0f} tokens each") for label, n, each in shown]
        if w.get("hook_max", 0) >= ADVISE_HOOK_TIMES:
            tips.append("같은 글을 되풀이해 넣는 훅은 끄거나 글을 줄일 수 있는지 본다. 들어온 글은 그 뒤 호출마다 다시 읽힌다." if ko else
                        "See whether a hook that keeps adding the same text can be turned off or made shorter. What it adds is read again on every later call.")
    inst = dict(w["start"][2]).get(area.S_INST, 0) if w.get("start") else 0
    if inst >= ADVISE_INST:
        tips.append("AI에게 되풀이해 고쳐 준 규칙은 지침 파일에 줄을 더하기 전에 자동 검사(린트·테스트·훅)로 옮길 수 있는지 본다. 테스트와 린트는 맥락에 실리지 않고, 훅은 걸릴 때만 글을 넣는다." if ko else
                    "Before adding a line to an instruction file for a correction you keep making, see whether a lint rule, a test or a hook can hold it. A test or a lint rule takes no context, and a hook adds text only when it fires.")
    if tips:
        tips.append("지침 문장이 낡았는지, 규칙끼리 부딪히는지는 이 계산으로 볼 수 없다. Claude에게 \"프롬프트 감사와 하네스 감사를 해 줘\"(prompt audit, harness audit)라고 맡길 수 있다." if ko else
                    "This calculation cannot tell whether an instruction is out of date or two rules pull against each other. Ask Claude for a prompt audit and a harness audit.")
        out.append("  해 볼 것(계산이 아니라 제안)" if ko else "  Things to try (suggestions, not a calculation)")
        out += [f"    - {t}" for t in tips]
    return out


def weight_lines(w, ko):
    """--where 보고의 "한도 무게"(종류별 몫·보이지 않는 출력·파일에 쓴 글 값)와 "릴레이 다리" 블록. 기록이 없으면 그 블록은 뺀다."""
    import area
    out, x, lg = [], w.get("weights"), w.get("legs")
    if x:
        t = x["tokens"]
        parts = {"in": area.W_IN * t["in"], "cr": area.W_CR * t["cr"], "cw": area.W_CW5 * t["cw5"] + area.W_CW1 * t["cw1"], "out": area.W_OUT * t["out"]}
        total = sum(parts.values())
        if total:
            pc = lambda k: f"{parts[k] / total * 100:.0f}%"
            think = max(t["out"] - sum(x["out_parts"].values()), 0) / t["out"] * 100 if t["out"] else 0
            file_w = x["out_parts"].get("file", 0) * area.W_OUT
            if ko:
                out += [f"  한도 무게(어림): 캐시 읽기 {pc('cr')} · 캐시 쓰기 {pc('cw')} · 출력 {pc('out')}",
                        f"    출력 중 화면에 안 보이는 몫(생각 등) 약 {think:.0f}%" + (f" · 파일에 쓴 글 1토큰에 한도 약 {total / file_w:,.0f}토큰어치(입력 토큰 값으로)" if file_w else "")]
            else:
                out += [f"  Limit weight (estimate): cache reads {pc('cr')} · cache writes {pc('cw')} · output {pc('out')}",
                        f"    Share of output you never see on screen (thinking and the like) about {think:.0f}%"
                        + (f" · each token written into a file costs about {total / file_w:,.0f} tokens of limit (counted as input tokens)" if file_w else "")]
    if lg and lg["leg_w"] > 0:
        names = " · ".join(f"{k} {v}" for k, v in lg["models"].most_common())
        m = lg["main_w"] / lg["leg_w"]
        out.append(f"  릴레이 다리 {lg['n']}개({names}): 같은 일을 주 대화에서 했다면 계산상 {m:.1f}배 무거웠다(어림 — 주 대화가 이미 아는 것은 못 침, 모델 단가 비 5:3:1 가정)" if ko else
                   f"  Relay legs: {lg['n']} ({names}). Done in the main thread instead, the same work would have weighed {m:.1f}x as much on paper "
                   "(estimate: what the main thread already knows is not credited; model price ratio assumed 5:3:1)")
    return out


def where_report(w, days, ko):
    import area  # where_labels와 같은 이유로 여기서 부른다
    privacy = (f"기록은 이 컴퓨터 밖으로 나가지 않는다: {usage_week.projects_shown()}의 세션 기록을 읽기만 하고, 아무것도 보내거나 저장하지 않는다."
               if ko else f"Your records never leave this computer: this reads the session logs in {usage_week.projects_shown()} and "
                          "sends or saves nothing.")
    lines = [f"baton 비용 점검 — 한도가 어디서 쌓이나 · 어림(측정 아님) · 지난 {days}일({w['since']}~, 오늘 포함)에 시작한 세션" if ko else
             f"baton cost check — where your limit goes · an estimate, not a measurement · sessions started in the last {days} "
             f"days ({w['since']} to today)"]
    if w["counted"] and not w["top"]:
        lines.append(f"  세션 {w['counted']}개를 봤지만 기록에 토큰 수가 없어 나눌 수 없다. 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻이다." if ko else
                     f"  Looked at {many(w['counted'], 'session')}, but the logs carry no token counts, so there is nothing to split. "
                     "That means they could not be counted, not that nothing was used.")
        return "\n".join(lines + ["", privacy])
    if not w["counted"]:
        lines.append(f"  셀 세션이 0개다(찾은 세션 {w['seen']}개 중 호출이 2번 이상인 것이 없다). 쓴 게 없다는 뜻이 아니라 못 셌다는 뜻일 수 있다 — "
                     f"기록 폴더 {usage_week.projects_shown()}와 --days를 확인한다." if ko else
                     f"  0 sessions counted (of {w['seen']} found, none had 2 or more calls). That may mean they could not be "
                     f"counted, not that nothing was used: check {usage_week.projects_shown()} and --days.")
        return "\n".join(lines + ["", privacy])
    pct = lambda x: f"{x * 100:.0f}%"
    pct1 = lambda x: f"{x * 100:.1f}%"
    label = where_labels(ko)
    if ko:
        lines += [f"  세션 {w['counted']}개 · 호출 {w['calls']:,}번을 봤다. 한도 사용은 호출마다 맥락 크기를 더한 값에 가깝다 — 맥락에 한 번 들어온"
                  " 토큰은 그 뒤 남은 호출마다 다시 읽힌다.",
                  "  대화 맥락을 가장 많이 채운 것(다시 읽힌 횟수까지 친 몫)"]
        lines += [f"    {i}. {label.get(k, k)} {pct(v)}" for i, (k, v) in enumerate(w["top"], 1)]
        if w["start"]:
            n, med, rows = w["start"]
            given = [(k, v) for k, v in rows if k in area.S_GIVEN]
            lines.append(f"  시작할 때부터 실리는 것: 세션 {n}개는 첫 호출이 {med:,.0f}토큰으로 시작한다(중앙값). 호출마다 다시 읽히므로, 그 글이 없었다면"
                         " 그 세션들이 이만큼 덜 읽었다(계산). 압축 뒤 호출까지 쳐서, 다 더하면 순위의 '고정 시작 맥락'보다 클 수 있다. 에이전트·도구 목록에는 기본 제공 항목도 섞여 있다")
            lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows if k not in area.S_GIVEN]
            if given:
                lines.append("    Claude Code가 넣는 것(내가 고르는 내용이 아니다)")
                lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in given]
        else:
            lines.append("  시작할 때부터 실리는 것: 출처별 기록이 있는 세션이 없어 나누지 못했다(없다는 뜻이 아니다).")
        if w["run"]:
            n, rows, kinds, nk = w["run"]
            lines.append(f"  실행 호출 안을 보면: 세션 {n}개에서 실행 호출이 늘린 맥락을 나누면 이렇다(순위와 같은 몫, 글자 수 어림)")
            lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows]
            if kinds:
                lines.append(f"    출력이 큰 명령(종류 {nk}개 중, 줄의 첫 명령으로 묶음): " + " · ".join(f"{k} {pct1(v)}" for k, v in kinds))
        if w["subs"]:
            n, share, base, c = w["subs"]
            lines.append(f"  서브에이전트: {n}개가 주 대화의 {pct(share)}만큼을 따로 썼다. 하나가 {base:,.0f}토큰을 안고 시작해 {c:g}번 호출한다(중앙값).")
            ns, rows, kinds, nk = w["sub_start"]
            if ns:
                given = [(k, v) for k, v in rows if k in area.S_GIVEN]
                lines.append(f"  서브에이전트가 안고 시작하는 것: {n}개 중 출처 기록이 있는 {ns}개의 시작 맥락을 나누면 이렇다(그 서브에이전트들 맥락 합에서의 몫, 호출마다"
                             " 다시 읽힌 횟수까지 침, 글자 수 어림). 맡긴 일(첫 요청)은 '그 밖'에 들어 있다")
                lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows if k not in area.S_GIVEN]
                if given:
                    lines.append("    Claude Code가 넣는 것(내가 고르는 내용이 아니다)")
                    lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in given]
            else:
                lines.append("  서브에이전트가 안고 시작하는 것: 출처별 기록이 있는 서브에이전트가 없어 나누지 못했다(없다는 뜻이 아니다).")
            lines.append(f"    종류별(종류 {nk}개 중 많이 쓴 순, 몫은 서브에이전트 전체 맥락 합에서)")
            lines += [f"    - {label.get(k, k)} {m}개 · 시작 {b:,.0f}토큰(중앙값) · {pct1(v)}" for k, m, b, v in kinds]
        else:
            lines.append("  서브에이전트: 이 기간 기록이 없다(부르지 않았거나 기록이 남지 않았다).")
        if w["reads"]:
            lines.append(f"  읽었던 파일 또 읽기: Read {w['reads']:,}번 중 {w['rereads']:,}번({pct(w['rereads'] / w['reads'])})"
                         f" — 그중 {w['partial']:,}번은 범위를 정한 읽기라 나눠 읽은 것일 수 있다.")
        lines += weight_lines(w, ko)
        lines += idle_lines(w, ko)
        lines += ["", "가정",
                  "  - 어림이다. 맥락이 늘어난 만큼을 바로 앞 호출의 몫으로 돌린다 — 도구 결과에 그 사이 사람 글·훅 주입이 섞인다.",
                  "  - 시작 맥락의 출처별 크기는 기록된 글을 글자 수로 어림한 토큰이다(ASCII 글자 2.8자에 1토큰, 그 밖 글자(한글 등) 1자에 2토큰 — 한 사람 기록의 합계에 맞춘 계수라"
                  " 출처 하나하나의 정확도는 모른다). 첫 요청에 붙은 훅 글과 못 가른 것은 첫 압축 전까지만, 나머지는 세션 내내 맥락에 남는다고 친다.",
                  "  - 그 글이 없었다면 AI가 더 찾아 읽었을 수 있다. 그 몫은 치지 않았다.",
                  *(["  - 실행 호출의 내역: AI가 쓴 글은 기록된 출력 토큰이고, 그중 도구 입력 글만큼을 명령문으로, 나머지를 그 밖의 글로 친다."
                     " 명령 출력과 끼어든 글은 글자 수 어림이다. 출력을 줄이는 도구(rtk 등)를 쓰고 있다면 줄어든 뒤의 크기다."
                     " 같은 호출에 다른 도구가 섞였으면 그 입력과 결과도 함께 센다."] if w["run"] else []),
                  "  - 호출마다 맥락 크기를 더한 값은 한도 사용에 가까운 값이지 한도 그 자체가 아니다. 출력 토큰과 모델별 무게는 뺐다.",
                  "  - 서브에이전트는 주 대화와 다른 모델로 돌 수 있어 한도에서의 무게가 같지 않을 수 있다.",
                  *(["  - 한도 무게: 입력 1 · 캐시 읽기 0.1 · 쓰기 1.25(1시간은 2) · 출력 5의 비로 센 어림이다(입력은 캐시 읽기의 10배). 측정이 아니다."] if w.get("weights") else []),
                  *(["  - 서브에이전트의 종류는 기록 옆 메타 파일에 적힌 이름이다(이름을 붙여 부른 에이전트는 원래 종류로 묶고, 원래 종류가 안 적혀 있으면 그 이름으로 나온다). 출처별 크기는 주 대화에"
                     " 맞춘 글자 수 계수를 그대로 쓴 어림이다."] if w["sub_start"] else []),
                  *(["  - 부른 횟수: 이 기간에 시작한 세션 중 기록에 남은 것만 센다. 지워진 기록, 빠진 세션(아래), 다른 컴퓨터에서 쓴 것은 모른다. 훅이나 상태 줄만 쓰는"
                     " 플러그인도 0번으로 나온다. 끄기 전에 다른 데서 쓰는지 확인한다.",
                     "  - 묶음별 크기는 최근 목록의 글자 수 어림이다. 스킬 목록은 자리가 모자라면 설명을 줄여 싣기 때문에, 하나를 끄면 다른 설명이 길어져 실제로는 덜 줄 수 있다."] if w.get("idle") else []),
                  *(["  - 훅 글은 기록에 어느 플러그인의 것인지가 없어 훅 이름과 첫머리로 묶었다. 보이는 첫머리에서 경로는 가렸다."] if w.get("hooks") else []),
                  "  - 임시 폴더(/tmp 등)나 .data/ 아래에서 연 세션, claude -p·SDK 실행, Codex 세션은 빠진다.",
                  "", privacy]
    else:
        lines += [f"  Looked at {many(w['counted'], 'session')}, {many(w['calls'], 'call')}. Limit use is close to the sum of the context size of "
                  "every call, so a token that enters the context is read again on every call after it.",
                  "  What filled the main thread's context most (share, counting the re-reads)"]
        lines += [f"    {i}. {label.get(k, k)} {pct(v)}" for i, (k, v) in enumerate(w["top"], 1)]
        if w["start"]:
            n, med, rows = w["start"]
            given = [(k, v) for k, v in rows if k in area.S_GIVEN]
            lines.append(f"  Carried from the start: in {n} session{'' if n == 1 else 's'} the first call already holds {med:,.0f} tokens "
                         "(median). It is read again on every call, so without that text those sessions would have read this much less "
                         "(calculated). Calls after a compaction count too, so the lines can add up to more than the fixed starting "
                         "context in the ranking. The agent and tool lists include built-in entries")
            lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows if k not in area.S_GIVEN]
            if given:
                lines.append("    Put in by Claude Code (not yours to choose)")
                lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in given]
        else:
            lines.append("  Carried from the start: no session kept a record of its sources, so it could not be split "
                         "(that does not mean there is nothing).")
        if w["run"]:
            n, rows, kinds, nk = w["run"]
            lines.append(f"  Inside the command calls: what they added to the context in {n} session{'' if n == 1 else 's'}, split "
                         "(same kind of share as the ranking, sized by character count)")
            lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows]
            if kinds:
                lines.append(f"    Commands with the most output (of {nk} kind{'' if nk == 1 else 's'}, grouped by the first command on the line): "
                             + ", ".join(f"{k} {pct1(v)}" for k, v in kinds))
        if w["subs"]:
            n, share, base, c = w["subs"]
            lines.append(f"  Subagents: {n} of them used another {pct(share)} of the main thread's total. One starts with "
                         f"{base:,.0f} tokens of context and makes {c:g} calls (medians).")
            ns, rows, kinds, nk = w["sub_start"]
            if ns:
                given = [(k, v) for k, v in rows if k in area.S_GIVEN]
                lines.append(f"  What subagents carry from the start: the starting context of the {ns} of {n} that kept a record of "
                             "its sources, split by "
                             "source (share of those subagents' total context, counting the re-reads on every call, sized by character "
                             "count). The task they were given (the first request) is inside 'the rest'")
                lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in rows if k not in area.S_GIVEN]
                if given:
                    lines.append("    Put in by Claude Code (not yours to choose)")
                    lines += [f"    - {label.get(k, k)} {pct1(v)}" for k, v in given]
            else:
                lines.append("  What subagents carry from the start: no subagent kept a record of its sources, so it could not be split "
                             "(that does not mean there is nothing).")
            lines.append(f"    By kind (of {nk} kind{'' if nk == 1 else 's'}, largest first; share of all subagents' total context)")
            lines += [f"    - {label.get(k, k)}: {m} subagent{'' if m == 1 else 's'}, starts with {b:,.0f} tokens (median), {pct1(v)}" for k, m, b, v in kinds]
        else:
            lines.append("  Subagents: no records in this window (none were started, or no logs were kept).")
        if w["reads"]:
            lines.append(f"  Reading a file again: {w['rereads']:,} of {w['reads']:,} Read calls ({pct(w['rereads'] / w['reads'])}) "
                         f"opened a file already read in that session; {w['partial']:,} of those read a range, so they may be "
                         "one file read in parts.")
        lines += weight_lines(w, ko)
        lines += idle_lines(w, ko)
        lines += ["", "Assumptions",
                  "  - An estimate. Context growth is put down to the call just before it, so a tool result is mixed with any "
                  "message or hook text that came in between.",
                  "  - The sources of the starting context are sized from the recorded text by character count (2.8 ASCII characters to a "
                  "token, 2 tokens to any other character: fitted to the totals of one person's records, so the accuracy of a single source is unknown). Hook text on the first request and "
                  "the rest are counted up to the first compaction, everything else is assumed to stay in the context all session.",
                  "  - Without that text the agent might have read more to find things out. That is not counted.",
                  *(["  - Inside the command calls: what the AI wrote is the recorded output tokens; as much of it as the tool input "
                     "text is counted as the command, the remainder as other text. Command output and text that came in between are sized "
                     "by character count. If a tool that trims output (rtk and the like) is in use, this is the size after trimming. "
                     "If a call mixed in other tools, their input and results are counted too."]
                    if w["run"] else []),
                  "  - The sum of context sizes is close to limit use, not the limit itself. Output tokens and per-model weights "
                  "are left out.",
                  "  - Subagents may run on a different model, so they may not weigh the same against your limit.",
                  *(["  - Limit weight: counted at input 1 · cache read 0.1 · cache write 1.25 (2 for the 1-hour kind) · output 5 (input is 10x a cache read). An estimate, not a measurement."] if w.get("weights") else []),
                  *(["  - A subagent's kind is the name in the metadata file next to its log (an agent started under a name is grouped under the kind it was "
                     "started from, or under that name when the kind is not recorded). Its sources are sized with the same character-count factors that were fitted to the main thread."]
                    if w["sub_start"] else []),
                  *(["  - Calls: only sessions started in this window whose records are still here. Deleted records, the sessions left out below and other "
                     "computers are unknown. A plugin used only for its hooks or status line also shows 0. Check that nothing else needs it before turning it off.",
                     "  - Size by plugin is a character-count estimate from the recent lists. The skill list shortens descriptions when it runs out of "
                     "room, so with one plugin off the others may get longer and the real drop may be smaller."] if w.get("idle") else []),
                  *(["  - Hook text carries no plugin name in the record, so it is grouped by hook name and opening words. Paths are "
                     "hidden in the opening words shown."] if w.get("hooks") else []),
                  "  - Sessions opened in a temp folder (/tmp and the like) or under .data/, claude -p and SDK runs, and Codex "
                  "sessions are left out.",
                  "", privacy]
    return "\n".join(lines)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--days", type=int, default=30, help="sessions started in the last N days, today included (default 30)")
    p.add_argument("--tokens", type=int, default=250_000,
                   help="context threshold in tokens (default 250000, the first default value of BATON_SPLIT_TOKENS)")
    p.add_argument("--min-calls", type=int, default=20, help="calls before the first compaction a session needs (default 20)")
    p.add_argument("--where", action="store_true",
                   help="show where the limit goes (what fills the context, the starting context by source, subagents and their starting context, repeated reads) instead of the cost")
    a = p.parse_args(argv)
    ko = i18n.lang(os.getcwd()) == "ko"
    if a.where:
        if a.days < 1:
            p.error("--days must be 1 or more")
        print(where_report(where(a.days), a.days, ko))
        return
    if a.days < 1 or a.tokens < 1000 or a.min_calls < 1:
        p.error("--days and --min-calls must be 1 or more, --tokens 1000 or more")
    print(report(check(a.days, a.tokens, a.min_calls), a.days, a.tokens, a.min_calls, ko))


if __name__ == "__main__":
    main(sys.argv[1:])
