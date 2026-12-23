#!/usr/bin/env python3
"""CONCEPTS.md 파서. 스크립트들이 공유한다.

이 파일 하나만 형식을 안다. bash 쪽은 탭으로 구분된 줄만 읽는다.
형식이 바뀌면 여기만 고친다.

  concepts.py <파일> sections   →  번호 \t 이름
  concepts.py <파일> table      →  번호 \t 상태        (번호 열 없는 표면 빈 출력)
  concepts.py <파일> rows       →  요약표 데이터 행 수
  concepts.py <파일> meta       →  번호 \t 이름 \t 상태 \t 날짜 \t 해시 \t 파일들 \t 이웃 \t 문서들
  concepts.py <파일> refs       →  가리키는쪽 \t 가리켜지는쪽
  concepts.py <파일> evidence   →  근거로 쓰인 경로 (중복 제거)
  concepts.py <파일> states     →  쓰인 상태 어휘 (중복 제거)
  concepts.py <파일> related    →  stdin의 DECISIONS.md diff에서 새로 들어온 '관련' 줄이 가리킨 개념 번호 (중복 제거)
                                   번호 없이 이름으로 가리켰는데 절 이름과 안 맞으면  ? \t 이름
  concepts.py <파일> warnings   →  파서가 못 읽은 부분 경고 한 줄씩(열린 채 끝난 코드 펜스)
  concepts.py <파일> index      →  개념 색인(index) — 개념마다 이름·제목의 '—' 뒤 한 줄·주요 파일 한 줄. 훅이 세션 첫 프롬프트에 넣는 것과 같다(인계서를 보지 않아 늘 지도 순서)
"""
import io
import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 개념 번호: 1~999 — 바로 뒤에 숫자가 없어야 한다. 연도·날짜(2026, 2026.12.04)·판 번호는 번호가 아니고, 범위(개념 1~N)도 999를 못 넘는다.
# 색인은 개념 200개까지라(INDEX_MAX_CONCEPTS) 자리를 더 늘려도 얻는 것이 없다. 번호를 읽는 곳(아래·compiler·notes)은 모두 이것을 쓴다
NUM = r"\d{1,3}(?!\d)"
SECTION = re.compile(r"^##\s*(" + NUM + r")\.(?!\d)\s*(.*)$")  # '## 1.2.0 릴리스'는 개념 1이 아니다
# 숫자 없는 #·## 제목(일치 확인된 것·유지 규칙 등)은 개념 절을 닫는다. 안 닫으면 마지막 개념 본문에 붙는다(2026-11-21 baton CONCEPTS.md)
OTHER_HEADING = re.compile(r"^#{1,2}\s")
# 코드 펜스(``` · ~~~). 펜스 안의 '# 주석'·'## 1.'은 제목이 아니다(PR #11 리뷰가 잡은 회귀)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
META = re.compile(r"^- \*\*(?:메타|Meta)\*\*:")
# 메타 줄 키. 한국어가 코드 안의 정본 이름이고 영어 지도는 오른쪽 이름을 쓴다. 어느 언어 설정이든 둘 다 읽는다
KEY_EN = {"상태": "status", "확인": "checked", "파일": "files", "이웃": "neighbors", "문서": "docs", "별칭": "aliases"}
KEY_KO = {v: k for k, v in KEY_EN.items()}
# 개념을 부르는 말: "개념 12" · "Concept 12"(영어 지도). 영어는 낱말 경계에서만 — 'subconcept 2'는 아니다
CONCEPT_WORD = r"(?:개념|\b[Cc]oncepts?)"
# "개념 12", "개념 1·3" 만 잡는다. 문장 안의 일반 · 구분자는 먹지 않는다.
REF = re.compile(CONCEPT_WORD + r"\s*(" + NUM + r"(?:\s*[·,]\s*" + NUM + r")*)")
# `경로.확장자:줄번호` 형태의 근거. 빈칸이 든 것(`python3 a.py:3`)과 `<경로>.py:3`·`$X/a.py:3` 같은 틀은 뺀다
EVIDENCE = re.compile(r"`([^`:\s<>$*{}]+\.[a-z][a-z0-9]*):[0-9][0-9,~-]*`")
# related 전용: '관련' 뒤의 개념 가리킴. 개수("개념 35개")·부정("개념 1은 변경 없음")은 가리킴이 아니다
REL_NUM = re.compile(CONCEPT_WORD + r"\s*(" + NUM + r"(?:\s*[·,~]\s*" + NUM + r")*)(?!\d|\s*(?:개|종|가지))")
REL_NEG = re.compile(r"^\S{0,3}\s*(?:은|는)?\s*(?:변경\s*없|그대로|무관)"
                     r"|^\s*(?:is\s+|was\s+)?(?:unchanged|not\s+changed|no\s+change|unaffected|not\s+affected|unrelated)", re.I)
# 개념 "A"·"B" 처럼 이름으로 가리킨 것. 개념 뒤 따옴표 묶음을 다음 '개념' 전까지 전부 잡는다
REL_NAME_RUN = re.compile(CONCEPT_WORD + r"\s*([\"“'‘].*?)(?=" + CONCEPT_WORD + r"|$)")
# 영어 결정 기록의 'Related:' 줄. 영어 'related'는 흔한 낱말이라 콜론까지 붙은 것만 본다(한국어 '관련'은 지금처럼 어디서든)
REL_EN = re.compile(r"\b[Rr]elated\s*:")
QUOTED = re.compile(r"[\"“'‘]([^\"”'’]{2,40})[\"”'’]")
TABLE_ROW = re.compile(r"^\|\s*\*{0,2}(" + NUM + r")\*{0,2}\s*\|")
TABLE_SEP = re.compile(r"^\|[\s:-]+\|")
META_KEY = re.compile(r"^[가-힣A-Za-z_]+$")


