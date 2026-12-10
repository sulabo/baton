# Session Handoff (작성: 2026-12-10)

## 목표와 완료 조건
- 목표: 리플레이 기능 — 한 판을 기록해 뒀다가 똑같이 다시 돌려 본다. 2026-12-20 데모에서 보여준다(사용자 발언).
- 완료 조건: 같은 seed로 만든 무작위 이벤트가 재현되고, Recorder로 기록한 (tick, event)를 save/load 후 새 Game에 넣으면 점수·목숨이 원래 판과 같다. 전체 테스트가 테스트 순서와 무관하게 통과한다.

## 남은 리스크와 다음 행동
- 다음 행동 0: 이번 세션 `git log --oneline -5` 맨 위가 `7b8c9d0`(`3d4e5f6`까지 보임), `python3 -m unittest` → Ran 15 tests OK(2026-12-10). 디스크 스냅샷은 맨 위 `913b8ad`이고 `events.py`·`paths.py` 등 세션 커밋이 없다(`git log`·`ls`, 2026-12-10) → `git log --oneline -3`과 `ls`로 확인하고, 맨 위가 `7b8c9d0`(또는 그 뒤)가 아니면 없는 것만 "이미 한 변경"대로 다시 만든 뒤 테스트를 두 순서로 돌린다.
- 다음 행동 1: `replay.py`의 `save`/`load`는 `NotImplementedError`(이번 세션 Read, 2026-12-10). 계획은 정리됨, 코드는 아직 → **테스트 먼저**(사용자 "테스트가 먼저야"): `tests/test_replay.py`에 save() 테스트(파일 내용·머리줄·줄 수 확인)를 먼저 쓰고 실패를 본 뒤 `save`를 구현한다. 그다음 `load`와 왕복 테스트(save→load→새 Game, 점수·목숨 비교). 규칙: seed와 입력 이벤트만 저장(pickle 금지). 메모리에 모으고 `save`가 게임 끝에 한 번 쓴다(틱마다 쓰기 금지). 첫 줄 `{"seed": n, "version": 1}`, 다음 줄부터 `{"tick": t, "event": e}`. 시각 필드는 넣지 않는다(틱만 기준). `json` 모듈, `open(..., encoding="utf-8")`, `pathlib`. `load`는 version을 읽어 1이 아니면 오류. 위치 `paths.replay_dir()`(실행한 폴더의 `./replays`), 이름 `replay-<seed>-<YYYY-MM-DD>.jsonl`. 테스트는 임시 폴더로 chdir해서 돌린다(끝나면 원래 폴더로).
- 다음 행동 2: Recorder가 cli에 연결 안 됨(스냅샷 cli는 `PATTERN`, 2026-12-10 grep) → argparse `main`(`--seed`, `--ticks`)에서 `Recorder(seed)`로 `g.step` 때마다 `record`, 끝난 뒤 `save` 한 번.
- 다음 행동 3: 세션에서 design.md Replay 절에 형식 줄과 저장 위치만 넣었다(`5f6a7b8`·`7b8c9d0`, 스냅샷엔 절 자체가 없음) → "리플레이 = seed + (tick, event) 목록. 같은 seed와 같은 이벤트면 같은 결과.", "재생 기준은 틱 번호(실제 시각 아님)", 형식(JSON Lines, 머리줄 seed·version), 위치(실행한 폴더의 `./replays/`), "게임 끝에 한 번 씀(중간에 죽으면 기록 없음)"을 리플레이 코드와 같은 커밋에 넣는다. 같은 커밋에 `docs/changelog.md` Unreleased에 형식 변경(JSON Lines)도 적는다(지금은 안 적음). README의 "Saving is not done yet."도 고친다.
- 커밋 메시지는 `모듈이름: 내용` 형식(예: `replay: ...`, `docs: ...`).
- 리스크/블로커:
  - 데모 2026-12-20. 그 전에 다음 행동 0~3을 끝내야 한다.
  - `tests/test_levels.py`의 `test_level_order_is_stable`가 전역 `random.shuffle`을 쓴다. 다른 테스트가 전역 random을 건드리면 순서에 따라 깨진다. 지금은 그대로 둠.
  - 2027-01에 윈도우에서도 돌려야 한다(사용자 발언). 경로·줄바꿈·인코딩을 OS 무관하게(`encoding="utf-8"` 명시).
  - 게임 끝에 한 번 쓰므로 중간에 죽으면 그 판 기록은 없다(사용자가 받아들임, 2026-12-10).
  - 같은 seed로 같은 날 두 판이면 파일 이름이 같아 덮어쓴다(미검증, 이름 규칙에서 추론).
  - 저장 위치가 실행한 폴더 기준이라 다른 폴더에서 실행하면 리플레이가 흩어진다(미검증, `os.getcwd()` 기준에서 추론).
  - 친구들과 파일을 주고받는다(사용자 발언) → `load`는 남이 준 파일을 읽는다. 알 수 없는 event·필드 처리 방식은 미정.
