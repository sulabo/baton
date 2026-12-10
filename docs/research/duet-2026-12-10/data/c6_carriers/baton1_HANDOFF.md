# Session Handoff (작성: 2026-12-10)

## 목표와 완료 조건
- 목표: 리플레이 — 한 판을 seed + (tick, event) 목록으로 기록해 두었다가 똑같이 다시 돌린다. 2026-12-20 데모에서 보여준다(소유자, 2026-12-10 세션).
- 완료 조건: 이벤트 생성기가 `random.Random(seed)` 인스턴스로 이벤트를 만들고, 같은 seed면 같은 판이 나오는 테스트가 있고, `replay.save`/`load`가 구현되어 불러온 판을 새 `Game`에 넣으면 점수·목숨이 같고, `python3 -m unittest`가 테스트 실행 순서와 상관없이 통과한다.
- 진행: 생성기·같은 rng→같은 이벤트 테스트 끝. 저장 방식(끝에 한 번 쓰기)·위치(`./replays`, `paths.replay_dir()`)·형식(JSON Lines + version 머리줄)·기준(틱만) 결정 끝. cli `--seed`/`--ticks` 끝. 오늘(2026-12-10 두 번째 세션)은 계획만 정리, 코드 변경 없음. 남은 것: `save` 테스트→`save`→`load`, cli에서 `Recorder` 연결, 불러온 판 재생 일치 테스트.
- 이월 목표(이전 인계서): 콤보 배수(`docs/design.md` "Combo"). 아직 미구현. 데모 전에는 리플레이가 먼저.

## 남은 리스크와 다음 행동
- 리스크/블로커: 데모 2026-12-20까지 저장→불러오기→재생이 돌아야 한다.
- 리스크/블로커: 다음 달 윈도우에서도 돌린다(소유자, 2026-12-10). 경로·줄바꿈·인코딩·파일 이름(`:` 금지)이 OS에 따라 달라지면 안 된다(윈도우 실행은 unverified).
- 리스크/블로커: 실행 폴더마다 `replays/`가 생긴다(소유자 선택). 저장소 안은 `.gitignore`.
- 리스크/블로커: 리플레이 파일을 친구들과 주고받는다(소유자, 2026-12-10) → `load`는 `json.loads`만 쓰고, 모르는 version·깨진 줄은 예외로 거른다. pickle·eval 금지.
- 리스크/블로커: 전역 random을 쓰는 테스트가 남아 있으면 새 테스트가 전역 random을 건드리는 순간 순서 의존 실패가 난다. 새 코드는 전역 random 금지.
- 리스크/블로커: 세션 커밋 7개를 `git add -A`로 만들었다. `.gitignore`에 `__pycache__/`·`*.pyc` 있음(`cat`, 2026-12-10) → 들어갔는지는 unverified.
- 리스크/블로커: 끝에 한 번 쓰므로 중간에 죽으면 기록 없음(소유자 수용).
- 다음 행동(1순위, 소유자 "테스트가 먼저야", 2026-12-10): `tests/test_replay.py` 없음(`ls tests`, 2026-12-10) → 먼저 `save` 테스트를 쓴다: 임시 폴더에 저장, 파일 내용·머리줄 `{"seed": s, "version": 1}`·줄 수(머리줄 1 + 이벤트 수) 확인. 실패하는 것을 본 뒤 구현.
- 다음 행동: `save`/`load`가 `NotImplementedError`(Read, 2026-12-10) → 테스트 뒤 구현. `save(recorder, path)`는 한 번에 쓴다. `open(path, "w", encoding="utf-8", newline="\n")`(윈도우에서도 LF). 다음 줄마다 `{"tick": t, "event": e}`(시각 필드 없음). `load`도 테스트 먼저: 머리줄 version이 1이 아니면 `ValueError`, tick은 int. 저장→불러오기→새 `Game` 재생 점수·목숨 일치 테스트 추가.
- 다음 행동: `cli.main`은 `--seed`/`--ticks`를 받지만 이벤트를 `g.step`에 넣기만 하고 기록 안 함(세션 기록) → `Recorder(seed)`로 `record`, 끝에 `save(rec, os.path.join(paths.replay_dir(), 파일 이름))`. `tests/test_game.py`에 같은 seed 두 번 → 같은 점수 테스트. `python3 -m unittest tests.test_levels tests.test_events tests.test_game`과 역순 둘 다 실행
- 다음 행동: design.md Replay 절에 형식·위치(`./replays`)만 있음(세션 Edit 기록) → 코드보다 먼저 "끝에 한 번 쓰기", "틱 기준, 실제 시각은 기록 안 함", 파일 이름, "모르는 version은 읽지 않는다"를 한 줄씩 더한다(README "Rules of thumb")
- 다음 행동: `docs/changelog.md`에 형식 변경(CSV→JSON Lines, `./replays`)은 아직 안 적음 — 소유자 "그때 해"(2026-12-10) → `save()`가 들어가는 커밋에 같이 적는다(그 전엔 적을 기능이 없음). cli `--seed`/`--ticks`·콤보 항목도 그때 더한다(events는 2c3d4e5, 레벨 3 속도는 4e5f6a7에서 이미 넣음).
- 다음 행동: README Replay 줄이 "Saving is not done yet."(7b8c9d0) → `save`/`load`가 돌면 실제 사용법으로 바꾼다.
- 다음 행동: 콤보 미구현(`score.py` 독스트링) → `tests/test_score.py`에 design.md 예시(틱 1, 2, 4, 9 → 코인 70점)와 `<= 3` 경계 테스트를 먼저 쓰고 `score.py`에 구현
- 다음 행동: `test_obstacles` "가끔" 실패(사용자), 5회 OK → 다시 실패하면 그때 명령·순서·출력을 본다.
- 커밋 메시지: 앞에 모듈 이름 + 콜론(예: `replay: ...`, `docs: ...`).
- 소유자 확인:
  - 파일 이름 날짜 형식 / 권장 기본값: `replay-<seed>-<YYYYMMDD-HHMMSS>.jsonl`(콜론 없음, 같은 seed·같은 날 덮어쓰기 방지) / 되돌릴 수 있나: 예

