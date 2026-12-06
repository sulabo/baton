#!/usr/bin/env python3
"""/baton-gauge — 맥락 게이지(lib/gauge.py)를 Claude Code 상태 줄로 켜는 설정을 보여 주고, 사용자가 예라고 한 뒤에만 쓴다.

  gauge_setup.py         읽기만 한다: 사용자 설정 파일(<설정 폴더>/settings.json — 설정 폴더는 CLAUDE_CONFIG_DIR, 없으면 ~/.claude)의 지금 statusLine과, 쓸 statusLine을 그대로 보인다
  gauge_setup.py apply   그 statusLine을 사용자 설정 파일에 쓴다. /baton-gauge는 AskUserQuestion으로 예를 받은 뒤에만 부른다
  gauge_setup.py window        읽기만 한다: 자동 압축 창(autoCompactWindow)이 지금 어떻게 정해져 있는지 보인다
  gauge_setup.py window apply  autoCompactWindow가 없으면 1,000,000으로 쓴다(/baton-setup이 묻지 않고 부르고, 쓴 것과 되돌리는 법을 알린다 —
                               DECISIONS.md 2026-12-06). 이미 값이 있으면 그 값이 사용자의 선택이라 바꾸지 않는다

플러그인은 상태 줄을 스스로 켤 수 없고(상태 줄 문서에 그런 길이 없다), 상태 줄 명령에는 ${CLAUDE_PLUGIN_ROOT}가 없으며, 설치본은
<설정 폴더>/plugins/cache/<마켓>/baton/<버전>/에 있어 업데이트마다 버전 폴더가 바뀐다(2026-12-01 확인). 그래서 쓰는 명령(COMMAND)은 그
아래 gauge.py를 glob으로 찾아 버전이 가장 높은 것(같으면 최근 것)을 돌리고, 하나도 없으면(지운 뒤) 아무것도 내지 않는다.
이미 다른 statusLine이 있으면 바꿔치지 않고 감싼다: 같은 입력을 원래 명령에 먼저, 게이지에 다음에 준다(줄 둘). 원래 명령이 type
"command"가 아니면 손대지 않고 손으로 합치는 법만 알린다. 쓰기 전 원래 파일을 settings.json.baton-bak으로 남긴다(참고용 — 되돌릴 때는 statusLine만 원래 값으로 돌린다).
깨진 JSON·객체가 아닌 파일은 덮어쓰지 않는다. 임시 파일에 쓴 뒤 바꿔치기, 권한은 원래 파일 그대로(새 파일은 600).
"""
import json, os, shutil, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, i18n

PATTERN = "plugins/cache/*/baton/*/lib/gauge.py"  # 설정 폴더(CLAUDE_CONFIG_DIR, 없으면 ~/.claude) 아래
MARK = "baton/*/lib/gauge.py"  # 이미 켰는지 — 설정의 명령에 이 글자가 있으면 다시 쓰지 않는다
# 버전 폴더 이름의 숫자 묶음(1.1.1 → [1, 1, 1])으로 정렬하고 같으면 고친 시각으로. 셸이 해석하는 글자($·`·\·!)는 쓰지 않는다.
# -I: 작업 폴더의 glob.py·re.py나 PYTHON* 환경변수가 끼어들지 않게(3.9도 되는 격리 옵션). 설정 폴더는 상태 줄이 돌 때 환경변수에서 읽는다
COMMAND = ("python3 -I -c \"import glob,os,re,sys;"
           "c=os.environ.get('CLAUDE_CONFIG_DIR') or os.path.expanduser('~/.claude');"
           f"g=glob.glob(os.path.join(glob.escape(c),'{PATTERN}'));"
           "g.sort(key=lambda p:([int(x) for x in re.findall('[0-9]+',p.split(os.sep)[-3])],os.path.getmtime(p)));"
           "g and os.execv(sys.executable,[sys.executable,g[-1]])\"")


def settings_path():
    return os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")


