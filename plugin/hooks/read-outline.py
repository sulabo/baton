#!/usr/bin/env python3
"""PreToolUse 훅(Read 앞). 저장소 안 큰 파일(2만 자 넘음)을 대화에서 처음 통째로 읽으려 하면 그 호출 한 번을 막고 목차(줄 번호)를
보인다. AI는 필요한 부분만 offset·limit로 읽는다. 같은 호출을 다시 하면 통과한다 — 전부 필요하면 한 번 더 부르면 된다(Read 자체 한도를
넘는 파일은 그때도 Read가 첫 쪽만 준다). Claude Code는 거절 이유를 "PreToolUse:Read hook error" 머리말로 보여서, 오류가 아니라고 적는다.

왜 막나: 통째로 읽은 글은 대화에 남아 뒤의 모든 모델 호출이 다시 읽는다. 막지 않고 글만 덧붙이면(additionalContext) 그 글은 읽은 결과 옆에 붙어 이번 읽기를 줄이지 못한다(Claude Code hooks 문서
"PreToolUse decision control" — deny의 permissionDecisionReason은 Claude에게 보인다).
한 번 = 대화(session_id)·에이전트(agent_id, 없으면 main)·파일 실제 경로마다 표지 하나를 O_EXCL로 만든다. 표지가 있으면 통과.
부분 읽기(offset·limit·pages)는 표지를 쓰지 않는다. 256KB 넘는 파일은 Claude Code Read가 스스로 거절하므로 그대로 둔다.
목차는 확장자별 줄 규칙(OUTLINES)으로 만든다. 규칙이 없는 확장자나 목차가 세 줄이 안 되는 파일은 고를 게 없어 막지 않는다.
두 경우는 막지 않는다(출력·표지·로그 없음). 목차 항목 하나가 평균 3,000자를 넘으면 절이 너무 커 고를 게 없다. 입력의
allow_large가 true면 AI가 전부 필요하다고 이미 밝혔다(표지를 안 만드니, 뒤에 이 표시 없이 통째로 부르면 그때 한 번 막는다).
끄기: BATON_READ_OUTLINE=off. fail-open — 어떤 오류든 아무것도 출력하지 않고 끝난다(읽기는 그대로 진행).
Codex에는 Read 도구가 없어 Claude Code에서만 등록한다.
ponytail: 목차 규칙은 마크다운 제목(#~####)과 파이썬 class·def(맨 앞·한 단계 들여 씀)만 있다 — 다른 언어는 막지 않는다. 늘리려면
OUTLINES에 확장자와 줄 규칙을 더한다. 막은 일은 관찰 로그(read_outline)에 남는다. 효과는 "부분 읽기로 간 비율"이 아니라 결국 읽은
몫으로 본다(나눠서 다 읽으면 줄지 않는다).
"""
import hashlib, json, os, re, stat, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

THRESHOLD = 20_000      # 이보다 긴 글(문자 수)을 통째로 읽으려 하면 목차를 먼저 보인다
MAX_BYTES = 256 * 1024  # Claude Code Read가 이보다 큰 파일은 거절한다
MIN_ENTRIES, MAX_ENTRIES, MAX_CHARS, CUT = 3, 80, 4000, 100
MAX_CHARS_PER_ENTRY = 3000  # 목차 항목 하나의 평균 글자 수가 이보다 크면 성겨서 막지 않는다
PARTIAL = ("offset", "limit", "pages")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")  # 여는 울타리 — 같은 글자로 같은 길이 이상일 때만 닫힌다(CommonMark)
HEADING = re.compile(r"^#{1,4}\s+\S")
PY_DEF = re.compile(r"^(?: {4})?(?:class|def|async\s+def)\s+\w")
OUTLINES = {".md": (HEADING, True), ".markdown": (HEADING, True), ".py": (PY_DEF, False)}  # 확장자 → (목차 줄 규칙, 코드 울타리 건너뜀)


def outline(text, ext):
    """[(줄 번호, 줄)] — 줄 번호는 Read와 같이 \\n으로 나눈 1부터."""
    pat, fenced = OUTLINES[ext]
    out, fence = [], ""
    for i, line in enumerate(text.split("\n"), 1):
        if i == 1:
            line = line.lstrip("\ufeff")  # BOM이 첫 줄 제목을 가리지 않게(줄 번호는 그대로)
        m = FENCE.match(line) if fenced else None
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip():
                fence = ""
        elif m:
            fence = m.group(1)
        elif pat.match(line):
            out.append((i, line.strip()[:CUT]))
    return out


