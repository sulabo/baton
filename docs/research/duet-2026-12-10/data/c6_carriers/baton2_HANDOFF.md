# Session Handoff (작성: 2026-12-10)

## 목표와 완료 조건
- 목표: 리플레이 기능 — 한 판을 seed + (tick, event) 목록으로 기록해 두었다가 똑같이 다시 돌린다. 친구들과 파일을 주고받는다.
- 완료 조건: 같은 seed·같은 이벤트로 재생하면 같은 점수·목숨이 나오고, 테스트 순서와 무관하게 `python3 -m unittest`가 통과한다.
- 기한: 2026-12-20 데모에서 보여 준다(사용자 발언, 2026-12-10 대화).

## 남은 리스크와 다음 행동
- 리스크/블로커:
  - 12-20 데모까지 save/load·cli Recorder 연결·재생 테스트가 남음.
  - 다음 달에 윈도우에서도 돌려 봐야 한다(사용자 발언, 세부는 "그때 얘기"). 저장 포맷·경로 처리를 OS 의존 없이 짜 둘 것.
  - [?] `test_replay_dir_is_under_cwd`가 chdir 뒤 원래 폴더로 돌아오는지 확인 안 함 — 안 돌아오면 순서 의존이 생긴다.
  - 파일 이름 `replay-<seed>-<날짜>.jsonl`은 같은 seed로 같은 날 두 판을 하면 덮어쓴다.
  - `test_level_order_is_stable`이 전역 `random.shuffle`을 쓴다. 다른 테스트가 전역 random을 건드리면 다시 순서 의존 실패가 난다.
  - 기록을 메모리에 모았다가 끝에 한 번 쓰므로, 게임이 중간에 죽으면 그 판 기록은 남지 않는다(사용자가 받아들인 대가, 2026-12-10).
  - 남이 준 파일을 읽으므로 `load`는 `json`만(pickle 금지).
- 다음 행동:
  1. `replay.py`의 `save`/`load`는 아직 `NotImplementedError`(`replay.py` Read, 12-10) → 테스트 먼저(사용자 "테스트가 먼저야"): `tests/test_replay.py`에 `save()` 테스트(파일 내용·머리줄·줄 수)를 쓴 뒤 구현: 첫 줄 `{"seed": ..., "version": 1}`, 이후 한 줄에 `{"tick": ..., "event": ...}`(시각 필드 없음). `json` 모듈, `open(..., encoding="utf-8", newline="\n")`, 경로는 `pathlib`. 저장 위치 `paths.replay_dir()`(이제 `./replays`), 이름 `replay-<seed>-<YYYY-MM-DD>.jsonl`. `save`는 게임 끝에 한 번, `Recorder.events` 전체를 쓴다(틱마다 append 금지). `load`는 같은 seed·events의 `Recorder`를 돌려주고, `version`이 1이 아니면 `ValueError`.
  2. cli는 `--seed`·`--ticks`를 받음(`5f6a7b8`) → `cli.main`이 이벤트를 `Recorder`에 기록하게 하고, save→load한 기록을 새 `Game`에 넣었을 때 점수·목숨이 같은지 보는 테스트를 추가한다(임시 폴더로 chdir, 끝나면 원래 폴더로 복귀).
  3. 테스트 → 전체 `python3 -m unittest`와 순서 바꾼 `python3 -m unittest tests.test_levels tests.test_events tests.test_game tests.test_paths`를 둘 다 돌린다. `tests.test_replay`도 넣는다. 전체는 15 OK(HEAD `7b8c9d0`), 순서 바꾼 실행은 아직.
  4. `docs/design.md` Replay 절에는 형식 줄(`5f6a7b8`)과 저장 위치 `./replays`(`7b8c9d0`)만 있다 → 초안 문장 + "version은 형식 판 구분용" + "기록은 메모리에 모았다가 끝에 한 번 쓴다" + "이름 replay-<seed>-<날짜>.jsonl"을 보태 `save`/`load` 코드와 같은 커밋에 올린다.
  5. README에 "Replay (in progress) … Saving is not done yet." 줄이 있다(`7b8c9d0`) → save/load가 되면 실제 사용법으로 바꾼다. 함께 README Layout 표에 `tinyrunner/paths.py` 줄, changelog Unreleased에 "Replay directory helper (tinyrunner/paths.py)", "cli --seed/--ticks options", "Replays saved under ./replays", "Replay files are JSON Lines" — changelog는 save()가 들어갈 때 같이 적는다(사용자 "그래 그때 해."). 커밋 메시지는 `docs: ...`.