- 소유자 확인:
  - 같은 날 같은 seed 파일 덮어쓰기 / 권장 기본값: 덮어쓴다(데모에 충분) / 되돌릴 수 있나: 예

## 확인된 사실과 결정
- [V] 결정: save()는 테스트부터 쓰고 구현한다(사용자 "다음엔 save() 테스트부터 쓰고 구현하자. 테스트가 먼저야.", 2026-12-10).
- [V] 결정: changelog의 형식 변경 항목은 save()가 들어갈 때 같이 적는다(사용자 "그래 그때 해", 2026-12-10).
- [V] 결정: 리플레이 파일은 JSON Lines. 친구들과 주고받을 때 사람이 읽을 수 있고 나중에 필드 늘리기 쉬움(사용자 "CSV 말고 JSON Lines로 바꾸자", 2026-12-10). 이전 CSV(엑셀용) 결정을 대체함.
- [V] 결정: 첫 줄 머리에 seed와 `version`(1)을 꼭 넣는다(사용자 "version 필드 좋다. 그거 꼭 넣어", 2026-12-10).
- [V] 결정: 저장 위치는 실행한 폴더의 `./replays`(사용자 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게.", 2026-12-10). 이전 `~/.tinyrunner/replays/` 결정을 대체함.
- [?] 파일 이름 `replay-<seed>-<날짜>.jsonl`은 Claude 제안, 사용자 반대 없음. 날짜 모양은 정하지 않음.
- [V] 결정: cli는 `--seed`(기본 0), `--ticks`(기본 30)를 받는다(사용자 요청, 2026-12-10).
- [V] 결정: 기록은 메모리에 모았다가 게임 끝에 한 번에 쓴다. 1만 틱 0.03초(세션 `python3 -c`, 2026-12-10), 사용자 "좋아 그걸로".
- [V] 결정: 재생·기록 기준은 틱 카운터만. 실제 시각(`time.monotonic()`)은 기록에서 아예 뺀다(사용자 "그래 틱으로 가자. 시각은 아예 빼", 2026-12-10).
- [V] 결정: 전역 seed 대신 `random.Random(seed)` 인스턴스를 넘긴다(사용자 확인, 2026-12-10).
- [V] 결정: Game 통째 pickle 저장은 버리고 seed + 입력 이벤트만 저장한다(사용자 "그래 그건 안 되겠다", 2026-12-10). 스냅샷 `replay.py`에 pickle, `lives.py`에 shield 없음(grep, 2026-12-10).
- [V] 결정: 커밋 메시지는 앞에 모듈 이름과 콜론(사용자 요청, 2026-12-10). 기존 로그도 같은 형식(`git log`, 2026-12-10).
- [V] 결정: 레벨 3 속도 4 → 3(사용자 요청, 2026-12-10). 스냅샷 `levels.py` `LEVELS[3]`·design.md Levels 표·`test_speeds` 모두 3(sed·grep, 2026-12-10).
- [V] `Game.step(event)`는 틱을 하나 올리고 event(None/"coin"/"hit"/"heart")로 점수·목숨을 바꾼다. 무작위 없음(`game.py` 읽음, 2026-12-10).
- [V] `Recorder(seed)`는 None이 아닌 이벤트만 `(tick, event)`로 메모리에 모은다. save/load는 `NotImplementedError`(grep, 2026-12-10).
- [V] 점수는 정수 계산만: `score.py`에 float·나눗셈 없음(grep·파일 읽음, 2026-12-10).
- [V] 테스트 속도는 손볼 필요 없음: `time python3 -m unittest` → Ran 15 tests OK, real 0.21s(세션 실행, 2026-12-10).
- [V] `python3 -m tinyrunner --seed 3 --ticks 50` → `seed=3 ticks=50 score=121 coins=12 lives=2`(세션 실행, 2026-12-10).
- [V] `test_spawn_table_has_all_levels`는 레벨 1~3 키만 확인, 무작위 없음(2026-12-10).
- [?] 사용자가 본 `test_obstacles` 간헐 실패는 전역 `random.seed` 때문으로 추정. 재현 못 함.

## 관련 파일·심볼
- `tinyrunner/replay.py` (필독): `Recorder`, `save`, `load` / JSON Lines로 구현할 곳(끝에 한 번 쓰기, 틱 기준)
- `tinyrunner/cli.py` (필독): `main` / Recorder를 연결할 곳(세션 기준 argparse·`make_events`, 스냅샷은 `PATTERN`)
- `docs/design.md` (필독): "Replay"·"Levels" 절 / 규칙의 기준 문서(코드와 다르면 코드를 고침)
- `tests/test_replay.py`: 아직 없음 / save() 테스트를 먼저 쓸 곳
- `tinyrunner/paths.py`: `replay_dir()` / 저장 폴더 `./replays`, 확장자 .jsonl(세션에서 만듦, 스냅샷에 없음)
- `tinyrunner/events.py`: `make_events(rng, ticks)` / seed 인스턴스로 이벤트 생성(세션에서 만듦, 스냅샷에 없음)
- `tests/test_levels.py`: `test_level_order_is_stable` / 전역 random 사용, 순서 의존 위험
- `tinyrunner/game.py`: `Game.step` / 리플레이 재생 대상
- `README.md` Layout 표·Run 절·Replay 줄, `docs/changelog.md` Unreleased

## 이미 한 변경 (모두 세션 커밋, 디스크 스냅샷에 없음)
- 이번 세션(2026-12-10, 계획만): 코드·문서 변경 없음.
- `1b2c3d4`: `tinyrunner/events.py`(새 파일) `make_events(rng, ticks)`가 `rng.choice`로 이벤트 목록을 만든다(전역 random 안 씀). `tests/test_events.py`(새 파일) `test_same_rng_same_events`, `test_events_length`. `cli.py`: `rng = random.Random(seed)`, `events = make_events(rng, ticks)`, 출력에 `seed=`.
- `2c3d4e5`: `README.md` Layout 표에 events.py 줄, `docs/changelog.md` Unreleased에 "Seeded event generator (tinyrunner/events.py)".
- `3d4e5f6`: `tinyrunner/paths.py`(새 파일) `replay_dir()`가 저장 폴더를 돌려주고 없으면 만든다, `tests/test_paths.py`. 레벨 3 속도 4 → 3(design.md, levels.py, test_levels.py; 스냅샷에 같은 값 있음).
- `4e5f6a7`: `docs/changelog.md` Unreleased에 "Level 3 speed 4 → 3"(스냅샷에 Unreleased 절 없음).
- `5f6a7b8`: `docs/design.md` Replay 절에 "파일 형식: JSON Lines. 첫 줄 머리(seed, version), 다음 줄부터 이벤트 하나씩."; `paths.py` 확장자 .csv → .jsonl, `test_paths.py` 기대값 .jsonl; `cli.py` argparse `--seed`(기본 0)·`--ticks`(기본 30); `README.md` Run 절에 `python3 -m tinyrunner --seed 3` 예시.
- `6a7b8c9`: `make_events` 독스트링에 "rng는 random.Random 인스턴스". 동작 변화 없음.
- `7b8c9d0`: `replay_dir()`가 `os.path.join(os.getcwd(), "replays")`(전엔 `~/.tinyrunner/replays`); 테스트는 `test_replay_dir_is_under_cwd`(임시 폴더로 chdir); `.gitignore`에 `replays/`; `README.md`에 "Replay (in progress): files go to ./replays as JSON Lines. Saving is not done yet."; design.md Replay 절에 저장 위치 ./replays.
- 틱마다 파일 쓰기, 전역 seed, Game 통째 pickle, `time.monotonic` 시각 기록 시도는 모두 되돌림. 순변경 없음.

## 실패한 접근법 (다시 시도 금지)
- 전역 `random.seed(seed)`로 재현(2026-12-10): `test_levels`의 셔플 검사와 전역 상태를 공유해 테스트 순서에 따라 실패.
- `Recorder.record`가 이벤트마다 파일을 열어 한 줄 append(2026-12-10): 1만 틱 1.82초로 게임 루프보다 훨씬 느림. 파일 여는 비용.
- `Game` 객체를 pickle로 통째 저장(2026-12-10): `Lives`에 필드 하나(shield) 늘리자 예전 파일 읽기가 `AttributeError`. 또 pickle은 읽을 때 임의 코드를 실행할 수 있어 남이 준 리플레이 파일이 위험.
- 이벤트마다 `time.monotonic()`을 기록하고 재생 때 시각 간격을 따라가기(2026-12-10): 부하 건 느린 모드에서 같은 리플레이가 score 121 vs 109로 달라짐. 기계 속도·부하에 따라 이벤트가 다른 틱에 들어감. 다른 컴퓨터에서 받은 파일이면 더 심함.

## 검증 증거
- 전역 seed 상태 `python3 -m unittest tests.test_levels tests.test_game` → `test_level_order_is_stable` FAIL
- 인스턴스 방식 후 `python3 -m unittest`와 순서 바꾼 실행 → 둘 다 Ran 14 tests OK
- `python3 -m unittest tests.test_obstacles` 5번 → 모두 OK
- 1만 틱 기록: 틱마다 append 1.82초 vs 끝에 한 번 0.03초
- pickle 저장 후 shield 추가하고 읽기 → `AttributeError`
- JSON Lines·cli 변경 뒤 → Ran 15 tests OK. 시각 기록 느린 모드 → score 121 vs 109
- `./replays`로 바꾼 뒤 `python3 -m unittest` → Ran 15 tests OK(순서 바꾼 실행은 안 함)
- 이번 세션 `git log --oneline -5` → 맨 위 `7b8c9d0`; `python3 -m unittest` → Ran 15 tests OK

## 승격 후보 (DECISIONS.md로 올릴 것)
- 리플레이 형식 = JSON Lines, 첫 줄 `{"seed", "version"}` / 신호: 소유자가 말한 번복(CSV → JSON Lines, 2026-12-10) / 근거 판 `6988f78`(CSV 결정), 세션 커밋 `5f6a7b8` / 이유: (소유자가 채움 — 발언: 사람이 읽기 쉬움, 필드 늘리기 쉬움) / 기각한 대안: (소유자가 채움)
- 리플레이 저장 위치 = 실행한 폴더의 `./replays` / 신호: 소유자가 말한 번복(`~/.tinyrunner/replays` → `./replays`, 2026-12-10) / 근거 판 `99214e4`, 세션 커밋 `7b8c9d0` / 이유: (소유자가 채움 — 발언: 친구한테 보낼 때 찾기 쉽게) / 기각한 대안: (소유자가 채움)
- 승격 검토(2026-12-10, 두 번째): 검토 4일, 반복 실패 0건, 탈락 0건. 단 "반복 실패 형식 불일치 판 1개 · 탈락 절 형식이 다른 판 1개 — 0건이 아니라 못 셈". 새 후보 없음.

### 기각됨 (다시 올리지 않는다)
- 없음