def render(entries, lang):
    lines, size = [], 0
    for n, t in entries[:MAX_ENTRIES]:
        s = f"  {n}  {t}"
        if size + len(s) + 1 > MAX_CHARS:
            break
        lines.append(s)
        size += len(s) + 1
    left = len(entries) - len(lines)
    if left:
        lines.append(f"  … 목차 {left:,}개 더 있음" if lang == "ko" else f"  … {left:,} more entries not shown")
    return "\n".join(lines)


def message(lang, rel, text, entries):
    chars, n = len(text), text.count("\n") + (not text.endswith("\n"))
    if lang == "ko":
        head = (f"[baton] `{rel}`는 {chars:,}자({n:,}줄)라 통째로 읽기 전에 목차를 보여요. 필요한 부분만 `offset`·`limit`로 읽어요. "
                "오류나 권한 거절이 아니에요. 전부 필요하면 같은 호출을 한 번 더 해요 — 이 훅은 두 번 막지 않아요.")
    else:
        head = (f"[baton] `{rel}` is {chars:,} characters ({n:,} lines), so here is its outline before a whole read. "
                "Read only the part you need with `offset` and `limit`. This is not an error or a permission refusal. If you need "
                "all of it, make the same call again; this hook won't stop it a second time.")
    return head + "\n" + render(entries, lang)


def top(cwd):
    """cwd의 git 최상위. 못 찾으면 ""."""
    import subprocess
    try:
        return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=cwd,
                              timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def within(real, root):
    return bool(root) and real.startswith(os.path.realpath(root).rstrip(os.sep) + os.sep)


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or data.get("tool_name") != "Read":
        return
    inp = data.get("tool_input")
    fp = inp.get("file_path") if isinstance(inp, dict) else None
    if not isinstance(fp, str) or not fp or any(inp.get(k) is not None for k in PARTIAL) \
            or inp.get("allow_large") is True:
        return
    ext = os.path.splitext(fp)[1].lower()
    if ext not in OUTLINES:
        return
    real = os.path.realpath(os.path.expanduser(fp))
    st = os.stat(real)
    if not stat.S_ISREG(st.st_mode) or not THRESHOLD < st.st_size <= MAX_BYTES:  # 바이트 ≥ 문자 수 — 작은 파일은 읽지 않고 거른다
        return
    import runlog
    seen = runlog.session_dir("read-outline", data.get("session_id"))
    if not seen:  # 표지를 못 두면 "다시 부르면 통과"를 지킬 수 없다
        return
    import config, rules  # 걸러진 뒤에만 — git을 부를 수 있다
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    repo = rules.repo_root(cwd)
    if not within(real, repo):  # 프로젝트 폴더 밖 작업 사본(워크트리)이면 지금 폴더의 git 최상위
        cwd_top = top(cwd) if cwd and not within(os.path.realpath(cwd) + os.sep + "x", repo) else ""
        if not within(real, cwd_top):
            return
        repo = cwd_top
    if config.off("BATON_READ_OUTLINE", repo):
        return
    with open(real, "rb") as f:
        text = f.read().decode("utf-8", errors="replace")
    if len(text) <= THRESHOLD:
        return
    entries = outline(text, ext)
    if len(entries) < MIN_ENTRIES or len(text) / len(entries) > MAX_CHARS_PER_ENTRY:
        return
    who = re.sub(r"[^\w-]", "_", str(data.get("agent_id") or "main"))[:64]
    os.makedirs(seen, mode=0o700, exist_ok=True)
    mark = os.path.join(seen, f"{who}.{hashlib.sha256(real.encode('utf-8', 'surrogateescape')).hexdigest()[:20]}")
    try:
        os.close(os.open(mark, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:  # 이미 한 번 막았다 — 같은 호출을 다시 했으니 통과
        return
    import i18n
    rel = os.path.relpath(real, os.path.realpath(repo)).replace(os.sep, "/").replace("`", "'")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": message(i18n.lang(repo), rel, text, entries)}},
                     ensure_ascii=False))
    runlog.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "read_outline", "session_id": data.get("session_id"),
                   "subagent": who != "main", "chars": len(text), "entries": len(entries), "ext": ext})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
