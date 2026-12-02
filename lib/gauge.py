#!/usr/bin/env python3
"""맥락 게이지 — Claude Code 상태 줄(statusLine)에 지금 대화의 맥락 크기와, 지금 넘기면 호출마다 덜 읽을 토큰 추정을 한 줄로 낸다.

  상태 줄 명령으로 돈다: Claude Code가 상태 JSON을 표준 입력으로 주고, 표준 출력 한 줄이 상태 줄에 보인다.
  켜는 법은 /baton-gauge(lib/gauge_setup.py). 내 상태 줄과 같이 쓰려면 같은 입력을 두 명령에 차례로 준다(REFERENCE.md "Context gauge").

소유자 결정(2026-12-01): "세션은 신선하고 효율적으로, 맥락은 내가 고른다" — 언제 넘길지는 사용자가 고르고, 게이지는 그 판단에 쓸 수만 보인다.
200K 창은 25만 전에 자동 압축되어 맥락 문턱 알림(hooks/split-notice.py)이 울리지 않는다 — 게이지는 그 세션의 창 크기에 대한 %를 보인다.

보이는 것(Claude Code 상태 줄 문서, 2026-12-01 확인):
 - 맥락 %: context_window.used_percentage(입력 토큰만 센다). 없으면(대화 초반 null) current_usage ÷ context_window_size.
 - 맥락 토큰: current_usage의 input + 캐시 쓰기 + 캐시 읽기(split-notice ctx_of와 같은 세 키). /compact 직후 null·0이면 %로 거꾸로 센다.
 - 덜 읽을 토큰(추정): 지금 맥락 − (이 대화 첫 호출 맥락 + 인계서 4천). 지금이 첫 호출 + MIN_GAIN(2만 4천) 이하면 수 대신 "아직 없음".
   observer/research/split_sim.py split_dollars의 끊기 조건(cur > first + handoff + 20_000, handoff=4000)과 같은 수다.
   호출마다 다시 읽는 토큰의 추정일 뿐 돈이 아니다 — 새 대화로 넘기는 데 드는 몫(인계서 쓰기·새 세션 캐시 쓰기)은 빼지 않았다.
 - 비용 문장: 지금 맥락이 CLAIM_MIN(25만) 이상일 때만 "만든 사람의 기록으로는 대개 더 싸다"(split-notice claims_cheaper). 그 아래는 비용을 말하지 않는다.
빠르게: git을 부르지 않는다(언어·끄기는 환경변수와 설정 파일 전역 절만). 기록은 첫 assistant 줄까지만 읽고(HEAD_BYTES 상한),
  첫 호출 맥락은 대화마다 <캐시>/baton/gauge/<sid>/first에 남겨 다음부터 기록을 열지 않는다. 30일 지난 것은 Stop이 지운다(handoff-check prune_seen).
죽지 않는다: 깨진 입력·빠진 값·못 읽는 기록이면 짧은 줄을 내거나 아무것도 내지 않는다. 오류 추적을 내지 않는다.
끄기: BATON_GAUGE=off(환경변수 또는 설정 파일 전역 절) — 아무것도 내지 않는다.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HANDOFF_TOKENS = 4000  # 인계서 몫 — split_sim.py handoff 기본값, split-notice MIN_GAIN(4천 + 여유 2만)의 앞부분
HEAD_BYTES = 4 * 1024 * 1024  # 첫 assistant 줄을 찾을 때 읽는 상한. 넘도록 못 찾으면 "모름"으로 남겨 다시 읽지 않는다
_split = []


def split_mod():
    """hooks/split-notice.py(ctx_of·man·MIN_GAIN·CLAIM_MIN·claims_cheaper). 못 불러오면 None — 그때는 %와 토큰만 낸다."""
    if not _split:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("split_notice", os.path.join(os.path.dirname(HERE), "hooks", "split-notice.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _split.append(mod)
        except Exception:
            _split.append(None)
    return _split[0]


def num(x):
    """숫자면 그 값, 아니면 None(bool·문자열·NaN은 숫자로 치지 않는다)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or x < 0:
        return None
    return x


