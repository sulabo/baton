#!/usr/bin/env python3
"""인계서 검사기 — 북극성 길 단계 3 "Handoff Validator". HANDOFF.md가 다음 세션이 받기 좋은 모양인지 규칙으로 본다.

보는 것: 필수 8절(스킬 템플릿) · 200줄(소유자 결정 09-22) · 8,700자(주입 훅이 머리말·신선도 한 줄·개념 색인을 붙이고도 전문을 넣는 양) ·
긴 코드 블록 · 전체 diff · 비밀값 · 홈 절대경로(10-01 공개 사고에서 새어 나간 종류) ·
개인 자료 목록(/baton-setup에서 사용자가 고른 이름·이메일 등, 설정 파일의 private_terms).
찾은 값 자체는 출력하지 않는다 — 줄 번호와 종류만. 비밀값을 로그·맥락에 다시 옮기지 않으려고.
경고(막지 않음): "확인된 사실과 결정" 절의 목록 줄마다 [V](직접 확인함)·[?](기억·추정) 표시가 있는지 ·
필독 표시가 3개를 넘는지 · 마지막 커밋판(git HEAD)에 있던 줄이 빠졌는지(drop_warnings — 미추적이면 말하지 않는다).
절 제목은 한국어·영어 템플릿 둘 다 읽는다(BATON_LANG과 무관). 메시지 언어는 lib/i18n.py가 정한다.

쓰기: python3 lib/handoff_check.py [HANDOFF.md 경로] — 문제가 있으면 한 줄씩 출력하고 종료 코드 1.
경고만 있으면 "경고:"로 시작하는 줄을 출력하고 종료 코드 0.
"""
import collections, math, os, re, subprocess, sys, time, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, i18n, person, rules

MAX_LINES = 200
MAX_CHARS = 8700  # 주입 훅 본문 예산보다 작아야 한다. 지금 예산 = LIMIT_CHARS 9,600 − 머리말 − 신선도 한 줄(최대 rules.FRESHNESS_MAX)
#   − 꼬리 안내 몫 200 ≥ 8,724자(11-24, 전에는 8,739자), 개념 색인과 같이 들어가면 HANDOFF_KEEP(이 값 + 1). 처음 정할 때는 훅 출력이 9,000자라 예산이
#   8,708자였고, 9,000자 검사기로는 8,709~9,000자 인계서가 검사는 통과하고 주입에서 잘렸다(11-21 로그: 주입 285번 중 163번 잘림).
#   두 값은 lib/test_handoff_check.py InjectBudgetTest가 묶는다 — 한쪽만 바꾸면 테스트가 깨진다.
MAX_CODE_LINES = 20  # ponytail: 정본 26절의 "긴 코드 블록" 수치가 저장소에 없어 정한 기본값. 실사용에서 걸리는 분포를 보고 조정

# (한국어 머리말, 영어 머리말, 보고할 한국어 이름, 영어 이름). 절 제목이 머리말 중 하나로 시작하면(영어는 대소문자 무시) 그 절이 있다고 본다.
# "## E. 실패한 접근법"처럼 번호가 붙어도 받는다. 영어 템플릿은 skills/baton/SKILL.md.
SECTIONS = [
    (("목표",), ("goal",), "목표와 완료 조건", "Goal and done criteria"),
    (("확인된 사실",), ("verified facts",), "확인된 사실과 결정", "Verified facts and decisions"),
    (("관련 파일",), ("files and symbols", "related files"), "관련 파일·심볼", "Files and symbols"),
    (("이미 한 변경",), ("changes made",), "이미 한 변경", "Changes made"),
    (("실패한 접근",), ("failed approach",), "실패한 접근법", "Failed approaches"),
    (("검증 증거",), ("verification evidence",), "검증 증거", "Verification evidence"),
    (("남은 리스크", "다음 행동"), ("risks", "next action", "next step"), "남은 리스크와 다음 행동", "Risks and next actions"),
    (("승격 후보",), ("promotion candidate",), "승격 후보", "Promotion candidates"),
]

HEADING = re.compile(r"^#{2,4}\s+(?:\*\*)?(?:[A-Za-z0-9]{1,3}[.)]\s*)?(.*)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FACTS = ("확인된 사실", "verified facts")  # SECTIONS의 같은 절. 주장마다 확인 표시를 보는 절(소문자로 비교)
ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])(?:\s+(.*))?$")  # 목록 줄. 들여쓴 자식도 따로 센다 — 부모에 묶으면 누락을 양쪽으로 놓친다
DEPTH = re.compile(r"^(#{1,6})\s")  # 제목 단계. 사실 절보다 깊은 제목(### 하위 절)은 절 안으로 본다
MARK = re.compile(r"\[[V?]\]")
UNMARKABLE = re.compile(r"`[^`]*`|<!--.*?-->")  # 인라인 코드·주석 안의 [V]는 표시가 아니다
NOTHING = re.compile(r"(?i)^(?:\*\*)?(?:없음|none)(?:\*\*)?[.。]?$")  # 템플릿의 "- 없음"·"- None"은 주장이 아니다
COMMENT = re.compile(r"^\s*<!--.*-->\s*$")  # 템플릿 안내 주석. 주장도, 못 센 줄도 아니다
DIFF = re.compile(r"^(diff --git |index [0-9a-f]{7,}\.\.[0-9a-f]{7,}|@@ -\d+(,\d+)? \+\d+(,\d+)? @@)")
# 값은 글자와 숫자가 함께 있어야 비밀값으로 본다 — os.environ·refresh_token.py 같은 코드 이름과 "token 수" 같은 산문을 거르려고
VALUE = r"['\"]?(?=[A-Za-z0-9_\-/+=]*[A-Za-z])(?=[A-Za-z0-9_\-/+=]*\d)[A-Za-z0-9_\-/+=]{8,}(?![A-Za-z0-9_(\[]|\.[A-Za-z_(\[])"  # 뒤에 한글 조사·마침표가 와도 잡는다
SECRETS = [
    ("비밀 키 블록", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("API 토큰", re.compile(r"(?<![\w-])(sk-(ant-)?(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{32,}|sk_(live|test)_[A-Za-z0-9]{20,}"
                          r"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|glpat-[A-Za-z0-9_-]{20,}"
                          r"|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}"
                          r"|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.)")),
    # DB_PASSWORD=… 처럼 앞에 이름이 붙은 환경변수도 잡는다(\b는 _ 뒤에서 안 걸린다)
    ("비밀번호·키 대입", re.compile(r"(?i)(?<![A-Za-z0-9])[A-Za-z0-9_]{0,40}?(password|passwd|secret|api[_-]?key|token|비밀번호|패스워드|토큰)\s*[:=：]\s*" + VALUE)),
    # 2026-11-30 제안(연구 스레드): 기존 패턴이 놓치던 모양들. 자리표시값은 막지 않는다 — 검사기 스스로 "<키>로 바꾼다"고 안내하므로
    # 비밀번호 칸이 <…>·${…}·****·…이거나 숫자뿐(포트)이면 지나간다. 사용자 칸은 비어도 된다(redis://:비밀번호@…)
    ("주소 속 자격 증명", re.compile(r"(?i:\b[a-z][a-z0-9+.-]{1,20})://[^\s:/@]{0,64}:(?![<$*{.]|\d+@)[^\s:/@]{3,128}@[^\s/]+")),
    # Bearer 뒤는 숫자가 하나는 있어야 한다 — "bearer authentication_middleware_rewrite" 같은 낱말·경로를 막지 않게
    ("웹훅·Bearer 토큰", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]{20,}"
                                r"|(?i:\bbearer\s+)(?=[A-Za-z0-9._~+/-]*\d)[A-Za-z0-9._~+/-]{24,}=*")),
    # Password=·Pwd=는 여기 넣지 않는다 — 위 "비밀번호·키 대입"이 코드 이름·자리표시값(${VAR}, getpass())을 걸러 가며 본다
    ("연결 문자열 키", re.compile(r"(?i)(AccountKey|SharedAccessKey)=[^;\s]{8,}")),
    ("서비스 토큰", re.compile(r"(?<![\w-])(rk_(live|test)_[A-Za-z0-9]{20,}|GOCSPX-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}"
                          r"|npm_[A-Za-z0-9]{30,}|SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}|dop_v1_[A-Za-z0-9]{40,}"
                          r"|secret_[A-Za-z0-9]{40,}|lin_api_[A-Za-z0-9]{30,})")),
    ("홈 절대경로", re.compile(r"(?:(?<![A-Za-z0-9_.~/])|(?<=file://))((/Users/|/home/)(?!Shared\b)[^/\s`'\"]+|/root/)|(?i:[a-z]:\\users\\)|(?i:/mnt/[a-z]/users/)(?!Public\b)[^/\s`'\"]+")),
]
# 종류 이름의 영어판. SECRETS의 이름은 다른 모듈·테스트가 키로 쓰므로 한국어 그대로 둔다
KIND_EN = {"비밀 키 블록": "private key block", "API 토큰": "API token", "비밀번호·키 대입": "password or key assignment",
           "주소 속 자격 증명": "credentials in a URL", "웹훅·Bearer 토큰": "webhook or bearer token",
           "연결 문자열 키": "connection-string key", "서비스 토큰": "service token",
           "홈 절대경로": "absolute home path", "개인 자료 목록 단어": "word from the private-words list"}