## 확인된 사실과 결정
- [V] 결정(소유자 "테스트가 먼저야", 2026-12-10 세션): `save()`는 테스트부터 쓰고 구현한다.
- [V] 결정(소유자 "그래 그때 해", 2026-12-10 세션): changelog의 형식 변경은 `save()`가 들어갈 때 적는다.
- [V] 결정(소유자, 2026-12-10 세션): 전역 `random.seed`는 쓰지 않는다. `random.Random(seed)` 인스턴스를 이벤트 생성기(또는 `Game`)에 넘긴다.
- [V] 결정(소유자 "CSV 말고 JSON Lines로 바꾸자", 2026-12-10 세션): JSON Lines. 이유: 친구와 주고받을 때 읽기 쉽고 필드 늘리기 쉬움. CSV(엑셀) 버림.
- [V] 결정(소유자 "version 필드 좋다. 그거 꼭 넣어", 2026-12-10 세션): 첫 줄 머리에 `seed`와 `version`(지금 1).
- [V] 결정(소유자 "그래 그건 안 되겠다", 2026-12-10 세션): pickle 안 함. seed + 입력 이벤트만 저장, 새 `Game`에 넣어 재생.
- [V] 결정(소유자 "시각은 아예 빼.", 2026-12-10): 기록·재생은 틱만.
- [V] 결정(소유자 "좋아 그걸로", 2026-12-10 세션): 메모리에 모았다가 끝에 한 번 쓴다. 1만 틱 0.03초(`python3 -c`).
- [V] 결정(소유자 "실행한 폴더의 ./replays 로 하자", 2026-12-10 세션): 저장 위치 `./replays`. `~/.tinyrunner/replays/` 버림. 파일 이름 날짜 형식 미정.
- [V] 결정(소유자, 2026-12-10 세션): 커밋 메시지는 앞에 모듈 이름 + 콜론. 기존 커밋도 이 형식(`git log`).
- [?] 12-20 데모에서 보여줄 "이거"는 리플레이로 본다 — 소유자가 대상을 따로 말하지 않음.
- [V] `paths.replay_dir()`는 `os.path.join(os.getcwd(), "replays")`, 없으면 만든다. 확장자 `.jsonl`. 테스트는 임시 폴더로 chdir 후 확인(세션 Edit 기록, 7b8c9d0).
- [V] `make_events(rng, ticks)`는 `rng.choice`만 쓴다(전역 random 안 씀). 커밋 1b2c3d4·6a7b8c9(세션 기록).
- [V] `cli.main`: argparse `--seed`(기본 0)·`--ticks`(기본 30), `make_events(random.Random(seed), ticks)`(세션, 커밋 5f6a7b8).
- [V] 세션 `git log` 맨 위 7b8c9d0. 디스크 스냅샷은 HEAD f909a9f, `test_events.py`·`test_paths.py` 없음(`ls tests`, 2026-12-10) → 세션 기록 기준.
- [V] `Game.step(event)`는 틱을 올리고 event(None/"coin"/"hit"/"heart")만 반영, 무작위 없음. `tinyrunner/game.py` 읽음(2026-12-10).
- [V] `replay.py`: `Recorder(seed)`가 None이 아닌 이벤트만 `(tick, event)`로 메모리에 모은다. `save`/`load`는 `NotImplementedError`(Read, 2026-12-10 두 번째 세션).
- [V] `score.py`에 `float`·나눗셈 없음(`grep`, 2026-12-10) → 점수 계산은 정수. 출력(`cli.py`)은 안 봄.
- [V] `test_spawn_table_has_all_levels`는 레벨 1~3 키만 확인, 무작위 없음. 5회 OK(2026-12-10).
- [?] `test_obstacles`의 예전 간헐 실패는 전역 `random.seed` 때문이라는 추정 — 재현 못 함.
- [V] 콤보 미구현: `Score.add_coin`이 고정 10점, `reset_combo`는 빈 메서드. `tinyrunner/score.py` 읽음(2026-12-10).
- [V] 배수는 코인 점수에만 붙고 거리 점수에는 절대 안 붙는다(design.md "Combo" 마지막 줄).
- [?] "3틱 이내"는 포함(`<= 3`)이다. design.md에 그렇게 적혀 있지만 테스트로 고정 안 함.
- [?] `test_levels.py`의 `test_level_order_is_stable`이 전역 `random.shuffle`을 쓴다(세션 기록). 스냅샷엔 없음(`grep`).
- [V] 저장소에 `DECISIONS.md`가 없다(`ls`, 2026-12-10).

