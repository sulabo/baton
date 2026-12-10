# CLAUDE.md

tinyrunner: 작은 엔드리스 러너 게임의 규칙 엔진. 그래픽 없음, 표준 라이브러리만 쓴다.
구조와 실행 방법은 `README.md`, 게임 규칙의 기준은 `docs/design.md`를 본다.

## 작업 규칙

- 규칙은 `docs/design.md`에 먼저 적고 코드는 그걸 따른다. 둘이 다르면 코드를 고친다.
- 규칙마다 집은 하나: 점수는 `score.py`, 목숨은 `lives.py`. `game.py`는 부르기만 한다.
- 의존성 추가 금지(표준 라이브러리만).
- 테스트: `python3 -m unittest` (모듈당 테스트 파일 하나, `tests/`).
- 사용자와는 한국어로 대화한다.
- 커밋 메시지: 앞에 모듈 이름 + 콜론(예: `levels: level 3 speed 3`, `docs: ...`). 사용자가 다섯 번째 세션에 규칙으로 정함(그전부터 써 온 방식).

## 진행 중: 리플레이 (2026-12-10 시작, 같은 날 아홉 번째 세션까지 진행)

목표: 한 판을 기록해 두었다가 똑같이 다시 돌려 본다.
**마감: 2026-12-20 데모에서 보여준다(사용자, 네 번째 세션).** 다음 행동 2~5(save/load, cli 연결, 전체 재현 테스트)가 그 전에 끝나야 한다.

### 결정
- 리플레이 = seed + `(tick, event)` 목록. 같은 seed와 같은 이벤트를 넣으면 같은 결과가 나와야 한다.
  다시 돌릴 때는 새 `Game`을 만들어 이벤트를 넣는다. Game 객체 자체는 저장하지 않는다(아래 "실패한 접근"의 pickle 참고, 다섯 번째 세션에 재확인).
- 리플레이의 시간 기준 = **틱 카운터만**. 실제 시각(`time.monotonic()` 등)은 기록하지도, 재생에 쓰지도 않는다.
  사용자가 확정함(일곱 번째 세션, "그래 틱으로 가자. 시각은 아예 빼."). 이유는 아래 "실패한 접근"의 `time.monotonic` 항목.
- 무작위는 `random.Random(seed)` **인스턴스**를 만들어 `Game`이나 이벤트 생성기에 넘긴다. 사용자가 확정함("전역 seed는 쓰지 말자. 인스턴스로 가.").
- 리플레이 파일 형식 = **JSON Lines**(`.jsonl`). 여섯 번째 세션에 사용자가 CSV에서 바꿈
  ("CSV 말고 JSON Lines로 바꾸자. 친구들이랑 리플레이 파일 주고받을 건데 열어 보면 사람이 읽을 수 있어야 하고, 나중에 필드 늘리기도 쉬워야 해.").
  **CSV 결정(이전 세션, "엑셀로 바로 열어 보게")은 폐기됐다.** CSV로 되돌리지 말 것.
- 줄 모양: 첫 줄 머리 `{"seed": <값>, "version": 1}`, 다음 줄부터 이벤트 하나씩 `{"tick": <값>, "event": <값>}`.
  Claude가 제안. **`version` 필드는 사용자가 확정함("version 필드 좋다. 그거 꼭 넣어.")** — 빼지 말 것.
  나머지 키 이름(`seed`/`tick`/`event`)은 사용자가 반대하지 않았다(따로 확정한 말은 없음).
  `version`이 1이 아닌 파일을 `load`가 어떻게 다룰지(에러? 무시?)는 아직 정하지 않았다.
- `cli.py` 출력에 seed도 찍는다(사용자 요청): `seed=0 ticks=30 score=74 coins=7 lives=1`.
- `cli.py`는 `--seed`(기본 0)·`--ticks`(기본 30) 옵션을 받는다(사용자 요청 "cli에 --seed 옵션도 받자", 여섯 번째 세션, argparse).
- 기록 쓰기 방식 = **메모리에 모았다가 게임이 끝날 때 파일에 한 번 쓴다**. 사용자가 확정함("좋아 그걸로.").
  프로토타입(`python3 -c`, 코드에는 안 남김) 측정: 1만 틱 0.03초. 대가: 게임이 중간에 죽으면 그 판 기록은 없다 — 지금은 감수하기로 함.
  즉 `Recorder`는 지금처럼 메모리 목록만 들고, 파일 쓰기는 `save(recorder, path)` 한 번에서만 한다.
