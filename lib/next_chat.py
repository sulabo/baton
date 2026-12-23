#!/usr/bin/env python3
"""한 번 눌러 새 대화로 이어 가기 — 물을지, 비워도 되는지를 정하는 쪽. 묻고 /clear하는 쪽은 hooks/next-chat.ts다.

맥락이 문턱(BATON_SPLIT_TOKENS)을 넘어 Stop이 인계서 갱신을 요청할 때 offer가 질문거리를 남긴다. 화면 모듈이 그 턴이 끝난 뒤 take로 꺼내
사용자에게 한 번 묻는다. "새 대화로 이어 가기"를 고르면 모듈이 인계서를 갱신하는 턴을 돌리고, 그 턴의 Stop이 남긴 판정을 ready로 읽는다.
맥락을 지우는 일이라 모르면 비우지 않는 쪽으로 떨어진다: 이 대화가 인계서를 고치지 않았거나, 검사에 걸리거나, 뒤에서 도는 일이 있거나,
판정이 없거나, 판정 뒤에 파일이 또 바뀌었으면 비우지 않는다.

상태: <캐시>/baton/handoff-seen/<sid>/next-chat.json (30일 지나면 Stop의 prune_seen이 폴더째 지운다)
  offered → (take) asked → (begin, "예"를 고른 때) saving → (ready) done. 한 대화에 한 번만 묻는다.
  offered·saving일 때만 Stop이 다시 적는다(note_stop). begin이 앞 판정을 지워, 판정은 늘 저장을 맡긴 뒤의 Stop 것이다.
끄기: BATON_NEXT_CHAT=off. BATON_SPLIT_NOTICE=off나 BATON_HANDOFF_AUTO=off여도 묻지 않는다(인계서 갱신 요청이 없다).
BATON_HANDOFF_INJECT=off여도 묻지 않는다(새 대화의 "이어서"에 인계서가 들어가지 않는다).

  next_chat.py take <sid>            물을 것이 있으면 문구(JSON)를 내고 물은 것으로 적는다. 없으면 아무것도 내지 않는다
  next_chat.py begin <sid>           "예"를 골랐다 — 지금 인계서를 기준으로 잡고 {"ok": true}. 못 적으면 아무것도 내지 않는다(넘어가지 않는다)
  next_chat.py ready <sid>           {"ok": true} 또는 {"ok": false, "why": "<사용자에게 보일 한 줄>"}
  next_chat.py log <sid> <한 일>      관찰 로그에만 남긴다(no·moved·kept) — 실제로 따르는 비율을 세려고
"""
import hashlib, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, i18n, runlog

ACTIONS = ("no", "moved", "kept")
WORK_BUDGET = 1.5  # work_left의 시한(초) — 같은 Stop 훅(시한 10초)이 뒤에 WORK_BUDGET 4초를 또 쓴다


def state_file(sid):
    d = runlog.session_dir("handoff-seen", sid)
    return os.path.join(d, "next-chat.json") if d else None


def load(sid):
    try:
        with open(state_file(sid), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, TypeError, ValueError):
        return {}


def save(sid, d):
    """썼으면 True. 임시 파일에 쓴 뒤 바꿔치기한다(폴더 700·파일 600)."""
    p = state_file(sid)
    if not p:
        return False
    try:
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        tmp = f"{p}.{os.getpid()}.tmp"
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, p)
        return True
    except OSError:
        return False


def digest(path):
    """HANDOFF.md 내용의 해시. 파일이 없으면 빈 글, 못 읽으면 None(모름)."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except FileNotFoundError:
        return ""
    except OSError:
        return None


def body(path):
    """첫 줄(제목·작성일)을 뺀 내용의 해시. 못 읽으면 None."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read().partition(b"\n")[2]).hexdigest()
    except OSError:
        return None