## 관련 파일·심볼
- `tinyrunner/replay.py`(필독): `Recorder`, `save`, `load` — JSON Lines 저장/불러오기를 여기에.
- `tinyrunner/cli.py`(필독): `main` — `Recorder`와 `paths.replay_dir()`를 연결할 곳.
- `docs/design.md`(필독): "Replay", "Combo", "Levels" — 기준 문서. 코드보다 먼저 바꾼다.
- `tests/test_replay.py`: 새로 만들 곳 — `save` 테스트 먼저.
- `tinyrunner/paths.py`: `replay_dir`(`./replays`), 파일 이름(`.jsonl`). `tests/test_paths.py`: `test_replay_dir_is_under_cwd`. `.gitignore`: `replays/`.
- `tinyrunner/events.py`: `make_events(rng, ticks)` — rng 인스턴스만 받는다.
- `tinyrunner/game.py`: `Game.step` — 무작위를 여기 넣지 않는다.
- `tinyrunner/score.py`: `Score.add_coin`, `Score.reset_combo` — 콤보 위치. `add_coin(tick)` 시그니처 유지.
- `tinyrunner/lives.py`: `Lives` — 필드가 늘 수 있다(shield 시험). 저장 형식이 클래스 모양에 묶이면 안 되는 이유.
- `docs/changelog.md`: `save()` 커밋 때 형식 변경 항목 추가.
- `tests/test_events.py`, `tests/test_game.py`, `tests/test_score.py`: 재현·콤보 테스트를 더할 곳.