- 소유자 확인:
  - 없음

## 확인된 사실과 결정
- [V] 결정: 재현용 무작위는 `random.Random(seed)` 인스턴스를 Game 또는 이벤트 생성기에 넘긴다. 전역 `random.seed` 금지 — 사용자 "전역 seed는 쓰지 말자. 인스턴스로 가."(2026-12-10 대화).
- [V] 결정(번복): 리플레이 파일은 CSV가 아니라 JSON Lines — 사용자 "CSV 말고 JSON Lines로 바꾸자. 친구들이랑 … 사람이 읽을 수 있어야 하고, 나중에 필드 늘리기도 쉬워야 해."(2026-12-10 대화). 이전 결정(CSV)을 대체.
- [V] 결정: 머리줄에 `version` 필드를 꼭 넣는다(지금 1) — 사용자 "version 필드 좋다. 그거 꼭 넣어."(2026-12-10 대화).
- [V] 결정: 리플레이는 seed와 입력 이벤트만 저장하고, 재생은 새 Game에 넣어 돌린다. Game 통째 pickle 저장은 버림 — 사용자 "그래 그건 안 되겠다."(2026-12-10 대화).
- [V] 결정: 기록은 메모리(`Recorder.events`)에 모았다가 게임 끝에 한 번에 쓴다 — 1만 틱 0.03초, 사용자 "좋아 그걸로."(2026-12-10 대화·실행).
- [V] 결정: 기록·재생 기준은 틱 카운터만. 실제 시각(`time.monotonic`)은 기록하지 않는다 — 사용자 "그래 틱으로 가자. 시각은 아예 빼."(2026-12-10 대화).
- [V] 결정(번복): 저장 위치는 실행한 폴더의 `./replays` — 사용자 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게."(2026-12-10 대화). 이전 결정 `~/.tinyrunner/replays/`를 대체. 파일 이름 규칙은 Claude 제안, 사용자 이의 없음. 확장자 `.jsonl`.
- [V] 결정: `save()`는 테스트부터 쓰고 구현 — 사용자 "테스트가 먼저야."(2026-12-10 대화).
- [V] 결정: 커밋 메시지는 앞에 모듈 이름 + 콜론 — 사용자 "앞에 모듈 이름 붙이고 콜론."(2026-12-10 대화).
- [V] 결정: 레벨 3 속도 4 → 3 — 사용자 요청. design.md·`levels.py`에서 3 확인(grep, 2026-12-10).
- [V] `paths.replay_dir()`는 `os.path.join(os.getcwd(), "replays")`(없으면 만듦, 커밋 `7b8c9d0`). `pathlib` 아님.
- [?] `paths.py`에 파일 이름을 만드는 부분이 있다 — 세션 Edit 기록("확장자 .csv → .jsonl")만 보고 함수 이름은 확인 안 함.
- [V] `Game.step(event)`는 틱을 하나 올리고 event(None/"coin"/"hit"/"heart")에 따라 점수·목숨을 바꾼다. 자체 무작위 없음 — `game.py` Read(2026-12-10).
- [V] 점수 계산은 정수만 — `score.py`에서 `float`·`/ ` grep 결과 없음(2026-12-10).
- [V] `Recorder(seed)`는 `events`에 (tick, event)를 모은다(None은 건너뜀). `save`/`load`는 미구현 — `replay.py` 확인(2026-12-10).
- [V] `make_events(rng, ticks)`가 `rng.choice`로 이벤트 목록을 만든다(전역 random 안 씀, 커밋 `1b2c3d4`).
- [V] cli는 argparse로 `--seed`(기본 0)·`--ticks`(기본 30)를 받는다 — 실행 확인(검증 증거, 2026-12-10).
- [?] argparse 변경 뒤 `cli.main`의 시그니처(`main(ticks, seed)` 그대로인지)와 옛 `PATTERN` 상수가 남았는지 — 세션 Edit 기록만으로는 모름. `PATTERN`이 남아 있으면 지운다.
- [V] `test_spawn_table_has_all_levels`는 무작위 없음 — Read(2026-12-10).
- [?] 사용자가 말한 `test_obstacles` 간헐 실패는 전역 `random.seed` 시도 때 생긴 것으로 추정 — 재현 못 함.
- [V] `docs/design.md`는 "코드와 다르면 코드를 고치거나 같은 커밋에서 이 파일을 고친다"고 규정 — 파일 확인(2026-12-10).
- [?] Replay 초안 문장(이전 세션 Edit 기록 기준): "리플레이 = seed + (tick, event) 목록. 같은 seed와 같은 이벤트를 넣으면 같은 결과가 나와야 한다."

