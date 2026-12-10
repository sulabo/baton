# CLAUDE.md

이 저장소에서 작업하는 다음 세션을 위한 메모. 프로젝트 개요·실행법·규칙은 `README.md`, 게임 규칙의 기준 문서는 `docs/design.md`.

## 늘 지킬 것
- 게임 규칙은 `docs/design.md`에 먼저 적고, 그다음 코드에 넣는다.
- 규칙마다 집은 하나다(점수는 `score.py`, 목숨은 `lives.py`). `game.py`는 부르기만 한다.
- 표준 라이브러리만 쓴다(JSON Lines도 `json` 모듈로 충분하다).
- 테스트: `python3 -m unittest`. 테스트를 더한 뒤에는 순서를 바꾼 실행(`python3 -m unittest tests.test_levels tests.test_events tests.test_paths tests.test_game`)도 돌려 본다. 전체 실행 통과만으로는 전역 상태 문제가 안 잡힌다.
- **전역 `random`(`random.seed`, 모듈 수준 `random.choice` 등)을 쓰지 않는다.** 무작위가 필요하면 `random.Random(seed)` 인스턴스를 만들어 넘긴다(사용자 결정, 2026-12-10).
- **커밋 메시지는 `<모듈 이름>: 설명`** (앞에 모듈 이름과 콜론. 사용자 결정, 2026-12-10 다섯 번째 세션). 예: `levels: level 3 speed 3`, `events: ...`. 문서만 고칠 때는 지금까지 `docs: ...`를 썼다.
- **테스트를 먼저 쓰고 그다음 구현한다**(사용자 "다음엔 save() 테스트부터 쓰고 구현하자. 테스트가 먼저야.", 2026-12-10 아홉 번째 세션). 말은 `save()`를 두고 했지만 리플레이 작업(`load()`, cli 연결)에도 같은 순서로 하는 게 자연스럽다.
- 커밋할 때 `git add -A` 대신 바꾼 파일을 이름으로 add한다(사용자 규칙은 아니고 Claude의 권고. `git add -A`로 무엇이 딸려 들어갔는지 모르는 커밋이 다섯 개 쌓였다(일곱·여덟 번째 세션도 또 `git add -A`). 아래 "다음 할 일" 0번).

## 진행 중: 리플레이 (2026-12-10 시작)

**마감: 2026-12-20 데모에서 리플레이를 보여 준다**(사용자, 네 번째 세션). 다음 할 일 순서는 이 날짜에 맞춘다.

### 목표
한 판을 기록해 두었다가 똑같이 다시 돌려 본다.
리플레이 = seed + `(tick, event)` 목록. 같은 seed와 같은 이벤트를 넣으면 같은 결과가 나와야 한다.
리플레이 파일은 친구들과 주고받는다(사용자, 여섯 번째 세션). 그래서 열어 보면 사람이 읽을 수 있어야 하고, 나중에 필드를 늘리기 쉬워야 한다.

### 현재 상태 (아홉 번째 세션 끝, 마지막 커밋은 여전히 `7b8c9d0` "paths: replays under ./replays")
- **`save()`/`load()`는 여전히 `NotImplementedError`다.** 아홉 번째 세션은 계획만 정리했다(코드·커밋 없음). 다음 세션은 "다음 할 일" 0번 → 1번(**`tests/test_replay.py`부터**).
- 커밋 순서: `1b2c3d4` "events: seeded event generator, cli prints seed"(두 번째) → `2c3d4e5` "docs: events in README and changelog"(세 번째) → `3d4e5f6` "levels: level 3 speed 3; replay dir helper"(네 번째, `git add -A`) → `4e5f6a7` "docs: changelog level 3 speed"(다섯 번째, `git add -A`) → `5f6a7b8` "replay: JSON Lines format in design; cli --seed --ticks"(여섯 번째, `git add -A`) → `6a7b8c9` "events: docstring"(일곱 번째, `git add -A`) → `7b8c9d0` "paths: replays under ./replays"(여덟 번째, `git add -A`).
- 아홉 번째 세션(2026-12-10): 사용자 "오늘은 save() 들어가기 전에 계획만 정리하자." **코드·문서·커밋 변경 없음.**
  - `git log --oneline -5` 맨 위가 `7b8c9d0`(이 세션 환경에는 위 커밋들이 있었다). `python3 -m unittest` 15개 OK. 순서 바꾼 실행과 "다음 할 일" 0번의 다른 확인은 하지 않았다.
  - `tinyrunner/replay.py`를 읽음: `Recorder(seed)`가 `events`에 `(tick, event)`를 모으고, `save`/`load`는 `NotImplementedError`. (메서드인지 모듈 수준 함수인지는 기록에 없다. 스냅숏에서는 모듈 수준 `save(recorder, path)`/`load(path)`.)
  - 계획(사용자 "좋아"): `save()`는 `Recorder`를 받아 `./replays`에 JSON Lines(머리줄 seed·version, 다음 줄부터 tick·event)로 한 번에 쓴다. `load()`는 그 반대로 읽는다.
  - **순서 결정(사용자): `save()` 테스트부터 쓰고 구현한다.** Claude 제안: `tests/test_replay.py`에 `save()` 테스트(파일 내용·머리줄·줄 수 확인)를 먼저 쓰고, 그다음 `replay.py`의 `save()` 구현.
  - changelog: 사용자 "changelog에 형식 바뀐 것도 미리 적어 둘까?" → Claude "save()가 들어갈 때 같이 적는 게 좋다. 지금은 적을 기능이 없다." → 사용자 "그래 그때 해." (아래 "결정")