def field(line, key):
    """메타 줄에서 한 항목을 꺼낸다. 항목 구분자는 ' · '. key는 한국어 이름 — 영어 이름(KEY_EN, 대소문자 무시)도 같이 찾는다."""
    # 키 바로 앞은 줄 시작·':'·'·'(사이 공백은 몇 개든) — '파일='이 '근거파일=' 같은 다른 키 안에서 걸리지 않게.
    # '**메타**:상태=…'처럼 공백이 없거나 두 칸인 손글씨 줄도 main 이전처럼 읽는다
    names = re.escape(key) + ("|" + re.escape(KEY_EN[key]) if key in KEY_EN else "")
    m = re.search(r"(?:^|[:·])\s*(?:" + names + r")=(.*?)(?: · |$)", line, re.I)
    return m.group(1).strip() if m else ""


def no_files(value):
    """목록 값이 '없음'인가: '없음…' 또는 영어 'none'·'none(rule concept)'. 파일=(규칙 개념)과 문서=에 쓴다."""
    v = value.strip()
    return v.startswith("없음") or re.match(r"(?i)none(?:$|[\s(])", v) is not None


CLI_REPO = None  # 명령줄로 돌 때 지도가 든 폴더 — 저장소 절의 BATON_LANG도 보게


def lang_of(lang=None):
    """메시지 언어. 부르는 쪽이 정했으면 그것, 아니면 lib/i18n.py 순서(환경변수 > 저장소·전역 설정 > 로캘).
    i18n(설정 읽기)은 여기서만 불러온다 — 언어가 필요 없는 명령(sections·meta 등)은 시작이 느려지지 않게."""
    if lang in ("ko", "en"):
        return lang
    import i18n
    return i18n.lang(CLI_REPO)


def read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def read_text(path):
    with io.open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def fences(lines):
    """줄마다 (그 줄이 펜스 안·펜스 경계인가, 그 줄에서 열린 펜스의 시작 줄 번호 또는 None)."""
    fence = None  # 열린 펜스의 (표지 문자, 길이, 시작 줄 번호)
    for i, line in enumerate(lines, 1):
        f = FENCE.match(line)
        if fence is not None:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= fence[1] and not f.group(2).strip():
                fence = None
            yield True, None
        elif f:
            fence = (f.group(1)[0], len(f.group(1)), i)
            yield True, i
        else:
            yield False, None
    yield None, fence[2] if fence else None  # 마지막: 파일 끝에서 열려 있는 펜스의 시작 줄


def walk(lines):
    """(개념번호, 이름, 그 절의 줄들)을 차례로 내놓는다. 개념 절은 다음 개념 절이나 숫자 없는 #·## 제목에서 끝난다.
    코드 펜스 안의 줄은 제목으로 보지 않는다."""
    num = name = None
    body = []
    for line, (fenced, _) in zip(lines, fences(lines)):
        if fenced:
            if num:
                body.append(line)
            continue
        m = SECTION.match(line)
        if m or OTHER_HEADING.match(line):
            if num:
                yield num, name, body
            num, name, body = (m.group(1), m.group(2).strip(), []) if m else (None, None, [])
        elif num:
            body.append(line)
    if num:
        yield num, name, body


def cmd_sections(lines):
    for num, name, _ in walk(lines):
        print("%s\t%s" % (num, name))


def cmd_table(lines):
    for num, row in table_cells(lines).items():   # 요약표만 — 본문의 다른 표 행('| 150 | 4 |')은 개념이 아니다
        print("%s\t%s" % (num, row.get("상태", row.get("status", ""))))


def cmd_rows(lines):
    n = sum(1 for l in lines if l.startswith("| ") and not TABLE_SEP.match(l))
    print(max(n - 1, 0))          # 헤더 한 줄을 뺀다


def cmd_meta(lines):
    for num, name, body in walk(lines):
        for line in body:
            if META.match(line):
                # 파일·문서 목록은 색인과 같은 규칙(meta_fields·meta_files)으로 풀어 쉼표로 잇는다 — fresh.sh paths_of는 쉼표로만
                # 나눈다. 전에는 날 값을 넘겨 줄 번호(`a.py:12,30`)·설명 괄호·' · ' 뒤 경로를 색인과 다르게 읽었다.
                # 규칙 개념의 '없음…'은 그대로 낸다(fresh.sh가 그 낱말로 가른다). ponytail: 쉼표가 든 경로는 둘로 쪼개진다
                m = meta_fields(line)
                files, date_hash = m.get("파일", ""), m.get("확인", "")
                d = re.search(r"(\d{4}-\d{2}-\d{2})", date_hash)
                h = re.search(r"`([0-9a-f]{7,40})`", date_hash)
                # 빈 칸은 "-" 로 채운다. 탭은 IFS 공백이라 연속되면 bash가 합쳐 버린다.
                cells = [
                    num,
                    name.split("—")[0].strip()[:20],
                    m.get("상태", "").split(" · ")[0] or "?",   # 상태 뒤 ' · ' 설명은 상태가 아니다(field()처럼 첫 조각)
                    d.group(1) if d else "",
                    h.group(1) if h else "",
                    files if no_files(files) else ",".join(meta_files(files)),
                    m.get("이웃", ""),
                    # 문서=없음 · docs=none은 '설명된 문서가 없다'이지 경로가 아니다 — 경로로 넘기면 fresh.sh가 '문서 경로 소실'을
                    # 영영 낸다(그 개념이 재확인에 묶인다). meta_files가 빈 목록으로 낸다
                    ",".join(meta_files(m.get("문서", ""))),
                ]
                print("\t".join(c if c else "-" for c in cells))
                break