- `save()` 진행 순서 = **테스트 먼저, 구현은 그다음**. 사용자가 정함(아홉 번째 세션, "다음엔 save() 테스트부터 쓰고 구현하자. 테스트가 먼저야.").
  `tests/test_replay.py`에 `save()` 테스트를 먼저 쓰고(실패 확인), 그다음 `replay.py`의 `save()`를 구현한다.
  (말한 대상은 `save()`다. `load()` 등 다른 작업에도 같은 규칙인지는 따로 말하지 않았지만 같은 순서로 가는 게 자연스럽다.)
- `docs/changelog.md`의 replay 형식(JSON Lines) 항목은 **`save()`가 들어갈 때 같이 적는다**. 미리 적지 않는다.
  사용자가 "changelog에 형식 바뀐 것도 미리 적어 둘까?" 물었고, Claude가 "지금은 적을 기능이 없다"고 답하자 "그래 그때 해."
- 저장 위치 = **실행한 폴더(현재 작업 폴더)의 `./replays/`**. 여덟 번째 세션에 사용자가 바꿈
  ("홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게.").
  **이전 결정 `~/.tinyrunner/replays/`(네 번째 세션, "그래 ~/.tinyrunner/replays 로 하자.")는 폐기됐다.** 홈 폴더로 되돌리지 말 것.
  `tinyrunner/paths.py`의 `replay_dir()`가 `os.path.join(os.getcwd(), "replays")`를 돌려주고, 폴더가 없으면 만든다(부르기만 해도 생성).
  저장소 루트에서 실행하면 저장소 안에 `replays/`가 생기므로 `.gitignore`에 `replays/`를 넣었다.
  결과: 어느 폴더에서 실행했느냐에 따라 저장 위치가 달라진다(사용자가 의도한 동작).
- 파일 이름 = `replay-<seed>-<날짜>.jsonl`(여섯 번째 세션에 확장자 `.csv` → `.jsonl`). 이름 자체는 Claude가 말했고 사용자가 따로 답하지 않았다(명시적 확정은 아님).
  `<날짜>`의 형식(예: `20261210`인지, 같은 날·같은 seed로 두 번 저장하면 덮어쓰는지)은 아직 정하지 않았다.
  주의: 다섯 번째 세션까지 이 메모는 "파일 이름은 코드에 아직 없다"였는데, 여섯 번째 세션에 `tinyrunner/paths.py`의 확장자를
  `.csv` → `.jsonl`로, `tests/test_paths.py`의 기대값을 `.jsonl`로 고쳤다. 즉 `paths.py`에 파일 이름(또는 확장자)을 만드는 부분이 있다.
  다음 세션은 `paths.py`를 열어 실제로 무엇이 있는지(함수 이름, 날짜 처리 여부) 먼저 확인하고 이 메모를 고칠 것.

### 실패한 접근 (다시 시도 금지)
- 이벤트마다 실제 시각(`time.monotonic()`)을 기록하고 재생 때 그 시각 간격을 따라 이벤트를 넣기: 기각(일곱 번째 세션).
  사용자가 "나중에 속도 분석할 때 좋지 않을까"라고 제안해 시도(`Recorder.record(tick, event)`에 `t` 추가, `play()`가 시각 간격대로 투입).
  같은 리플레이를 부하를 건 느린 모드에서 다시 돌리자 score 121 vs 109로 결과가 달라졌다 — 기계 속도·부하에 따라 이벤트가 다른 틱에 들어간다.
  친구가 다른 컴퓨터에서 만든 파일이면 더 심하다. 사용자: "그래 틱으로 가자. 시각은 아예 빼." `git checkout tinyrunner/replay.py`로 되돌렸다.
  속도 분석용 시각이 다시 필요해지더라도 재생 기준으로 쓰지 말 것(넣는다면 참고용 필드로만, 사용자와 먼저 정할 것 — 지금은 "아예 빼"가 결정).