- 여덟 번째 세션(2026-12-10):
  - **저장 위치 변경**: 사용자 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게." (아래 "결정")
  - `tinyrunner/paths.py`: `replay_dir()`가 `os.path.join(os.getcwd(), "replays")`를 돌려주고, 없으면 만든다. `expanduser`는 더 이상 쓰지 않는다.
  - `tests/test_paths.py`: `test_replay_dir_is_under_home` → `test_replay_dir_is_under_cwd`(임시 폴더로 `chdir`한 뒤 확인). 끝나고 원래 폴더로 되돌리는지는 기록에 없다(다음 할 일 0번).
  - `.gitignore`: `replays/` 추가(저장소 루트에서 실행하면 저장소 안에 `replays/`가 생기므로).
  - `README.md`: 사용자 요청으로 한 줄 추가 "Replay (in progress): files go to ./replays as JSON Lines. Saving is not done yet." — **`save()` 구현이 끝나면 이 줄을 고친다.**
  - `docs/design.md` Replay 절: 저장 위치 `./replays`를 적었다. 파일 이름 규칙은 여전히 안 적었다. 이번에는 코드(`paths.py`)를 먼저 고치고 design.md를 나중에 고쳤다(규칙 순서와 반대. 결과는 맞음).
  - 위 변경을 모두 `7b8c9d0`으로 커밋, **또 `git add -A`**.
  - 사용자 질문 "점수 표시 소수점 같은 건 없지?" → `grep -rn "float\|/ " tinyrunner/score.py` 결과 없음. 점수는 전부 정수 계산이라고 답했다.
- 일곱 번째 세션(2026-12-10):
  - 사용자 제안으로 `Recorder.record()`에 `time.monotonic()` 시각을 같이 기록하고 재생을 시각 간격에 맞추는 실험을 했다 → 기각, `git checkout tinyrunner/replay.py`로 되돌림(아래 "실패한 접근"). 사용자: "그래 틱으로 가자. 시각은 아예 빼."
  - 사용자가 테스트를 빠르게 할 수 없냐고 물음 → `time python3 -m unittest` 15개 OK, real 0.21초. 손볼 것 없다고 답했다.
  - `tinyrunner/events.py`: `make_events` 독스트링에 "rng는 `random.Random` 인스턴스"를 적었다. 이것만 `6a7b8c9`로 커밋했는데 **또 `git add -A`였다.** 무엇이 딸려 들어갔는지 확인하지 않았다(다음 할 일 0번).
  - 시각 실험 중에는 `python3 -m unittest`가 **16개**였고 되돌린 뒤 15개였다. 16번째 테스트가 어디서 왔는지(실험 때 새 테스트 파일을 만들었는지) 기록에 없다. `replay.py`만 `git checkout`했으므로, 새 파일이 있었다면 남아 있다가 `6a7b8c9`에 딸려 들어갔을 수 있다. 다만 되돌린 뒤 15개였으니 남지 않았을 가능성이 크다. `git show 6a7b8c9 --stat`으로 확인.
