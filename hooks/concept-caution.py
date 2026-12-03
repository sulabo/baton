#!/usr/bin/env python3
# baton PostToolUse(Read): 상태가 착각을 부르는 개념(낡은 문서·중복 정본·미구현·미결 — lib/concepts.py CAUTION)의 파일을 열면
# 그 개념을 한 줄로 알린다. 문서 설명을 그대로 믿고 헛길로 가는 것을 막는 자리다. 한 세션에 개념마다 한 번만.
# 끄기: BATON_CONCEPT_CAUTION=off. fail-open — 어떤 오류든 아무 말 없이 끝난다(도구 호출은 이미 끝났다).
# Codex에는 Read 도구가 없어 이 훅이 돌지 않는다 — 그쪽은 세션 첫 프롬프트의 개념 색인에 붙은 같은 표시만 본다.
import json, os, sys, unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))


def main():
    import concepts, config, rules, runlog
    data = json.load(sys.stdin)
    fp = (data.get("tool_input") or {}).get("file_path")
    if data.get("tool_name") != "Read" or not isinstance(fp, str) or not fp:
        return
    repo = rules.repo_root()
    if config.off("BATON_CONCEPT_CAUTION", repo):
        return
    path, rel = rules.concept_path(repo)
    if not path:
        return
    target = os.path.relpath(os.path.realpath(fp), os.path.realpath(repo))
    if target.startswith(".."):
        return
    target = unicodedata.normalize("NFC", target.replace(os.sep, "/"))
    ko = concepts.lang_of(None) == "ko"
    hits = [c for c in concepts.cautions(concepts.read_text(path), ko) if target in (f[2:] if f.startswith("./") else f for f in c[3])]
    seen = runlog.session_dir("caution", data.get("session_id"))
    if seen:
        hits = [c for c in hits if not os.path.exists(os.path.join(seen, c[0]))]
    if not hits:
        return
    word = "개념" if ko else "concept"
    tail = ("근거는 %s의 그 절." if ko else "The evidence is in that section of %s.") % rel
    line = "[baton] %s — %s. %s" % (target, ", ".join("%s %s %s%s" % (word, n, t, m) for n, t, m, _ in hits), tail)
    if seen:
        os.makedirs(seen, mode=0o700, exist_ok=True)
        for n, *_ in hits:
            open(os.path.join(seen, n), "a").close()
    # ponytail: 세션마다 빈 표지 파일 몇 개가 캐시에 남는다(지우지 않음) — 늘면 handoff-inject의 SEEN_KEEP_DAYS 정리를 같이 쓴다
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": line}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