def current(cw):
    """(맥락 토큰, 맥락 %, 창 크기) — 모르는 값은 None. cw: 입력의 context_window."""
    if not isinstance(cw, dict):
        return None, None, None
    size = num(cw.get("context_window_size"))
    size = int(size) if size else None
    pct = num(cw.get("used_percentage"))
    tokens = None
    u = cw.get("current_usage")
    if isinstance(u, dict):
        parts = [num(u.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
        total = int(sum(p for p in parts if p is not None))
        tokens = total or None  # /compact 직후 0은 "모름" — 0%로 보이면 안 된다
    if pct is None and tokens and size:
        pct = tokens * 100 / size
    if tokens is None and pct is not None and size:
        tokens = int(round(pct * size / 100)) or None  # %만 있고 창 크기도 모르면 %만 보인다
    return tokens, pct, size


def cache_file(sid):
    import runlog
    d = runlog.session_dir("gauge", sid)
    return os.path.join(d, "first") if d else None


def first_ctx(sid, transcript, split):
    """이 대화 첫 호출 맥락(토큰). 모르면 None. 대화마다 캐시에 한 번 남긴다(0 = 상한까지 읽어도 못 찾음)."""
    p = cache_file(sid)
    if p:
        try:
            with open(p, encoding="utf-8") as f:
                v = int(f.read().strip())
            return v or None
        except (OSError, ValueError):
            pass
    if not isinstance(transcript, str) or not split:
        return None
    first, read, size = None, 0, 0
    try:
        with open(transcript, encoding="utf-8", errors="ignore") as f:
            size = os.fstat(f.fileno()).st_size
            for ln in f:
                read += len(ln)
                r = split.ctx_of(ln)
                if r:
                    first = r
                    break
                if read > HEAD_BYTES:
                    break
    except OSError:
        return None
    if first is None and read <= HEAD_BYTES:
        return None  # 아직 첫 응답 전 — 남기지 않고 다음에 다시 본다
    if p:
        try:
            os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(str(first or 0))
        except OSError:
            pass
    return first


def tok(lang, n, split):
    """토큰 수를 말로 — 한국어는 split-notice man()("31만"), 영어는 K(백만 이상 창 크기는 M)."""
    if lang == "ko":
        return split.man(n) if split else f"{n:,}"
    if n >= 1_000_000 and n % 100_000 == 0:
        return f"{n / 1_000_000:g}M"
    return f"{n // 1000}K" if n >= 1000 else str(n)


def line(data, lang):
    """상태 줄 한 줄. 말할 것이 없으면(입력이 상태 JSON이 아님) 빈 문자열."""
    if not isinstance(data, dict):
        return ""
    ko = lang == "ko"
    tokens, pct, size = current(data.get("context_window"))
    if tokens is None:
        if pct is not None:
            return f"[baton] {'맥락' if ko else 'context'} {pct:.0f}%"
        return "[baton] 맥락: 첫 응답 전" if ko else "[baton] context: before the first reply"
    split = split_mod()
    unit = "토큰" if ko else "tokens"
    head = f"[baton] {'맥락' if ko else 'context'} "
    if pct is not None and size:
        head += f"{pct:.0f}% ({tok(lang, tokens, split)}/{tok(lang, size, split)} {unit})"
    elif pct is not None:
        head += f"{pct:.0f}% ({tok(lang, tokens, split)} {unit})"
    else:
        head += f"{tok(lang, tokens, split)} {unit}"
    sid = data.get("session_id")
    first = first_ctx(sid, data.get("transcript_path"), split) if split else None
    if not first:
        return head  # 첫 호출을 모르면 추정을 내지 않는다
    if tokens <= first + split.MIN_GAIN:
        return head + (" · 지금 넘겨도 아직 줄 것 없음" if ko else " · nothing to gain from a handoff yet")
    gain = tokens - (first + HANDOFF_TOKENS)
    out = head + (f" · 지금 넘기면 호출마다 약 {tok(lang, gain, split)} 덜 읽음 (추정)" if ko else
                  f" · hand off now: ~{tok(lang, gain, split)} fewer tokens per call (est.)")
    if split.claims_cheaper(tokens):
        out += (" · 만든 사람의 기록으론 이 크기부터 새 대화가 대개 더 쌈" if ko else
                " · by a recount of the author's sessions, a new conversation is usually cheaper from this size")
    return out


def main():
    try:
        import config
        if config.get("BATON_GAUGE").strip().lower() in ("off", "0", "false", "no"):
            return
        raw = sys.stdin.read()
        try:
            data = json.loads(raw)
        except ValueError:
            return
        import i18n
        out = line(data, i18n.lang())  # 저장소 절은 안 본다 — 저장소 키가 git을 부른다(config.repo_key)
        if out:
            sys.stdout.write(out + "\n")
            sys.stdout.flush()
    except Exception:
        return  # 상태 줄에 오류 추적을 내지 않는다


if __name__ == "__main__":
    main()