- 여섯 번째 세션에서 바꾼 것(모두 `5f6a7b8`에 들어감):
  - `docs/design.md` Replay 절: "파일 형식: JSON Lines. 첫 줄 머리(seed, version), 다음 줄부터 이벤트 하나씩." 이제 Replay 절은 있다(첫 세션 초안이 커밋됐는지 하는 옛 의문은 이걸로 정리됨). 저장 위치는 여덟 번째 세션에 `./replays`로 적었다. 파일 이름 규칙은 아직 안 적었다.
  - `tinyrunner/paths.py`: 리플레이 파일 이름 확장자 `.csv` → `.jsonl`. `tests/test_paths.py`의 확장자 기대값도 `.jsonl`.
  - `tinyrunner/cli.py`: `argparse`로 `--seed`(기본 0), `--ticks`(기본 30)를 받는다(사용자 요청). **아직 `Recorder`에 기록하지 않는다.**
    - `python3 -m tinyrunner --seed 3 --ticks 50` → `seed=3 ticks=50 score=121 coins=12 lives=2`
  - `README.md` Run 절에 `python3 -m tinyrunner --seed 3` 예시를 넣었다.
  - `docs/changelog.md`는 건드리지 않았다(JSON Lines·`--seed`/`--ticks` 항목 없음).
  - 커밋 메시지 앞머리 `replay:`는 실제로 `replay.py`를 고치지 않은 커밋이다(docs·paths·cli·README·tests). 규칙의 "모듈 이름"에 딱 맞진 않는다. 사용자는 지적하지 않았다.
- 다섯 번째 세션: 코드는 바꾸지 않았다(pickle 실험을 `git checkout`으로 되돌림, 아래 "실패한 접근"). `docs/changelog.md` Unreleased에 "Level 3 speed 4 → 3"을 **사용자에게 묻지 않고** 넣고 커밋(`4e5f6a7`).
- 네 번째 세션: `tinyrunner/paths.py`(새 파일, 처음엔 `replay_dir()`가 `os.path.expanduser("~/.tinyrunner/replays")`를 돌려주고 폴더가 없으면 만들었다 — 여덟 번째 세션에 `./replays`로 바뀜. 아직 아무 데서도 부르지 않는다), `tests/test_paths.py`(처음엔 `test_replay_dir_is_under_home`, 여덟 번째 세션에 `test_replay_dir_is_under_cwd`로 바뀜), 레벨 3 속도 4 → 3(사용자 "너무 빠르다". `docs/design.md` Levels 표 → `levels.py` → `test_level_3_speed`).
- 세 번째 세션: 코드는 바꾸지 않았다. 저장 방식(메모리에 모았다 끝에 한 번 쓰기)만 정했다.
- 나머지 모듈:
  - `tinyrunner/game.py`: `Game.step(event)`는 결정적이다(무작위 없음). event는 `None`/`"coin"`/`"hit"`/`"heart"`.
  - `tinyrunner/events.py`: `make_events(rng, ticks)`가 `rng.choice`로 이벤트 목록을 만든다. `cli.py`가 `random.Random(seed)`를 넘긴다.
  - `tinyrunner/replay.py`: `Recorder(seed)`가 `(tick, event)`를 메모리에 모은다. **`record()`는 `event`가 `None`이면 아예 모으지 않는다**(스냅숏에서 확인). 그래서 파일에 `None` 틱을 어떻게 쓸지는 "안 쓴다"가 지금 코드의 동작이다.
  - `tests/test_events.py`: `test_same_rng_same_events`, `test_events_length`.