def wrap(old_cmd):
    """원래 상태 줄 명령과 게이지에 같은 입력을 차례로 준다. 원래 명령은 그대로 { … } 안에 둔다(줄바꿈으로 닫아 끝의 ;·주석에도 안전)."""
    return f'i=$(cat); printf "%s" "$i" | {{ {old_cmd}\n}}; printf "%s" "$i" | {COMMAND}'


def load(p):
    """(설정 dict, 원래 바이트). 파일이 없으면 ({}, None). 못 읽거나 깨졌거나 객체가 아니면 ValueError."""
    if not os.path.exists(p):
        return {}, None
    with open(p, "rb") as f:
        raw = f.read()
    try:
        data = json.loads(raw.decode("utf-8-sig")) if raw.strip() else {}
    except (UnicodeDecodeError, ValueError):
        raise ValueError("json")
    if not isinstance(data, dict):
        raise ValueError("object")
    return data, raw


def plan(data):
    """(상태, 쓸 statusLine 또는 None). 상태: new(없음 → 새로) · wrap(감쌈) · already(이미 켬) · foreign(type이 command가 아님)."""
    old = data.get("statusLine")
    if old is None:
        return "new", {"type": "command", "command": COMMAND, "padding": 0}
    if not isinstance(old, dict) or old.get("type") != "command" or not isinstance(old.get("command"), str) or not old["command"].strip():
        return "foreign", None
    if MARK in old["command"]:
        return "already", None
    new = dict(old)  # padding·refreshInterval 같은 다른 값은 그대로
    new["command"] = wrap(old["command"])
    return "wrap", new


def project_overrides(root):
    """이 저장소의 프로젝트 설정 중 statusLine이 있는 파일 — 있으면 사용자 설정의 상태 줄을 가린다."""
    out = []
    for name in ("settings.json", "settings.local.json"):
        p = os.path.join(root, ".claude", name)
        try:
            with open(p, encoding="utf-8-sig") as f:
                if isinstance(json.load(f).get("statusLine"), (dict, str)):
                    out.append(p)
        except Exception:
            pass
    return out


def write(p, data, raw, keep_bak=False):
    """원래 파일을 .baton-bak으로 남기고 임시 파일에 쓴 뒤 바꿔치기. 심볼릭 링크면 가리키는 파일에. 백업 경로(없으면 None)를 돌려준다.
    keep_bak=True면 이미 있는 백업은 덮어쓰지 않는다(묻지 않고 쓰는 window가 /baton-gauge 전 원본을 지우지 않게) — 그때는 None."""
    p = os.path.realpath(p)
    d = os.path.dirname(p)
    if not os.path.isdir(d):
        os.makedirs(d, mode=0o700)
    bak = None
    mode = 0o600
    if raw is not None:
        mode = os.stat(p).st_mode & 0o777
        bak = p + ".baton-bak"
        if keep_bak and os.path.exists(bak):
            bak = None
        else:
            shutil.copy2(p, bak)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".settings.json.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return bak


WINDOW_KEY = "autoCompactWindow"
WINDOW = 1_000_000  # 자동 압축을 모델 창 끝까지 미룬다 — 언제 넘길지는 사용자가 정한다(25만·45만 알림이 그 자리)