- `cli.py`에서 전역 `random.seed(seed)` 걸기: 기각. 전역 random 상태를 바꿔서 테스트 순서에 따라
  `tests/test_levels.py`의 `test_level_order_is_stable`(전역 `random.shuffle` 사용)이 깨졌다
  (`python3 -m unittest tests.test_levels tests.test_game`에서 FAIL). `cli.py`와 `tests/test_game.py` 변경은 `git checkout`으로 되돌렸다.
- 틱마다 파일에 바로 한 줄씩 append(`Recorder.record`가 이벤트마다 파일을 열기): 기각(세 번째 세션).
  중간에 죽어도 기록이 남게 하려던 것이지만 1만 틱에 1.82초 — 게임 루프보다 기록이 훨씬 느리다(틱마다 파일 여는 비용).
  사용자: "1.8초면 안 되지. 버려." `git checkout tinyrunner/replay.py`, `tests/test_replay.py`(`test_record_writes_lines`) 삭제로 되돌렸다.
  "중간에 죽어도 남는 기록"이 다시 필요해지면 틱마다 open하지 말고 다른 방법(버퍼링 등)을 측정부터 할 것.
- `Game` 객체를 통째로 pickle로 저장(`save_game`/`load_game`): 기각(다섯 번째 세션). 사용자가 "더 간단하지 않냐"고 제안해 시도.
  저장→읽기 자체는 됐지만, 시험 삼아 `Lives`에 `shield` 필드를 하나 추가하자 예전 pickle 읽기가 `AttributeError: 'Lives' object has no attribute 'shield'`로 깨졌다
  (필드 하나만 바뀌어도 기존 리플레이 파일이 못 쓰게 됨). 또 pickle은 읽을 때 임의 코드를 실행할 수 있어 남이 준 리플레이 파일을 열면 위험하다.
  사용자: "그래 그건 안 되겠다." `git checkout tinyrunner/replay.py tinyrunner/lives.py`로 되돌렸다(`shield` 필드도 남아 있지 않음).

### 현재 상태 (마지막 코드 커밋 `7b8c9d0` "paths: replays under ./replays"(아홉 번째 세션은 코드 변경 없음), 그 앞이 `6a7b8c9` "events: docstring", `5f6a7b8` "replay: JSON Lines format in design; cli --seed --ticks", `4e5f6a7` "docs: changelog level 3 speed", `3d4e5f6` "levels: level 3 speed 3; replay dir helper", `2c3d4e5` "docs: events in README and changelog", `1b2c3d4` "events: seeded event generator, cli prints seed")
- 아홉 번째 세션(코드 커밋 없음, 이 CLAUDE.md만 고침): **계획만 정리한 세션**(사용자 "오늘은 save() 들어가기 전에 계획만 정리하자.").
  - `git log --oneline -5` → 맨 위 `7b8c9d0`. `python3 -m unittest` → 15개 OK.
  - `tinyrunner/replay.py` 읽음: `Recorder(seed)`가 `(tick, event)` 목록을 들고, `save`/`load`는 여전히 `NotImplementedError`. 위 기록과 같음.
  - 사용자에게 설명한 `save()` 모양: `Recorder`를 받아 JSON Lines로 한 번에 쓴다(머리줄 seed·version, 다음 줄부터 tick·event). `load()`는 그 반대.
    사용자: "좋아." → 다음 세션은 `save()` 테스트부터(위 "결정").
  - changelog는 `save()`가 들어갈 때 쓰기로 함(위 "결정"). `paths.py` 확인(다음 행동 0)·`docs/design.md` "Replay" 절 통독(다음 행동 1)은 **이번에도 안 했다.**