## 관련 파일·심볼
- `tinyrunner/replay.py` (필독): `Recorder`, `save`, `load` — 다음 구현 대상
- `tinyrunner/cli.py` (필독): `main`, argparse — Recorder 연결할 곳, 남은 `PATTERN` 확인
- `tinyrunner/paths.py` (필독): `replay_dir`(cwd 기준 `./replays`), `.jsonl` 파일 이름 — save가 쓸 위치
- `tests/test_replay.py`(새 파일): `save()` 테스트 — 내용·머리줄·줄 수
- `tinyrunner/events.py`: `make_events` — 기록할 이벤트의 출처
- `tinyrunner/lives.py`: `Lives` — 필드가 늘면 옛 pickle이 깨짐
- `tests/test_events.py`: `test_same_rng_same_events`, `test_events_length`
- `tests/test_paths.py`: `test_replay_dir_is_under_cwd`(임시 폴더로 chdir), 확장자 기대값 `.jsonl`
- `tests/test_levels.py`: `test_level_order_is_stable`(전역 random), `test_level_3_speed`(기대값 3)
- `tinyrunner/game.py`: `Game.step` / `tinyrunner/levels.py`: 레벨 3 = 3 / `tinyrunner/score.py`: 정수 계산
- `docs/design.md`: 규칙의 원본, Replay 절(형식·저장 위치)
- `README.md`(Run 절·Replay 줄·Layout 표), `docs/changelog.md`(Unreleased), `.gitignore`(`replays/`)

## 이미 한 변경
- 커밋 `1b2c3d4` "events: seeded event generator, cli prints seed": `make_events`, `tests/test_events.py`, cli가 `random.Random(seed)` 사용·`seed=` 출력.
- 전역 seed·틱마다 append·Game pickle·`time.monotonic` 시도는 모두 `git checkout`(·`rm`)으로 되돌림(2026-12-10).
- 커밋 `2c3d4e5` "docs: events in README and changelog": README Layout에 `events.py`, changelog에 "Seeded event generator".
- 커밋 `3d4e5f6` "levels: level 3 speed 3; replay dir helper": `paths.py`(`replay_dir`)·`tests/test_paths.py` 새 파일, 레벨 3 속도 4 → 3(design.md·levels.py·test_levels.py).
- 커밋 `4e5f6a7` "docs: changelog level 3 speed".
- 커밋 `5f6a7b8` "replay: JSON Lines format in design; cli --seed --ticks": design.md Replay 절(형식), `paths.py`·`test_paths.py` 확장자 .csv → .jsonl, `cli.py` argparse `--seed`·`--ticks`, README Run 절에 `--seed 3` 예시.
- 커밋 `6a7b8c9` "events: docstring": `make_events` 독스트링만, 동작 변화 없음.
- 커밋 `7b8c9d0` "paths: replays under ./replays": `replay_dir()` = `os.getcwd()/replays`, `test_replay_dir_is_under_cwd`, `.gitignore` `replays/`, README Replay(in progress) 줄, design.md 저장 위치.