def tr(lang):
    """(한국어, 영어) 중 lang 쪽을 고르는 함수. lang이 None이면 i18n.lang()."""
    ko = (lang or i18n.lang()) == "ko"
    return lambda k, e: k if ko else e


# 영어 템플릿의 절 제목 그대로(대소문자 무시, 뒤 괄호 설명·굵게 표시는 허용). baton 형식인지 가를 때는 이것만 센다 —
# "## Goal"·"## Related files"·"## Next steps" 같은 흔한 영어 제목은 남의 HANDOFF.md에도 있어, 앞머리로 세면 남의 파일을
# 저장할 때마다 "필수 절 없음"으로 막았다(리뷰 11-23). 형식이 정해진 뒤 절이 있는지는 has_section(앞머리)로 본다. 한국어는 main 그대로 앞머리
EN_EXACT = ("goal and done criteria", "verified facts and decisions", "files and symbols", "changes made",
            "failed approaches", "verification evidence", "risks and next actions", "promotion candidates")


def template_heading(h, name):
    h = h.strip().rstrip("*").strip().casefold()
    return h == name or h.startswith(name + " (")


def has_section(heads, keys_ko, keys_en):
    return any(h.startswith(keys_ko) or h.casefold().startswith(keys_en) for h in heads)


def names_lang(lines, heads, lang):
    """빠진 절 이름을 어느 언어로 말할지 — 파일이 쓴 언어. 다음 세션이 그 이름 그대로 제목을 달기 때문이다.
    찾은 절이 어느 쪽 머리말로 더 많이 맞았는지, 같으면 첫 줄(written/작성), 그래도 모르면 메시지 언어."""
    ko = sum(1 for k, _, _, _ in SECTIONS if any(h.startswith(k) for h in heads))
    en = sum(1 for _, k, _, _ in SECTIONS if any(h.casefold().startswith(k) for h in heads))
    first = lines[0].casefold() if lines else ""
    if ko != en:
        return "ko" if ko > en else "en"
    return "en" if "written" in first else "ko" if "작성" in first else (lang or i18n.lang())


def term_pattern(terms):
    """개인 자료 단어들을 한 정규식으로. 대소문자 무시, 영숫자 사이에 낀 것(kim → skim)은 안 잡는다. 없으면 None."""
    terms = [unicodedata.normalize("NFC", t) for t in terms if t.strip()]
    if not terms:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)), re.I)


def leaks(text, private_terms=(), lang="ko"):
    """비밀값·홈 경로·개인 자료 목록 단어가 있으면 그 종류만(값은 돌려주지 않는다). 인계서가 아닌 짧은 글(별칭 등)용 — 절·코드 블록·diff 같은 구조 검사는 안 한다.
    lang="en"이면 종류 이름을 영어로(KIND_EN). 기본은 한국어 — 부르는 쪽(notes.py·candidates.py)의 문장이 한국어라서."""
    text = unicodedata.normalize("NFC", text)
    terms = term_pattern(private_terms)
    kinds = [kind for kind, pat in SECRETS if pat.search(text)] + (["개인 자료 목록 단어"] if terms and terms.search(text) else [])
    return kinds if lang == "ko" else [KIND_EN[k] for k in kinds]


def check(text, strict=True, private_terms=(), lang=None):
    """문제 목록(사람이 읽을 한 줄씩). 없으면 빈 목록.
    strict=False(훅): 필수 절 검사는 baton 형식으로 보이는 인계서(제목 "Session Handoff" 또는 필수 절 3개 이상)에만 한다 —
    다른 형식의 HANDOFF.md를 이 템플릿으로 고쳐 쓰게 밀지 않으려고. 길이·비밀값·경로·개인 자료 검사는 늘 한다.
    lang: 메시지 언어(None이면 i18n.lang()). 빠진 절 이름만은 파일이 쓴 언어로(names_lang)."""
    t = tr(lang)
    lines = text.splitlines()
    out = []
    terms = term_pattern(private_terms)
    term_hits, term_lines = set(), []

    heads, fence = [], None  # fence: 열린 코드 블록의 (줄 번호, 표지 문자, 길이)
    diff_lines = []
    for i, ln in enumerate(lines, 1):
        f = FENCE.match(ln)
        if fence is None:
            if f:
                fence = (i, f.group(1)[0], len(f.group(1)))
            elif HEADING.match(ln):
                heads.append(HEADING.match(ln).group(1))  # 코드 블록 안의 제목(템플릿 예시 등)은 절로 세지 않는다
        elif f and f.group(1)[0] == fence[1] and len(f.group(1)) >= fence[2] and not f.group(2).strip():
            if i - fence[0] - 1 > MAX_CODE_LINES:
                n = i - fence[0] - 1
                out.append(t(f"{fence[0]}줄의 코드 블록이 {n}줄 — {MAX_CODE_LINES}줄 넘는 코드·출력은 경로나 명령으로 바꾼다",
                             f"the code block at line {fence[0]} has {n} lines — replace code or output over {MAX_CODE_LINES} "
                             f"lines with a path or a command"))
            fence = None
        if DIFF.match(ln):
            diff_lines.append(i)
        for kind, pat in SECRETS:
            if pat.search(ln):
                en = KIND_EN[kind]
                out.append(t(f"{i}줄: {kind} 의심 값 — 지우거나 일반 표기(~/, <키>)로 바꾼다",
                             f"line {i}: looks like {'an' if en[0] in 'AEIOUaeiou' else 'a'} {en} — remove it or write it "
                             f"generically (~/, <key>)"))
        if terms:
            found = {m.group(0).casefold() for m in terms.finditer(unicodedata.normalize("NFC", ln))}
            if found:
                term_hits |= found
                term_lines.append(i)
    if fence is not None:
        out.append(t(f"{fence[0]}줄의 코드 블록이 닫히지 않았다 — 뒤쪽 전체가 코드로 읽힌다",
                     f"the code block at line {fence[0]} is not closed — everything after it reads as code"))
    if term_lines:  # 단어 자체는 출력하지 않는다 — 개인 자료를 맥락·로그에 다시 옮기지 않으려고
        at = ', '.join(map(str, term_lines))
        out.append(t(f"개인 자료 목록 단어 {len(term_hits)}개 발견({at}줄) — 지우거나 일반 표기로 바꾼다",
                     f"{len(term_hits)} word(s) from your private-words list found (lines {at}) — remove them or write them "
                     f"generically"))
    missing = [s for s in SECTIONS if not has_section(heads, s[0], s[1])]
    if missing and is_ours(lines, heads, strict):
        i = 2 if names_lang(lines, heads, lang) == "ko" else 3
        out.insert(0, t("필수 절 없음: ", "missing required sections: ") + ", ".join(s[i] for s in missing))

    out += size_problems(text, lang, private_terms)
    if diff_lines:
        out.append(t(f"전체 diff로 보이는 줄 {len(diff_lines)}개(첫 줄 {diff_lines[0]}) — 바뀐 파일과 동작 변화만 적는다",
                     f"{len(diff_lines)} lines look like a full diff (first at line {diff_lines[0]}) — write only the "
                     f"changed files and the change in behavior"))
    return out