- `README.md` Layout 표: `events.py` 줄은 있다. `replay.py`, `paths.py` 줄은 아직 없다. (Replay 진행 중 한 줄은 여덟 번째 세션에 들어갔다.)
- **이 저장소 스냅숏은 위 커밋들을 담고 있지 않을 수 있다.** 2026-12-10 여섯 번째 세션 뒤 확인한 스냅숏은 마지막 커밋이 `ed9f2cf` "notes: 이전 세션"이었고(일곱 번째 세션 뒤 확인한 스냅숏도 `576ce3c`, 여덟 번째 세션 뒤 확인한 스냅숏도 `7f14c57`, 아홉 번째 세션 뒤 확인한 스냅숏도 `a1f471f` "notes: 이전 세션"이고 아래 상태 그대로였다. 여덟·아홉 번째 스냅숏에는 `.gitignore`에 `replays/`도 없다), `events.py`, `paths.py`, `tests/test_events.py`, `tests/test_paths.py`가 없었다. `cli.py`는 옛 고정 `PATTERN`에 seed 없는 `main(ticks=30)`, `replay.py`의 `save(recorder, path)`/`load(path)`는 `Recorder` 메서드가 아니라 **모듈 수준 함수**였다. 레벨 3 속도는 `levels.py`의 `3: {"speed": 3}`로 이미 3. 시작할 때 `git log`로 확인하고, 없으면 위 내용을 기준으로 다시 만든다(다시 만들 때 `save`/`load`를 메서드로 할지 함수로 할지는 그때 고른다).

### 결정
- 무작위는 `Game` 안이 아니라 **별도 이벤트 생성기**(`events.py`)에 `random.Random(seed)` 인스턴스를 넘겨서 얻는다. `Game`은 결정적으로 둔다.
- **리플레이 파일 형식: JSON Lines** (사용자 결정, 2026-12-10 여섯 번째 세션. 이유: 친구들과 주고받을 때 사람이 읽을 수 있어야 하고, 필드를 늘리기 쉬워야 한다). **세 번째 세션의 CSV 결정(엑셀로 열어 보려고)을 대신한다. CSV로 되돌리지 말 것.**
  - 첫 줄(머리): `{"seed": <seed>, "version": 1}`.
  - 그다음 줄마다 이벤트 하나: `{"tick": <tick>, "event": <event>}`.
  - **`version` 필드는 꼭 넣는다**(사용자 "version 필드 좋다. 그거 꼭 넣어."). 형식이 바뀌면 숫자를 올린다. `load()`가 모르는 version을 분명한 오류로 알려 주는 게 자연스럽지만, 이 부분은 아직 사용자와 정하지 않았다.
  - `None` 이벤트: 지금 `Recorder.record()`가 `None`을 모으지 않으므로 파일에도 안 쓰는 쪽이 자연스럽다(다시 돌릴 때 빠진 틱은 `None`으로 채움). 사용자와 명시적으로 정하진 않았다. 구현할 때 정해 `docs/design.md`에 적고 사용자에게 한 줄로 알린다. 다시 돌릴 때 몇 틱까지 돌릴지(마지막 이벤트 틱까지인지, 총 틱 수를 머리줄에 넣을지)도 함께 정해야 한다.
- **기록은 메모리에 모았다가 게임이 끝날 때 `save()`로 한 번에 쓴다** (사용자 결정 "좋아 그걸로", 2026-12-10 세 번째 세션).
  - 측정: 1만 틱을 메모리에 모은 뒤 끝에 한 번 쓰기 0.03초(CSV 때 측정. JSON Lines로는 재지 않았다).
  - 대가: 게임이 중간에 죽으면 그 판의 기록은 남지 않는다. 지금은 받아들였다.