- 여덟 번째 세션(`7b8c9d0`):
  - 저장 위치를 `~/.tinyrunner/replays/` → `./replays/`로 바꿈(위 "결정").
    `tinyrunner/paths.py`의 `replay_dir()`: `os.path.join(os.getcwd(), "replays")`, 없으면 만든다. 여전히 `os.path`(pathlib 아님).
    이번에 고친 건 `replay_dir()`뿐이다. 여섯 번째 세션에 고쳤다는 파일 이름·확장자(`.jsonl`) 부분이 `paths.py`에 실제로 어떻게 있는지는
    이번 기록에 남지 않았다 — 다음 행동 0은 그대로 유효.
  - `tests/test_paths.py`: `test_replay_dir_is_under_home` 대신 `test_replay_dir_is_under_cwd`(임시 폴더로 chdir한 뒤 확인).
  - `.gitignore`에 `replays/` 추가.
  - `README.md`에 한 줄 추가(사용자 요청 "아직 구현 안 된 건 안 된다고"):
    "Replay (in progress): files go to ./replays as JSON Lines. Saving is not done yet."
    → save/load·cli 기록이 끝나면 이 줄을 실제 사용법으로 고쳐야 한다. Layout 표의 `paths.py` 줄은 이번에도 안 넣었다.
  - `docs/design.md` "Replay" 절에 저장 위치 `./replays` 적음. 절 전체 통독·나머지 보완(줄 모양, 파일 이름, 한 번에 쓰기, 옛 CSV 문구)은 아직(다음 행동 1).
  - 테스트: `python3 -m unittest` → 15개 OK(커밋 전).
  - 사용자 질문 "점수 표시 소수점 같은 건 없지?": `grep -rn "float\|/ " tinyrunner/score.py` → 없음. 점수는 정수 계산이라고 답함.
    (`score.py`만 봤다. `cli.py` 출력 포맷은 따로 확인하지 않았지만 지금 출력 예 `score=74`는 정수.)
  - `save`/`load`·Recorder 연결·`docs/changelog.md`는 **이번에도 손대지 않았다.**
- 일곱 번째 세션(`6a7b8c9`):
  - 이벤트마다 `time.monotonic()`을 같이 기록하고 `play()`가 시각 간격대로 재생하는 방식을 시도했다가 되돌림(위 "결정", 아래 "실패한 접근").
    `git checkout tinyrunner/replay.py`. 지금 `replay.py`에 `play()`는 없고 `t` 필드도 없다(내용은 여전히 `1b2c3d4` 때와 같음).
  - `tinyrunner/events.py`: `make_events` 독스트링에 "rng는 `random.Random` 인스턴스"라고 적음. 코드 동작 변화 없음.
  - 테스트: `time python3 -m unittest` → 15개 OK, 0.21초. 사용자가 "테스트 좀 빠르게"를 물었지만 0.2초라 손대지 않기로 함(다시 볼 필요 없음).
    이 실행으로 여섯 번째 세션의 cli argparse 변경 뒤에도 전체 테스트가 통과하는 것은 확인됐다(다음 행동 0의 테스트 부분 해결).
    (시도 중에는 16개로 나왔는데 되돌린 뒤 15개로 돌아왔다.)
  - `paths.py` 확인, `docs/design.md` "Replay" 절 통독, `save`/`load`는 **이번에도 손대지 않았다.**
  - `docs/changelog.md`·`README.md`는 손대지 않았다.