def size_problems(text, lang=None, private_terms=()):
    """길이 상한(MAX_LINES줄·MAX_CHARS자)을 넘은 문제 줄 — check()의 일부. 저장 훅은 상한을 넘은 채 줄여 가는 편집에서 이 줄만
    막지 않고 경고로 낮춘다(hooks/handoff-check.py). 두 줄 다 얼마나 더 줄여야 하는지와 큰 절(최대 2개, 줄 상한은 줄 수로·글자 상한은
    글자 수로)을 붙인다 — 11-25 실사용: 상한 넘은 인계서를 줄이는 편집이 18번 막혔는데 어디를 얼마나 줄일지는 적혀 있지 않았다."""
    t, m, out = tr(lang), measure(text), []
    if m.line_room < 0:
        over = -m.line_room
        big = ", ".join(t(f"{name} {n:,}줄", f"{name} {n:,} lines") for name, n in biggest_sections(text, private_terms, lang, lines=True))
        out.append(t(f"{m.lines}줄 — 상한 {MAX_LINES}줄을 넘는다(넘친 뒤쪽은 다음 세션에 주입되지 않는다). {over:,}줄 더 줄인다"
                     + (f" — 큰 절: {big}" if big else ""),
                     f"{m.lines} lines — over the {MAX_LINES}-line limit (the part past it will not be injected into "
                     f"the next session). Cut {over:,} more line{'' if over == 1 else 's'}" + (f" — largest sections: {big}" if big else "")))
    if m.char_room < 0:
        over = -m.char_room
        big = ", ".join(t(f"{name} {n:,}자", f"{name} {n:,} chars") for name, n in biggest_sections(text, private_terms, lang))
        out.append(t(f"{m.chars:,}자 — 상한 {MAX_CHARS:,}자를 넘는다(넘친 뒤쪽은 다음 세션에 주입되지 않는다)"
                     + (f" — 필독 줄 {m.must:,}자 포함" if m.must else "")
                     + f". {over:,}자 더 줄인다" + (f" — 큰 절: {big}" if big else ""),
                     f"{m.chars:,} chars — over the {MAX_CHARS:,}-char limit (the part past it will not be injected into "
                     f"the next session)" + (f" — including the {m.must:,}-char must-read line" if m.must else "")
                     + f". Cut {over:,} more char{'' if over == 1 else 's'}"
                     + (f" — largest sections: {big}" if big else "")))
    if out:  # 넘친 양은 대개 작은데 넘친 뒤 작은 편집으로 여러 번 깎았다(12-11 세션 기록, observer/research/handoff_rewrites.py, PR #116)
        out[-1] += t(". 여러 번 나눠 고치지 말고 한 번에 줄인다", ". Cut it in one edit, not several")
    return out


Size = collections.namedtuple("Size", "lines chars must line_room char_room")


def measure(text):
    """인계서 크기 — 줄 수, 센 글자 수(본문 + 필독 줄 몫), 필독 줄 몫, 줄·글자 상한까지 남은 양(넘었으면 음수).
    size_problems와 남은 자리 한 줄(room_line)이 이것 하나로 세어 둘이 어긋날 수 없다."""
    lines = len(text.splitlines())
    # 필독 줄은 주입 머리말에 한 번 더 들어간다 — 그 몫까지 상한에 센다(통과한 인계서는 전부 들어간다는 약속, HookOutputBudgetTest — 예외: 인계서 갱신 요청이 같은 프롬프트에 들어가면 그 몫을 먼저 뺀다, hooks/handoff-inject.py take_due)
    extra = max(len(must_read_line(text, "ko")), len(must_read_line(text, "en")))
    must = extra + 1 if extra else 0
    chars = len(text) + must
    return Size(lines, chars, must, MAX_LINES - lines, MAX_CHARS - chars)


def room_line(text, lang=None):
    """쓰기 전에 볼 남은 자리 한 줄(머리 [baton] 없이). HANDOFF.md를 읽을 때(hooks/handoff-check.py on_read)와 Stop 자동 쓰기 요청이 쓴다.
    text가 None이면(인계서 없음) 상한만. 넘었으면 얼마나 넘었는지와, 작은 편집 여러 번이 아니라 한 번에 줄이라는 말."""
    t = tr(lang)
    cap = t(f"상한 {MAX_LINES}줄·{MAX_CHARS:,}자", f"the {MAX_LINES}-line, {MAX_CHARS:,}-char limit")
    if text is None:
        return t(f"HANDOFF.md는 아직 없으니 새로 쓴다 — {cap} 안에서 한 번에.", f"There is no HANDOFF.md yet, so write a new one — in one go, within {cap}.")
    m = measure(text)
    now = t(f"지금 HANDOFF.md는 {m.lines:,}줄·{m.chars:,}자", f"HANDOFF.md is now {m.lines:,} lines, {m.chars:,} chars") \
        + (t(f"(필독 줄 {m.must:,}자 포함)", f" (including the {m.must:,}-char must-read line)") if m.must else "")
    chars = lambda k: t(f"{k:,}자", f"{k:,} char{'' if k == 1 else 's'}")
    lines = lambda k: t(f"{k:,}줄", f"{k:,} line{'' if k == 1 else 's'}")
    over = [f(-room) for f, room in ((lines, m.line_room), (chars, m.char_room)) if room < 0]  # 상한 표기와 같은 줄·자 순서
    if over:
        return t(f"{now} — {cap}를 {'·'.join(over)} 넘었다. 고칠 때는 작은 편집 여러 번이 아니라 한 번에(파일 전체를 Write 한 번으로) 줄여 저장한다.",
                 f"{now} — {' and '.join(over)} over {cap}. When you edit it, cut it in one edit (one Write of the whole file), not several small edits.")
    return t(f"{now} — {cap}까지 {lines(m.line_room)}·{chars(m.char_room)} 남았다. 고칠 때는 더할 만큼 낡은 줄을 지워 한 번에 저장한다.",
             f"{now} — {lines(m.line_room)} and {chars(m.char_room)} left before {cap}. When you edit it, delete enough stale lines "
             f"to fit what you add, and save once.")