def cmd_refs(lines):
    out = set()
    for num, _, body in walk(lines):
        for line in body:
            for group in REF.findall(line):
                for target in re.split(r"[·,]", group):
                    target = target.strip()
                    if target and target != num:
                        out.add((num, target))
    for a, b in sorted(out, key=lambda x: (int(x[0]), int(x[1]))):
        print("%s\t%s" % (a, b))


def cmd_evidence(lines):
    seen = sorted({m for line in lines for m in EVIDENCE.findall(line) if not m.startswith("~")})  # ~/…은 저장소 밖이다
    print("\n".join(seen))


def cmd_states(lines):
    out = {meta_fields(l).get("상태", "").split(" · ")[0] for l in lines if META.match(l)} | set(table_states(lines).values())
    for s in sorted(x for x in out if x):
        print(s)


def cmd_related(lines):
    """새 결정의 '관련' 줄이 가리킨 개념. 줄 앞 '관련'만이 아니라 표 칸 안의 '- 관련:'도 잡는다.
    절에 없는 번호·못 이은 이름은 '?' 줄로 낸다 — 못 센 것을 0으로 두지 않는다."""
    sections = [(num, name.split("—")[0].strip()) for num, name, _ in walk(lines)]
    nums = {n for n, _ in sections}
    no_section = "개념 %d(절 없음)" if lang_of() == "ko" else "Concept %d (no section)"
    hit, unknown = set(), set()
    for line in sys.stdin.read().splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        tail = line.split("관련", 1)
        if len(tail) < 2:
            m = REL_EN.search(line)
            if not m:
                continue
            tail = ["", line[m.end():]]
        tail = tail[1]
        for m in REL_NUM.finditer(tail):
            if REL_NEG.match(tail[m.end():]):
                continue
            for part in re.split(r"[·,]", m.group(1)):
                ends = [int(x) for x in re.split(r"~", part) if x.strip()]
                for n in (range(ends[0], ends[-1] + 1) if len(ends) == 2 else ends):
                    (hit if str(n) in nums else unknown).add(str(n) if str(n) in nums else no_section % n)
        for run in REL_NAME_RUN.findall(tail):
            for ref in QUOTED.findall(run):
                ref = ref.strip().rstrip("…").strip()
                found = [n for n, head in sections if ref == head or head in ref or (len(ref) >= 4 and head.startswith(ref))]
                if found:
                    hit.update(found)
                else:
                    unknown.add(ref)
    for n in sorted(hit, key=int):
        print(n)
    for ref in sorted(unknown):
        print("?\t%s" % ref)


def warnings(lines, lang=None):
    """파서가 조용히 못 읽은 부분(한 줄씩). 못 센 것을 0으로 두지 않으려고 따로 낸다(2026-11-21 재검증: 열린 채 끝난 펜스 뒤 개념이 사라졌다).
    정상으로 닫힌 펜스 안의 '## N.'은 예시라서 경고하지 않는다(재현 저장소 t6: 세션마다 거짓 알림이 났다)."""
    *_, (_, open_at) = fences(lines)
    if not open_at:
        return []
    lost = sum(1 for l in lines[open_at:] if SECTION.match(l))
    if lang_of(lang) == "ko":
        return ["코드 펜스가 %d줄에서 열린 채 파일이 끝난다 — 그 뒤 개념 %d개를 못 읽었다" % (open_at, lost)]
    return ["a code fence opened at line %d is never closed — %d concept%s after it could not be read"
            % (open_at, lost, "" if lost == 1 else "s")]


def cmd_warnings(lines):
    for w in warnings(lines):
        print(w)


# 개념 색인 — 북극성 3절의 기준선 ②: 메인 모델이 색인만 보고 스스로 고른다(추가 호출 0). 규칙으로 프롬프트와 개념 제목을
# 맞추는 방식은 오프라인 평가에서 정밀도 0~1%였다 — 사람의 말과 개념 이름이 달라서다. 그래서 맞추지 않고 목록을 건넨다.
INDEX_LIMIT_CHARS = 1500
INDEX_FILES = 3      # 개념마다 보이는 파일 수(나머지는 "(+N)")
INDEX_SUMMARY = 60   # 한 줄 요약의 최대 글자(넘으면 "…")
INDEX_MAX_CONCEPTS = 200  # 이보다 많은 개념은 '… N개 더'로만 센다 — 아주 큰 지도로 훅 시한을 넘겨 인계서까지 잃지 않게
# 인계서·개념 절 머리말과 같은 입장: 지도는 가설이다. "그 파일만"이라고 하면 탐색을 너무 일찍 멈춘다(리뷰 MEDIUM-5)
INDEX_HEAD = ("[baton] 이 저장소 개념 지도({path}) 색인이다. 작업에 맞는 개념의 파일부터 연다. "
              "개념은 탐색 앵커다 — 실제 동작은 코드로 확인한다. 근거는 지도 전체가 아니라 그 개념의 `## N.` 절만 읽는다.")