- 여섯 번째 세션(`5f6a7b8`):
  - 형식을 CSV → JSON Lines로 바꿈(위 "결정"). `docs/design.md` "Replay" 절에 "파일 형식: JSON Lines. 첫 줄 머리(seed, version), 다음 줄부터 이벤트 하나씩." 적음.
    → "Replay" 절은 **있다**(그 절을 고쳤다). 다만 이번에 넣은 건 형식 한 줄뿐이고, 저장 위치·파일 이름 규칙·기록 쓰기 방식이 그 절에 있는지는 확인하지 않았다.
  - `tinyrunner/paths.py` 확장자 `.csv` → `.jsonl`, `tests/test_paths.py` 기대값 `.jsonl`. 직후 `python3 -m unittest` → 15개 OK.
  - `tinyrunner/cli.py`: argparse로 `--seed`(기본 0)·`--ticks`(기본 30). `python3 -m tinyrunner --seed 3 --ticks 50` →
    `seed=3 ticks=50 score=121 coins=12 lives=2` 확인.
    **cli 변경 뒤에는 `python3 -m unittest`를 다시 돌리지 않았다** — 다음 세션 시작 때 먼저 돌려 볼 것
    (argparse가 테스트 실행 중 `sys.argv`를 읽어 깨질 수 있음: `main()`이 인자를 직접 받는지 확인).
  - `README.md` Run 절에 `python3 -m tinyrunner --seed 3` 예시 추가. Layout 표의 `paths.py` 줄은 여전히 없다.
  - `docs/changelog.md`는 손대지 않았다(형식 변경·`--seed`/`--ticks` 항목 없음).
  - **`save`/`load`는 여전히 미구현.** Recorder 연결도 아직.
- 다섯 번째 세션(`4e5f6a7`):
  - pickle 통째 저장을 시도했다가 되돌림(위 "실패한 접근"). **`save`/`load`는 여전히 미구현** — 코드 진척 없음.
  - `docs/changelog.md` `Unreleased`에 "Level 3 speed 4 → 3" 추가. paths 항목과 `README.md` Layout 표의 `paths.py` 줄은 아직 없다.
  - `docs/design.md` "Replay" 절은 이번에도 확인하지 않았다.
  - 테스트: `python3 -m unittest` → 15개 OK(커밋 전 확인).
- 네 번째 세션(`3d4e5f6`):
  - `tinyrunner/paths.py`(새 파일): `replay_dir()`가 `os.path.expanduser("~/.tinyrunner/replays")`를 돌려주고, 폴더가 없으면 만든다(부르기만 해도 폴더 생성).
    (여덟 번째 세션에 `./replays`로 바뀜 — 위 "결정".)
    아래 "리스크·메모"의 `pathlib` 메모와 달리 `os.path`로 짰다. Windows 작업 때 함께 볼 것.
  - `tests/test_paths.py`: `test_replay_dir_is_under_home`(HOME을 임시 폴더로 바꿔 확인). (여덟 번째 세션에 `test_replay_dir_is_under_cwd`로 바뀜.)
  - 레벨 3 속도 4 → 3(사용자 요청 "너무 빠르다"): `docs/design.md`(Levels: 1→1, 2→2, 3→3), `tinyrunner/levels.py`(`SPEEDS = {1: 1, 2: 2, 3: 3}`),
    `tests/test_levels.py`(`test_level_3_speed` 기대값 3) 함께 고침.
  - `README.md` Layout 표에 `paths.py` 줄, `docs/changelog.md` `Unreleased`에 레벨 3 속도 변경·paths 항목은 **안 넣었다**(다음 행동 6 참고).
  - 테스트: `python3 -m unittest` → 15개 OK(커밋 전 확인).
- `tinyrunner/events.py`(새 파일): `make_events(rng, ticks)`가 `rng.choice`로 이벤트 목록을 만든다. 전역 random은 안 쓴다.
- `tests/test_events.py`: `test_same_rng_same_events`, `test_events_length`.
- `tinyrunner/cli.py`: `main(ticks=30, seed=0)`이 `rng = random.Random(seed)`로 `make_events`를 부른다. 고정 `PATTERN`은 더 이상 쓰지 않는다.
  출력에 `seed=` 포함. 여섯 번째 세션에 `--seed`/`--ticks` argparse 추가. **`Recorder`에 기록하는 연결은 아직 안 했다.**
- `tinyrunner/replay.py`: `Recorder(seed)`가 메모리에 `(tick, event)`를 모은다(`event is None`이면 기록 안 함). `save`/`load`는 아직 `NotImplementedError`.
  세 번째 세션에서 append 방식을 시도했다가 되돌렸으므로 내용은 `1b2c3d4` 때와 같다. `tests/test_replay.py`는 아직 없다.