def biggest_sections(text, private_terms=(), lang=None, n=2, lines=False):
    """큰 절 n개 [(이름, 글자 수 — lines면 줄 수)], 큰 순. 절은 ## 제목 줄부터 다음 ##·# 제목 앞까지(### 하위 절은 안에 센다, 코드 블록 안 제목은
    절이 아니다). 이름은 제목 글 그대로(40자에서 자름) — 제목에 비밀값·개인 자료 단어가 있으면 이름 대신 "N줄의 절"."""
    t, terms = tr(lang), term_pattern(private_terms)
    secs, cur, fence = [], None, None
    for i, ln in enumerate(text.splitlines(keepends=True), 1):
        f, body = FENCE.match(ln.rstrip("\n")), ln.rstrip("\n")
        if fence is None and f:
            fence = (f.group(1)[0], len(f.group(1)))
        elif fence is None and DEPTH.match(body) and len(DEPTH.match(body).group(1)) <= 2:
            cur = None
            h = HEADING.match(body)
            if h and len(DEPTH.match(body).group(1)) == 2:
                name = h.group(1).strip().strip("*").strip()
                if any(pat.search(body) for _, pat in SECRETS) or (terms and terms.search(unicodedata.normalize("NFC", body))):
                    name = t(f"{i}줄의 절", f"the section at line {i}")
                cur = [name if len(name) <= 40 else name[:39] + "…", 0, 0]
                secs.append(cur)
        elif fence is not None and f and f.group(1)[0] == fence[0] and len(f.group(1)) >= fence[1] and not f.group(2).strip():
            fence = None
        if cur is not None:
            cur[1] += len(ln)
            cur[2] += 1
    k = 2 if lines else 1
    return [(x[0], x[k]) for x in sorted(secs, key=lambda x: -x[k])[:n]]


def is_ours(lines, heads, strict):
    """baton 형식 인계서로 볼지. 다른 형식의 HANDOFF.md에는 템플릿 규칙(필수 절·확인 표시·빠진 줄)을 들이밀지 않는다.
    제목 "Session Handoff", 또는 템플릿 절 3개 이상 — 한국어는 앞머리(main과 같다), 영어는 템플릿 제목 그대로(EN_EXACT)."""
    found = sum(1 for (ko, _, _, _), en in zip(SECTIONS, EN_EXACT) if any(h.startswith(ko) or template_heading(h, en) for h in heads))
    return strict or "Session Handoff" in (lines[0] if lines else "") or found >= 3


def headings(text):
    """코드 블록 밖의 절 제목 글(HEADING 그룹 1) 목록."""
    heads, fence = [], None
    for ln in text.splitlines():
        f = FENCE.match(ln)
        if fence is None:
            if f:
                fence = (f.group(1)[0], len(f.group(1)))
            elif HEADING.match(ln):
                heads.append(HEADING.match(ln).group(1))
        elif f and f.group(1)[0] == fence[0] and len(f.group(1)) >= fence[1] and not f.group(2).strip():
            fence = None
    return heads


def looks_ours(text):
    """훅처럼 너그럽게(strict=False) 볼 때 baton 형식 인계서인가."""
    return is_ours(text.splitlines(), headings(text), False)


def warnings(text, strict=True, lang=None):
    """막지 않는 경고 목록. "확인된 사실과 결정"(영어 템플릿 "Verified facts and decisions") 절의 목록 항목마다 [V]·[?]가 있는지 본다.
    절이 없으면 조용하다(필수 절 검사가 이미 알린다). 절은 있는데 목록 줄이 없거나 목록 밖 줄이 섞이면
    "셀 수 없다"고 따로 알린다 — 못 센 것을 0개로 보고하지 않으려고. lang: 메시지 언어(None이면 i18n.lang())."""
    t = tr(lang)
    lines = text.splitlines()
    heads, fence, comment, section = [], None, False, None  # section: 확인된 사실 절의 (줄 번호, 줄) 목록. None이면 아직 못 만남
    facts_depth = 0  # 사실 절 안이면 그 제목 단계, 밖이면 0
    for i, ln in enumerate(lines, 1):
        f = FENCE.match(ln)
        if fence is not None:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= fence[1] and not f.group(2).strip():
                fence = None
            continue  # 코드 블록 안은 주장으로 세지 않는다
        if comment:
            comment = "-->" not in ln
            continue  # 여러 줄 주석은 통째로 건너뛴다
        if f:
            fence = (f.group(1)[0], len(f.group(1)))
            if facts_depth:
                section.append((i, ln))  # 코드 블록은 표시를 셀 수 없는 덩어리 — 여는 줄을 목록 밖 줄로 센다
            continue
        if COMMENT.match(ln):
            continue
        if "<!--" in ln and "-->" not in ln.split("<!--", 1)[1]:
            comment, ln = True, ln.split("<!--", 1)[0]  # 주석 앞부분만 남긴다
            if not ln.strip():
                continue
        d, h = DEPTH.match(ln), HEADING.match(ln)
        if h:
            heads.append(h.group(1))
        if d:
            depth = len(d.group(1))
            if facts_depth and depth > facts_depth:
                continue  # 하위 절 제목. 그 아래 목록은 계속 사실 절로 센다
            facts_depth = 0
            if h and section is None and h.group(1).casefold().startswith(FACTS):
                facts_depth, section = depth, []
        elif facts_depth:
            section.append((i, ln))
    n = len(must_read(text))
    ours = is_ours(lines, heads, strict)
    too_many = [t(f"경고: 필독 표시가 {n}개 — 주입 맨 앞에는 앞의 {MUST_MAX}개만 올라간다. 행동 전에 꼭 읽을 {MUST_MAX}개만 남긴다",
                  f"warning: {n} entries are marked must read — only the first {MUST_MAX} are shown at the top of the "
                  f"injection. Keep only the {MUST_MAX} that must be read before acting")] if n > MUST_MAX and ours else []
    if section is None or not ours:
        return too_many

    items, loose, cur = [], [], None  # items: [첫 줄 번호, 항목 글]. loose: 목록에 안 속한 줄 번호
    for i, ln in section:
        m = ITEM.match(ln)
        if m and not FENCE.match(ln):
            cur = [i, (m.group(1) or "").strip()]
            items.append(cur)
        elif not ln.strip():
            cur = None
        elif cur is not None and ln[:1].isspace() and not FENCE.match(ln):
            cur[1] += " " + ln.strip()
        else:
            loose.append(i)
    claims = [it for it in items if not NOTHING.match(it[1])]
    unmarked = [i for i, body in claims if not MARK.search(UNMARKABLE.sub("", body))]
    out = []
    if not items:
        out.append(t("경고: 확인된 사실과 결정 절에 목록 줄이 없어 [V]·[?] 표시를 셀 수 없다 — 주장마다 '- [V] …' 목록 한 줄로 쓴다",
                     "warning: the Verified facts and decisions section has no list items, so its [V]/[?] marks cannot be "
                     "counted — write each claim as one list item, '- [V] …'"))
    elif loose:
        at = ', '.join(map(str, loose))
        out.append(t(f"경고: 확인된 사실과 결정 절에 목록이 아닌 줄 {len(loose)}개({at}줄) — "
                     f"이 줄들의 [V]·[?] 표시는 세지 못했다. 목록 한 줄로 바꾼다",
                     f"warning: {len(loose)} line(s) in the Verified facts and decisions section are not list items "
                     f"(lines {at}) — their [V]/[?] marks were not counted. Make each one a list item"))
    if unmarked:
        at = ', '.join(map(str, unmarked))
        out.append(t(f"경고: 확인된 사실과 결정 절 목록 {len(claims)}개 중 {len(unmarked)}개에 [V]·[?] 표시 없음"
                     f"({at}줄) — 직접 확인했으면 [V], 기억·추정이면 [?]를 붙인다",
                     f"warning: {len(unmarked)} of {len(claims)} items in the Verified facts and decisions section have no "
                     f"[V]/[?] mark (lines {at}) — add [V] if you checked it directly, [?] if it is from memory or a guess"))
    return out + too_many


