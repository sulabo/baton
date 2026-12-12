#!/usr/bin/env python3
# baton PostToolUse(Write|Edit|MultiEdit): 노트가 정본인 볼트(CONCEPTS.md 옆 concepts/에 _색인.md)의 개념 노트를 AI가 고치면
# CONCEPTS.md를 노트에서 다시 만들고(lib/notes.py rebuild) notes.py check가 찾은 문제를 한 줄로 알린다. 색인·주의 알림·/drift는
# CONCEPTS.md를 읽으므로, 노트만 고치고 build를 잊으면 다음 대화가 옛 지도를 본다 — 그 명령을 AI가 기억하지 않아도 되게 한다.
# CONCEPTS.md를 직접 고치면 "다음에 다시 만들 때 사라진다"고 알린다.
# 볼트는 고친 파일의 경로에서 찾는다(CLAUDE_PROJECT_DIR가 아니다): ~/baton에서 대화하며 다른 워크트리의 노트를 고쳐도 그 워크트리의
# 지도를 다시 만든다. 그래서 경로 글자만 보고 먼저 거른다 — 노트가 아닌 .md 편집은 모듈도 설정도 읽지 않고 끝난다.
# 저장소에 쓰는 까닭: CONCEPTS.md는 노트로 다시 만들 수 있는 생성본이다. 커밋 안 된 손 수정·커밋판 없음·링크면 쓰지 않고
# 까닭별로 알린다. 커밋판은 덮어쓰고(git에 남는다), 그 판에 노트로 안 나오는 줄이 있었으면 그렇다고 알린다.
# 끄기: BATON_CONCEPT_BUILD=off. fail-open — 어떤 오류든 아무 말 없이 끝난다.
# Codex에서는 돌지 않는다(apply_patch는 훅에 경로를 주지 않는다) — 스킬이 build·check를 직접 돌린다.
import json, os, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.normpath(os.path.join(HERE, "..", "lib"))
INDEX = "_색인.md"   # notes.INDEX — 거르기 전에 notes를 읽지 않으려고 여기 둔다(test_concept_build가 같은지 본다)
SHOW = 5   # 문제는 앞의 몇 개만 — 나머지는 수만


def locate(fp):
    """편집한 파일 → (볼트, 지도를 직접 고쳤나) 또는 None. 경로 글자와 stat만 쓴다. 지도가 없는 볼트는 None."""
    p = os.path.abspath(fp)
    if os.path.basename(p) == "CONCEPTS.md":
        vault = os.path.join(os.path.dirname(p), "concepts")
        return (vault, True) if os.path.isfile(os.path.join(vault, INDEX)) else None
    d = os.path.dirname(p)
    while True:
        if os.path.basename(d) == "concepts" and os.path.isfile(os.path.join(d, INDEX)):
            if any(x.startswith(".") for x in os.path.relpath(p, d).split(os.sep)):
                return None   # .obsidian 같은 설정 폴더
            return (d, False) if os.path.lexists(os.path.join(os.path.dirname(d), "CONCEPTS.md")) else None
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def main():
    data = json.load(sys.stdin)
    fp = (data.get("tool_input") or {}).get("file_path")
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit") or not isinstance(fp, str) or not fp.endswith(".md") \
            or not (os.path.basename(fp) == "CONCEPTS.md" or "concepts" in fp.replace(os.sep, "/").split("/")[:-1]):
        return
    found = locate(fp)
    if not found:
        return
    vault, direct = found
    sys.path.insert(0, LIB)
    import shlex, concepts, config, notes
    home = os.path.dirname(vault)
    if config.off("BATON_CONCEPT_BUILD", home):
        return
    # macOS 경로는 NFD일 수 있다. 링크인 지도는 링크 이름 그대로 보인다(폴더만 실제 경로로)
    nfc = lambda p: unicodedata.normalize("NFC", os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p)))
    proj = os.environ.get("CLAUDE_PROJECT_DIR")

    def show(p):   # 대화 폴더 안이면 그 기준 상대 경로, 밖(다른 워크트리)이면 절대 경로
        r = os.path.relpath(nfc(p), nfc(proj)) if proj else ".."
        return (nfc(p) if r.startswith("..") else r).replace(os.sep, "/")

    path = os.path.join(home, "CONCEPTS.md")
    rel, vrel = show(path), show(vault)
    ko = concepts.lang_of(None) == "ko"
    t = lambda k, e: k if ko else e
    q = shlex.quote
    build = "python3 %s build %s > %s && mv %s %s" % (q(os.path.join(LIB, "notes.py")), q(vrel), q(rel + ".new"), q(rel + ".new"), q(rel))
    if direct:
        with open(path, encoding="utf-8", newline="") as fh:
            if fh.read() == notes.to_concepts_md(notes.read_dir(vault)):
                return   # 노트와 같은 판으로 썼다 — 잃을 것이 없다
        say(t("[baton] %s는 %s/ 노트에서 만드는 파일이라 이 수정은 다음에 다시 만들 때 사라진다 — 같은 수정을 노트에 한다."
              % (rel, vrel),
              "[baton] %s is generated from the notes in %s/, so this edit is lost on the next rebuild — make the same change in the notes."
              % (rel, vrel)))
        return
    lines = []
    try:
        result, _, dropped = notes.rebuild(vault)
    except ValueError as e:
        result, dropped = None, []
        lines.append(t("[baton] 노트에서 %s를 만들지 못했다: %s" % (rel, e), "[baton] Couldn't build %s from the notes: %s" % (rel, e)))
    if result == "written":
        lines.append(t("[baton] %s/ 노트에서 %s를 다시 만들었다 — 노트와 같이 커밋한다." % (vrel, rel),
                       "[baton] Rebuilt %s from the notes in %s/ — commit it together with the notes." % (rel, vrel)))
    if dropped:
        first = dropped[0] if len(dropped[0]) <= 80 else dropped[0][:79] + "…"
        old = "git -C %s show HEAD:./CONCEPTS.md" % q(os.path.dirname(rel) or ".")
        lines.append(t("[baton] 커밋된 %s에 노트로는 안 나오는 줄 %d개가 있었고 다시 만들며 빠졌다(첫 줄: %s). 남길 것이면 `%s`에서 노트로 옮긴다."
                       % (rel, len(dropped), first, old),
                       "[baton] The committed %s had %d line(s) the notes don't produce, and the rebuild dropped them (first: %s). "
                       "To keep them, move them from `%s` into the notes." % (rel, len(dropped), first, old)))
    why = {"edited": ("%s에 노트에 없는 커밋 안 된 수정이 있어(지우지 않게)" % rel, "%s has uncommitted edits that aren't in the notes, so it" % rel),
           "untracked": ("%s가 git에 커밋돼 있지 않아(되돌릴 판이 없어)" % rel, "%s has no committed version to fall back on, so it" % rel),
           "link": ("%s가 링크라(가리키는 파일이 저장소 밖일 수 있어)" % rel, "%s is a symlink (its target may be outside the repo), so it" % rel)}
    if result in why:
        ko_why, en_why = why[result]
        lines.append(t("[baton] %s 다시 만들지 않았다. 노트에서 다시 만들려면: %s" % (ko_why, build),
                       "[baton] %s wasn't rebuilt. To rebuild it from the notes: %s" % (en_why, build)))
    problems = notes.check(notes.read_dir(vault), config.terms("private_terms", home))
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