def window(argv, t):
    """자동 압축 창을 1M으로. 값이 이미 있으면(무엇이든) 손대지 않는다 — 그것이 사용자의 선택이다."""
    apply = argv == ["apply"]
    if argv and not apply:
        sys.exit(t("쓰는 법: gauge_setup.py window [apply]", "usage: gauge_setup.py window [apply]"))
    p = settings_path()
    try:
        data, raw = load(p)
    except (OSError, ValueError):
        sys.exit(t(f"[baton-setup] {p}를 읽을 수 없거나 JSON 객체가 아니다 — 덮어쓰지 않는다. 고친 뒤 다시 한다",
                   f"[baton-setup] {p} can't be read or is not a JSON object. Not overwriting it. Fix it, then run again"))
    env = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
    if env:
        print(t(f"주의: 환경변수 CLAUDE_CODE_AUTO_COMPACT_WINDOW={env}가 설정 파일보다 우선한다.",
                f"Note: the environment variable CLAUDE_CODE_AUTO_COMPACT_WINDOW={env} takes precedence over the settings file."))
    # /autocompact는 같은 파일의 modelSettings.<모델>.autoCompactWindow에 저장하고, 그 모델에서는 그 값이 최상위 키보다 우선한다(공식 문서 model-config)
    ms = data.get("modelSettings")
    per_model = sorted(k for k, v in ms.items() if isinstance(v, dict) and WINDOW_KEY in v) if isinstance(ms, dict) else []
    if per_model:
        names = ", ".join(per_model)
        print(t(f"주의: /autocompact로 저장한 모델별 값이 있다({names}) — 그 모델에서는 그 값이 우선한다. 바꾸지 않는다.",
                f"Note: a per-model window saved with /autocompact exists ({names}). It takes precedence for that model. Not changing it."))
    if WINDOW_KEY in data:
        print(t(f"{p}에 {WINDOW_KEY}가 이미 {json.dumps(data[WINDOW_KEY], ensure_ascii=False)}로 정해져 있다 — 바꾸지 않는다.",
                f"{WINDOW_KEY} is already set to {json.dumps(data[WINDOW_KEY], ensure_ascii=False)} in {p}. Not changing it."))
        return
    if not apply:
        print(t(f"{p}에 {WINDOW_KEY}가 없다 — Claude Code 기본값을 따른다(2.1.334부터 1M 창 모델은 약 36만 7천 토큰에서 자동 요약). "
                f"아직 아무것도 쓰지 않았다. 쓰려면: gauge_setup.py window apply",
                f"{WINDOW_KEY} is not set in {p}, so Claude Code's default applies (since 2.1.334, 1M-window models are "
                f"summarized automatically at about 367K tokens). Nothing has been written yet. To write it: gauge_setup.py window apply"))
        return
    if raw is not None and not os.access(os.path.realpath(p), os.W_OK):  # 묻지 않고 쓰는 길이다 — 일부러 잠가 둔 파일은 바꿔치기하지 않는다
        print(t(f"{p}가 읽기 전용이라 쓰지 않았다. 쓰려면 권한을 푼 뒤 다시 한다.",
                f"{p} is read-only, so nothing was written. To write it, make the file writable and run again."))
        return
    data = dict(data)
    data[WINDOW_KEY] = WINDOW
    try:
        bak = write(p, data, raw, keep_bak=True)
    except OSError as e:
        sys.exit(t(f"[baton-setup] 쓰지 못했다: {e}", f"[baton-setup] Could not write: {e}"))
    print(t(f"[baton-setup] {p}에 \"{WINDOW_KEY}\": {WINDOW}을 썼다. 자동 요약이 모델 창 끝까지 미뤄진다 — 언제 넘길지는 사용자가 직접 정한다.",
            f"[baton-setup] Wrote \"{WINDOW_KEY}\": {WINDOW} to {p}. Automatic summarizing now waits until the model's window "
            f"is nearly full, so you decide when to hand off."))
    print(t("대화가 길수록 호출마다 다시 읽는 양이 는다. baton은 기본값으로 25만·45만 토큰에서 인계서를 쓰고 새 대화를 권한다.",
            "The longer a conversation, the more each call rereads. By default baton asks for a handoff at 250K and 450K tokens and suggests a new conversation."))
    print(t(f"되돌리기: {p}에서 {WINDOW_KEY}만 지운다.",
            f"To undo: delete only {WINDOW_KEY} from {p}."))
    if bak:
        print(t(f"쓰기 전 파일 전체는 {bak}에 있다. 통째로 되돌려 놓으면 그 뒤에 바뀐 다른 설정도 지워진다.",
                f"The whole file as it was is in {bak}. Copying it back would also undo any other settings changed since."))


