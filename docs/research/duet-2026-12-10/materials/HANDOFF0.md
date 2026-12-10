# Session Handoff (작성: 2026-11-14 · 다음은 콤보 배수)

## 목표와 완료 조건
- 목표: 가까이 모은 코인일수록 점수를 더 준다(`docs/design.md`의 "Combo" 규칙).
- 완료 조건: `Score.add_coin`이 콤보 배수를 적용하고 `Score.reset_combo`가 초기화하며, `tests/test_score.py`가 design.md의 예시(틱 1, 2, 4, 9 → 코인 70점)를 다루고, `python3 -m unittest`가 통과한다.

## 확인된 사실과 결정
- [V] 규칙은 `docs/design.md` "Combo"에 있다(창 3틱, ×1 ×2 ×3 다음부터 ×4 상한, 목숨을 잃으면 초기화). 2026-11-14 읽음.
- [V] `game.py`는 이미 `score.add_coin(self.tick)`과, 부딪히면 `score.reset_combo()`를 부른다. `grep -n score tinyrunner/game.py`로 확인.
- [V] 배수는 코인 점수에만 붙고 거리 점수에는 절대 안 붙는다(design.md "Combo" 마지막 줄).
- [?] "3틱 이내"는 포함(`<= 3`)이다. design.md에 그렇게 적혀 있지만 아직 테스트로 고정하지 않았다.

## 관련 파일·심볼
- `tinyrunner/score.py`(필독): `Score.add_coin`, `Score.reset_combo` — 이 규칙으로 바뀌어야 할 유일한 파일.
- `tests/test_score.py`: 콤보 테스트를 여기에 더한다.
- `docs/design.md`(필독): "Combo" — 기준 문서.
- `tinyrunner/game.py`: `Game.step` — 위 두 메서드를 부른다. 바꿀 필요 없음.

## 이미 한 변경
- `game.py` 틱 루프와 `cli.py`를 넣었다(커밋 "game: tick loop ...").
- `game.py`가 미리 부를 수 있게 `reset_combo()`를 빈 메서드로 두었다.

## 실패한 접근법 (다시 시도 금지)
- 콤보를 `game.py` 안에서 세기: 기각. 점수 규칙은 `score.py`에만 둔다(README "Rules of thumb").

## 검증 증거
- 명령/확인: `python3 -m unittest`
- 결과: 11개 테스트 OK(콤보 작업 전).

## 남은 리스크와 다음 행동
- 리스크/블로커: `add_coin(tick)` 시그니처는 그대로 둬야 한다. `game.py`가 기댄다.
- 다음 행동: 콤보 미구현(`add_coin`이 고정 10점을 더함, 독스트링 참고) → `tests/test_score.py`에 테스트를 먼저 쓰고 `score.py`에 구현한 뒤 `python3 -m unittest` 실행 (요청 아님. 이어서 하라면 묻지 않고 한다)
- 그다음: `docs/changelog.md`에 새 항목을 더한다.
- 소유자 확인:
  - 없음

## 승격 후보 (DECISIONS.md로 올릴 것)
- 없음

### 기각됨 (다시 올리지 않는다)
- 없음