INDEX_HEAD_EN = ("[baton] Index of this repo's concept map ({path}). Open the files of the concept that fits the task first. "
                 "A concept is a navigation anchor — check actual behavior in the code. For evidence read only its `## N.` section.")
RETIRED = ("폐기", "폐기됨", "retired")  # 상태의 첫 낱말이 정확히 이것일 때만(스킬 어휘는 '폐기됨(날짜)')
# 쓰는 순간 착각을 막는 상태(색인 줄에 붙이고, 줄일 때도 떼지 않는다). 영어 지도 어휘(skills/driftmap 대응표)도 읽는다
CAUTION = {"낡은 문서": "낡은 문서", "stale doc": "낡은 문서", "중복 정본": "중복 정본", "two sources of truth": "중복 정본",
           "미구현": "미구현", "not built yet": "미구현", "미결": "미결", "undecided": "미결"}
CANON = re.compile(REF.pattern + r"\s*\(\s*(?:정본|source of truth)\s*\)", re.I)


def caution_key(state):
    s = state.strip().lower()
    return next((v for k, v in CAUTION.items() if s.startswith(k)), None)


def caution(state, neighbors, ko=True):
    """상태가 착각을 부를 때만 ' (…)' 한 토막. 겹치는 사실의 기준은 메타 줄의 정본 이웃(skills/driftmap Edges 절)."""
    key = caution_key(state)
    if not key:
        return ""
    canon = "·".join(n for m in CANON.finditer(neighbors or "") for n in re.split(r"\s*[·,]\s*", m.group(1)))
    if ko:
        josa = "가" if canon and canon[-1] in "2459" else "이"  # 둘·넷·다섯·아홉 → 가, 나머지 숫자 → 이
        text = {"낡은 문서": "코드와 개념 %s%s 기준" % (canon, josa) if canon else "코드가 기준",
                "중복 정본": "개념 %s%s 기준" % (canon, josa) if canon else "어느 쪽이 기준인지 확인",
                "미구현": "문서가 코드보다 앞섬", "미결": "정해지지 않음"}[key]
        return " (%s: %s)" % (key, text)
    word = {"낡은 문서": "stale doc", "중복 정본": "two sources of truth", "미구현": "not built yet", "미결": "undecided"}[key]
    text = {"낡은 문서": "the code and concept %s decide" % canon if canon else "the code decides",
            "중복 정본": "concept %s decides" % canon if canon else "check which one decides",
            "미구현": "docs ahead of code", "미결": "nothing decided yet"}[key]
    return " (%s: %s)" % (word, text)
# 색인에 내지 않는 경로: 홈 절대경로(lib/handoff_check.py SECRETS의 '홈 절대경로'와 같은 범위)와 '~/'. 공개 저장소의 지도에
# 남아 있어도 다른 사람 컴퓨터에서는 열리지 않고 사용자 이름을 드러낸다. 같은 범위인지는 lib/test_concepts_index.py가 묶는다
HOME_PATH = re.compile(r"^(?:~/|(?:/Users/|/home/)(?!Shared(?:/|$))[^/\s]+|/root/|[A-Za-z]:\\[Uu]sers\\"
                       r"|/mnt/[A-Za-z]/[Uu]sers/(?!Public(?:/|$))[^/\s]+)")


def meta_fields(line):
    """메타 줄 → {키: 값}. 값 안의 ' · '도 받는다 — '키='로 시작하지 않는 조각은 앞 키 값의 이어짐이다
    (lib/notes.py parse_meta의 이음 규칙, concept-notes 브랜치). field()는 ' · '에서 값을 끊는다.
    구분자는 dot_split — '상태=구현 ·파일=…' 같은 손글씨 줄도 읽고, '개념 1·3'·백틱 안의 '·'·'낡은 문서 ·README=…'는 나누지 않는다.
    메타 줄의 키를 읽는 곳(cmd_meta·cmd_states·색인·주의 훅·조립기·별칭)은 모두 이것을 쓴다."""
    out, cur = {}, None
    for item in dot_split(META.sub("", line, 1).strip()):
        key, eq, val = item.partition("=")
        key = KEY_KO.get(key.strip().lower(), key.strip())  # 영어 키는 한국어 이름으로 맞춘다 — 읽는 쪽은 한 이름만 본다
        if eq and META_KEY.match(key) and key not in out:
            cur = key
            out[cur] = val.strip()
        elif cur is not None:
            out[cur] += " · " + item.strip()
    return out


# 메타 항목 구분자: 양쪽에 공백이 있는 '·', 또는 한쪽에만 공백이 있어도 바로 뒤가 아는 키('파일='·'files=' 등)일 때.
# 모르는 낱말 앞의 한쪽 공백 '·'('낡은 문서 ·README=옛 설명')는 값 안의 글자다 — 가짜 키를 만들지 않는다
DOT = re.compile(r"\s+·\s+|(?:\s+·\s*|\s*·\s+)(?=(?i:%s)=)" % "|".join(map(re.escape, list(KEY_EN) + list(KEY_EN.values()))))


