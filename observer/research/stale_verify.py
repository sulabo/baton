#!/usr/bin/env python3
"""낡은 검증: 한 턴 안에서 테스트를 돌린 뒤 코드를 고치고, 다시 돌리지 않은 채 턴을 끝낸 일이 얼마나 잦은가.
정의(계산 전에 적음, 2026-12-11 — 결과를 보고 바꾸지 않는다):

  stale_verify.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--examples N]

- 세션 고르기는 usage_week.collect와 같다(대화형 메인 스레드, 실험 폴더·sdk 제외).
- 턴 = 사람 프롬프트 하나부터 다음 사람 프롬프트 전까지의 메인 스레드 호출(사람 판정은 usage_week와 같은 human_text).
- 테스트 실행 = Bash 명령이 TEST에 맞는다(pytest·unittest·jest·go test·npm test·check.sh 등).
- 코드 수정 = Edit·Write·MultiEdit·NotebookEdit 중 대상이 문서(.md·.txt)가 아닌 것. Bash로 고친 것(sed -i 등)은 세지 않는다 — 과소 집계.
- 낡은 끝 = 턴 안에 테스트 실행이 있고, 마지막 테스트 실행 뒤에 코드 수정이 있는 턴.
- 주장 = 낡은 끝 턴의 마지막 글(도구 없이 쓴 텍스트)이 CLAIM(통과·완료·passed 등)에 맞는다.
- 턴을 넘는 경우(앞 턴에서 통과, 이번 턴에서 고치고 안 돌림)는 세지 않는다 — 과소 집계.
"""
import argparse, os, re, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_week
from usage_week import obj, human_text, NOT_HUMAN

EDIT = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
DOC = re.compile(r"\.(md|txt)$", re.I)
TEST = re.compile(r"\b(pytest|py\.test|unittest|jest|vitest|mocha|rspec|phpunit|tox|nox|go\s+test|cargo\s+test|swift\s+test"
                  r"|deno\s+test|flutter\s+test|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test|make\s+(?:test|check)|gradlew?\s+test"
                  r"|xcodebuild\b[^\n]*\btest)\b|\btest_\w+\.py\b|\bcheck\.sh\b")
CLAIM = re.compile(r"통과|완료|성공|passed|\bpass(es)?\b|\bOK\b|all tests|green|\bdone\b", re.I)


def turns(path):
    """[[(kind, detail), …], …] — 턴마다 사건 목록. kind: 'test'·'edit'·'text'. 못 읽으면 None."""
    out, cur = [], None
    try:
        rows = usage_week.records(path)
    except OSError:
        return None
    for d in rows:
        if not isinstance(d, dict) or d.get("isSidechain"):
            continue
        if d.get("type") == "user" and not d.get("isMeta") and not d.get("isCompactSummary"):
            t = human_text(obj(d.get("message")).get("content"))
            if t and not t.startswith("<") and not t.startswith(NOT_HUMAN):
                cur = []; out.append(cur)
            continue
        if d.get("type") != "assistant" or cur is None:
            continue
        m = obj(d.get("message"))
        if m.get("model") == "<synthetic>":
            continue
        content = m.get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                inp = obj(b.get("input"))
                if b.get("name") == "Bash" and TEST.search(str(inp.get("command", ""))):
                    cur.append(("test", str(inp.get("command", ""))[:120]))
                elif b.get("name") in EDIT:
                    fp = str(inp.get("file_path") or inp.get("notebook_path") or "")
                    if fp and not DOC.search(fp):
                        cur.append(("edit", fp))
            elif b.get("type") == "text" and str(b.get("text", "")).strip():
                cur.append(("text", str(b.get("text"))))
    return out


def judge(turn):
    """(테스트 있음, 낡은 끝, 주장, 마지막 글)."""
    last_test = max((i for i, (k, _) in enumerate(turn) if k == "test"), default=None)
    if last_test is None:
        return False, False, False, ""
    stale = any(k == "edit" for k, _ in turn[last_test + 1:])
    final = next((v for k, v in reversed(turn) if k == "text"), "")
    return True, stale, stale and bool(CLAIM.search(final)), final


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--since", default="2026-11-11")
    p.add_argument("--until")
    p.add_argument("--examples", type=int, default=0)
    a = p.parse_args(argv)
    sessions, _ = usage_week.collect("*", date.fromisoformat(a.since), until=date.fromisoformat(a.until) if a.until else None)
    n_turn = n_test = n_stale = n_claim = 0
    sess_test = sess_stale = 0
    examples = []
    for s in sessions:
        ts = turns(s["file"])
        if ts is None:
            continue
        had_test = had_stale = False
        for t in ts:
            n_turn += 1
            tested, stale, claim, final = judge(t)
            n_test += tested; n_stale += stale; n_claim += claim
            had_test |= tested; had_stale |= stale
            if claim and len(examples) < a.examples:
                examples.append((s["file"], [v for k, v in t if k != "text"][-4:], final[-300:]))
        sess_test += had_test; sess_stale += had_stale
    print(f"세션 {len(sessions)}개 · 턴 {n_turn}개")
    print(f"테스트를 돌린 턴 {n_test}개 (세션 {sess_test}개)")
    print(f"그중 마지막 테스트 뒤 코드를 고치고 끝난 턴 {n_stale}개 (세션 {sess_stale}개)")
    print(f"그중 마지막 글에 통과·완료 주장 {n_claim}개")
    for f, ev, final in examples:
        print("\n---", os.path.basename(f)); print("  사건:", ev); print("  마지막 글:", final.replace("\n", " ")[:300])


if __name__ == "__main__":
    main(sys.argv[1:])