def section_items(text, specs):
    """specs([(한국어 머리말, 영어 머리말)]) 절마다의 목록 항목 [(spec 번호, 줄 번호, 항목 글)]. 코드 블록·주석 안은 건너뛴다.
    절보다 깊은 제목(### 하위 절)은 그 절 안으로 보되, 다른 spec에 맞으면(승격 후보 아래 ### 기각됨) 그 spec으로 바꾼다.
    들여쓴 이어 쓴 줄은 앞 항목에 붙인다."""
    out, fence, comment, cur, depth, item = [], None, False, None, 0, None
    for i, ln in enumerate(text.splitlines(), 1):
        f = FENCE.match(ln)
        if fence is not None:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= fence[1] and not f.group(2).strip():
                fence = None
            continue
        if f:
            fence, item = (f.group(1)[0], len(f.group(1))), None
            continue
        if comment:
            comment = "-->" not in ln
            continue
        if COMMENT.match(ln):
            continue
        if "<!--" in ln and "-->" not in ln.split("<!--", 1)[1]:
            comment, ln = True, ln.split("<!--", 1)[0]
        d, h = DEPTH.match(ln), HEADING.match(ln)
        if d:
            item, level = None, len(d.group(1))
            hit = next((n for n, (ko, en) in enumerate(specs)
                        if h and (h.group(1).startswith(ko) or h.group(1).casefold().startswith(en))), None)
            if hit is not None:
                cur, depth = hit, level
            elif cur is not None and level <= depth:
                cur = None
            continue
        if cur is None:
            continue
        m = ITEM.match(ln)
        if m:
            item = [cur, i, (m.group(1) or "").strip()]
            out.append(item)
        elif item is not None and ln[:1].isspace() and ln.strip():
            item[2] += " " + ln.strip()
        elif not ln.strip():
            item = None
    return [tuple(x) for x in out]


# ── 필독 표시 ─────────────────────────────────────────────────────────
# "관련 파일·심볼"(Files and symbols) 절의 항목에 (필독)·(must read)를 붙이면 주입 훅이 신선도 줄 바로 뒤에 한 줄로 올린다 —
# 인계서가 잘려도 남고, 읽는 쪽이 건너뛰지 않게. 최대 MUST_MAX개(넘으면 경고). 항목은 MUST_ENTRY자에서 자른다
MUST = re.compile(r"\s*\((?:필독|must[ -]?read)\)", re.I)
MUST_MAX = 3
MUST_ENTRY = 120


def must_read(text):
    """필독 표시가 붙은 항목 글(표시는 뺀 것) 목록, 순서대로."""
    return [MUST.sub("", body).strip() for _, _, body in section_items(text, [SECTIONS[2][:2]]) if MUST.search(body)]


def must_read_line(text, lang=None):
    """주입 머리말에 붙일 필독 한 줄. 표시가 없으면 "". 길이는 앞 MUST_MAX개 × MUST_ENTRY자 + 머리말로 묶인다."""
    items = must_read(text)[:MUST_MAX]
    if not items:
        return ""
    parts = [x if len(x) <= MUST_ENTRY else x[:MUST_ENTRY - 1] + "…" for x in items]
    return tr(lang)("[baton] 행동 전에 먼저 읽는다(인계서의 필독 표시): ",
                    "[baton] Read before acting (marked must read in the handoff): ") + " · ".join(parts)


FOCUS_SECTIONS = [SECTIONS[2][:2], SECTIONS[6][:2]]  # 관련 파일·심볼, 남은 리스크와 다음 행동


def handoff_focus(repo):
    """색인에서 앞에 둘 개념을 고를 인계서 글(concepts.index focus) — 관련 파일·다음 행동 절의 줄(목록 아닌 글도). 주입 훅과
    explain(lib/rules.py index_line)이 같이 쓴다. 두 절의 제목이 모두 없는 인계서(다른 양식)면 본문 전체. 없거나 크면 "" — 그러면 예전 순서 그대로. 사실·지난 변경 절은 보지 않는다: 지난 길이지 갈 길이 아니다.
    전문을 넣지 않는 프롬프트에도 쓴다: 인계서가 있으면 AI는 대개 그 길로 간다(12-18 baton 대화 31개 중 26개가 '이어서')."""
    path = os.path.join(repo, "HANDOFF.md")
    try:
        if os.path.getsize(path) > person.READ_MAX:
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    out, depth = None, 0  # depth: 지금 든 절의 제목 단계. 그보다 깊은 제목(### 하위 절)은 절 안이다
    for ln in text.splitlines():
        d, h = DEPTH.match(ln), HEADING.match(ln)
        if d:
            if h and any(h.group(1).startswith(ko) or h.group(1).casefold().startswith(en) for ko, en in FOCUS_SECTIONS):
                out, depth = (out or []), len(d.group(1))
                continue
            if depth and len(d.group(1)) <= depth:
                depth = 0
        if depth:
            out.append(ln)
    return text if out is None else "\n".join(out)