def dot_split(text):
    """text를 DOT으로 나눈다. 백틱 안('`docs/a · b.md`')은 나누지 않는다."""
    spans = []
    hidden = re.sub(r"`[^`]*`", lambda m: spans.append(m.group(0)) or "\x00%d\x00" % (len(spans) - 1), text)
    return [re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], p) for p in DOT.split(hidden)]


PATHLIKE = re.compile(r"^(?:\S*[./]\S*|[A-Za-z0-9_.\-/]+)$")   # '/'·'.'이 든 토막, 또는 공백 없는 영문 이름(Makefile·LICENSE)


def meta_files(value):
    """'파일=' 값 → 경로 목록. 백틱 안은 통째로 경로 하나다 — 먼저 꺼낸다(`a.py:12,30`의 쉼표에서 끊지 않게). 백틱 밖에 남은 것만
    쉼표(전각 '，' 포함)·' · '로 나눈다(뒤에 붙은 '(코드)' 같은 설명은 뗀다). 줄 번호(':12')는 뗀다. '없음(규칙 개념)'·'-'는 파일이
    없다는 뜻이다. ' · ' 뒤에 백틱 없이 적은 조각은 경로처럼 보일 때만(PATHLIKE) 받는다. 홈 절대경로·'~/'는 뺀다(HOME_PATH). 파일·문서 목록을 읽는 곳(색인·주의 훅·fresh.sh·check.sh·조립기)은 모두 이것을 쓴다."""
    out, cands = [], []
    for i, piece in enumerate(dot_split(value)):   # meta_fields와 같은 ' · '
        for m in re.finditer(r"`([^`]+)`|([^`]+)", piece):  # 적힌 순서를 지킨다 — 첫 파일이 그 개념의 입구다
            if m.group(1):
                cands.append(m.group(1))
                continue
            # 쉼표와 공백 붙은 '·'에서만 나눈다 — 'docs/결정·기록.md'처럼 경로 안에 붙여 쓴 '·'는 경로의 글자다
            for x in re.split(r"\s*[,，]\s*|\s+·\s*|\s*·\s+", m.group(2)):
                x = re.sub(r"\s*\(.*\)$", "", x).strip()
                # ' · ' 뒤 백틱 없는 조각은 경로처럼 보일 때만(공백 없이 '/'나 '.'이 있음) — '`a.py` · 코드 참고'의 설명을 경로로 읽지 않게
                if i == 0 or PATHLIKE.match(x):
                    cands.append(x)
    for x in cands:
        x = re.sub(r":[0-9][0-9,~-]*$", "", x.strip())
        if x and x != "-" and not no_files(x) and not x.startswith("(") and not HOME_PATH.match(x) and x not in out:
            out.append(x)
    return out


def split_list(v):
    """메타 값 '`a`,`b`' 또는 'a, b' → [a, b]. '없음'·괄호 설명은 버린다. 별칭 목록용(경로는 meta_files)."""
    v = re.sub(r"\(.*?\)", "", v or "")
    out = []
    for x in re.split(r"[,，]", v):
        x = x.strip().strip("`").strip()
        if x and x != "없음" and x.lower() != "none" and x != "-":
            out.append(x)
    return out


def meta_aliases(line):
    """메타 줄의 별칭(두 글자 이상). 조립기 그래프·개념 후보·규칙 판단(rules.concept_hits)이 같은 목록을 본다."""
    return [a for a in split_list(meta_fields(line).get("별칭", "")) if len(a) >= 2]


def alias_in(alias, text):
    """별칭이 글에 있는가(대소문자 무시). 영숫자로 시작·끝나는 쪽은 낱말 경계에서만 — 'ui'가 'build'·'quit'에, 'api'가 'rapid'에
    걸리지 않게. 한글 쪽은 조사가 붙으므로('저장 슬롯이') 부분 문자열 그대로다. 규칙 판단·개념 후보·조립기가 같이 쓴다."""
    a = alias.lower()
    edge = lambda c: c.isascii() and (c.isalnum() or c == "_")
    pat = ("(?<![0-9a-z_])" if edge(a[:1]) else "") + re.escape(a) + ("(?![0-9a-z_])" if edge(a[-1:]) else "")
    return re.search(pat, text.lower()) is not None


def table_states(lines):
    return {n: c.get("상태", c.get("status", "")) for n, c in table_cells(lines).items()}


def table_cells(lines):
    """요약표 → {번호: {칸 이름: 값}}. 칸 이름은 머리 줄 그대로(소문자, ** 뗌) — 표마다 칸 순서가 달라 이름으로 찾는다.
    요약표는 번호 행이 든 표 하나다: 개념 절 밖의 첫 표(lib/notes.py가 요약표 자리를 고르는 규칙과 같다), 그런 표가 없으면 맨 앞의
    번호 표(지도 끝에 붙인 요약표). 다른 표의 숫자 행('| 150 | 4 |')은 개념으로 세지 않는다. 코드 펜스 안의 표와 머리 줄을 못 찾은 표는
    읽지 않는다. 색인(index)은 '상태'만 쓴다(폐기된 개념 빼기). '한 줄' 칸은 어긋남의 경과를 적어
    파일 찾기에는 쓸모가 없었고(2026-11-22 실측), 주의 한 줄(cautions)에서 무엇이 어긋났는지로만 쓴다."""
    cols, inside, blocks = None, False, []   # blocks: [(개념 절 안인가, {번호: 행})]
    for line, (fenced, _) in zip(lines, fences(lines)):
        if not fenced and (SECTION.match(line) or OTHER_HEADING.match(line)):
            inside = bool(SECTION.match(line))
        if fenced or not line.startswith("|"):
            cols = None
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        m = TABLE_ROW.match(line)
        if m and cols:
            if not blocks or blocks[-1][2] is not cols:
                blocks.append((inside, {}, cols))
            row = {}
            for i, c in enumerate(cols[:len(cells)]):
                row.setdefault(c, cells[i])   # 이름이 겹치는 칸은 앞 칸(전과 같다)
            blocks[-1][1].setdefault(m.group(1), row)
        elif not m and not TABLE_SEP.match(line):
            cols = [c.strip("* ").lower() for c in cells]
    pick = next((b for b in blocks if not b[0]), blocks[0] if blocks else None)
    return pick[1] if pick else {}


