"""인계서 갱신 대기(1.6.0) — Stop 훅(hooks/handoff-check.py on_stop)이 "다음 답을 쓰기 전에 인계서부터"를 남기고,
주입 훅(hooks/handoff-inject.py due_text)이 프롬프트에 넣고, 저장 검사(hooks/handoff-check.py check_handoff)가 지운다.

기록(due record)의 모양 — JSON 객체 하나:
  {"handoff": 요청한 인계서, 곧 저장소 루트 HANDOFF.md의 절대 경로(realpath),
   "at": 남긴 때(epoch 초, 소수),
   "session": 남긴 대화의 id,
   "text": AI에게 넣을 요청 전문(hooks/handoff-check.py auto_reason — 언어는 이미 골랐다)}
같은 기록을 두 곳에 쓴다(hooks/handoff-check.py write_state: 임시 파일 뒤 바꿔치기, 폴더 700·파일 600):
  - 대화 몫 <캐시>/baton/handoff-seen/<sid>/due — 그 대화의 프롬프트마다 들어간다.
  - 저장소 몫 <캐시>/baton/handoff-due/<저장소 루트 해시>.json — /clear나 창 닫기로 대화 id가 바뀌면 대화 몫은 다시 읽히지 않는다.
    그때 기록 뒤에 시작한 대화가 한 번 받는다(리뷰 12-12 HIGH: 세션에 한 번 표지는 이미 섰는데 요청만 사라져 인계서가 끝내 안 고쳐졌다).
신선도 규칙(여기 한 곳, load): 그 인계서 파일의 mtime이 at보다 늦으면 이미 쓴 것이다 — 편집 도구·Bash·편집기·다른 창·git pull
어느 길이든. 저장 검사가 바로 그 경로의 저장을 보면 그때도 지운다(clear_saved). 쓴 기록은 읽을 때 지운다.
대화 몫은 대화 폴더째, 저장소 몫은 30일 넘게 안 건드리면 Stop이 지운다(hooks/handoff-check.py prune_seen).
"""
import hashlib, json, os, time

import runlog

TAKEN = "due-taken"  # 다른 대화의 저장소 몫을 받은 대화의 표지 <캐시>/baton/handoff-seen/<sid>/due-taken — 받은 기록의 at(repr)


def session_path(sid):
    d = runlog.session_dir("handoff-seen", sid)
    return os.path.join(d, "due") if d else None


def repo_path(root):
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
    """p의 기록(dict). 없거나 깨졌거나 이미 쓴 것이면 None — 쓴 것은 지운다(신선도 규칙, 머리 주석)."""
    try:
        with open(p, encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, TypeError, ValueError):
        return None
    if not (isinstance(rec, dict) and isinstance(rec.get("handoff"), str) and isinstance(rec.get("at"), (int, float))
            and isinstance(rec.get("session"), str) and isinstance(rec.get("text"), str) and rec["text"].strip()):
        return None
    try:
        spent = os.stat(rec["handoff"]).st_mtime > rec["at"]
    except OSError:
        spent = False  # 인계서가 아직 없다 — 새로 쓰라는 요청이다
    if spent:
        remove(p)
        return None
    return rec


def clear_saved(sid, path):
    """저장 검사가 path 저장을 봤다 — 이 대화 몫과 그 저장소 몫 가운데 바로 그 파일을 요청한 기록만 지운다.
    하위 폴더나 다른 저장소의 HANDOFF.md 저장은 지우지 않는다(리뷰 12-12 LOW)."""
    real = os.path.realpath(path)
    for p in (session_path(sid), repo_path(os.path.dirname(real))):
        rec = load(p) if p else None
        if rec and rec["handoff"] == real:
            remove(p)


def session_start(path, lines=50):
    """세션 기록 앞 lines줄에서 처음 읽히는 timestamp(초) — 이 대화가 시작된 때. 못 찾으면 None."""
    from candidates import when
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for _, ln in zip(range(lines), f):
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                t = when(d.get("timestamp")) if isinstance(d, dict) else None
                if t:
                    return t.timestamp()
    except (OSError, TypeError):
        pass
    return None


def began(transcript):
    """이 대화가 시작된 때(초) — 세션 기록의 첫 timestamp. 대화마다 남는 상태 파일은 훅이 무언가 쓸 때에야 생겨, 그보다 먼저 연
    대화도 새 대화로 보이므로 쓰지 않는다. 기록 경로를 모르면 None(받지 않는다). 기록이 아직 없거나 앞줄에 시각이 없으면 지금 —
    아직 아무것도 쓰지 않은 새 대화.
    ponytail: 기록을 못 읽는 오래된 대화도 새 대화로 보고 한 번 받는다."""
    if not isinstance(transcript, str) or not transcript:
        return None
    t = session_start(transcript)
    return t if t is not None else time.time()


def taken(sid, rec):
    """sid 대화가 이 저장소 몫(rec)을 이미 받았나."""
    d = runlog.session_dir("handoff-seen", sid)
    try:
        with open(os.path.join(d, TAKEN), encoding="utf-8") as f:
            return f.read() == repr(rec["at"])
    except (OSError, TypeError):
        return False


def take(sid, at):
    """sid 대화가 at에 남은 저장소 몫을 받았다고 남긴다. 실패는 넘긴다 — 한 번 더 받을 뿐이다."""
    d = runlog.session_dir("handoff-seen", sid)
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(os.path.join(d, TAKEN), "w", encoding="utf-8") as f:
            f.write(repr(at))
    except (OSError, TypeError):
        pass