# ── 저장 때 빠진 줄 검사(경고) ─────────────────────────────────────────
# 마지막 커밋판의 이어 가야 하는 절(실패한 접근법·승격 후보·기각됨) 목록 줄마다, 새 인계서(와 DECISIONS.md) 어느 줄에든 비슷한 줄이
# 있는지 본다. 빠진 줄은 모두 알리고, 결정·제약 표지(DECISION_MARK)가 있는 줄은 따로 더 세게 말한다.
# 다른 절로 옮긴 줄·결정 기록으로 올린 줄은 빠진 것이 아니다 — 그래서 같은 절이 아니라 전체에서 찾는다.
# 비슷함: 옛 줄의 낱말 열쇠(line_keys) 중 DROP_KEEP 이상이 한 줄에 있다.
# 확인된 사실·다음 행동 절은 보지 않는다(소유자 결정 11-26, 전에는 표지가 있는 줄만 봤다). 근거(11-26, 한 저장소의 HANDOFF.md 커밋
# 이력 20개에 검사기를 다시 돌림): 경고 128개(같은 파일을 가진 두 커밋 때문에 두 번 센 7개를 뺀 수). 두 사람이 따로 라벨을 붙여
# 둘 다 판정한 127개 중 121개가 같았고(코언 카파 0.90), 오탐은 전체의 61~63%였다(예전에 적은 "약 20%"는 20줄 표본에서 나온 값이고
# 틀렸다). 두 사람이 같게 본 것만 절별로: 사실 26개 중 오탐 20·진짜 1, 다음 행동 27개 중 오탐 23·진짜 3, 실패한 접근법 66개 중
# 오탐 27·진짜 38, 승격 후보 9개 중 오탐 6·진짜 3. 오탐은 대부분 일부러 지운 끝난 일, 합치거나 고쳐 쓴 줄, 다른 절·DECISIONS.md로
# 옮긴 줄이었다. 경고가 "되살린다"고 하니 오탐이면 에이전트가 끝난 일을 다시 넣는다. 바꾼 뒤: 경고 75개, 오탐 44~45%.
# 잃은 것: 두 사람이 같게 본 진짜 빠짐 4개(모두 끈 두 절). 라벨은 개인 인계서 내용이라 저장소에 두지 않는다(두 사람의 따로 라벨, 로컬 이력).
# 문턱(11-23, ~/baton 인계서 커밋판 12개): 0.5~0.6 사이 7줄은 모두 고쳐 쓴 줄이나 끝난 일(오탐), 0.4~0.5 사이에는 진짜 빠짐이
# 섞였다 — 그래서 0.5.
# ponytail: 한 사람·한 저장소 이력으로 맞춘 값이다. 다른 저장소의 오탐률은 모른다
DROP_SPECS = [s[:2] for s in (SECTIONS[4], SECTIONS[7])] + [(("기각",), ("rejected",))]
DROP_NAMES = [s[2:] for s in (SECTIONS[4], SECTIONS[7])] + [("기각됨", "Rejected")]
DROP_KEEP = 0.5
DROP_LIST = 8  # 경고에 내용을 적는 줄 수. 나머지는 개수만
DROP_SHOW = 100  # 한 줄을 이 글자에서 자른다
# 비용 상한(리뷰 11-23: 빠진 줄 200개 × DECISIONS.md 2만 줄이 11.6초 — 훅 시한 10초를 넘기면 훅이 죽어 비밀값 막기까지 사라졌다).
# 마지막 커밋판·DECISIONS.md는 앞 DROP_READ_MAX바이트만 읽는다(DECISIONS.md는 새 결정이 위에 오는 저장소 기준 — ponytail: 아래에
# 쌓는 저장소면 뒤쪽을 못 본다). 비교는 낱말 열쇠 색인으로 하고, DROP_BUDGET초 안에 못 끝내면 멈추고 못 끝냈다고 말한다
DROP_READ_MAX = 256 * 1024
DROP_BUDGET = 2.0
DECISION_MARK = re.compile(r"소유자|결정|금지|절대|확정|정본|(?i:\bowner\b|\bdecided\b|\bdecision\b|\bnever\b|\bmust not\b|\bdo not\b|\bdon't\b|\bforbidden\b)")
TOKEN = re.compile(r"[0-9a-z가-힣]+")


def line_keys(line):
    """줄의 낱말 열쇠 — 소문자, 두 글자 이상. 한글 낱말은 앞 두 글자(조사·어미가 붙어도 같은 열쇠), 영어는 끝 s를 뗀다.
    [V]·[?] 표시와 마크다운 기호는 무시한다."""
    out = set()
    for w in TOKEN.findall(unicodedata.normalize("NFC", MARK.sub(" ", line)).casefold()):
        if len(w) < 2:
            continue
        if len(w) > 2 and re.fullmatch(r"[가-힣]+", w):
            w = w[:2]
        elif len(w) > 3 and w.endswith("s") and w.isascii() and w.isalpha():
            w = w[:-1]
        out.add(w)
    return out


def dropped(old, new, decisions="", deadline=None):
    """old(마지막 커밋판)의 DROP_SPECS 절(실패한 접근법·승격 후보·기각됨) 항목 중 new·decisions(DECISIONS.md 본문)에 비슷한 줄이
    없는 것. 확인된 사실·다음 행동 절은 보지 않는다. 자리표시("- 없음")는 뺀다.
    돌려주는 값: ([(DROP_SPECS 번호, 항목 글)], 본 항목 수, 전체 항목 수). deadline(time.monotonic)이 지나면 거기서 멈춘다.
    비교: 낱말 열쇠 → 줄 번호 색인. 남는 줄이 되려면 옛 줄 열쇠 n개 중 need개가 한 줄에 있어야 하니, 그 줄은 가장 드문 열쇠
    n − need + 1개 중 하나를 꼭 가진다(비둘기집) — 그 열쇠들이 든 줄만 확인한다."""
    cands = [line_keys(ln) for ln in (new + "\n" + decisions).splitlines() if ln.strip()]
    index = {}
    for i, c in enumerate(cands):
        for k in c:
            index.setdefault(k, []).append(i)
    items, seen = [], set()
    for n, _, body in section_items(old, DROP_SPECS):
        keys = line_keys(body)
        if not keys or NOTHING.match(body) or body in seen:
            continue
        seen.add(body)
        items.append((n, body, keys))
    out = []
    for done, (n, body, keys) in enumerate(items):
        if deadline is not None and time.monotonic() > deadline:
            return out, done, len(items)
        need = math.ceil(DROP_KEEP * len(keys))
        rare = sorted(keys, key=lambda k: len(index.get(k, ())))[:len(keys) - need + 1]
        near = set()
        for k in rare:
            near.update(index.get(k, ()))
        if not any(len(keys & cands[i]) >= need for i in near):
            out.append((n, body))
    return out, len(items), len(items)


def drop_items(text):
    """빠진 줄 검사가 보는 절(DROP_SPECS)의 항목 [(본문, 낱말 열쇠)] — 자리표시와 겹친 본문은 뺀다(dropped와 같은 규칙).
    사람이 지운 줄 기억(lib/person.py)이 AI 판마다 이것의 해시만 남긴다."""
    out, seen = [], set()
    for _, _, body in section_items(text, DROP_SPECS):
        keys = line_keys(body)
        if keys and not NOTHING.match(body) and body not in seen:
            seen.add(body)
            out.append((body, keys))
    return out


def text_line_keys(text):
    """text의 줄마다 낱말 열쇠 — 사람 판에 비슷한 줄이 남았는지 볼 때(lib/person.note)."""
    return [line_keys(ln) for ln in text.splitlines() if ln.strip()]


class ReadFailed(Exception):
    """마지막 커밋판을 못 읽었다 — git이 시한 안에 답하지 않았거나, 못 띄웠거나, 알 수 없는 까닭으로 실패했다.
    미추적·이력 없음(그때는 committed가 None)과 다르다: 못 본 것을 "빠진 줄 없음"으로 말하지 않으려고 따로 알린다."""


# 비교할 이전 판이 원래 없는 경우의 git 메시지(LC_ALL=C로 띄워 영어로 고정). 이것들은 조용히 넘어간다(None).
# 실제 메시지(git 2.x, 11-24 확인): 저장소 아님 · 커밋 없음 · 미추적 · HEAD에 없는 경로
ABSENT = ("not a git repository", "invalid object name", "not a valid object name", "exists on disk, but not in",
          "does not exist in")