MISMATCH = re.compile(r"^- \*\*(?:어긋남|Mismatch)\**:?\**", re.I)
SETTLED = re.compile(r"해소됨|resolved", re.I)
CITED = re.compile(r"`([^`\s]+?):\d[\d,·~–-]*`")   # 줄 번호를 붙여 인용한 경로 — 그 줄이 무엇을 말하는지 적은 자리다
WHY_COLS = ("한 줄", "one line", "one-line", "summary")
CAUTION_WHY = 100


def stale_docs(body):
    """낡은 문서 개념의 '어긋남' 항목에서, 해소되지 않은 항목이 줄 번호로 인용한 경로들(적힌 순서, 겹침 없음).
    해소됨은 항목 첫 줄 어디에 적혀도 그 항목(과 더 깊이 들여 쓴 하위 줄)을 빼고, 머리에 적히면 블록 전체를 뺀다.
    ponytail: 어떤 문서가 낡았는지는 메타 줄에 따로 없어서 본문 인용에서 읽는다 — 줄 번호 없이 이름만 적은 파일은 못 잡고,
    살아 있는 항목이 '해소됨'이라는 낱말을 그냥 언급해도 빠진다. 낡은 문서를 메타 항목으로 따로 두면 이 추정을 지운다."""
    out, on, skip = [], False, None   # skip: 해소된 항목의 들여쓰기 — 그보다 깊은 줄은 같은 항목이다
    for line in body:
        line = line.replace("\t", "    ")
        if MISMATCH.match(line):
            head = MISMATCH.sub("", line).strip()
            label = head.split(":", 1)[0] if head.startswith("(") else ""   # '- **어긋남** (모두 해소됨):' 꼴의 머리표
            on, skip = not SETTLED.search(label), None
            parts = [head] if on and not SETTLED.search(head) else []
        elif on and line.startswith(" ") and line.strip():
            depth = len(line) - len(line.lstrip())
            if skip is not None and depth > skip:
                continue
            skip = None
            item = line.strip()
            if item.startswith(("- ", "* ")) and SETTLED.search(item):
                skip = depth
                continue
            parts = [item]
        elif on and line.strip():
            on = False   # 다음 최상위 항목 — 같은 절에 '어긋남'이 또 나오면 다시 켠다
            continue
        else:
            continue
        for part in parts:
            for p in CITED.findall(part):
                if p not in out:
                    out.append(p)
    return out


def cautions(text, ko=True):
    """착각을 부르는 상태(CAUTION)의 개념만 [dict(num, title, mark, files, why, line, checked)]. 파일을 열 때 한 줄 알리는 훅이 쓴다.
    files: 그 개념을 알릴 파일. 낡은 문서는 코드가 맞으니 코드가 아니라 '어긋남'이 인용한 낡은 문서를 연 순간 알린다
    (인용을 못 찾으면 예전처럼 '파일'). why: 요약표 '한 줄' 칸(무엇이 어긋났는지, 잘라서). line: 지도에서 그 절 제목의 줄 번호.
    checked: 메타 줄의 확인 날짜(없으면 "") — 판정은 그날 것이라, 파일이 그 뒤 바뀌었으면 틀릴 수 있다."""
    lines = unicodedata.normalize("NFC", text).splitlines()
    table = table_cells(lines)
    heads = {}
    raw = unicodedata.normalize("NFC", text).split("\n")   # 편집기가 세는 줄(splitlines는 \x0c 같은 것에서도 나눈다)
    for i, (line, (fenced, _)) in enumerate(zip(raw, fences(raw)), 1):
        m = None if fenced else SECTION.match(line)
        if m:
            heads.setdefault(m.group(1), i)
    out = []
    for num, name, body in walk(lines):
        meta = next((meta_fields(l) for l in body if META.match(l)), {})
        row = table.get(num, {})
        state = meta.get("상태", "") or row.get("상태", row.get("status", ""))
        mark = caution(state, meta.get("이웃", ""), ko)
        if not mark:
            continue
        files = meta_files(meta.get("파일", ""))
        if caution_key(state) == "낡은 문서":   # 코드는 맞다 — 인용에 코드가 섞여도 코드 파일은 빼고 문서만
            files = [p for p in stale_docs(body) if p not in files] or files
        why = next((row[c] for c in WHY_COLS if row.get(c)), "")
        out.append({"num": num, "title": name.partition(" — ")[0].strip(), "mark": mark, "files": files,
                    "why": clip(why, CAUTION_WHY) if why else "", "line": heads.get(num, 0),
                    "checked": (re.search(r"\d{4}-\d\d-\d\d", meta.get("확인", "")) or [""])[0]})
    return out


