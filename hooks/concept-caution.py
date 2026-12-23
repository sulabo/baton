#!/usr/bin/env python3
# baton PostToolUse(Read): 상태가 착각을 부르는 개념(낡은 문서·중복 정본·미구현·미결 — lib/concepts.py CAUTION)의 파일을 열면
# 그 개념을 한 줄로 알린다. 문서 설명을 그대로 믿고 헛길로 가는 것을 막는 자리다. 한 세션에 개념마다 한 번만.
# 낡은 문서 개념은 코드가 아니라 낡은 그 문서를 열 때 알린다(lib/concepts.py cautions). 한 줄에는 무엇이 어긋났는지(요약표 '한 줄')와
# 확인한 날(그 뒤 바뀐 파일에는 안 맞을 수 있다 — git으로 견주지는 않는다), 읽을 자리 — 노트 볼트가 있으면 그 개념 노트, 없으면 지도의 `파일:줄` — 를 적는다. 지도 전체(이 저장소는 100KB)를 열지 않게.
# 끄기: BATON_CONCEPT_CAUTION=off. fail-open — 어떤 오류든 아무 말 없이 끝난다(도구 호출은 이미 끝났다).
# Codex에는 Read 도구가 없어 이 훅이 돌지 않는다 — 그쪽은 세션 첫 프롬프트의 개념 색인에 붙은 같은 표시만 본다.
import json, os, sys, unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))


def note_paths(path, rel, notes):
    """{개념 번호: 저장소 기준 노트 경로} — 지도 옆 concepts/가 노트 볼트(_색인.md가 있음)일 때만. 아니면 {}."""
    vault = os.path.join(os.path.dirname(path), "concepts")
    if not os.path.isfile(os.path.join(vault, notes.INDEX)):
        return {}
    base = os.path.join(os.path.dirname(rel), "concepts").replace(os.sep, "/")
    return {str(n["no"]): "%s/%s" % (base, n["path"]) for n in notes.concept_notes(notes.read_dir(vault)) if n.get("no") is not None}


def named(name, dirs):
    """dirs의 지도 어디든 파일 이름이 글자 그대로 나오나 — 안 나오면 알릴 것이 없다. Read마다 돌아서 무거운 모듈을 부르기 전에 거른다.
    지도 자리는 rules.concept_path가 볼 수 있는 곳 전부다(어느 것이 먼저인지는 거기서 정한다)."""
    for p in (os.path.join(d, *sub, "CONCEPTS.md") for d in dirs for sub in ((), ("docs",))):
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                if name in unicodedata.normalize("NFC", f.read()):
                    return True
    return False


def main():
    data = json.load(sys.stdin)
    fp = (data.get("tool_input") or {}).get("file_path")
    if data.get("tool_name") != "Read" or not isinstance(fp, str) or not fp:
        return
    import reporoot
    opened = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    repo = reporoot.of(opened)
    target = os.path.relpath(os.path.realpath(fp), os.path.realpath(repo))
    if target.startswith(".."):
        return
    target = unicodedata.normalize("NFC", target.replace(os.sep, "/"))
    if not named(os.path.basename(target), dict.fromkeys((opened, repo))):
        return
    import concepts, config, notes, rules, runlog
    if config.off("BATON_CONCEPT_CAUTION", repo):
        return
    path, rel = rules.concept_path(repo)
    if not path:
        return
    ko = concepts.lang_of(None) == "ko"
    hits = [c for c in concepts.cautions(concepts.read_text(path), ko)
            if target in (f[2:] if f.startswith("./") else f for f in c["files"])]
    seen = runlog.session_dir("caution", data.get("session_id"))
    if seen:
        hits = [c for c in hits if not os.path.exists(os.path.join(seen, c["num"]))]
    if not hits:
        return
    try:
        where = note_paths(path, rel, notes)
    except Exception:   # 노트 하나가 깨져도(인코딩 등) 알림은 낸다 — 자리만 지도 줄로
        where = {}
    word, ev = ("개념", "근거") if ko else ("concept", "evidence")
    parts = []
    for c in hits:
        s = "%s %s %s%s" % (word, c["num"], c["title"], c["mark"])
        if c["why"]:
            s += " — " + c["why"]
        if c["checked"]:
            s += " (%s 확인 기준)" % c["checked"] if ko else " (as of the %s check)" % c["checked"]
        loc = where.get(c["num"]) or ("%s:%d" % (rel, c["line"]) if c["line"] else rel)
        parts.append("%s [%s: %s]" % (s, ev, loc))
    line = "[baton] %s — %s" % (target, " / ".join(parts))
    if seen:
        os.makedirs(seen, mode=0o700, exist_ok=True)
        for c in hits:
            open(os.path.join(seen, c["num"]), "a").close()
    # ponytail: 세션마다 빈 표지 파일 몇 개가 캐시에 남는다(지우지 않음) — 늘면 handoff-inject의 SEEN_KEEP_DAYS 정리를 같이 쓴다
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": line}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
