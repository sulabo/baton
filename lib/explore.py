"""탐색 호출 판정과 지금 이어지는 탐색 길이 — 정찰 알림 훅(hooks/scout-hint.py)과 연구 도구(observer/research/explore_cost.py)가 같이 쓴다.

탐색 호출 = 그 호출의 도구가 전부 읽기(Read·Grep·Glob·LS, 또는 읽기만 하는 Bash). 정의는 docs/research/LOOP_PLAN.md
"사전 등록 — 2026-12-04 헛탐색 비용" 절과 같다(여기서 바꾸면 사전 등록 지표가 바뀐다).
"""
import json, os, re

EDIT = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ = {"Read", "Grep", "Glob", "LS"}
# (( a > b )) · [[ a > b ]]의 >는 리다이렉트가 아니다(쓰기 판정 두 훅이 쓴다). [[는 명령 자리의 낱말일 때만이다 — `ls a[[]* > f`는 쓰기다. 묶음 1은 [[ 앞의 글
TESTS = re.compile(r"\(\([^()\n]*\)\)|((?:^|[;&|(){!\n]|\b(?:if|elif|while|until|then|do|else|time)\s)[ \t]*)\[\[\s[^\n]{0,1000}?\s\]\]")
CMD = re.compile(r"^(?:rtk\s+(?:proxy\s+)?)?(?:/usr/bin/|/bin/)?(?:cat|sed|head|tail|less|grep|rg|find|ls|tree|wc|nl|awk"
                 r"|git\s+(?:log|show|diff|status|grep|ls-files|blame))\b")
NEUTRAL = re.compile(r"^(?:cd|echo)\b")  # 자리 옮기기·구분선 출력은 탐색을 막지도 더하지도 않는다


class _Quoted:
    """따옴표 묶음(정규식 PAT와 같은 답)을 글 길이에 비례하는 시간에 찾는다. 정규식만 쓰면 닫히지 않은 `"` 뒤의 `\\"`마다 끝까지 다시 읽는다
    (90KB 명령에 26초 — 훅 시한 10초를 넘겼다, 12-23). 닫히지 않은 묶음 안의 `"`는 모두 `\\"`라 거기서 시작해도 같은 자리에서 막힌다."""
    PAT = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
    BODY = re.compile(r"\"(?:[^\"\\]|\\.)*")
    MARK = re.compile("['\"]")

    def finditer(self, text):
        pos = dead = 0  # dead 앞의 "는 닫히지 않는다
        while True:
            q = self.MARK.search(text, pos)
            if not q:
                return
            pos = q.end()
            if q.group() == '"' and q.start() < dead:
                continue
            m = self.PAT.match(text, q.start())
            if m:
                pos = m.end()
                yield m
            elif q.group() == '"':
                dead = self.BODY.match(text, q.start()).end()

    def sub(self, repl, text):
        out, pos = [], 0
        for m in self.finditer(text):
            out += [text[pos:m.start()], repl(m) if callable(repl) else repl]
            pos = m.end()
        return "".join(out) + text[pos:]


QUOTED = _Quoted()  # grep "a|b" 의 | 와 > 는 명령이 아니다
FD = re.compile(r"\d?>&\d|\d>\s*/dev/null|(?<![\d>])>\s*/dev/null")  # 2>&1 · 2>/dev/null · >/dev/null 은 파일에 쓰지 않는다
# 끝말은 따옴표 안 전체('END X')이거나 셸 기호 전까지(END-X, \EOF)다. `((…))` 안의 `<<`는 시프트라 heredoc이 아니다
# ponytail: 따옴표 안의 `<<`도 여는 표시로 읽는다 — `printf 'a <<\n'` 다음 줄의 명령은 본문으로 보고 지운다
HEREDOC_OPEN = re.compile(r"""(\(\()|(\)\))|(?<!<)<<(?!<)-?[ \t]*(?:'(\w[^'\n]*)'|"(\w[^"\n]*)"|\\?(\w[^\s;&|<>()'"`$]*))""")
WRITES = re.compile(r">|\bsed\s+-i\b|-exec\b|-delete\b")  # 리다이렉트·제자리 고치기·find로 실행하기는 읽기가 아니다
TOKEN_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
TAIL_BYTES = 512 * 1024
WIDE_BYTES = 8 * 1024 * 1024  # 끊는 호출이 꼬리에 없을 때 한 번 더 넓혀 읽는 양(도구 결과가 크면 512KB에 호출이 몇 개뿐이다)