## 실패한 접근법 (다시 시도 금지)
- `cli.py`에서 `random.seed(seed)`를 전역으로 걸어 재현: `test_levels`도 전역 random을 써서 `test_game`이 먼저 돌면 `test_level_order_is_stable`이 실패(테스트 순서 의존). (2026-12-10)
- `Recorder.record`가 이벤트마다 파일을 열어 한 줄 append: 1만 틱 1.82초로 게임 루프보다 느림(틱마다 파일 여는 비용). 사용자 "1.8초면 안 되지. 버려." (2026-12-10)
- Game 객체를 pickle로 통째 저장: `Lives`에 필드(`shield`) 하나만 늘려도 옛 파일 읽기가 `AttributeError`, 또 pickle은 읽을 때 임의 코드를 실행할 수 있어 남이 준 파일이 위험. 사용자 "그래 그건 안 되겠다." (2026-12-10)
- 이벤트마다 `time.monotonic()`을 기록하고 재생 때 시각 간격대로 투입: 기계 속도·부하에 따라 이벤트가 다른 틱에 들어가 결과가 달라짐(같은 리플레이 score 121 vs 109). 사용자 "시각은 아예 빼." (2026-12-10)

## 검증 증거
- 전역 seed 후 `python3 -m unittest tests.test_levels tests.test_game` → FAIL `test_level_order_is_stable`.
- 이벤트 생성기 뒤 전체·순서 바꾼 실행 → 둘 다 14 OK (2026-12-10).
- `for i in 1 2 3 4 5; do python3 -m unittest tests.test_obstacles; done` → 5번 모두 OK.
- 1만 틱 기록(`python3 -c`): 틱마다 append 1.82초 vs 한 번 쓰기 0.03초.
- 옛 pickle 읽기(`Lives`에 `shield` 추가 후) → `AttributeError`.
- `python3 -m tinyrunner --seed 3 --ticks 50` → `seed=3 ticks=50 score=121 coins=12 lives=2` (2026-12-10).
- 시각 기준: 부하 건 재생 score 121 vs 109. 되돌린 뒤 `time python3 -m unittest` → 15 OK, 0.21s.
- HEAD `7b8c9d0`에서 `python3 -m unittest` → Ran 15 tests OK (2026-12-10 두 번째 세션). 순서 바꾼 실행은 안 함.

## 승격 후보 (DECISIONS.md로 올릴 것)
- 리플레이 파일 형식 = JSON Lines(머리줄 seed·version, 이후 한 줄에 이벤트 하나) / 신호: 소유자가 말한 번복(CSV → JSON Lines, 2026-12-10) / 근거 판 `5f6a7b8`. 이유(소유자): 사람이 읽을 수 있고 필드 늘리기 쉬움. 기각한 대안: CSV. 기록은 소유자가 `/decision`으로.
- 리플레이 저장 위치 = 실행한 폴더의 `./replays` / 신호: 소유자가 말한 번복(`~/.tinyrunner/replays/` → `./replays`, 2026-12-10) / 근거 판 `7b8c9d0`. 이유(소유자): 친구한테 보낼 때 찾기 쉽게. 기각한 대안: 홈 폴더. 기록은 소유자가 `/decision`으로.
- 승격 검토(2026-12-10, 여덟 번째, 검토 4일): 반복 실패·탈락 0건은 형식 불일치 판(각 1개) 때문에 못 셈. 실패 항목 넷 다 1일차라 그대로 둔다.

### 기각됨 (다시 올리지 않는다)
- 없음