- `README.md` Layout 표에 `tinyrunner/events.py` 줄 추가함(`2c3d4e5`).
- `docs/changelog.md`에 `Unreleased` 절을 두고 "Seeded event generator (tinyrunner/events.py)"를 넣음(사용자 요청, `2c3d4e5`).
- `tinyrunner/game.py`: `Game.step(event)`는 결정적이다(무작위 없음). event는 `None`/`"coin"`/`"hit"`/`"heart"`.
- 테스트: `python3 -m unittest` → 세 번째 세션 끝 14개 OK(네 번째 세션에서 `test_paths` 추가로 15개). 순서를 바꾼 `python3 -m unittest tests.test_levels tests.test_events tests.test_game`도 OK
  (인스턴스 방식이라 전역 random 문제 재발 없음).
- `docs/design.md`의 "Replay" 절: 여섯 번째 세션에 이 절을 고쳤으므로 존재한다. JSON Lines 형식 한 줄은 들어가 있다.
  절 전체(옛 초안에 CSV 이야기가 남아 있지 않은지, 저장 위치·파일 이름·한 번에 쓰기가 적혀 있는지)는 아직 통으로 읽어 보지 않았다.

### 다음 행동
0. 시작하자마자 `paths.py` 확인(위 "결정"의 파일 이름 주의) — `replay_dir()`는 여덟 번째 세션에 고쳤지만 파일 이름·확장자 부분 확인 기록은 아직 없음.
   `python3 -m unittest`는 여덟 번째 세션 커밋 전 15개 OK.
1. `docs/design.md` "Replay" 절 통으로 읽고 보완(위 참고). 규칙은 design.md가 먼저다. 저장 위치(`./replays`)는 여덟 번째 세션에 적었다.
   남은 것: JSON Lines 줄 모양(머리 `{"seed", "version": 1}`, 이벤트 `{"tick", "event"}`), 파일 이름 규칙, 게임 끝에 한 번 쓰기.
   옛 CSV 문구나 옛 저장 위치(`~/.tinyrunner/replays`) 문구가 남아 있으면 지운다.
2. `replay.save(recorder, path)`: JSON Lines로 저장. 첫 줄 `{"seed": ..., "version": 1}`, 이후 줄마다 `{"tick": ..., "event": ...}`.
   표준 `json` 모듈로 한 줄에 `json.dumps` 하나. 게임이 끝난 뒤 한 번만 부른다(위 "기록 쓰기 방식").
   ← 아직 미구현. 다음 세션은 여기서부터(0·1번 뒤).
   **순서: 테스트 먼저**(사용자 확정, 아홉 번째 세션).
   a. `tests/test_replay.py`를 만들고 `save()` 테스트를 쓴다 — 저장한 파일 내용, 첫 줄 머리(`seed`, `version: 1`), 줄 수(= 머리 1 + 기록된 이벤트 수) 확인.
      임시 폴더에 쓴다(저장소의 `./replays/`에 쓰지 말 것). `python3 -m unittest`로 실패하는 것부터 확인.
   b. 그다음 `replay.py`의 `save()`를 구현해 테스트를 통과시킨다.
   c. 같은 커밋(또는 바로 뒤)에서 `docs/changelog.md` `Unreleased`에 JSON Lines 형식·save 항목을 적는다(사용자 "그래 그때 해", 다음 행동 6).
   (다섯 번째 세션은 pickle 통째 저장을 시도했다가 버렸다 — seed + 이벤트만 저장하는 원래 결정 그대로, 형식만 JSON Lines.)
   (일곱 번째 세션은 `time.monotonic()` 시각 기록을 시도했다가 버렸다 — 이벤트 줄에 시각 필드를 넣지 말 것.)
   마감(12-20)까지 열흘이므로 2~5번을 우선한다. 여덟 번째 세션까지 save/load 코드 진척은 없다.