def clip(text, n):
    text = re.sub(r"\s+", " ", text.replace("**", "")).strip()
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


GLOB = re.compile(r"[*?\[]")


def on_disk(root, p):
    """지도 경로 p가 저장소(root 기준 — lib/lib.sh ROOT·lib/fresh.sh와 같다)에 있는가. 글롭은 펼쳐 보지 않고 있다고 본다.
    fail-open: 없다고 확인된 때(FileNotFoundError·NotADirectoryError)만 없다 — 권한 같은 다른 오류는 있다고 본다."""
    if GLOB.search(p):
        return True
    for q in (p, p.split("#", 1)[0]) if "#" in p else (p,):   # 'a.md#절' — 절 앵커는 떼고도 본다
        try:
            os.stat(os.path.join(root, q))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError):
            return True
        return True
    return False


def path_root(map_dir, default=None):
    """지도 경로의 기준 폴더 — 지도가 든 폴더의 git 최상위(lib/lib.sh ROOT·lib/fresh.sh와 같다). git이 아니거나 못 물으면
    default(훅·explain은 프로젝트 폴더 — docs/CONCEPTS.md도 프로젝트 기준), 없으면 그 폴더(lib.sh와 같다).
    CLAUDE_PROJECT_DIR가 모노레포의 하위 폴더여도 지도 경로는 git 최상위 기준이다."""
    try:
        r = subprocess.run(["git", "-C", map_dir, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        top = r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        top = ""
    return top or default or map_dir


def gone_mark(n, ko=True):
    """지도에 적혔지만 저장소에 없는 파일 수 표시. 제목에 붙여 줄일 때도 떼지 않는다(caution과 같다)."""
    if not n:
        return ""
    return " (없는 파일 %d개)" % n if ko else " (%d file%s gone)" % (n, "" if n == 1 else "s")


FOCUS_MARK = {True: " (인계서에 나옴)", False: " (in handoff)"}  # 키: 한국어인가


def mentioned(path, text):
    """지도 경로 path가 글 text에 경로 통째로 나오는가. 앞뒤가 경로 글자면 다른 경로다('old/a.py'·'a.py.bak'·'a.pyx').
    뒤에 한국어 조사·문장부호·':줄'·'#앵커'는 된다. 글롭·'#절' 앵커가 붙은 지도 경로는 앵커를 떼고 본다.
    지도 경로의 앞 './'는 뗀다. 글에 './a.py'로 적어도 맞는다('.' 뒤 '/'는 경로 글자가 아니게 본다).
    ponytail: 글롭 경로(src/*.ts)는 맞춰 보지 않는다 — 필요하면 fnmatch로 인계서의 경로 토막과 대조.
    ponytail: 절대 경로·'~/'·URL·'\\' 구분자로 적은 경로는 앞이 경로 글자라 다른 경로로 본다('old/a.py'를 막는 값).
    부르는 쪽이 text를 NFC로 맞춘다(index가 한다)."""
    p = path.split("#", 1)[0]
    while p.startswith("./"):
        p = p[2:]
    if not p or GLOB.search(p) or p not in text:  # 부분 문자열로 먼저 거른다 — 개념 200개 × 큰 인계서에서 정규식을 다 돌지 않게
        return False
    return re.search(r"(?:(?<![A-Za-z0-9_./-])|(?<=(?<![A-Za-z0-9_./-])\./))" + re.escape(p) + r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])", text) is not None


def index(text, max_chars=INDEX_LIMIT_CHARS, path="CONCEPTS.md", lang="ko", root=None, focus=""):
    """개념 색인 문자열(끝 줄바꿈 포함). 넣을 개념이 없거나 머리말조차 안 들어가면 "".
    한 줄: 'N. 이름 — 한 줄 요약 · 파일: a.py, b/c.py (+2)'. 요약은 절 제목의 '—' 뒤뿐이다. 없으면 요약 없이 이름만.
    폐기된 개념은 뺀다(메타 줄 상태 또는 요약표 상태). 파일이 없는 개념(규칙 개념)은 파일 부분이 없다.
    max_chars를 넘으면 이 순서로 줄인다: 뒤쪽 개념부터 요약을 뗀다 → 뒤쪽 개념부터 첫 파일만 남긴다 → 뒤쪽 개념을 빼고
    '… N개 더' 한 줄로 남긴다(조용히 자르지 않는다). 결정론·표준 라이브러리만.
    lang: "ko"·"en"(머리말과 '파일:'·'… N개 더' 낱말). 기본값은 예전 그대로 한국어 — 부르는 쪽(훅)이 정한 언어를 넘긴다.
    None이면 lang_of()(환경변수 > 설정 > 로캘).
    root: 저장소 루트. 주면 저장소에 있는 파일만 보이고('(+N)'도 있는 파일만 센다), 없는 파일이 있는 개념의 제목에
    '(없는 파일 N개)'를 붙인다 — AI를 없어진 파일로 보내지 않게. None이면 확인하지 않는다(예전 그대로).
    focus: 인계서 글. 대표 파일(보이는 첫 파일 — 줄일 때도 남는 파일)이 그 글에 경로 통째로 나오는 개념은 '(인계서에 나옴)'을
    붙여 맨 앞에 둔다(지도 순서 유지) — 줄일 때 뒤쪽부터 줄이므로 인계서가 가리키는 개념이 마지막까지 남는다. 빈 글이면 예전 그대로.
    대표 파일만 보는 까닭: 여러 개념이 함께 적은 파일(훅 하나)까지 맞추면 baton에서 15개 중 6개가 짚여 표시가 길잡이가 못 됐다(12-18)."""
    ko = lang_of(lang) == "ko"
    lines = unicodedata.normalize("NFC", text).splitlines()  # macOS에서 온 NFD 글자도 같은 이름으로
    focus = unicodedata.normalize("NFC", focus or "")  # 인계서도 — Finder에서 붙여 넣은 한글 경로
    table = table_states(lines)
    items = []
    for num, name, body in walk(lines):
        meta = next((meta_fields(l) for l in body if META.match(l)), {})
        state = (meta.get("상태", "") or table.get(num, "")).strip()
        if state and re.split(r"[\s(]", state, maxsplit=1)[0].lower() in RETIRED:
            continue
        title, _, sub = name.partition(" — ")
        if not title.strip():
            continue  # 제목 없는 절('## 3.')은 고를 이름이 없다
        files = meta_files(meta.get("파일", ""))
        mark = caution(state, meta.get("이웃", ""), ko)
        if root is not None:
            present = [p for p in files if on_disk(root, p)]
            files, mark = present, mark + gone_mark(len(files) - len(present), ko)
        hit = bool(focus and files) and mentioned(files[0], focus)
        mark += FOCUS_MARK[ko] if hit else ""
        items.append((not hit, num, title.strip() + mark, clip(sub.strip(), INDEX_SUMMARY), files))
    if not items:
        return ""
    items = [it[1:] for it in sorted(items, key=lambda it: it[0])]  # 안정 정렬 — 짚인 개념 먼저, 그 안팎은 지도 순서
    head = (INDEX_HEAD if ko else INDEX_HEAD_EN).format(path=path)

    def line(item, level):  # level 0 전부 · 1 요약 없음 · 2 요약 없음·첫 파일만
        num, title, summary, files = item
        s = "%s. %s" % (num, title)
        if summary and level == 0:
            s += " — " + summary
        if files:
            k = INDEX_FILES if level < 2 else 1
            s += (" · 파일: " if ko else " · files: ") + ", ".join(files[:k]) + (" (+%d)" % (len(files) - k) if len(files) > k else "")
        return s

    def more(n):
        return ("… %d개 더 — %s 요약표" if ko else "… %d more — see the summary table in %s") % (n, path)

    # 줄은 개념마다 세 단계를 미리 만들어 두고 길이 합만 고쳐 간다 — 개념 수에 비례(O(n)). 줄마다 끝 줄바꿈 1자
    shown = items[:INDEX_MAX_CONCEPTS]
    variants = [[line(it, lv) for lv in (0, 1, 2)] for it in shown]
    levels = [0] * len(shown)
    rest = len(items) - len(shown)
    total = len(head) + 1 + sum(len(v[0]) + 1 for v in variants) + (len(more(rest)) + 1 if rest else 0)
    for lv in (1, 2):
        for i in reversed(range(len(shown))):
            if total <= max_chars:
                break
            total += len(variants[i][lv]) - len(variants[i][levels[i]])
            levels[i] = lv
    keep = len(shown)
    while keep and total > max_chars:  # 뒤쪽 개념을 빼고 '… N개 더'로 센다
        total -= len(variants[keep - 1][levels[keep - 1]]) + 1
        if rest:
            total -= len(more(rest)) + 1
        keep, rest = keep - 1, rest + 1
        total += len(more(rest)) + 1
    if not keep:
        return ""
    out = [head] + [variants[i][levels[i]] for i in range(keep)] + ([more(rest)] if rest else [])
    return "\n".join(out) + "\n"


def cmd_index(lines):
    sys.stdout.write(index("\n".join(lines), lang=lang_of(), root=path_root(CLI_REPO)))  # 훅과 같은 색인(인계서는 모르므로 지도 순서)


USAGE_EN = """CONCEPTS.md parser shared by baton's scripts. Prints tab-separated lines.

  concepts.py <file> sections   ->  number \t name
  concepts.py <file> table      ->  number \t status       (empty for a table without a number column)
  concepts.py <file> rows       ->  number of data rows in the summary table
  concepts.py <file> meta       ->  number \t name \t status \t date \t hash \t files \t neighbors \t docs
  concepts.py <file> refs       ->  from \t to (references between concepts)
  concepts.py <file> evidence   ->  evidence paths (path:line), deduplicated
  concepts.py <file> states     ->  status words in use, deduplicated
  concepts.py <file> related    ->  concept numbers that new Related lines in a DECISIONS.md diff (stdin) point to
                                    a name that matches no section: ? \t name
  concepts.py <file> warnings   ->  parts the parser could not read (a code fence left open), one per line
  concepts.py <file> index      ->  the concept index the hook adds to a session's first prompt (always in map order: it
                                    does not read the handoff)
"""

COMMANDS = {
    "sections": cmd_sections, "table": cmd_table, "rows": cmd_rows,
    "meta": cmd_meta, "refs": cmd_refs, "evidence": cmd_evidence,
    "states": cmd_states, "related": cmd_related, "warnings": cmd_warnings,
    "index": cmd_index,
}

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in COMMANDS:
        sys.exit(__doc__ if lang_of() == "ko" else USAGE_EN)
    CLI_REPO = os.path.dirname(os.path.abspath(sys.argv[1]))
    COMMANDS[sys.argv[2]](read(sys.argv[1]))
