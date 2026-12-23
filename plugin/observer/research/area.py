#!/usr/bin/env python3
"""면적 진단: 한도 사용이 어디서 쌓이는지 나눠 본다. 판정에는 쓰지 않는다(docs/research/LOOP_PLAN.md "진단 — 2026-12-04 면적" 절).

  area.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--scout-base N]

한도 사용 ≈ 호출마다 맥락 크기의 합. 그래서 맥락에 들어온 토큰은 그 뒤 남은 호출 수만큼 다시 읽힌다(면적 = 토큰 × 남은 호출 수).
세션 고르기·맥락·탐색 정의는 explore_cost와 같다. 맥락이 직전의 절반 아래로 떨어지면 압축으로 보고 구간을 나눈다.
근사: 맥락이 늘어난 만큼을 직전 호출의 몫으로 돌린다(도구 결과와 그 사이 사람 글·훅 주입이 섞인다).
맥락이 압축 없이 줄어든 만큼은 "맥락이 줄어든 만큼"에 음수로 적어, 몫을 다 더하면 본선 맥락 합과 같다.
"""
import argparse, collections, glob, json, os, re, statistics, sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explore_cost as ec
import usage_week

START, SUMMARY, SHRINK = "고정 시작 맥락", "압축 뒤 남은 요약", "맥락이 줄어든 만큼"
TALK, EDIT, AGENT, SKILL, EXPLORE, MCP, RUN, OTHER = ("대화(사람 글·훅 주입·답글)", "파일 수정", "서브에이전트 결과", "스킬 불러오기",
                                                      "탐색(읽기·검색)", "MCP 도구", "실행(테스트·git·빌드)", "그 밖 도구")
BIG = 10000  # 한 번에 이보다 많이 늘린 호출을 "큰 호출"로 센다
SCOUT_BASE = 26000  # 읽기 전용 탐색 에이전트의 시작 맥락 어림(기록의 Explore 중앙값, 표본이 적다) — --scout-base로 바꾼다
SCOUT_MIN = (2, 3, 5, 8)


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
    """세션 하나(ec.calls 결과)의 면적. area를 다 더하면 맥락 합과 같다.
    runs: 탐색이 이어진 구간마다 (탐색 호출 수 n, 그 구간이 늘린 맥락 E, 시작할 때 본선 맥락 C, 구간 뒤 남은 호출 수 R)."""
    r = {"area": collections.Counter(), "tokens": collections.Counter(), "big": 0, "pre": 0, "post": 0, "reads": 0, "rereads": 0,
         "partial": 0, "edited": False, "runs": [], "agent": []}
    if not rows:
        return r
    seen = set()
    for k, (a, b) in enumerate(segments([c for c, _ in rows])):
        base = START if k == 0 else SUMMARY
        r["area"][base] += rows[a][0] * (b - a); r["tokens"][base] += rows[a][0]
        run = None
        for i in range(a, b):
            c = category(rows[i][1])
            for n, inp in rows[i][1]:
                inp = usage_week.obj(inp); fp = inp.get("file_path") if n == "Read" else None
                if fp:
                    r["reads"] += 1
                    if fp in seen:
                        r["rereads"] += 1; r["partial"] += inp.get("offset") is not None or inp.get("limit") is not None
                    seen.add(fp)
            d = rows[i + 1][0] - rows[i][0] if i + 1 < b else 0
            left = b - i - 1
            if d < 0:
                r["area"][SHRINK] += d * left; d = 0
            w = d * left
            r["area"][c] += w; r["tokens"][c] += d
            if d > BIG: r["big"] += w
            if c == EXPLORE:
                r["post" if r["edited"] else "pre"] += w
                run = [run[0] + 1, run[1] + d, run[2]] if run else [1, d, rows[i][0]]
            elif run:
                r["runs"].append((run[0], run[1], run[2], b - i)); run = None
            if c == AGENT and left: r["agent"].append(d)
            if c == EDIT: r["edited"] = True
        if run:
            r["runs"].append((run[0], run[1], run[2], 0))
    return r


def scout_gain(n, E, C, R, B, r):
    """탐색 n번을 정찰에 맡길 때 줄어드는 면적(음수면 손해). 정찰이 본선과 같은 n번만 호출한다고 치는 후한 어림.
    본선: n번이 본선 맥락 C를 다시 읽고(n×C) 결과 E가 남은 R번 다시 읽힌다. 구간 안에서 쌓이는 몫(E×n/2)은 양쪽이 같아 뺀다.
    정찰: n번이 시작 맥락 B를 읽고(n×B), 답을 쓰는 호출 한 번(B), 본선이 부르는 호출 한 번(C + r), 답 r이 R번 다시 읽힌다.
    답을 쓰는 호출은 실제로 B + E를 읽는다 — 그 E만큼 이득을 크게 잡는다(C에 견주면 작다)."""
    return (n * C + E * R) - (n * B + B + C + r + r * R)