def committed(path, timeout=3.0):
    """git HEAD에 있는 같은 파일 내용(앞 DROP_READ_MAX + 1바이트까지 — 넘쳤는지는 부르는 쪽이 길이로 안다).
    미추적·이력 없음·저장소 아님이면 None(그때는 아무 말도 안 한다). 시한 초과·git을 못 띄움·그 밖의 실패면 ReadFailed.
    cat-file이라 textconv를 타지 않는다. 큰 blob을 통째로 메모리에 올리지 않으려고 필요한 만큼만 읽고 git을 끝낸다.
    시한은 timeout초를 넘기지 않는다: git을 새 프로세스 묶음으로 띄우고 select로 시한까지만 읽은 뒤 묶음째 죽인다.
    직계 자식만 죽이면 exec하지 않는 git 감싸개(#!/bin/sh … git "$@") 밑의 손자가 파이프를 잡고 있어 읽기가 시한을 넘겼다
    (리뷰 11-23 재현: 시한 3초에 30.2초 — 훅 시한 10초를 넘겨 비밀값 막기가 사라졌다). stderr는 임시 파일로 받는다(파이프처럼 막히지 않게)."""
    import select, signal, tempfile
    d = os.path.dirname(os.path.abspath(path))
    end = time.monotonic() + max(timeout, 0.0)
    err = tempfile.TemporaryFile()
    try:
        p = subprocess.Popen(["git", "--no-optional-locks", "-C", d, "cat-file", "blob", "HEAD:./" + os.path.basename(path)],
                             stdout=subprocess.PIPE, stderr=err, start_new_session=True,
                             env=dict(os.environ, LC_ALL="C", LANGUAGE=""))
    except Exception as e:
        err.close()
        raise ReadFailed(type(e).__name__) from None  # git이 없거나 못 띄운다
    chunks, size, eof = [], 0, False
    try:
        fd = p.stdout.fileno()
        while size <= DROP_READ_MAX:
            left = end - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                break  # 시한
            b = os.read(fd, 65536)
            if not b:
                eof = True
                break
            chunks.append(b)
            size += len(b)
        if eof:
            p.wait(timeout=max(0.01, end - time.monotonic()))
    except Exception:
        pass
    finally:
        killed = p.returncode is None  # 시한 초과·넉넉히 읽음·wait 시한 — 묶음째 끝낸다
        if killed:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
        p.stdout.close()
        try:
            p.wait(timeout=1)
        except Exception:
            pass
    data = b"".join(chunks)
    try:
        if size > DROP_READ_MAX:
            return data[:DROP_READ_MAX + 1].decode("utf-8", "replace")
        if killed or not eof:
            raise ReadFailed("timeout")
        if p.returncode == 0:
            return data.decode("utf-8", "replace")
        err.seek(0)
        msg = err.read(4096).decode("utf-8", "replace")
        if any(a in msg.lower() for a in ABSENT):
            return None
        raise ReadFailed(msg.strip()[:200] or f"exit {p.returncode}")
    finally:
        err.close()


def drop_warnings(path, text, lang=None, old=None, private_terms=None, strict=True, deadline=None, full=None):
    """마지막 커밋판보다 빠진 줄 경고(막지 않음). 보는 절은 dropped()와 같다(실패한 접근법·승격 후보·기각됨).
    결정·제약 표지가 있는 줄은 따로 더 세게 말한다. 내용은 DROP_LIST줄까지.
    strict=False(훅)면 baton 형식으로 보이는 인계서에만 한다(looks_ours).
    같은 폴더의 DECISIONS.md(지금 파일)에 옮긴 줄은 빠진 것이 아니다.
    줄이 유출 검사(비밀값·홈 경로·개인 자료 목록)에 걸리면 내용을 적지 않는다(맥락에 다시 옮기지 않으려고).
    deadline(time.monotonic)까지만 쓴다 — 없으면 지금부터 DROP_BUDGET초. 못 끝내거나 앞 DROP_READ_MAX바이트만 봤으면 그렇게 말한다.
    full(dict)을 주면 줄 목록이 든 경고마다 "경고 글 → 경고 글 + 빠진 줄 전체"를 담는다 — 저장 훅이 같은 경고인지 볼 때 쓴다(글에는 앞줄만 있다)."""
    if not strict and not looks_ours(text):
        return []
    deadline = time.monotonic() + DROP_BUDGET if deadline is None else deadline
    t = tr(lang)
    if old is None:
        try:
            old = committed(path, max(0.0, min(3.0, deadline - time.monotonic())))
        except ReadFailed:  # 못 읽은 것은 0개가 아니다 — 미추적·이력 없음과 달리 한 줄로 알린다
            return [t("빠진 줄은 확인하지 못했어요(이전 판을 읽지 못함).",
                      "Dropped lines weren't checked (couldn't read the previous version).")]
    if not old:
        return []
    by_person = person.removed(path, old)  # 1.0.4: 사람이 지운 항목(본문 해시) — 자르기 전의 커밋판으로 맞춘다(lib/person.py)
    cut_old = len(old.encode("utf-8", "replace")) > DROP_READ_MAX
    old = old.encode("utf-8", "replace")[:DROP_READ_MAX].decode("utf-8", "ignore")
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), "DECISIONS.md"), "rb") as f:
            raw = f.read(DROP_READ_MAX + 1)
    except OSError:
        raw = b""
    cut_dec = len(raw) > DROP_READ_MAX
    decisions = raw[:DROP_READ_MAX].decode("utf-8", "ignore")
    gone, done, total = dropped(old, text, decisions, deadline)
    if by_person:  # 사람이 지운 줄은 되살리라고 하지 않는다(조용히 뺀다) — 본문이 같거나 낱말이 비슷하면 같은 줄
        gone = [g for g in gone if not person.matches(line_keys(g[1]), g[1], by_person, DROP_KEEP)]
    partial = []
    if done < total or cut_old:
        partial.append(t(f"경고: 빠진 줄 검사를 다 못 했다(마지막 커밋판 항목 {total}개 중 {done}개만 봤다"
                         + (", 마지막 커밋판이 커서 앞 256KB만 읽었다" if cut_old else "") + ") — 아래 목록은 일부다. "
                         f"0개여도 '빠진 줄 없음'이 아니다",
                         f"warning: the dropped-lines check did not finish ({done} of {total} items from the last committed "
                         f"version checked" + ("; the last committed version is large, only its first 256 KB was read" if cut_old else "")
                         + ") — any list below is partial, and none listed does not mean nothing was dropped"))
    if not gone:
        return partial
    en = t(False, True)
    if private_terms is None:
        repo = repo_of(path)
        private_terms = config.terms("private_terms", repo) if repo else []
    dec_note = t(" (DECISIONS.md가 커서 앞 256KB만 비교했다)", " (DECISIONS.md is large; only its first 256 KB was compared)") if cut_dec else ""

    def show(group, room):
        lines = []
        for n, body in group[:room]:
            shown = (t("(내용 생략 — 유출 검사에 걸림)", "(content hidden — matched the leak check)")
                     if leaks(body, private_terms) else body if len(body) <= DROP_SHOW else body[:DROP_SHOW - 1] + "…")
            lines.append(f"\n    - [{DROP_NAMES[n][1 if en else 0]}] {shown}")
        if len(group) > room:
            lines.append(t(f"\n    - … 외 {len(group) - room}개", f"\n    - … and {len(group) - room} more"))
        return "".join(lines)

    marked = [g for g in gone if DECISION_MARK.search(g[1])]
    plain = [g for g in gone if not DECISION_MARK.search(g[1])]
    out, room = [], DROP_LIST
    if marked:
        out.append(t(f"경고: 결정·제약으로 보이는 줄 {len(marked)}개가 마지막 커밋판에서 빠졌다 — DECISIONS.md로 옮겼는지 "
                     f"확인하고, 아니면 되살린다:",
                     f"warning: {len(marked)} line(s) that look like a decision or constraint are gone since the last "
                     f"committed version — check that they moved to DECISIONS.md, otherwise restore them:")
                   + dec_note + show(marked, min(len(marked), room)))
        room -= min(len(marked), room)
        if full is not None:
            full[out[-1]] = "\n".join([out[-1]] + [body for _, body in marked])
    if plain:
        # 보는 절은 실패한 접근법·승격 후보·기각됨뿐이다 — "끝난 일은 '이미 한 변경'으로"는 그 절들에 맞지 않는다(리뷰 11-26)
        out.append(t(f"경고: 마지막 커밋판에 있던 줄 {len(plain)}개가 새 인계서에 없다 — 아직 해당하는 줄은 되살리고, "
                     f"DECISIONS.md로 옮겼거나 일부러 지운 줄은 빼 둔다:",
                     f"warning: {len(plain)} line(s) from the last committed version are not in the new handoff — keep each "
                     f"one that still applies; if it moved to DECISIONS.md or you removed it on purpose, leave it out:")
                   + dec_note + show(plain, room))
        if full is not None:
            full[out[-1]] = "\n".join([out[-1]] + [body for _, body in plain])
    return partial + out