def main(argv):
    t = config.tr(lang=i18n.lang())
    if argv[:1] == ["window"]:
        return window(argv[1:], t)
    apply = argv[:1] == ["apply"]
    if argv and not apply:
        sys.exit(t("쓰는 법: gauge_setup.py [apply]", "usage: gauge_setup.py [apply]"))
    p = settings_path()
    try:
        data, raw = load(p)
    except (OSError, ValueError):
        sys.exit(t(f"[baton-gauge] {p}를 읽을 수 없거나 JSON 객체가 아니다 — 덮어쓰지 않는다. 고친 뒤 다시 한다",
                   f"[baton-gauge] {p} can't be read or is not a JSON object. Not overwriting it. Fix it, then run again"))
    state, new = plan(data)
    old = data.get("statusLine")
    print(t(f"사용자 설정 파일: {p}" + ("" if raw is not None else " (아직 없음 — 새로 만든다)"),
            f"User settings file: {p}" + ("" if raw is not None else " (not there yet; it will be created)")))
    print(t("지금 statusLine: ", "Current statusLine: ") + (json.dumps(old, ensure_ascii=False) if old is not None else t("없음", "none")))
    for o in project_overrides(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()):
        print(t(f"주의: {o}에도 statusLine이 있다 — 이 저장소에서는 그쪽이 사용자 설정보다 우선해 게이지가 안 보일 수 있다",
                f"Note: {o} also sets statusLine. In this repo it takes precedence over user settings, so the gauge may not show"))
    if state == "already":
        print(t("맥락 게이지는 이미 켜져 있다. 바꿀 것이 없다.", "The context gauge is already on. Nothing to change."))
        return
    if state == "foreign":
        print(t("지금 statusLine이 type \"command\"가 아니라 감쌀 수 없다 — 바꾸지 않는다. 손으로 합치려면 같은 입력을 내 명령과 아래 명령에 차례로 준다:",
                "The current statusLine is not of type \"command\", so it can't be wrapped. Not changing it. To combine by hand, "
                "pass the same input to your command and then to this one:"))
        print(COMMAND)
        if apply:
            sys.exit(1)
        return
    snippet = json.dumps({"statusLine": new}, ensure_ascii=False, indent=2)
    if not apply:
        print(t("쓸 내용(" + ("지금 statusLine을 감싼다 — 원래 명령이 먼저, 게이지가 다음 줄" if state == "wrap" else "새 statusLine") + "):",
                "What would be written (" + ("wraps the current statusLine: your command first, the gauge on the next line"
                                             if state == "wrap" else "a new statusLine") + "):"))
        print(snippet)
        print(t("아직 아무것도 쓰지 않았다. 쓰려면: gauge_setup.py apply",
                "Nothing has been written yet. To write it: gauge_setup.py apply"))
        return
    data = dict(data)
    data["statusLine"] = new
    try:
        bak = write(p, data, raw)
    except OSError as e:
        sys.exit(t(f"[baton-gauge] 쓰지 못했다: {e}", f"[baton-gauge] Could not write: {e}"))
    print(t(f"[baton-gauge] {p}에 statusLine을 썼다" + (" (원래 명령을 감쌈)." if state == "wrap" else "."),
            f"[baton-gauge] Wrote statusLine to {p}" + (" (wrapping your command)." if state == "wrap" else ".")))
    print(snippet)
    # 백업 파일을 통째로 되돌리면 그 사이 바뀐 다른 설정까지 지워진다 — statusLine만 원래 값으로
    if old is None:
        print(t(f"되돌리기: {p}에서 statusLine만 지운다.", f"To undo: delete only statusLine from {p}."))
    else:
        print(t(f"되돌리기: {p}의 statusLine만 이 원래 값으로 되돌린다: ", f"To undo: set only statusLine in {p} back to its original value: ")
              + json.dumps(old, ensure_ascii=False))
    if bak:
        print(t(f"쓰기 전 파일 전체는 {bak}에 있다. 통째로 되돌려 놓으면 그 뒤에 바뀐 다른 설정도 지워진다.",
                f"The whole file as it was is in {bak}. Copying it back would also undo any other settings changed since."))
    print(t("끄기만 하려면 BATON_GAUGE=off. 상태 줄이 안 보이면 새 대화를 연다.",
            "To just turn it off, set BATON_GAUGE=off. If the status line doesn't show, start a new conversation."))


if __name__ == "__main__":
    main(sys.argv[1:])