def scout_report(parts, main_total, B=SCOUT_BASE):
    runs = [x for p in parts for x in p["runs"]]; agent = [x for p in parts for x in p["agent"]]
    if not runs or not agent:
        return ["  정찰 어림: 탐색 구간이나 서브에이전트 호출 기록이 없어 셀 수 없다"]
    r = statistics.median(agent)
    out = [f"  정찰 어림(대입, 후한 상한 · 시작 맥락 {B:,} · 돌아온 답 중앙값 {r:,.0f}, 답 하나로는 상한): 탐색이 이어진 구간 {len(runs):,}개"
           f" · 길이 중앙값 {statistics.median(x[0] for x in runs):g} · 구간 시작 때 본선 맥락 중앙값 {statistics.median(x[2] for x in runs):,.0f}"]
    for m in SCOUT_MIN:
        g = [scout_gain(*x, B, r) for x in runs if x[0] >= m]
        out.append(f"    {m}번 이상 이어진 구간 {len(g)}개를 옮기면: 이득 구간 {sum(x > 0 for x in g)}개 · 줄어드는 면적 {sum(g) / 1e6:,.0f}M"
                   f" (본선의 {sum(g) / (main_total or 1) * 100:.1f}%)")
    return out


NO_KIND = "종류 기록 없음"