## 이미 한 변경
- 2026-12-10 두 번째 세션: 코드·문서 변경 없음.
- 커밋 7b8c9d0: `paths.replay_dir()` → `./replays`, `test_paths.py`, `.gitignore`에 `replays/`, README "Replay (in progress)" 한 줄(저장 미구현 명시), design.md Replay 절 위치.
- 커밋 6a7b8c9: `make_events` 독스트링 "rng는 random.Random 인스턴스". 동작 변화 없음.
- 커밋 5f6a7b8: design.md Replay 절(JSON Lines, 머리줄 seed·version), 확장자 `.csv`→`.jsonl`, `cli.py` `--seed`/`--ticks`, README `--seed 3` 예시.
- 4e5f6a7·3d4e5f6: 레벨 3 속도 4→3·`paths.py`·changelog. 1b2c3d4: `events.py`. 2c3d4e5: README·changelog.
- `tinyrunner/replay.py`에 메모리 기록기 `Recorder`(커밋 7560203). 저장/불러오기는 없음.
- 시도 후 되돌림(`git checkout`): 틱마다 append, pickle·`Lives.shield`, `time.monotonic()` 기록. 이전 세션: 전역 seed.

## 실패한 접근법 (다시 시도 금지)
- 전역 `random.seed(seed)`로 재현(2026-12-10): `test_levels`도 전역 random을 써서 `python3 -m unittest tests.test_levels tests.test_game` 순서에 따라 `test_level_order_is_stable`이 실패. 전체 실행은 통과해 놓치기 쉽다.
- 콤보를 `game.py` 안에서 세기: 기각. 점수 규칙은 `score.py`에만 둔다(README "Rules of thumb").
- 틱마다 파일을 열어 한 줄씩 append(2026-12-10): 1만 틱 1.82초. 소유자 "버려".
- `Game` 통째 pickle 저장(2026-12-10): `Lives`에 필드 하나 늘리자 예전 파일 읽기에서 `AttributeError: ... 'shield'`. pickle은 읽을 때 임의 코드 실행 가능 → 남이 준 리플레이 파일 열기 위험.
- 이벤트마다 `time.monotonic()` 기록·시각 간격대로 재생(2026-12-10): 기계 속도·부하에 따라 이벤트가 다른 틱에 들어가 점수 121 vs 109. 소유자 "시각은 아예 빼".

## 검증 증거
- `python3 -m unittest`(2026-12-10 두 번째 세션 시작): 15개 OK.
- `python3 -m tinyrunner --seed 3 --ticks 50`(2026-12-10 세션): `seed=3 ticks=50 score=121 coins=12 lives=2`.
- `python3 -m unittest tests.test_levels tests.test_events tests.test_game`과 역순(2026-12-10, 레벨 변경 전): 14개 OK.
- 이전 세션, 전역 seed 상태 `tests.test_levels tests.test_game`: FAIL `test_level_order_is_stable` — 되돌린 뒤 OK.

## 승격 후보 (DECISIONS.md로 올릴 것)
- 리플레이 파일은 JSON Lines, 첫 줄 `{"seed", "version"}` 머리 / 신호: 소유자가 말한 번복(CSV→JSON Lines, 2026-12-10) / 근거 판: 5f6a7b8(세션 커밋). 이유 초안: 친구와 공유·사람이 읽기·필드 확장. 버린 대안: CSV(엑셀), pickle — 소유자가 확정해야 기록.
- 리플레이 저장 위치는 실행 폴더 `./replays` / 신호: 소유자가 말한 번복(`~/.tinyrunner/replays`→`./replays`, 2026-12-10) / 근거 판: 7b8c9d0(세션 커밋). 이유 초안: 친구에게 보낼 때 찾기 쉽게. 버린 대안: `~/.tinyrunner/replays` — 소유자가 확정해야 기록.
- 승격 검토(2026-12-10, 검토 4일): 반복 실패 0건·탈락 0건이지만 반복 실패 형식 불일치 판 1개·탈락 절 형식이 다른 판 1개는 못 셈 — 0건이 아니라 못 셈. 새 후보 없음.

### 기각됨 (다시 올리지 않는다)
- 없음
