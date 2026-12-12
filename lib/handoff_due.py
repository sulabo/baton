"""인계서 갱신 대기(1.6.0) — Stop 훅(hooks/handoff-check.py on_stop)이 "다음 답을 쓰기 전에 인계서부터"를 남기고,
주입 훅(hooks/handoff-inject.py due_text)이 프롬프트에 넣고, 저장 검사(hooks/handoff-check.py check_handoff)가 지운다.

기록(due record)의 모양 — JSON 객체 하나:
  {"handoff": 요청한 인계서, 곧 저장소 루트 HANDOFF.md의 절대 경로(realpath),
   "at": 남긴 때(epoch 초, 소수),
   "session": 남긴 대화의 id,
   "text": AI에게 넣을 요청 전문(hooks/handoff-check.py auto_reason — 언어는 이미 골랐다)}
대화 몫 <캐시>/baton/handoff-seen/<sid>/due — Stop이 쓰고(runlog.write_state: 임시 파일 뒤 바꿔치기, 폴더 700·파일 600),
  그 대화의 프롬프트마다 들어간다.
끝나는 때는 하나: 저장 검사가 바로 그 경로의 저장을 봤을 때(clear_saved — 편집 도구, 그리고 저장 검사가 그 경로의 쓰기로 본 Bash).
  git checkout·pull·stash, 편집기, 다른 창이 HANDOFF.md를 바꿔도 끝나지 않는다 — 시각으로 "썼겠지"를 짐작하지 않는다(리뷰 12-12:
  mtime 규칙은 git이 다시 쓴 인계서에 요청을 지웠다). 값: 이미 고친 인계서에 한 번 더 묻는다.
대화가 끝나면(SessionEnd — 창 닫기·/clear·/resume으로 바꾸기, hooks/handoff-check.py session_end) 안 끝난 대화 몫을 저장소 몫
  "고아" <캐시>/baton/handoff-due/<저장소 루트 해시>.json으로 옮긴다(end — 기록에 "ended_at"·"reason"을 더한다). 끝나기 전에는
  저장소 몫이 없다 — 같은 저장소에 함께 열린 다른 창은 아무것도 받지 않는다(리뷰 12-12 HIGH: Stop 때 쓴 저장소 몫을 새 창이 가져가
  git만 보고 인계서를 다시 썼다).
  자기 몫이 없는 대화가 그 저장소에서 프롬프트를 보내면 고아를 가져간다(claim — os.rename으로 그 대화 몫 자리로 옮겨, 둘이 동시에
  가져가도 하나만 얻는다). 그 뒤로는 그 대화의 몫이다. ORPHAN_DAYS일 넘은 고아는 가져가지 않고 Stop도 지운다(prune_seen).
ponytail: 같은 저장소에 고아가 이미 있는데 다른 대화가 또 끝나면 새 것이 덮는다 — 옛 요청의 파일 목록은 잃고, 인계서를 고치라는 요청은 남는다.
"""
import hashlib, json, os, time

import runlog

ORPHAN_DAYS = 7  # 끝난 대화가 남긴 요청을 새 대화가 가져가는 기한 — 그보다 오래된 요청은 저장소 상태가 이미 많이 바뀌었다


def session_path(sid):
    d = runlog.session_dir("handoff-seen", sid)
    return os.path.join(d, "due") if d else None


def orphan_path(root):
    if not isinstance(root, str) or not root:
        return None
    key = hashlib.sha1(os.path.realpath(root).encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return os.path.join(runlog.cache_dir(), "handoff-due", key + ".json")


def dump(sid, root, text):
    """root 저장소의 인계서를 sid 대화가 지금 요청한다는 기록(JSON 글)."""
    return json.dumps({"handoff": os.path.join(os.path.realpath(root), "HANDOFF.md"), "at": time.time(), "session": sid,
                       "text": text}, ensure_ascii=False)


def remove(p):
    try:
        if p:
            os.remove(p)
    except OSError:
        pass


def load(p):
    """p의 기록(dict). 없거나 깨졌으면 None."""
    try:
        with open(p, encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, TypeError, ValueError):
        return None
    if not (isinstance(rec, dict) and isinstance(rec.get("handoff"), str) and isinstance(rec.get("at"), (int, float))
            and isinstance(rec.get("session"), str) and isinstance(rec.get("text"), str) and rec["text"].strip()):
        return None
    return rec


def clear_saved(sid, path):
    """저장 검사가 path 저장을 봤다 — 이 대화 몫(가져간 고아 포함)이 바로 그 파일을 요청했으면 끝낸다.
    하위 폴더나 다른 저장소의 HANDOFF.md 저장은 끝내지 않는다(리뷰 12-12 LOW)."""
    p = session_path(sid)
    rec = load(p) if p else None
    if rec and rec["handoff"] == os.path.realpath(path):
        remove(p)


def end(sid, reason):
    """SessionEnd — sid 대화에 안 끝난 몫이 있으면 그 저장소의 고아로 옮긴다. 옮겼으면 True."""
    p = session_path(sid)
    rec = load(p) if p else None
    if not rec:
        return False
    rec.update(ended_at=time.time(), reason=reason if isinstance(reason, str) else None)
    if not runlog.write_state(orphan_path(os.path.dirname(rec["handoff"])), json.dumps(rec, ensure_ascii=False)):
        return False
    remove(p)
    return True


def claim(sid, root):
    """자기 몫이 없는 sid 대화가 root 저장소의 고아를 가져간다 — 가져간 기록, 없으면 None.
    os.rename은 원자적이라 동시에 가져가려는 대화 가운데 하나만 성공한다(나머지는 FileNotFoundError)."""
    src, dst = orphan_path(root), session_path(sid)
    if not (src and dst):
        return None
    try:
        os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
        os.rename(src, dst)
    except OSError:
        return None
    rec = load(dst)
    ended = rec.get("ended_at") if rec else None
    if not isinstance(ended, (int, float)) or ended < time.time() - ORPHAN_DAYS * 86400:
        remove(dst)  # 깨졌거나 오래된 고아 — 가져간 김에 버린다
        return None
    return rec