def agent_kind(agent_file):
    """서브에이전트 종류 — 기록 옆 agent-*.meta.json의 spawnedAgentType(이름을 붙여 부른 에이전트의 원래 종류), 없으면 agentType.
    이름 붙인 에이전트는 agentType이 그 이름이라, 그대로 쓰면 한 번 쓴 이름마다 종류가 하나씩 생긴다. 둘 다 없거나 못 읽으면 NO_KIND."""
    try:
        with open(agent_file[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as fh:
            m = usage_week.obj(json.load(fh))
    except (OSError, ValueError):
        return NO_KIND
    return next((k for k in (m.get("spawnedAgentType"), m.get("agentType")) if isinstance(k, str) and k.strip()), NO_KIND)


def subagents(session_file):
    """그 세션이 부른 서브에이전트마다 (기본 맥락, 호출 수, 맥락 합, 종류, 시작 맥락의 출처별 면적 또는 None).
    기록은 <세션>/subagents/agent-*.jsonl. 출처별 면적 = 그 출처 토큰 × 그 서브에이전트의 호출 수(S_ONCE는 첫 압축 전 호출 수만) —
    본선의 start_parts 무게와 같은 셈이다. None은 0이 아니라 못 나눈 것이다."""
    out = []
    for f in sorted(glob.glob(os.path.join(glob.escape(session_file[:-len(".jsonl")]), "subagents", "agent-*.jsonl"))):
        rows = ec.calls(f, side=True)
        if rows:
            sp = start_parts(f, rows[0][0], side=True)
            a0, b0 = segments([c for c, _ in rows])[0]
            out.append((rows[0][0], len(rows), sum(c for c, _ in rows), agent_kind(f),
                        {k: v * ((b0 - a0) if k in S_ONCE else len(rows)) for k, v in sp.items()} if sp else None))
    return out


RELAY_REPORT = 1500  # 릴레이 다리가 끝나며 주 대화에 남기는 보고의 어림 토큰(약 15줄)
W_IN, W_CR, W_CW5, W_CW1, W_OUT = 1, 0.1, 1.25, 2, 5  # 한도 무게 비율(입력 1 기준) — lib/cost_check.py LIST와 같은 비율


def _timed_calls(path, side):
    """기록의 호출 목록(시각 순서는 기록 순) — message.id당 한 번, 깨진 줄·시각 없는 줄은 건너뛴다. side: 서브에이전트 줄만(True)/주 대화 줄만(False)."""
    out, seen = [], set()
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return out
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
                m, u = d["message"], d["message"]["usage"]
                t = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00"))
                mid = m["id"]
                if d.get("type") != "assistant" or bool(d.get("isSidechain")) != side or not mid or mid in seen or not isinstance(u, dict):
                    continue
                cc = u.get("cache_creation") or {}
                c1 = cc.get("ephemeral_1h_input_tokens") or 0
                c5 = (cc.get("ephemeral_5m_input_tokens") or 0) if cc else (u.get("cache_creation_input_tokens") or 0)
                inp, cr, o = u.get("input_tokens") or 0, u.get("cache_read_input_tokens") or 0, u.get("output_tokens") or 0
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            seen.add(mid)
            out.append({"t": t, "ctx": inp + cr + c1 + c5, "model": m.get("model") or "?",
                        "w": W_IN * inp + W_CR * cr + W_CW5 * c5 + W_CW1 * c1 + W_OUT * o, "out": o})
    return out


def relay_legs(session_file):
    """그 세션의 릴레이 다리(종류 baton:relay-worker인 서브에이전트)마다 한 항목, 시작 시각 순. 다리가 없으면 [].
    leg_w = 다리 호출 무게 합 + 보고 꼬리(보고 쓰기 + 그 뒤 주 대화 호출이 읽는 만큼).
    main_w = 같은 일을 주 대화에서 했다면: 호출마다 읽기는 (주 대화 맥락 + 그때까지 늘어난 만큼), 새로 늘린 만큼은 1시간 쓰기, 출력은 같음, 더하기 늘린 만큼의 꼬리.
    main_ctx = 다리 첫 호출 이전 주 대화 마지막 호출의 맥락(없으면 0), growth = 다리 맥락 최댓값 − 시작 맥락, after = 다리 뒤 주 대화 호출 수."""
    main = _timed_calls(session_file, False)
    legs = []
    for f in glob.glob(os.path.join(glob.escape(session_file[:-len(".jsonl")]), "subagents", "agent-*.jsonl")):
        if agent_kind(f) == "baton:relay-worker":
            cs = _timed_calls(f, True)
            if cs:
                legs.append(cs)
    out = []
    for cs in sorted(legs, key=lambda cs: cs[0]["t"]):
        before = [c for c in main if c["t"] <= cs[0]["t"]]
        after = sum(c["t"] > cs[-1]["t"] for c in main)
        main_ctx, base = (before[-1]["ctx"] if before else 0), cs[0]["ctx"]
        main_w, prev = 0.0, base
        for c in cs:
            grow = max(c["ctx"] - prev, 0)
            prev = max(prev, c["ctx"])
            main_w += W_CR * (main_ctx + prev - base - grow) + W_CW1 * grow + W_OUT * c["out"]
        growth = prev - base
        out.append({"calls": len(cs), "model": collections.Counter(c["model"] for c in cs).most_common(1)[0][0],
                    "avg_ctx": sum(c["ctx"] for c in cs) / len(cs), "start_ctx": base, "main_ctx": main_ctx, "growth": growth, "after": after,
                    "leg_w": sum(c["w"] for c in cs) + W_CW1 * RELAY_REPORT + W_CR * RELAY_REPORT * after,
                    "main_w": main_w + W_CR * growth * after})
    return out


S_INST, S_MEM, S_SKILL, S_AGENT, S_MCP, S_TOOLS, S_HOOK, S_REST = ("지침 파일(CLAUDE.md 등)", "메모리 색인", "스킬 목록", "에이전트 목록",
                                                                   "MCP 서버 안내", "나중에 불러 쓰는 도구 목록", "훅이 시작할 때 넣은 글",
                                                                   "그 밖(첫 요청 등 기록에서 못 가른 것)")
S_SYS, S_BUILTIN, S_MCPTOOL = "시스템 지침", "기본 도구 정의", "MCP 도구 정의"
S_HOOK1 = "훅이 첫 요청에 넣은 글"
S_GIVEN = (S_SYS, S_BUILTIN)  # Claude Code가 넣는 것 — 사용자가 고르는 내용이 아니다
S_ONCE = (S_HOOK1, S_REST)  # 압축되면 요약에 흡수되고 다시 붙지 않는다 — 첫 압축 전 호출 수만 곱한다(SessionStart 훅 글은 압축 뒤 다시 붙는다)


def rough_tokens(text):
    """글자 수 → 토큰 어림. ponytail: 토크나이저가 없어 ASCII 1자 = 0.36토큰(2.8자에 1토큰), 그 밖 글자(한글 등) 1자 = 2토큰으로 친다.
    한 사람의 30일 기록 96개에서 출처 합이 첫 호출 크기와 같아지게 맞춘 계수다(최소제곱 0.356·2.05, 상수항 없음). 그 기록에서 합계가
    첫 호출과 어긋난 정도가 중앙값 1.1%, 최대 17%이고, 출처 하나하나의 정확도는 모른다. 세지 않는 글(첫 요청, 환경 안내 — 첫 호출의 1~2%)이
    계수에 녹아 있어 출처마다 조금 크게 나오고 "그 밖"은 작게 나온다. 비ASCII 글자는 표본의 3~6%뿐이라 그 계수는 1.7~2.1 사이에서 흔들린다.
    다른 언어·다른 모델에서는 더 어긋날 수 있다. 정확히 하려면 토큰 세기 API가 필요하다."""
    asc = len(text.encode("ascii", "ignore"))  # ASCII 글자 수 — 글자마다 도는 것보다 수십 배 빠르다
    return asc * 0.36 + (len(text) - asc) * 2


_FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def weights(path):
    """기록 하나의 토큰을 종류별(in·cr·cw5·cw1·out)로 합치고, 출력이 어디로 갔는지(보이는 글자의 어림 토큰)를 나눈다. 못 읽으면 None.
    실제 기록은 한 메시지를 블록마다 한 줄로 나눠 찍으므로, 사용량(토큰·모델·호출 수)은 message.id마다 한 번, 내용 블록은 줄마다 센다. cache_creation이 없는 옛 형식의 쓰기는 5분으로 본다."""
    tok = dict.fromkeys(("in", "cr", "cw5", "cw1", "out"), 0)
    parts = dict.fromkeys(("file", "bash", "tool", "text", "think"), 0.0)
    models, seen = collections.Counter(), set()
    try:
        for d in usage_week.records(path):
            m = d.get("message") if isinstance(d, dict) and d.get("type") == "assistant" else None
            if not isinstance(m, dict):
                continue
            u, mid = m.get("usage"), m.get("id")
            if not isinstance(u, dict) or not mid:
                continue
            if mid not in seen:  # 사용량은 메시지당 한 번 — 내용 블록은 아래에서 줄마다 센다
                seen.add(mid)
                models[m.get("model") or "?"] += 1
                cc = u.get("cache_creation") or {}
                tok["cw1"] += cc.get("ephemeral_1h_input_tokens") or 0
                tok["cw5"] += (cc.get("ephemeral_5m_input_tokens") or 0) if cc else (u.get("cache_creation_input_tokens") or 0)
                tok["in"] += u.get("input_tokens") or 0
                tok["cr"] += u.get("cache_read_input_tokens") or 0
                tok["out"] += u.get("output_tokens") or 0
            for b in m.get("content") or []:
                if not isinstance(b, dict):
                    continue
                t, i = b.get("type"), b.get("input") or {}
                if t == "text":
                    parts["text"] += rough_tokens(str(b.get("text", "")))
                elif t == "thinking":
                    parts["think"] += rough_tokens(str(b.get("thinking", "")))
                elif t == "tool_use" and b.get("name") in _FILE_TOOLS:
                    parts["file"] += rough_tokens(str(i.get("new_string", "")) + str(i.get("content", "")) + "".join(
                        str(e.get("new_string", "")) for e in i.get("edits") or [] if isinstance(e, dict)))
                elif t == "tool_use" and b.get("name") == "Bash":
                    parts["bash"] += rough_tokens(str(i.get("command", "")))
                elif t == "tool_use":
                    parts["tool"] += rough_tokens(json.dumps(i, ensure_ascii=False))
    except OSError:
        return None
    return {"calls": len(seen), "tokens": tok, "models": dict(models), "out_parts": parts}


def _start_texts(a):
    k, join = a.get("type"), lambda v: "\n".join(str(x) for x in v) if isinstance(v, list) else str(v or "")
    if k == "instructions":
        return [(S_MEM if f.get("type") == "AutoMem" else S_INST, str(f.get("content") or ""))
                for f in (a.get("files") if isinstance(a.get("files"), list) else []) if isinstance(f, dict)]
    if k == "skill_listing": return [(S_SKILL, join(a.get("content")))]
    if k == "agent_listing_delta": return [(S_AGENT, join(a.get("addedLines")))]
    if k == "mcp_instructions_delta": return [(S_MCP, join(a.get("addedBlocks")))]
    if k == "deferred_tools_delta":
        return [(S_TOOLS, join(a.get("addedLines")) + (json.dumps(a["surfacedDefinitions"], ensure_ascii=False) if a.get("surfacedDefinitions") else ""))]
    if k == "hook_additional_context": return [(S_HOOK if a.get("hookEvent") == "SessionStart" else S_HOOK1, join(a.get("content")))]
    return []


def start_parts(path, first, side=False):
    """첫 호출 전에 기록된 첨부로 시작 맥락(first 토큰)을 출처별로 나눈다: {출처: 토큰}, 다 더하면 first. 스킬 목록·지침 파일 기록이 둘 다
    없으면(옛 버전, 이어 받은 세션) None — 0이 아니라 못 나눈 것이다. 센 합이 first를 넘으면 비율대로 줄인다.
    side=True면 서브에이전트 기록 파일을 읽는다 — 스킬 목록·지침을 안 받는 종류가 있어, 첫 요청 모양(시스템 지침·도구 정의)만 있어도 나눈다."""
    got, shaped = collections.Counter(), False
    try:
        for d in usage_week.records(path):
            if not isinstance(d, dict): continue
            if d.get("type") == "assistant" and bool(d.get("isSidechain")) == side:
                if usage_week.obj(d.get("message")).get("model") == "<synthetic>": continue  # ec.calls가 건너뛰는 줄 — 첫 호출이 아니다
                break
            shape = d.get("shape") if d.get("type") == "api-request-shape" else None
            if isinstance(shape, dict) and not shaped:  # 첫 요청의 것만 — 시스템 지침과 도구 정의가 그대로 적혀 있다
                shaped = True
                got[S_SYS] += rough_tokens(json.dumps(shape.get("system") or "", ensure_ascii=False))
                for t in shape.get("tools") if isinstance(shape.get("tools"), list) else []:
                    mcp = isinstance(t, dict) and str(t.get("name")).startswith("mcp__")
                    got[S_MCPTOOL if mcp else S_BUILTIN] += rough_tokens(json.dumps(t, ensure_ascii=False))
            if d.get("type") == "attachment" and isinstance(d.get("attachment"), dict):
                for k, text in _start_texts(d["attachment"]):
                    got[k] += rough_tokens(text)
    except OSError:
        return None
    if not first or not (got[S_SKILL] or got[S_INST] or (side and shaped)):
        return None
    scale = min(1, first / sum(got.values()))
    out = {k: v * scale for k, v in got.items() if v}
    out[S_REST] = max(0, first - sum(out.values()))
    return out


USE_KINDS = ("skill", "agent", "mcp")  # usage()가 세는 종류
HOOK_HEAD = 40  # 훅 글을 묶고 보일 첫머리 글자 수
_COMMAND = re.compile(r"<command-name>/?([^<\s]+)</command-name>")
_strs = lambda v: [x for x in (v if isinstance(v, list) else []) if isinstance(x, str) and x]
_server = lambda tool: tool.split("__")[1] if tool.count("__") >= 2 else tool


def calls_in(rows):
    """기록 줄들에서 부른 것마다 (종류, 이름, 구별 값). 종류는 "skill"(Skill 도구·사람이 친 /명령), "agent"(Agent 도구), "mcp"(이름은 서버).
    기록은 이어 받거나 fork할 때 줄이 복사된다 — 구별 값(tool_use id, 친 명령은 시각)이 같으면 같은 호출이니 모아서 한 번만 센다."""
    for d in rows:
        if not isinstance(d, dict): continue
        content = usage_week.obj(d.get("message")).get("content")
        if d.get("type") == "user" and isinstance(content, str):
            for name in _COMMAND.findall(content): yield "skill", name, d.get("timestamp") or d.get("uuid")
        elif d.get("type") == "assistant":
            for k, b in enumerate(content if isinstance(content, list) else []):
                if not isinstance(b, dict) or b.get("type") != "tool_use": continue
                name, inp, key = str(b.get("name")), usage_week.obj(b.get("input")), str(b.get("id") or (d.get("uuid"), k))
                if name == "Skill" and isinstance(inp.get("skill"), str): yield "skill", inp["skill"].lstrip("/"), key
                elif name in ("Agent", "Task"): yield "agent", str(inp.get("subagent_type") or "general-purpose"), key
                elif name.startswith("mcp__"): yield "mcp", _server(name), key


def file_calls(path):
    """기록 파일 하나(본선이나 서브에이전트)에서 부른 것 — calls_in과 같은 모양. 못 읽으면 빈 목록."""
    try: out = list(calls_in(usage_week.records(path)))
    except OSError: return []
    if os.path.basename(os.path.dirname(os.path.dirname(path))) == "workflows" and os.path.basename(path).startswith("agent-"):
        out.append(("agent", agent_kind(path), path))  # 워크플로는 Agent 도구 없이 에이전트를 부른다
    return out


def carried(path):
    """세션 하나가 싣는 목록의 크기와 별칭: ({(종류, 이름, 조각): 어림 토큰}, {스킬 별칭: 이름}). mcp의 이름은 서버다.
    스킬 목록은 한 덩어리 글이라, "- "로 시작하는 줄 수가 이름 수와 같고 순서대로 맞을 때만 나눈다. 안 맞으면 그 스킬들의 크기는 없다(0이 아니다)."""
    size, alias, shaped, started = {}, {}, False, False  # started: 첫 호출 뒤에 불러온 도구 정의는 시작 맥락이 아니다
    lines = lambda a, names, texts: list(zip(_strs(a.get(names)), a[texts])) if isinstance(a.get(texts), list) and len(_strs(a.get(names))) == len(a[texts]) else []
    tool = lambda n, part, text: size.__setitem__(("mcp", _server(n), n + part), rough_tokens(text)) if n.startswith("mcp__") else None
    for d in usage_week.records(path):
        if not isinstance(d, dict) or d.get("isSidechain"): continue
        started = started or d.get("type") == "assistant" and usage_week.obj(d.get("message")).get("model") != "<synthetic>"
        a = usage_week.obj(d.get("attachment")); k = a.get("type")
        if k == "skill_listing":
            names, items = _strs(a.get("names")), re.split(r"^- ", str(a.get("content") or ""), flags=re.M)[1:]
            if len(names) != len(items) or not all(t.startswith(n) for n, t in zip(names, items)): continue
            for n, t in zip(names, items):
                size["skill", n, ""] = rough_tokens("- " + t)
                m = re.match(r" \(([^()\s]+)\)", t[len(n):])
                if m: alias[m.group(1)] = n
        elif k == "agent_listing_delta":
            for n, t in lines(a, "addedTypes", "addedLines"): size["agent", n, ""] = rough_tokens(str(t))
        elif k == "mcp_instructions_delta":
            for n, t in lines(a, "addedNames", "addedBlocks"): size["mcp", re.sub(r"[^\w-]", "_", n), ""] = rough_tokens(str(t))
        elif k == "deferred_tools_delta":
            for n, t in lines(a, "addedNames", "addedLines"): tool(n, " line", str(t))
            for x in [] if started else a.get("surfacedDefinitions") or []:
                if isinstance(x, dict): tool(str(x.get("name")), " def", json.dumps(x, ensure_ascii=False))
        elif d.get("type") == "api-request-shape" and not shaped:
            shaped, tools = True, usage_week.obj(d.get("shape")).get("tools")
            for x in tools if isinstance(tools, list) else []:
                if isinstance(x, dict): tool(str(x.get("name")), " def", json.dumps(x, ensure_ascii=False))
    return size, alias


def bundle(kind, name):
    """이름 → 끌 수 있는 묶음. "플러그인:이름"은 플러그인, MCP 서버 plugin_<플러그인>_<서버>도 그 플러그인, 다른 서버는 서버 이름, 나머지는 ""."""
    if kind == "mcp": return name.split("_")[1] if name.startswith("plugin_") else name
    return name.split(":", 1)[0] if ":" in name else ""


def usage(path):
    """세션 하나의 주 대화에서 (목록에 실린 것, 부른 것, 훅이 넣은 글): 앞의 둘은 {"skill"·"agent"·"mcp": 이름 집합},
    훅은 {(훅 이름, 글 첫머리): [넣은 횟수, 글자 수로 어림한 토큰 합]}. 기록을 못 읽으면 None(0이 아니라 못 센 것).
    실린 것 = 스킬 목록의 이름, 에이전트 목록의 종류(Claude Code 기본 제공은 뺀다), 도구 목록에 오른 MCP 서버 — 세션 중에 빠진 것
    (removedTypes·removedNames)은 뺀다.
    부른 것 = Skill 도구·사람이 친 /명령·불러 둔 스킬 기록, Agent 도구의 종류, mcp__서버__도구 호출의 서버.
    서브에이전트가 부른 것은 기록 파일이 따로라 여기 없다 — file_calls로 그 파일을 센다.
    훅 글은 같은 훅이 같은 첫머리로 넣은 것끼리 묶는다 — 기록에는 어느 플러그인의 훅인지가 없다."""
    listed, used = ({k: set() for k in USE_KINDS} for _ in range(2))
    builtin, hooks, mcp_tools = set(), {}, set()  # mcp_tools: 도구 이름째로 들고 있다가 끝에 서버로 묶는다(도구가 다 빠져야 서버가 빠진다)
    try:
        for k, name, _ in calls_in(d for d in usage_week.records(path) if isinstance(d, dict) and not d.get("isSidechain")):
            used[k].add(name)
        for d in usage_week.records(path):
            if not isinstance(d, dict) or d.get("isSidechain"): continue
            a = usage_week.obj(d.get("attachment"))
            if d.get("type") == "attachment":
                k = a.get("type")
                if k == "skill_listing": listed["skill"].update(_strs(a.get("names")))
                elif k == "agent_listing_delta":
                    listed["agent"].update(_strs(a.get("addedTypes"))); builtin.update(_strs(a.get("builtInTypes")))
                    listed["agent"].difference_update(_strs(a.get("removedTypes")))
                elif k == "deferred_tools_delta":
                    mcp_tools.difference_update(_strs(a.get("removedNames")))
                    mcp_tools.update(n for n in _strs(a.get("addedNames")) if n.startswith("mcp__"))
                elif k == "invoked_skills":
                    used["skill"].update(x["name"] for x in a.get("skills") or [] if isinstance(x, dict) and isinstance(x.get("name"), str))
                elif k == "hook_additional_context":
                    c = a.get("content"); text = "\n".join(map(str, c)) if isinstance(c, list) else str(c or "")
                    e = hooks.setdefault((str(a.get("hookName") or a.get("hookEvent") or "?"), " ".join(text.split())[:HOOK_HEAD]), [0, 0])
                    e[0] += 1; e[1] += rough_tokens(text)
            elif d.get("type") == "api-request-shape":
                tools = usage_week.obj(d.get("shape")).get("tools")
                mcp_tools.update(str(t.get("name")) for t in (tools if isinstance(tools, list) else [])
                                 if isinstance(t, dict) and str(t.get("name")).startswith("mcp__"))
    except OSError:
        return None
    listed["agent"] -= builtin
    listed["mcp"] = {_server(n) for n in mcp_tools}
    return listed, used, hooks


R_OUT, R_CMD, R_SAY, R_IN, R_REST = ("명령 출력", "AI가 쓴 명령문(스크립트 포함)", "AI가 쓴 그 밖의 글(생각·답글)", "끼어든 글(훅·사람 글)",
                                     "못 가른 것")
_LEAD = re.compile(r"""^\s*(cd\s+("[^"]*"|'[^']*'|\S+)\s*(&&|;|\n)|(source|\.)\s+\S+\s*(&&|;|\n)|\#[^\n]*(\n|$)|\(
                       |(export\s+)?[A-Za-z_]\w*=("[^"]*"|'[^']*'|\$\([^)]*\)|\S*)\s*(&&|;|\n)?|rtk\s+(proxy\s+)?|env\s|(lockf|timeout)\s+\S+\s)\s*""", re.X)


def command_kind(cmd):
    """명령 줄의 종류: 앞의 cd·변수 대입·주석·rtk·env·timeout 따위를 떼고 남은 첫 낱말(git·gh·npm·npx는 둘째 낱말까지).
    ponytail: 줄의 첫 명령만 본다 — `a && b | c`의 출력은 모두 a의 몫이 되고, `for … do …`는 "for"로 묶인다. 나누려면 셸 문법을 읽어야 한다."""
    c = str(cmd)
    for _ in range(8):
        c, n = _LEAD.subn("", c, count=1)
        if not n: break
    w = [x for x in (x.strip('();') for x in c.split()[:2]) if x]
    if not w: return "?"
    if w[0] in ("git", "gh", "npm", "npx") and len(w) > 1 and w[1][:1].isalpha(): return " ".join(w)
    return "python" if w[0].startswith("python") else os.path.basename(w[0])[:20] or "?"


def _text(c):
    """메시지 content(문자열이나 블록 목록)의 글. tool_result 안쪽 글도 편다."""
    if isinstance(c, str): return c
    return "\n".join(str(b.get("text") or "") if b.get("type") == "text" else _text(b.get("content")) if b.get("type") == "tool_result" else ""
                     for b in (c if isinstance(c, list) else []) if isinstance(b, dict))


def run_parts(path, rows):
    """실행 범주(RUN) 호출이 늘린 맥락을 내역별로 나눈다: ({내역: 면적}, {명령 종류: 그 Bash 명령 출력의 면적}). 내역을 다 더하면 breakdown의
    area[RUN]과 같다. rows는 ec.calls(path). 기록을 못 읽거나 호출 순서가 rows와 안 맞으면 None(0이 아니라 못 나눈 것).
    명령 출력 = 그 호출의 tool_result 글, AI가 쓴 글 = 그 호출의 출력 토큰(기록된 값) — 그중 도구 입력 글만큼이 명령문, 나머지가 그 밖의 글,
    끼어든 글 = 다음 호출 전에 온 사람 글(user 줄, 대기하다 들어온 queued_command)과 훅이 넣은 글(hook_additional_context) — 그 밖의
    첨부(훅 오류 글, 파일이 바뀌었다는 알림 등)는 세지 않아 "못 가른 것"에 남는다. 글은 rough_tokens로 어림한다.
    같은 호출에 Bash 말고 다른 도구가 섞였으면 그 입력·결과도 명령문·명령 출력에 든다(명령 종류에는 Bash 것만).
    센 합이 늘어난 맥락보다 크면 비율대로 줄이고, 모자라면 "못 가른 것"에 둔다."""
    order, at, ids = [], {}, {}
    try:
        cur = None
        for d in usage_week.records(path):
            if not isinstance(d, dict) or d.get("isSidechain"): continue
            m = usage_week.obj(d.get("message")); content = m.get("content"); blocks = content if isinstance(content, list) else []
            if d.get("type") == "assistant":
                if m.get("model") == "<synthetic>": continue
                cur = m.get("id") or d.get("uuid")
                if cur not in at:
                    order.append(cur); at[cur] = {"out": 0, "cmd": 0, "in": 0, "res": []}
                e = at[cur]
                e["out"] = max(e["out"], usage_week.tokens(usage_week.obj(m.get("usage")).get("output_tokens")))
                for b in blocks:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        e["cmd"] += rough_tokens(json.dumps(b.get("input"), ensure_ascii=False))
                        if isinstance(b.get("id"), str):
                            ids[b["id"]] = (cur, command_kind(usage_week.obj(b.get("input")).get("command", "")) if b.get("name") == "Bash" else None)
            elif cur is None:
                continue
            elif d.get("type") == "user":
                if isinstance(content, str): at[cur]["in"] += rough_tokens(content)
                for b in blocks:
                    if not isinstance(b, dict): continue
                    if b.get("type") == "text": at[cur]["in"] += rough_tokens(str(b.get("text") or ""))
                    elif b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str) and b["tool_use_id"] in ids:
                        mid, kind = ids[b["tool_use_id"]]
                        at[mid]["res"].append((kind, rough_tokens(_text(b.get("content")))))
            elif d.get("type") == "attachment":
                a = usage_week.obj(d.get("attachment"))
                if a.get("type") == "hook_additional_context":
                    c = a.get("content"); at[cur]["in"] += rough_tokens("\n".join(map(str, c)) if isinstance(c, list) else str(c or ""))
                elif a.get("type") == "queued_command":
                    at[cur]["in"] += rough_tokens(_text(a.get("prompt")))
    except OSError:
        return None
    if len(order) != len(rows):
        return None
    parts, kinds = collections.Counter(), collections.Counter()
    for a, b in segments([c for c, _ in rows]):
        for i in range(a, b - 1):
            if category(rows[i][1]) != RUN: continue
            d, left, e = max(0, rows[i + 1][0] - rows[i][0]), b - i - 1, at[order[i]]
            cmd = min(e["cmd"], e["out"]); res = sum(v for _, v in e["res"])
            got = {R_OUT: res, R_CMD: cmd, R_SAY: e["out"] - cmd, R_IN: e["in"]}
            total = sum(got.values()); scale = min(1, d / total) if total else 0
            for k, v in got.items(): parts[k] += v * scale * left
            parts[R_REST] += max(0, d - total) * left
            for k, v in e["res"]:
                if k is not None: kinds[k] += v * scale * left
    return parts, kinds


def sub_report(subs, main_total):
    if not subs:
        return ["  서브에이전트 0개 — 기록이 없거나 부르지 않았다"]
    total = sum(s[2] for s in subs); base = sum(s[0] * s[1] for s in subs)
    return [f"  서브에이전트 {len(subs)}개 · 기본 맥락 중앙값 {statistics.median(s[0] for s in subs):,.0f} · 호출 수 중앙값 {statistics.median(s[1] for s in subs):g}",
            f"  서브에이전트 맥락 합 {total / 1e6:,.0f}M = 본선 {main_total / 1e6:,.0f}M의 {total / (main_total or 1) * 100:.0f}% · 그중 기본 맥락을 다시 읽은 몫 {base / (total or 1) * 100:.0f}%"]


def pre_share(parts):
    """첫 수정 전 탐색이 맥락 합에서 차지하는 몫(%)."""
    return sum(p["pre"] for p in parts) / (sum(sum(p["area"].values()) for p in parts) or 1) * 100


def report(parts, mapped=()):
    """breakdown 결과 여러 개를 합쳐 글 줄 목록으로. mapped: 지도 있는 저장소의 고친 세션(사전 등록 주 지표와 같은 범위)."""
    if not parts:
        return ["세션 0개 — 0이 아니라 셀 것이 없다"]
    area, tok = collections.Counter(), collections.Counter()
    for p in parts:
        area.update(p["area"]); tok.update(p["tokens"])
    S = sum(area.values()) or 1
    tot = lambda k: sum(p[k] for p in parts)
    out = [f"  {k:<24} 면적 {v / S * 100:5.1f}%   들어온 토큰 {tok[k] / 1e6:6.1f}M" for k, v in sorted(area.items(), key=lambda kv: -kv[1])]
    out.append(f"  한 번에 {BIG:,} 토큰 넘게 늘린 호출의 몫 {tot('big') / S * 100:.1f}%")
    out.append(f"  탐색: 첫 수정 전 {tot('pre') / S * 100:.1f}% · 첫 수정 뒤 {tot('post') / S * 100:.1f}%"
               + (f" · 지도 있는 저장소의 고친 세션 {len(mapped)}개만 보면 첫 수정 전 {pre_share(mapped):.1f}%" if mapped else ""))
    reads, re_ = tot("reads"), tot("rereads")
    out.append(f"  Read {reads:,}번 중 같은 세션에서 읽었던 파일 {re_:,}번" + (f" ({re_ / reads * 100:.0f}%)" if reads else "")
               + f" — 그중 {tot('partial'):,}번은 범위를 정한 읽기(나눠 읽기일 수 있다)")
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-04")
    p.add_argument("--until")
    p.add_argument("--scout-base", type=int, default=SCOUT_BASE)
    a = p.parse_args(argv)
    sessions, _ = usage_week.collect("*", date.fromisoformat(a.since))
    until = date.fromisoformat(a.until) if a.until else None
    parts, lens, subs, mapped, main_total = [], [], [], [], 0
    for s in sessions:
        if until and s.get("start") and s["start"].date() > until: continue
        rows = ec.calls(s["file"])
        if not rows or len(rows) < 2: continue
        parts.append(breakdown(rows)); lens.append(len(rows))
        if parts[-1]["edited"] and s.get("cwd") and os.path.isfile(os.path.join(s["cwd"], "CONCEPTS.md")):
            mapped.append(parts[-1])
        main_total += sum(c for c, _ in rows); subs += subagents(s["file"])
    print(f"[MEASURED·근사] 면적 진단(판정에 안 씀) · {a.since}~{a.until or '오늘'} · 메인 스레드만")
    if lens:
        print(f"  세션 {len(lens)}개 · 호출 {sum(lens):,} · 호출 수 중앙값 {statistics.median(lens):g} · 맥락 합 {main_total / 1e6:,.0f}M")
    print("\n".join(report(parts, mapped)))
    print("  — 위 표는 본선만이다. 서브에이전트는 따로(모델이 달라 한도 무게가 다를 수 있다):")
    print("\n".join(sub_report(subs, main_total)))
    print("\n".join(scout_report(parts, main_total, a.scout_base)))


if __name__ == "__main__":
    main(sys.argv[1:])