def strip_heredocs(cmd):
    """heredoc 본문 줄을 뺀다 — 여는 줄에서 끝말을 모아, 그 끝말과 같은 줄까지 건너뛴다. 낡은 테스트 훅(hooks/stale-test.py)과
    넘길 일 세기(hooks/handoff-check.py)가 같이 쓴다(줄 단위 한 번, 정규식 되돌이 없음)."""
    out, ends = [], []
    for line in cmd.split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        out.append(line)
        held, inside = [], False  # `((` 뒤의 것은 `))`로 닫히면 시프트, 안 닫히면 겹친 서브셸 안의 heredoc이다
        for opened, closed, *end in HEREDOC_OPEN.findall(line):
            if opened or closed:
                ends += held if opened else []
                held = []
                inside = bool(opened)
            else:
                (held if inside else ends).append("".join(end))
        ends += held
    return "\n".join(out)


def is_explore(name, inp):
    if name in READ:
        return True
    if name != "Bash":
        return False
    cmd = FD.sub(" ", QUOTED.sub("''", str((inp if isinstance(inp, dict) else {}).get("command", ""))))
    if not cmd.strip() or WRITES.search(cmd):
        return False
    parts = [p.strip() for p in re.split(r"&&|\|\||[;|\n]", cmd) if p.strip()]
    return all(NEUTRAL.match(p) or CMD.match(p) for p in parts)


def tail_calls(path, tail=TAIL_BYTES):
    """메인 스레드 호출을 순서대로 [(호출 id, 맥락 토큰, [(도구 이름, 입력), …]), …] — 기록 끝 tail바이트만 읽는다.
    한 호출이 여러 줄(내용 블록마다)로 적히므로 message.id로 묶는다. 서브에이전트 줄(isSidechain)·합성 줄은 뺀다. 못 읽으면 None."""
    order, ctx, tools = [], {}, {}
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            size = os.fstat(f.fileno()).st_size
            f.seek(max(size - tail, 0))
            if size > tail:
                f.readline()  # 잘린 줄 버림
            for ln in f:
                if '"assistant"' not in ln:
                    continue
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("type") != "assistant" or d.get("isSidechain"):
                    continue
                m = d.get("message")
                if not isinstance(m, dict) or m.get("model") == "<synthetic>":
                    continue
                mid = m.get("id") or d.get("uuid")
                if mid not in ctx:
                    order.append(mid)
                    u = m.get("usage") if isinstance(m.get("usage"), dict) else {}
                    ctx[mid] = sum(v for v in (u.get(k) for k in TOKEN_KEYS) if isinstance(v, int) and not isinstance(v, bool))
                    tools[mid] = []
                for b in m.get("content") if isinstance(m.get("content"), list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        tools[mid].append((b.get("name"), b.get("input")))
    except OSError:
        return None
    return [(mid, ctx[mid], tools[mid]) for mid in order]


def streak(rows):
    """끝에서부터 이어진 탐색 호출 수, 그 구간을 연 끊는 호출의 id, 마지막 호출 맥락. rows = tail_calls 결과.
    탐색 아닌 호출(고치기·실행·도구 없는 답)을 만나면 멈춘다 — observer/research/area.py의 "이어진 구간"과 같은 끊김.
    끊는 호출이 rows 안에 없으면(구간이 읽은 꼬리보다 길다) 그 id는 None — 구간의 진짜 시작을 모른다."""
    n = 0
    for _, _, tools in reversed(rows or []):
        if not (tools and all(is_explore(*t) for t in tools)):
            break
        n += 1
    rows = rows or []
    return n, (rows[-n - 1][0] if n < len(rows) else None), (rows[-1][1] if rows else 0)