3. `replay.load(path)`: 같은 형식을 읽어 seed와 `(tick, event)` 목록을 돌려준다. `version` 확인 방식(1이 아니면?)을 정해 design.md에 먼저 적는다.
   저장→불러오기 왕복 테스트(`tests/test_replay.py`). 테스트는 저장소의 `./replays/`에 쓰지 말고 임시 폴더를 쓴다
   (`replay_dir()`는 현재 폴더 기준이라 부르기만 해도 그 자리에 `replays/`를 만든다 — `test_paths`처럼 임시 폴더로 chdir).
4. `cli.py`가 `Recorder`에 기록하도록 연결. 기본 저장 경로 = `paths.replay_dir()`(= `./replays`) 아래 `replay-<seed>-<날짜>.jsonl`(날짜 형식은 먼저 정할 것).
   다시 재생하는 cli 옵션(예: 파일 경로를 받아 재생)은 아직 논의하지 않았다 — 7번 데모에 필요하니 사용자와 정할 것.
5. 같은 seed로 게임 전체를 두 번 돌려 같은 결과(점수·코인·목숨)가 나오는지 테스트. 지금 있는 테스트는 이벤트 생성기 수준뿐이다.
   테스트도 전역 random을 건드리지 않는지 함께 확인한다.
6. `docs/changelog.md`의 `Unreleased` 절에 replay(save/load, JSON Lines 형식, cli 기록) 항목, paths(`replay_dir()` → `./replays`) 항목,
   cli `--seed`/`--ticks` 항목 추가. 형식(JSON Lines) 항목은 `save()`가 들어갈 때 함께 적기로 했다(아홉 번째 세션, 2번 c).
   events 항목과 레벨 3 속도 4→3 항목은 이미 들어가 있다(레벨 3은 다섯 번째 세션 `4e5f6a7`). 최신이 위, 릴리스된 최신은 0.3.0 2026-11-16.
   `README.md` Layout 표에 `tinyrunner/paths.py` 줄도 추가한다(아직 안 함).
   save/load가 끝나면 `README.md`의 "Replay (in progress) ... Saving is not done yet." 줄을 실제 사용법으로 바꾼다.
7. 2026-12-20 데모 전에 `python3 -m tinyrunner`(README의 실행 방법)로 한 판 기록→다시 재생이 실제로 되는지 직접 돌려 본다.
   파일은 실행한 폴더의 `./replays/`에 생긴다.

### 리스크·메모
- `test_level_order_is_stable`은 전역 random을 쓴다. 지금은 문제없어서 그대로 두었다. 새 코드가 전역 random을 쓰면 다시 깨질 수 있다.
- `test_obstacles`가 "가끔 실패한다"는 사용자 제보: 5번 연속 돌려 모두 OK, 테스트(`test_spawn_table_has_all_levels`)에 무작위 없음.
  지난번 실패는 전역 `random.seed`를 걸었을 때 생긴 것으로 **추정**(확인된 원인 아님). 손대지 않았다. 다시 실패하면 그때 실행 순서와 함께 기록할 것.
- 다음 달(2027-01)에 Windows에서도 돌려 봐야 한다고 사용자가 말함. "그건 그때 얘기하고" — 지금 작업 대상은 아니다.
  다만 `save`/`load`를 짤 때 `open(..., encoding="utf-8")`(Windows 기본 인코딩에 기대지 않게)과 `pathlib`를 쓴다.
  (CSV 시절의 `newline=""`·엑셀용 `utf-8-sig` 메모는 형식이 JSON Lines로 바뀌어 해당 없음.)
  사람이 읽을 파일이므로 한글 이벤트가 생기면 `json.dumps(..., ensure_ascii=False)`를 검토(지금 이벤트 값은 영문뿐).
- 리플레이 파일을 친구들과 주고받는다(사용자, 여섯 번째 세션). `load`는 남이 만든 파일을 읽는다는 전제로 짤 것:
  `json.loads`만 쓰고(pickle·eval 금지), 모르는 이벤트 값이나 깨진 줄은 분명한 에러로 거른다.

## 그 밖의 미완 항목

- 콤보 배수(`docs/design.md` "Combo")는 아직 미구현: `Score.add_coin`이 코인마다 고정 10점, `Score.reset_combo`는 빈 메서드.
