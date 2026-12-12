#!/usr/bin/env python3
# baton PostToolUse(Write|Edit|MultiEdit): 노트가 정본인 저장소(지도 옆 concepts/에 _색인.md)에서 AI가 개념 노트를 고치면
# CONCEPTS.md를 노트에서 다시 만들고(lib/notes.py rebuild) notes.py check가 찾은 문제를 한 줄로 알린다. 색인·주의 알림·/drift는
# CONCEPTS.md를 읽으므로, 노트만 고치고 build를 잊으면 다음 대화가 옛 지도를 본다 — 그 명령을 AI가 기억하지 않아도 되게 한다.
# CONCEPTS.md를 직접 고치면 "다음에 다시 만들 때 사라진다"고 알린다.
# 저장소에 쓰는 까닭: CONCEPTS.md는 노트로 다시 만들 수 있는 생성본이다. 지도가 마지막 커밋판도 이 훅이 마지막에 쓴 판도 아니면
# (손 수정이 있으면) 쓰지 않고 알린다. 쓰면 한 줄로 알린다(조용히 쓰지 않는다 — 노트와 함께 커밋하게).
# 끄기: BATON_CONCEPT_BUILD=off. fail-open — 어떤 오류든 아무 말 없이 끝난다.
# Codex에서는 돌지 않는다(apply_patch는 훅에 경로를 주지 않는다) — 스킬이 build·check를 직접 돌린다.
import json, os, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.normpath(os.path.join(HERE, "..", "lib"))
sys.path.insert(0, LIB)
SHOW = 5   # 문제는 앞의 몇 개만 — 나머지는 수만


def main():
    data = json.load(sys.stdin)
    fp = (data.get("tool_input") or {}).get("file_path")
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit") or not isinstance(fp, str) or not fp.endswith(".md"):
        return
    import concepts, config, notes, rules
    repo = rules.repo_root()
    path, rel = rules.concept_path(repo)
    if not path:
        return
    vault = os.path.join(os.path.dirname(path), "concepts")
    if not os.path.isfile(os.path.join(vault, notes.INDEX)) or config.off("BATON_CONCEPT_BUILD", repo):
        return
    real = lambda p: unicodedata.normalize("NFC", os.path.realpath(p))   # macOS 경로는 NFD일 수 있다
    target = real(fp)
    inside = os.path.relpath(target, real(vault)).replace(os.sep, "/")
    ko = concepts.lang_of(None) == "ko"
    t = lambda k, e: k if ko else e
    vrel = os.path.join(os.path.dirname(rel), "concepts").replace(os.sep, "/")
    build = 'python3 "%s" build %s > %s.new && mv %s.new %s' % (os.path.join(LIB, "notes.py"), vrel, rel, rel, rel)
    if target == real(path):
        with open(path, encoding="utf-8", newline="") as fh:
            if fh.read() == notes.to_concepts_md(notes.read_dir(vault)):
                return   # 노트와 같은 판으로 썼다 — 잃을 것이 없다
        say(t("[baton] %s는 %s/ 노트에서 만드는 파일이라 이 수정은 다음에 다시 만들 때 사라진다 — 같은 수정을 노트에 한다."
              % (rel, vrel),
              "[baton] %s is generated from the notes in %s/, so this edit is lost on the next rebuild — make the same change in the notes."
              % (rel, vrel)))
        return
    if any(p.startswith(".") for p in inside.split("/")):
        return   # 볼트 밖('..')이거나 .obsidian 같은 설정 폴더
    lines = []
    try:
        result, _ = notes.rebuild(vault)
    except ValueError as e:
        result = None
        lines.append(t("[baton] 노트에서 %s를 만들지 못했다: %s" % (rel, e), "[baton] Couldn't build %s from the notes: %s" % (rel, e)))
    if result == "written":
        lines.append(t("[baton] %s/ 노트에서 %s를 다시 만들었다 — 노트와 같이 커밋한다." % (vrel, rel),
                       "[baton] Rebuilt %s from the notes in %s/ — commit it together with the notes." % (rel, vrel)))
    elif result == "kept":
        lines.append(t("[baton] %s에 노트에 없는 수정이 있어 다시 만들지 않았다(손 수정을 지우지 않게). 그 수정을 노트로 옮긴 뒤: %s"
                       % (rel, build),
                       "[baton] %s has edits that aren't in the notes, so it wasn't rebuilt (to keep hand edits). Move them into the notes, then: %s"
                       % (rel, build)))
    problems = notes.check(notes.read_dir(vault), config.terms("private_terms", repo))
    if problems:
        more = t(" 외 %d개", " and %d more") % (len(problems) - SHOW) if len(problems) > SHOW else ""
        lines.append(t("[baton] 노트 검사(notes.py check): ", "[baton] Note check (notes.py check): ")
                     + " / ".join(problems[:SHOW]) + more)
    if lines:
        say("\n".join(lines))


def say(text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": unicodedata.normalize("NFC", text)}},
                     ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