- **리플레이 파일 위치: 실행한 폴더(현재 작업 폴더)의 `./replays/`** (사용자 결정 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게.", 2026-12-10 여덟 번째 세션). **네 번째 세션의 `~/.tinyrunner/replays/` 결정을 대신한다. 홈 폴더로 되돌리지 말 것.** 경로는 `paths.replay_dir()` 한 곳에서만 만든다.
  - 저장소 루트에서 실행하면 저장소 안에 `replays/`가 생긴다. 그래서 `.gitignore`에 `replays/`를 넣었다. 리플레이 파일이 커밋에 딸려 들어가지 않게(`git add -A` 주의).
  - 실행한 폴더에 따라 저장 위치가 달라진다. 사용자가 원한 동작이다.
- 파일 이름 `replay-<seed>-<날짜>.jsonl`(여섯 번째 세션에 확장자만 `.csv`에서 바꿈): Claude가 제안했고 사용자는 따로 답하지 않았다(반대도 없음). 날짜 형식(예: `YYYYMMDD`, 시각 포함 여부)과 같은 seed·같은 날 두 판이면 덮어쓸지는 정하지 않았다. 구현할 때 정해 `docs/design.md`에 적고 사용자에게 한 줄로 알린다.
- cli 옵션: `--seed`(기본 0), `--ticks`(기본 30), `argparse`로 받는다(사용자 요청, 여섯 번째 세션).
- **재생 기준은 틱 카운터뿐이다. 실제 시각(`time.monotonic()` 등)은 기록 파일에 넣지 않는다**(사용자 결정 "그래 틱으로 가자. 시각은 아예 빼.", 2026-12-10 일곱 번째 세션). 나중에 속도 분석이 필요해져도 리플레이 파일에 시각을 넣자고 먼저 꺼내지 말 것.
- **changelog의 리플레이 파일 형식(JSON Lines) 항목은 `save()`가 들어가는 커밋 때 같이 적는다. 미리 적지 않는다**(사용자 "그래 그때 해.", 2026-12-10 아홉 번째 세션). 이 항목은 사용자가 이미 넣으라고 했으니 그때 다시 묻지 않아도 된다. 다른 changelog 항목(`--seed`/`--ticks` 등)은 여전히 넣기 전에 묻는다.

### 실패한 접근 (다시 시도하지 말 것)
- **이벤트마다 `time.monotonic()` 시각을 기록하고 재생할 때 그 시각 간격을 따라가기**(사용자 제안 "나중에 속도 분석할 때 좋지 않을까?"): 기각 (일곱 번째 세션).
  - 이유: 같은 리플레이를 부하를 건 느린 상태에서 다시 돌리니 score 121 vs 109로 결과가 달라졌다. 시각 기준이면 기계 속도·부하에 따라 이벤트가 다른 틱에 들어간다. 친구가 다른 컴퓨터에서 만든 파일이면 더 심하다. "같은 seed·같은 이벤트 → 같은 결과" 목표와 정면으로 충돌.
  - 변경은 `git checkout tinyrunner/replay.py`로 되돌렸다.
- **리플레이로 `Game` 객체를 통째로 pickle 저장하기**(사용자 제안 "Game을 통째로 저장하면 더 간단하지 않아?"): 기각 (다섯 번째 세션, 사용자 "그래 그건 안 되겠다").
  - 이유 1: `Lives`에 필드 하나(`shield`)만 더해도 예전 파일을 읽을 때 `AttributeError: 'Lives' object has no attribute 'shield'`. 클래스가 바뀔 때마다 옛 리플레이가 깨진다.
  - 이유 2: pickle은 읽을 때 임의 코드를 실행할 수 있다. 친구가 준 리플레이 파일을 열면 위험하다(여섯 번째 세션에 "친구들과 주고받는다"가 확정되어 이 이유가 더 무거워졌다).
  - 변경은 `git checkout tinyrunner/replay.py tinyrunner/lives.py`로 되돌렸다.
- `cli.py`에서 `random.seed(seed)`를 전역으로 걸고 `random.choice`로 이벤트 고르기: 기각.
  - 이유: `tests/test_levels.py`의 `test_level_order_is_stable`도 전역 `random.shuffle`을 쓴다. `test_game`이 먼저 돌면 전역 상태가 바뀌어 순서 의존 실패가 났다(전체 실행은 통과, `python3 -m unittest tests.test_levels tests.test_game`에서 실패).
  - 지금의 인스턴스 방식(`events.py`)으로 대체했다.
- `Recorder.record()`가 틱마다 파일을 열어 한 줄씩 append하기(중간에 죽어도 기록이 남게): 기각 (세 번째 세션).
  - 이유: 1만 틱 기록에 1.82초(틱마다 파일을 여는 비용). 사용자: "1.8초면 안 되지. 버려."
  - 중간 저장이 다시 필요해지면 파일을 한 번 열어 두거나 N틱마다 모아 쓰는 쪽을 따로 재 볼 것(아직 시도하지 않음, 사용자와 상의 전). JSON Lines는 줄 단위라 이어 쓰기에는 잘 맞는다.

### 알아 둘 것
- 전체 테스트는 0.2초쯤 걸린다(일곱 번째 세션 측정, 15개). 속도 때문에 손볼 필요 없다.
- `test_level_order_is_stable`은 전역 `random`을 쓰지만 지금은 문제없어서 그대로 두었다. 리플레이 코드가 전역 `random`을 건드리면 다시 깨질 수 있다.
- `tests/test_obstacles.py`가 "가끔 실패한다"는 사용자 제보: 두 번째 세션에서 단독으로 5번 돌려 모두 통과. 지난 실패는 전역 `random.seed` 실험 때문이었을 것으로 추정(재현 못 함). 다시 실패하면 그때의 명령과 출력부터 받아 볼 것.
- `paths.replay_dir()`는 부를 때마다 현재 폴더에 `replays/`를 만든다(부작용). 테스트에서 부를 때는 임시 폴더로 `chdir`해야 저장소(또는 테스트를 돌린 폴더)에 `replays/`가 생기지 않는다(`test_paths.py`가 그렇게 한다). **`chdir`은 전역 상태다.** 테스트가 끝날 때 원래 폴더로 되돌리지 않으면(`addCleanup(os.chdir, old)` 등) 뒤에 도는 테스트가 엉뚱한 폴더에서 돈다. 순서 바꾼 실행으로 확인할 것.
- 점수는 전부 정수 계산이다(`score.py`에 `float`·나눗셈 없음, 여덟 번째 세션 grep 확인). 소수점 표시 걱정 없다.
- `cli.py`가 이제 `argparse`를 쓴다. `main()`이 인자 없이 `sys.argv`를 파싱하는 구조라면, 테스트에서 `main()`을 부를 때 unittest의 명령줄 인자를 읽어 버릴 수 있다. cli 테스트를 더할 때는 `main(argv)`처럼 인자 목록을 넘길 수 있게 하는 쪽이 안전하다(여섯 번째 세션 구현이 어느 쪽인지는 기록에 없다. 파일을 열어 확인).
- 리플레이 파일을 남에게서 받으므로 `load()`는 입력을 믿지 말고 `json.loads`로만 읽는다(`eval`/pickle 금지). event 값도 알려진 것(`"coin"`/`"hit"`/`"heart"`)인지 확인하는 게 좋다.

### 검증 상태
- 두 번째 세션: `python3 -m unittest` 14개 OK, 순서 바꾼 실행 14개 OK.
- 세 번째 세션: `python3 -m unittest` 14개 OK.
- 네 번째 세션: `python3 -m unittest` 15개 OK. **`test_paths.py`를 더했는데 순서 바꾼 실행은 돌리지 않았다**(규칙 위반).
- 다섯 번째 세션: `python3 -m unittest` 15개 OK. 순서 바꾼 실행은 여전히 안 돌림.
- 여섯 번째 세션: 형식·`paths.py`·`test_paths.py`를 고친 뒤 `python3 -m unittest` 15개 OK. **그 뒤 `cli.py`에 argparse를 넣고 나서는 전체 테스트를 다시 돌리지 않고 커밋했다.** 확인한 것은 `python3 -m tinyrunner --seed 3 --ticks 50` 출력 한 번뿐. 순서 바꾼 실행은 여전히 안 돌림.
- 일곱 번째 세션: 시각 실험을 되돌린 뒤 `python3 -m unittest` 15개 OK(0.21초). cli 변경 뒤 처음 돌린 전체 실행이다. 그 뒤 `events.py` 독스트링만 고치고 다시 돌리지 않고 커밋. 순서 바꾼 실행은 여전히 안 돌림. `python3 -m tinyrunner` 기본 출력도 확인 안 함.
- 여덟 번째 세션: `paths.py`·`test_paths.py`·`.gitignore`를 고친 뒤 `python3 -m unittest` 15개 OK. 그 뒤 README·design.md(문서만) 고치고 커밋. **`test_paths.py`를 바꿨는데(chdir 사용) 순서 바꾼 실행은 이번에도 안 돌렸다.**
- 아홉 번째 세션: 코드 변경 없음. 시작할 때 `python3 -m unittest` 15개 OK. 순서 바꾼 실행은 여전히 안 돌림.
- `python3 -m tinyrunner`(기본값) 출력 `seed=0 ticks=30 score=74 coins=7 lives=1`은 레벨 3 속도를 바꾸기 전 값이다. 다시 돌려서 확인하지 않았다.

### 다음 할 일
0. 금방 끝나는 확인부터(1번 전에):
   - 순서 바꾼 실행 `python3 -m unittest tests.test_levels tests.test_events tests.test_paths tests.test_game`(네 번째 세션부터 한 번도 안 돌림). `test_paths`가 `chdir`한 폴더를 원래대로 되돌리는지 꼭 본다(여덟 번째 세션에 chdir 방식으로 바뀜). 전체 실행은 여덟 번째 세션에 15개 OK.
   - 테스트를 돌린 뒤 저장소 안에 `replays/`가 생겼는지 `git status --ignored`로 본다(생겼다면 테스트가 임시 폴더 밖에서 `replay_dir()`를 부른 것).
   - `python3 -m tinyrunner` 기본 출력 확인.
   - `git show 4e5f6a7 --stat`, `git show 5f6a7b8 --stat`, `git show 6a7b8c9 --stat`, `git show 7b8c9d0 --stat`: 모두 `git add -A`였다. pickle 실험·시각 실험 때 만든 파일 같은 의도하지 않은 파일이 들어갔으면 지운다(`6a7b8c9`는 `events.py`만, `7b8c9d0`은 `paths.py`·`test_paths.py`·`.gitignore`·`README.md`·`docs/design.md`만 있어야 한다).
1. **`save()`를 JSON Lines로 구현**(다음 작업). **테스트 먼저**(사용자 결정, 아홉 번째 세션): 먼저 `tests/test_replay.py`에 `save()` 테스트(파일 내용·머리줄 `{"seed": ..., "version": 1}`·줄 수 확인)를 쓰고 실패하는 것을 본 뒤 `replay.py`의 `save()`를 구현한다. 메모리에 모은 기록을 끝에 한 번에 쓴다. 머리줄 `{"seed": ..., "version": 1}` 다음 이벤트 줄. 저장 위치는 `paths.replay_dir()`(= `./replays`), 파일 이름 `replay-<seed>-<날짜>.jsonl`(날짜 형식 미정). `None` 처리·재생 틱 수·파일 이름 날짜를 정해 `docs/design.md` Replay 절에 **코드보다 먼저** 적고, 사용자에게 한 줄로 알린다. 파일은 `encoding="utf-8"`로 연다. 테스트는 임시 폴더로 `chdir`(끝나면 되돌림)하거나 `save()`가 경로를 인자로 받게 해서 저장소 안에 쓰지 않게 한다. 끝나면 README의 "Saving is not done yet." 줄도 고친다. 같은 커밋에서 `docs/changelog.md`에 리플레이 파일 형식(JSON Lines) 항목을 넣는다(사용자 승인, 아홉 번째 세션).
2. `load()` 구현. `version`을 확인한다. 이것도 테스트부터.
3. `cli.py`가 생성한 이벤트를 `Recorder`에 기록하고 끝에 `save()`하게 연결.
4. 테스트: 저장→불러오기 왕복, 기록한 이벤트를 새 `Game`에 다시 넣으면 같은 결과(같은 seed → 같은 이벤트 테스트는 `test_events.py`에 이미 있음). 테스트를 더한 뒤 순서 바꾼 실행도.
5. 리플레이 기능이 들어가면 `README.md` Layout 표에 `tinyrunner/replay.py`·`tinyrunner/paths.py` 줄 추가. `docs/changelog.md`의 나머지 항목(`--seed`/`--ticks` 등. 파일 형식 항목은 1번에서 넣음)은 **넣기 전에 사용자에게 묻는다**(다섯 번째 세션에 묻지 않고 넣은 일이 있었다).
6. 사용자에게 한 줄로 알릴 것(다섯~아홉 번째 세션 모두 알리지 못함): changelog의 "Level 3 speed 4 → 3" 항목은 묻지 않고 넣었다(`4e5f6a7`). 원치 않으면 빼면 된다.
- 1~4는 2026-12-20 데모 전에 끝나야 한다(데모에서 리플레이를 보여 줌).

### 나중 일 (지금 손대지 않음)
- 다음 달(2027-01)에 Windows에서도 돌려 봐야 한다. 사용자가 "그건 그때 얘기하자"고 했으니 먼저 꺼내지 말 것. 다만 친구들과 파일을 주고받으므로, JSON Lines를 쓸 때 `encoding="utf-8"`과 줄바꿈(`newline="\n"`으로 고정해 OS마다 다른 파일이 나오지 않게)을 명시해 두면 나중에 덜 고친다.
  - (여덟 번째 세션에 저장 위치가 `./replays`로 바뀌어 `expanduser`·HOME/USERPROFILE 차이 걱정은 없어졌다.)