def work_left(sid, data, root):
    """마지막 인계서 저장 뒤에 고친 것 목록(hooks/handoff-check.py work_since_handoff). 모르면 None."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_check_hook", os.path.join(os.path.dirname(HERE), "hooks", "handoff-check.py"))
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        written = max(hook.bash_write_ts(sid, root) or 0, hook.write_ts(sid, root, ".edit_ts") or 0) or None
        work = hook.work_since_handoff(data["transcript_path"], time.monotonic() + WORK_BUDGET, written)
        # Esc로 멈춘 턴에는 Stop이 없다 — 이번 턴에 없으면 앞 턴들의 편집까지 본다. ponytail: 그런 턴의 Bash 쓰기는 못 본다
        return work if work != [] else sorted(hook.edited_since_handoff(data["transcript_path"], written=written))
    except Exception:
        return None


def busy(data):
    """이 대화가 기다리는 일이 있나 — 뒤에서 도는 셸·서브에이전트, 이 대화를 깨울 예약. Stop 입력에 목록이 없으면(옛 Claude Code) 모르니 참."""
    return any(not isinstance(data.get(k), list) or data[k] for k in ("background_tasks", "session_crons"))


def handoff(d):
    return os.path.join(str(d.get("root")), "HANDOFF.md")


def offer(sid, data, band, label, root, lang):
    """물을 거리를 남긴다. 이 대화에서 이미 물었으면 그대로 둔다. band·label: 넘은 문턱(450000, "45만 토큰")."""
    if load(sid).get("state") in (None, "offered"):
        save(sid, {"state": "offered", "band": band, "label": label, "root": root, "lang": lang, "busy": busy(data), "at": time.time()})


def note_stop(sid, data, context, wrote):
    """Stop마다 — 물을 거리가 남았거나 저장을 맡긴 대화만. context(): 지금 맥락 토큰 또는 None. wrote(path, since): 이 대화가 since(초) 뒤에
    그 인계서를 썼나(다른 창이 고친 것을 이 대화가 저장한 것으로 보지 않게)."""
    d = load(sid)
    if d.get("state") == "offered":
        # 미뤄 둔 사이 자동 요약됐으면 다시 문턱을 넘을 때까지 묻지 않는다. 버리면 안 된다 — 문턱은 한 번만 알리므로 offer가 다시 오지 않는다
        d["busy"] = busy(data) or (context() or 0) <= d.get("band", 0)
        # full: 이 대화가 쓰고 그 뒤 한 일이 없는 인계서의 해시. 저장한 뒤 일했거나 모르면 None — ready가 첫 줄만 바뀐 갱신을 믿을지 본다
        path, now = handoff(d), time.time()
        saved = wrote(path, d.get("at", now))
        if saved or d.get("full"):
            d["full"] = None if work_left(sid, data, d.get("root")) != [] else digest(path) if saved else d["full"]
        d["at"] = now
    elif d.get("state") == "saving":
        import handoff_check
        path = handoff(d)
        d.update(busy=busy(data), sha=digest(path), body=body(path), wrote=bool(wrote(path, d["since"])), problems=None)
        if d["sha"]:  # 빈 글이나 한 줄짜리도 걸러야 해서 엄격하게 본다 — 묻는 것은 baton 형식이거나 새로 쓸 때뿐이다
            d["problems"] = handoff_check.check_file(path, strict=True)
    else:
        return
    save(sid, d)


def texts(lang, label, path, saved=False):
    # saved: 질문을 미룬 사이 이미 쓴 인계서 뒤에 한 일이 없다 — 더 적을 것이 없을 수 있는데 ready는 이 턴에 고친 것만 믿어서, 작성일이라도 고치게 한다.
    # 일이 남았으면 이 길을 알려 주지 않는다 — ready가 거절해 한 번뿐인 질문이 헛되이 끝난다
    if lang == "ko":
        return {"question": f"대화가 {label}을 넘었어요. 인계서를 저장하고 새 대화로 이어 갈까요?",
                "header": "새 대화", "yes": "새 대화로 이어 가기", "no": "지금은 안 함",
                "prompt": f"인계서({path})를 지금 상태로 갱신해 줘. 곧 새 대화에서 이어 갈 거라, 아직 안 적은 결정과 다음 할 일도 적어 줘. "
                          + ("더 적을 것이 없으면 첫 줄의 작성일만 오늘 날짜와 지금 시각(HH:MM)으로 바꿔 줘. " if saved else "") +
                          "서브에이전트에 맡기지 말고 직접 고치고, 다른 일이나 커밋은 하지 마.",
                "resume": "이어서",
                "kept": "그사이 다른 요청이나 알림이 왔거나 쓰던 글이 있어서 대화를 비우지 않았어요. 넘어가려면 /clear를 입력하고 \"이어서\"라고 해 보세요.",
                "failed": "새 대화로 넘어가지 못했어요. /clear를 입력하고 \"이어서\"라고 해 보세요.",
                "lost": "새 대화를 열었지만 이어 가지 못했어요. \"이어서\"라고 해 보세요."}
    return {"question": f"This conversation passed {label}. Save a handoff and continue in a new conversation?",
            "header": "New chat", "yes": "Continue in a new one", "no": "Not now",
            "prompt": f"Update the handoff ({path}) to the current state. I'm about to continue in a new conversation, so include "
                      "decisions and next steps that aren't written down yet. "
                      + ("If nothing is missing, just change the date on its first line to today's date and the current time (HH:MM). " if saved else "") +
                      "Edit it yourself instead of delegating, do nothing else, and don't commit.",
            "resume": "where were we",
            "kept": "Another request or notification came in, or you have a draft, so the conversation was not cleared. To move, type /clear and say "
                    "\"where were we\".",
            "failed": "Couldn't move to a new conversation. Type /clear and say \"where were we\".",
            "lost": "Opened a new conversation but couldn't continue in it. Say \"where were we\"."}


def take(sid):
    """물을 문구(dict) 또는 None. 도는 일이 있으면 남겨 두고 다음 턴 끝에 다시 본다. 물었다고 못 적으면 묻지 않는다(한 번만이라는 약속)."""
    d = load(sid)
    if d.get("state") != "offered" or d.get("busy") is not False or any(
            config.off(k, d.get("root")) for k in ("BATON_NEXT_CHAT", "BATON_HANDOFF_INJECT", "BATON_HANDOFF_AUTO", "BATON_SPLIT_NOTICE")):
        return None
    d["state"] = "asked"
    if not save(sid, d):
        return None
    log(sid, "asked")
    return texts(d.get("lang"), d.get("label"), handoff(d), saved=bool(d.get("full")) and d["full"] == digest(handoff(d)))


def begin(sid):
    """"예"를 골랐다 — 지금 인계서를 기준으로 잡고, 저장을 맡긴 뒤의 Stop만 판정하게 한다. 못 하면 None."""
    d = load(sid)
    before = digest(handoff(d))
    if d.get("state") != "asked" or before is None:
        return None
    d.update(state="saving", before=before, before_body=body(handoff(d)), since=time.time())
    if not save(sid, d):
        return None
    log(sid, "yes")
    return {"ok": True}


def ready(sid):
    """인계서를 갱신한 턴 뒤 — 대화를 비워도 되나. 비우면 안 되면 사용자에게 보일 까닭. 판정은 한 번만 쓴다."""
    d = load(sid)
    if d and not save(sid, {**d, "state": "done"}):
        d = {}
    ko = d.get("lang") == "ko"
    how = "넘어가려면 /clear를 입력하고 \"이어서\"라고 해 보세요." if ko else "To move, type /clear and say \"where were we\"."
    if d.get("state") != "saving" or not d.get("sha") or d["sha"] == d.get("before") or not d.get("wrote") or digest(handoff(d)) != d["sha"]:
        why = "이 대화에서 인계서를 갱신했는지 확인하지 못해서" if ko else "couldn't confirm that this conversation updated the handoff"
    elif d.get("body") == d.get("before_body") and d.get("full") != d["before"]:
        why = "이미 한 일이 인계서에 다 있는지 확인하지 못해서" if ko else "couldn't confirm that the handoff covers all the work"
    elif d.get("problems") != []:
        why = "인계서가 저장 검사를 통과하지 못해서" if ko else "the handoff didn't pass its check"
    elif d.get("busy") is not False:
        why = "뒤에서 도는 작업이 있어서" if ko else "work is still running in the background"
    else:
        return {"ok": True}
    return {"ok": False, "why": f"{why} 대화를 비우지 않았어요. {how}" if ko else f"The conversation was not cleared: {why}. {how}"}


def log(sid, action):
    runlog.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "next_chat", "session_id": sid, "action": action})


def main(argv):
    cmd, sid = (argv + ["", ""])[:2]
    out = {"take": take, "begin": begin, "ready": ready}.get(cmd, lambda _: None)(sid)
    if out:
        print(json.dumps(out, ensure_ascii=False))
    if cmd == "log" and argv[2:3] and argv[2] in ACTIONS and state_file(sid):
        log(sid, argv[2])


if __name__ == "__main__":
    main(sys.argv[1:])