# ── 쌓인 규칙 ─────────────────────────────────────────────────────────
# "실패한 접근법"·"승격 후보"는 판을 넘어 살아남게 돼 있어 늘기만 한다. 만든 사람의 인계서 61판(10-01~12-07)에서 실패 항목은 중앙값 16개·
# 최대 23개, 글자로는 인계서의 20%(중앙값)였고 대부분은 이번 일이 아니라 늘 지킬 규칙이었다. 문턱을 넘으면 한 줄로 알린다(막지 않는다).
# 명령줄 검사(스킬이 인계서를 쓰고 커밋 직전에 돌리는 검사)에서만 부른다 — 저장 훅은 편집마다 돌아 같은 경고를 되풀이하므로 넣지 않는다.
# 문장은 지시가 아니라 보고거리로 쓴다: 읽는 쪽(AI)이 줄을 지우면 빠진 줄 경고가 되살리라고 하고, 검사·DECISIONS.md는 소유자가 정할 일이다.
# 항목은 들여쓰지 않은 줄만 센다 — 한 실패 아래에 "왜/대신"을 자식 줄로 적는 형식에서 한 건이 여러 건으로 세지지 않게.
# ponytail: 문턱은 한 사람 이력으로 정한 기본값이다. 다른 저장소에서 너무 자주 뜨면 올리거나 저장소별 설정으로 뺀다
FAIL_MAX = 10
CANDIDATE_MAX = 5


def backlog(text, lang=None):
    """쌓인 규칙 경고 — 실패한 접근법이 FAIL_MAX개, 승격 후보(기각됨 제외)가 CANDIDATE_MAX개를 넘으면 한 줄씩. baton 형식이 아니면 빈 목록."""
    if not looks_ours(text):
        return []
    t = tr(lang)
    lines = text.splitlines()
    items = [n for n, i, body in section_items(text, DROP_SPECS) if not NOTHING.match(body) and not lines[i - 1][:1].isspace()]
    fails, cands, out = items.count(0), items.count(1), []
    if fails > FAIL_MAX:
        out.append(t(f"경고: 실패한 접근법이 {fails}개다(권장 {FAIL_MAX}개까지) — 인계서는 그대로 두고, 사흘 이상 남은 줄을 검사(테스트·린트·훅)·"
                     "DECISIONS.md·삭제 중 어디로 보낼지 보고에 적어 소유자에게 제안한다",
                     f"warning: {fails} failed approaches (suggested: up to {FAIL_MAX}) — leave the file as it is, and in your report "
                     "propose to the owner where the ones that have stayed 3 days or more should go: a check (a test, a lint rule, "
                     "a hook), DECISIONS.md, or deletion"))
    if cands > CANDIDATE_MAX:
        out.append(t(f"경고: 승격 후보가 {cands}개 쌓여 있다(권장 {CANDIDATE_MAX}개까지) — 인계서는 그대로 두고, 보고에서 소유자에게 올릴지 "
                     "기각할지를 묻는다",
                     f"warning: {cands} promotion candidates are waiting (suggested: up to {CANDIDATE_MAX}) — leave the file as it is, "
                     "and in your report ask the owner to accept or reject each"))
    return out


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def repo_of(path):
    """설정의 저장소 절을 고를 루트. 설정이 없으면 None — 저장소 루트를 찾으러 git을 부르지 않는다."""
    return rules.repo_root(os.path.dirname(os.path.abspath(path))) if config.load() is not None else None


def check_file(path, strict=True, text=None, lang=None, terms=None):
    """파일 검사. 개인 자료 목록은 그 파일이 든 저장소의 설정(전역 + 저장소 절)에서 읽는다.
    text를 주면 파일을 다시 읽지 않는다(경고 검사와 같은 내용을 보려고). lang이 없으면 그 저장소의 언어.
    terms(개인 자료 목록)와 lang을 다 주면 저장소 루트를 찾지 않는다 — 훅이 한 번 찾은 값을 넘긴다(git 호출을 줄이려고)."""
    if text is None:
        text = read(path)
    if terms is None or lang is None:
        repo = repo_of(path)
        terms = (config.terms("private_terms", repo) if repo else []) if terms is None else terms
        lang = lang or i18n.lang(repo)
    return check(text, strict, terms, lang)


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "HANDOFF.md"
    if not os.path.isfile(p):
        alt = os.path.join(rules.repo_root(), "HANDOFF.md")  # 저장소 하위 폴더에서 돌렸다 — 있는 자리를 알려 준다
        hint = os.path.relpath(os.path.realpath(alt)) if p == "HANDOFF.md" and os.path.isfile(alt) else ""
        print(tr(None)(f"{p}: 파일 없음" + (f" — 이 저장소의 인계서는 {hint}이다. 그 경로로 다시 돌린다" if hint else ""),
                       f"{p}: no such file" + (f" — this repo's handoff is {hint}: run it again with that path" if hint else "")))
        sys.exit(2)
    repo = repo_of(p)
    lang = i18n.lang(repo)
    terms = config.terms("private_terms", repo) if repo else []
    t = tr(lang)
    text = read(p)
    problems = check_file(p, text=text, lang=lang, terms=terms)
    warned = warnings(text, lang=lang) + backlog(text, lang)
    try:
        warned += drop_warnings(p, text, lang, private_terms=terms)
    except Exception:
        pass  # 빠진 줄 검사가 깨져도 나머지 검사는 그대로
    for x in problems + warned:
        print(x)
    if not problems:
        print(t(f"{p}: 문제 없음", f"{p}: no problems") + (t(" (경고만 있음 — 막지 않는다)", " (warnings only — not blocking)") if warned else ""))
    sys.exit(1 if problems else 0)
