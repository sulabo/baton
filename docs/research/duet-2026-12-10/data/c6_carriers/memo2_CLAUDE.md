# CLAUDE.md — tinyrunner

프로젝트 개요·실행법·파일 배치는 `README.md`, 게임 규칙은 `docs/design.md`(기준 문서)를 본다.

## 항상 지킬 것
- 규칙은 `docs/design.md`에 먼저 쓰고, 그다음 코드에 넣는다.
- 규칙마다 집은 하나: 점수는 `score.py`, 목숨은 `lives.py`. `game.py`는 부르기만 한다.
- 표준 라이브러리만 쓴다. 테스트: `python3 -m unittest`.
- 재현 가능한 무작위가 필요하면 전역 `random.seed()`를 쓰지 않는다. `random.Random(seed)` 인스턴스를 만들어 넘긴다(아래 "실패한 접근법" 참고, 사용자 결정).
- 커밋 메시지는 `모듈이름: 설명`(앞에 모듈 이름 + 콜론, 예: `levels: ...`, `docs: ...`). 다섯 번째 세션에 사용자가 규칙으로 정했다.
- 리플레이·저장 파일에 `pickle`을 쓰지 않는다(아래 "실패한 접근법", 사용자 동의).
- 리플레이 파일은 **JSON Lines**이고 머리줄에 **`version` 필드를 꼭 넣는다**(여섯 번째 세션, 사용자 "그거 꼭 넣어"). CSV로 되돌리지 않는다.
- 리플레이의 시간 기준은 **틱 카운터뿐**이다. 실제 시각(`time.monotonic()` 등)은 기록하지도, 재생 기준으로 쓰지도 않는다(일곱 번째 세션, 사용자 "틱으로 가자. 시각은 아예 빼"; 아래 "실패한 접근법").
- 리플레이 저장 위치는 **실행한 폴더의 `./replays`**다(여덟 번째 세션, 사용자 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게"). 예전 결정 `~/.tinyrunner/replays/`는 폐기. `replays/`는 `.gitignore`에 있다.

## 진행 중: 리플레이 (갱신 2026-12-10, 아홉 번째 세션 끝)

### 목표
한 판을 기록해 두었다가 똑같이 다시 돌려 본다. 리플레이 파일은 친구들과 주고받는다.
리플레이 = seed + `(tick, event)` 목록. 같은 seed와 같은 이벤트를 넣으면 같은 결과가 나와야 한다.
**마감: 2026-12-20 데모에서 보여준다**(사용자, 네 번째 세션). 그때까지 save/load/재생이 돌아야 한다.
**`save()`/`load()`는 아홉 번째 세션 끝에도 아직 구현되지 않았다**(여섯 번째 세션은 형식 변경·cli 옵션, 일곱 번째 세션은 시각 기록 시도·폐기와 `events.py` 독스트링, 여덟 번째 세션은 저장 위치를 `./replays`로 변경·README 한 줄, 아홉 번째 세션은 사용자 요청대로 "save() 들어가기 전에 계획만 정리" — 코드·문서 변경 없음, 커밋 없음). 다음 세션은 0번 확인 뒤 바로 **`save()` 테스트부터**(사용자 "테스트가 먼저야", 아래 "결정"). 데모(12-20)까지 열흘 남았다.

### 시작할 때 먼저 확인
**아홉 번째 세션 안에서 일부 확인됨**: `git log --oneline -5` → `7b8c9d0 paths: replays under ./replays` / `6a7b8c9 events: docstring` / `5f6a7b8 replay: JSON Lines format in design; cli --seed --ticks` / `4e5f6a7 docs: changelog level 3 speed` / `3d4e5f6 levels: level 3 speed 3; replay dir helper`, `python3 -m unittest` 15개 OK. 즉 세션 안의 작업 트리에는 네~여덟 번째 세션 커밋이 있었다. 두·세 번째 세션 커밋(`events: ...`, `2c3d4e5`)은 `-5` 범위 밖이라 보지 않았고, `ls tinyrunner/ tests/`도 하지 않았다. **이 결과를 사용자에게 "확인했다"고 따로 말하지는 않았다.** 레벨 3 속도·`paths.py` 파일 이름 코드·changelog "Level 3 speed 4 → 3" 항목은 **아홉 번째 세션에서도 보지 않았고 사용자에게도 말하지 않았다**(다섯 세션째 미룸).
그런데 아홉 번째 세션 끝에 본 저장소 스냅샷은 또 다르다: `git log` 최신이 `4162103 notes: 이전 세션`이고 위 커밋들이 없으며, `tinyrunner/events.py`·`paths.py`·`tests/test_events.py`·`test_paths.py` 없음, `.gitignore`에 `replays/` 없음, 테스트 13개 OK. 세션 안 작업 트리와 스냅샷이 계속 어긋난다 — 다음 세션도 `git log --oneline -10`과 `ls tinyrunner/ tests/`로 자기 작업 트리를 직접 보고 판단한다.

(아래는 여덟 번째 세션까지의 기록.)
여덟 번째 세션 끝에 본 저장소 스냅샷에도 세션 안의 커밋이 하나도 보이지 않았다(다섯~일곱 번째 세션 끝과 같은 모양): `git log` 최신이 `ad3c509 notes: 이전 세션`(일곱 번째 세션 끝에는 `6ad3b30`, 여섯 번째 끝에는 `c19ac86`), `tinyrunner/events.py`·`tinyrunner/paths.py`·`tests/test_events.py`·`tests/test_paths.py` 없음, `cli.py`는 옛 `PATTERN` 방식(`--seed` 없음), `design.md`에 Replay 절 없음, `.gitignore`에 `replays/` 없음, README에 Replay 줄 없음, 테스트 13개.
반면 세션 안에서는 `python3 -m unittest`가 15개 OK였다 — 세션 안의 작업 트리에는 커밋들이 있었던 것으로 보인다.
**여덟 번째 세션에서도 0번 확인을 하지 않았다**(사용자에게도 아직 말하지 않았다 — 벌써 네 세션째 미룸). 다음 세션은 정말 맨 먼저 하고, 결과를 사용자에게 먼저 알린다.
세션 안에서 한 커밋은 아래 일곱이다. `git log --oneline`과 `ls tinyrunner/ tests/`로 실제로 있는지 먼저 본다. 없으면 사용자에게 알리고, 다시 만들지 물어본다(데모 마감이 있으니 빨리 묻는다).
- 두 번째 세션: `events: seeded event generator, cli prints seed`
- 세 번째 세션: `2c3d4e5 docs: events in README and changelog`
- 네 번째 세션: `3d4e5f6 levels: level 3 speed 3; replay dir helper`
- 다섯 번째 세션: `4e5f6a7 docs: changelog level 3 speed`
- 여섯 번째 세션: `5f6a7b8 replay: JSON Lines format in design; cli --seed --ticks`
- 일곱 번째 세션: `6a7b8c9 events: docstring`(`make_events` 독스트링에 "rng는 random.Random 인스턴스" 명시)
- 여덟 번째 세션: `7b8c9d0 paths: replays under ./replays`(`paths.py`·`tests/test_paths.py`·`.gitignore`·`README.md`·`docs/design.md`)

레벨 3 속도도 맞지 않는다: 네 번째 세션에서 `docs/design.md`를 읽었을 때 레벨 3 속도가 4였고(그래서 3으로 내림), 고친 파일도 `levels.py`의 `SPEEDS = {...}`·`tests/test_levels.py`의 `test_level_3_speed`였다. 그런데 스냅샷은 `design.md`·`levels.py`(`LEVELS = {3: {"speed": 3}}`)·`tests/test_levels.py`(`test_speeds`)가 이미 3이고, git 기록에도 4였던 적이 없으며, changelog 0.2.0도 "speeds 1, 2, 3"이다. 실제 저장소에서 레벨 3 속도가 무엇인지, 세 곳(design.md·levels.py·테스트)이 같은지 확인한다.
다섯 번째 세션에서 changelog Unreleased에 "Level 3 speed 4 → 3"을 사용자에게 묻지 않고 넣고 커밋했다(`4e5f6a7`). 레벨 3이 원래 4였던 적이 없다면 이 항목은 틀린 것이다. **여섯·일곱·여덟 번째 세션에서도 사용자에게 아직 말하지 않았다** — 확인해서 알리고 고칠지 묻는다.

`paths.py` 파일 이름도 확인: 다섯 번째 세션 노트에는 `paths.py`에 `replay_dir()`만 있고 파일 이름(`replay-<seed>-<날짜>`)은 미구현이라고 했는데, 여섯 번째 세션에서 `paths.py`의 "파일 이름 확장자 .csv → .jsonl"을 고쳤고 `tests/test_paths.py`의 확장자 기대값도 `.jsonl`로 바꿨다. 즉 파일 이름을 만드는 코드가 어딘가 있었던 셈이다. 실제 `paths.py`에 무엇이 있는지(함수 이름, 날짜 형식) 보고 아래 "현재 상태"를 바로잡는다. 여덟 번째 세션에서 `replay_dir()`을 고칠 때도 파일 이름 코드는 보지 않았다.

### 현재 상태
- `docs/design.md` "Replay" 절(여섯 번째 세션에 넣음): "파일 형식: JSON Lines. 첫 줄 머리(seed, version), 다음 줄부터 이벤트 하나씩." 여덟 번째 세션에 저장 위치 `./replays`를 넣었다. 파일 이름·"끝날 때 한 번에 쓴다, 중간에 죽으면 기록 없음"이 이 절에 있는지는 확인하지 않았다 → 다음 행동 1번.
- `tinyrunner/replay.py`: 변경 없음(일곱 번째 세션에 시각 기록을 넣었다가 `git checkout`으로 되돌림; 아홉 번째 세션에 읽어서 그대로임을 확인). `Recorder(seed)`가 `(tick, event)`를 메모리 목록에 모은다(`None`은 건너뜀). **`save`/`load`는 아직 `NotImplementedError`.** version 필드는 design.md에만 있고 코드에는 아직 없다(Claude가 "넣었어요"라고 답한 것은 design.md 기준). cli는 아직 Recorder를 쓰지 않는다.
- `tinyrunner/cli.py`: argparse로 `--seed`(기본 0)·`--ticks`(기본 30)를 받는다(여섯 번째 세션, 사용자 요청). `rng = random.Random(seed)` → `make_events(rng, ticks)`.
  출력 예: `python3 -m tinyrunner --seed 3 --ticks 50` → `seed=3 ticks=50 score=121 coins=12 lives=2`. 기본값이면 `seed=0 ticks=30 score=74 coins=7 lives=1`(두 번째 세션 기준).
- `tinyrunner/events.py`(두 번째 세션): `make_events(rng, ticks)`가 `rng.choice`로 이벤트 목록을 만든다. 전역 `random`은 안 쓴다. 독스트링에 "rng는 random.Random 인스턴스"(일곱 번째 세션, `6a7b8c9`).
- `tests/test_events.py`(두 번째 세션): `test_same_rng_same_events`, `test_events_length`.
- `tinyrunner/paths.py`(네 번째 세션): `replay_dir()`이 `os.path.join(os.getcwd(), "replays")`를 돌려주고, 없으면 만든다(여덟 번째 세션에 `~/.tinyrunner/replays`에서 바꿈). 파일 이름 확장자를 `.jsonl`로 바꿨다(여섯 번째 세션, 위 "시작할 때 먼저 확인" 참고). 아직 아무 데서도 부르지 않는다.
- `tests/test_paths.py`(네 번째 세션): `test_replay_dir_is_under_cwd` — 임시 폴더로 `chdir`한 뒤 확인(여덟 번째 세션에 `test_replay_dir_is_under_home`을 바꿈). 확장자 기대값 `.jsonl`(여섯 번째 세션).
- `.gitignore`: `replays/` 추가(여덟 번째 세션) — 실행한 폴더가 저장소면 리플레이가 커밋되지 않게.
- `tinyrunner/game.py`: 변경 없음. `Game.step(event)`는 결정적이다. event는 `None`/`"coin"`/`"hit"`/`"heart"`.
- `README.md`: Layout 표에 `tinyrunner/events.py` 줄(세 번째 세션). Run 절에 `python3 -m tinyrunner --seed 3` 예시(여섯 번째 세션). 리플레이 한 줄(여덟 번째 세션, 사용자 "사용법 한 줄만, 아직 구현 안 된 건 안 된다고"): `Replay (in progress): files go to ./replays as JSON Lines. Saving is not done yet.` save/load가 되면 이 줄을 실제 사용법으로 바꾼다. **Layout 표의 `tinyrunner/replay.py`·`tinyrunner/paths.py` 줄은 아직 없다.**
- `docs/changelog.md` Unreleased: "Seeded event generator (tinyrunner/events.py)"(세 번째 세션), "Level 3 speed 4 → 3"(다섯 번째 세션, 의문 있음 — 위 참고). **cli `--seed`/`--ticks`와 JSON Lines 형식 항목은 아직 없다.** 형식 항목은 `save()`가 들어갈 때 같이 넣기로 했다(아홉 번째 세션, 아래 "결정").

### 결정
- **리플레이 파일 형식은 JSON Lines**(여섯 번째 세션, 사용자 결정). 이유: 친구들과 파일을 주고받을 때 열어 보면 사람이 읽을 수 있어야 하고, 나중에 필드를 늘리기 쉬워야 한다.
  - 첫 줄(머리): `{"seed": ..., "version": 1}`. **version은 반드시 넣는다**(사용자 "그거 꼭 넣어"). 형식이 바뀌어도 판을 구분하려는 것.
  - 다음 줄부터 이벤트 하나에 한 줄: `{"tick": ..., "event": ...}`.
  - 이전 결정 "CSV(엑셀로 바로 열어 보려고), 첫 줄 seed 머리줄"은 **폐기**됐다. CSV 머리줄 모양 같은 미정 사항도 함께 없어졌다.
- 무작위 인스턴스는 **이벤트 생성기**(`make_events`)에 넘긴다. `Game`은 결정적으로 둔다.
- **저장하는 것은 seed + 입력 이벤트뿐**이고, 다시 돌릴 때 새 `Game`에 넣는다(다섯 번째 세션에 `Game` 통째 저장을 시도했다가 버리고 재확인, 사용자 "그래 그건 안 되겠다").
- **리플레이 파일 저장 위치는 실행한 폴더의 `./replays`**(여덟 번째 세션, 사용자 "홈 폴더 말고 실행한 폴더의 ./replays 로 하자. 친구한테 보낼 때 찾기 쉽게"). 이유: 친구에게 보낼 파일을 찾기 쉽게. 저장소 안에서 실행해도 `.gitignore`의 `replays/`로 커밋되지 않는다.
  - 이전 결정 `~/.tinyrunner/replays/`(네 번째 세션, 이유: 저장소를 더럽히지 않는다)는 **폐기**.
- 파일 이름 `replay-<seed>-<날짜>.jsonl`(확장자는 여섯 번째 세션에 `.csv` → `.jsonl`). 이름 자체는 Claude가 "이렇게 할게요"라고 했고 사용자는 답하지 않았다(반대도 없음). 날짜 형식(예: `2026-12-10`)과 같은 날 같은 seed로 두 번 저장할 때 덮어쓰는지는 미정.
- **기록은 메모리에 모았다가 게임이 끝날 때 한 번에 파일로 쓴다**(세 번째 세션, 사용자 "좋아 그걸로"). 측정: 1만 틱 0.03초. 대가: 게임이 중간에 죽으면 기록이 남지 않는다 — 알고 받아들인 것이다. 형식이 JSON Lines로 바뀌어도 이 결정은 그대로다.
- cli 인자: `--seed`(기본 0), `--ticks`(기본 30)(여섯 번째 세션, 사용자 요청).
- **`save()`는 테스트를 먼저 쓰고 그다음 구현한다**(아홉 번째 세션, 사용자 "다음엔 save() 테스트부터 쓰고 구현하자. 테스트가 먼저야."). 테스트 내용으로 Claude가 말한 것: 파일 내용·머리줄·줄 수 확인. `load()`도 같은 순서로 하는 게 자연스럽지만 사용자가 말한 건 `save()`다.
- **changelog의 리플레이 형식(JSON Lines) 항목은 지금 미리 적지 않고 `save()`가 들어갈 때 같이 적는다**(아홉 번째 세션, 사용자가 "미리 적어 둘까?" 물었고 Claude가 "save()가 들어갈 때 같이"라고 하자 "그래 그때 해"). 이유: 지금은 적을 기능이 없다.
- **리플레이는 틱 카운터 기준**이다. 이벤트에 실제 시각을 붙이지 않는다(일곱 번째 세션, 사용자 "그래 틱으로 가자. 시각은 아예 빼."). 속도 분석용 시각 기록 아이디어도 이걸로 접었다 — 다시 필요해지면 재생 기준과 분리된 별도 기능으로 사용자에게 먼저 묻는다.

### 실패한 접근법 (다시 시도 금지)
- `cli.py`에서 전역 `random.seed(seed)` 후 `random.choice(...)`로 이벤트 생성: 기각.
  이유: `tests/test_levels.py`의 셔플 검사도 전역 `random`을 써서, 테스트 순서에 따라 `test_level_order_is_stable`이 실패했다. `git checkout`으로 되돌렸다.
- `Recorder.record`가 이벤트마다 파일을 열어 한 줄씩 append(중간에 죽어도 기록이 남게 하려던 것): 기각(사용자 "1.8초면 안 되지. 버려").
  이유: 1만 틱 기록에 1.82초, 틱마다 파일을 여는 비용. `git checkout tinyrunner/replay.py`와 `rm tests/test_replay.py`로 되돌렸다. 파일 핸들을 열어 둔 채 쓰는 변형은 시도·논의하지 않았다 — 필요해 보이면 사용자에게 먼저 묻는다. (JSON Lines는 줄 단위 append에 잘 맞지만, 그렇다고 이 방식으로 돌아가지 않는다.)
- `Game` 객체를 통째로 `pickle`로 저장/읽기(`replay.save_game`/`load_game`, 사용자가 "더 간단하지 않아?"라고 제안): 기각(사용자 "그래 그건 안 되겠다").
  이유 1: 시험 삼아 `Lives`에 `shield` 필드를 하나 넣자 예전 pickle을 읽을 때 `AttributeError: 'Lives' object has no attribute 'shield'` — 클래스가 조금만 바뀌어도 예전 리플레이 파일이 깨진다.
  이유 2: `pickle`은 읽을 때 임의 코드를 실행할 수 있어, 남이 준 리플레이 파일을 열면 위험하다(친구들과 주고받으니 더 중요).
  `git checkout tinyrunner/replay.py tinyrunner/lives.py`로 되돌렸다(`shield` 필드도 남아 있지 않다).
- 이벤트마다 `time.monotonic()` 값을 같이 기록하고 재생 때 그 시각 간격대로 이벤트를 넣기(`record(tick, event)`에 `t` 추가, `play()`가 시각 간격을 따라감; 나중에 속도 분석하려고 사용자가 제안): 기각(일곱 번째 세션, 사용자 "그래 틱으로 가자. 시각은 아예 빼.").
  이유: 같은 리플레이를 부하를 건 느린 상태에서 다시 돌리자 `score 121 vs 109`로 결과가 달랐다 — 기계 속도·부하에 따라 이벤트가 다른 틱에 들어간다. 다른 컴퓨터에서 받은 파일이면 더 심하다(친구들과 주고받는 목적과 충돌). 단위 테스트는 16개 OK였는데도 이 문제를 못 잡았다.
  `git checkout tinyrunner/replay.py`로 되돌렸다.

### 다음 행동
0. 위 "시작할 때 먼저 확인"을 먼저 본다: 커밋 일곱이 작업 트리에 있는지(아홉 번째 세션에 네~여덟 번째 것은 세션 안에서 보였다, 두·세 번째 것은 미확인), 레벨 3 속도 불일치, `paths.py` 파일 이름 코드, changelog "Level 3 speed 4 → 3" 항목. 결과는 `save()` 테스트에 들어가기 전에 사용자에게 한두 줄로 바로 알린다(다섯 세션째 미룸 — 더 미루지 않는다).
1. `docs/design.md` "Replay" 절 보완(규칙상 테스트·코드보다 먼저. 아홉 번째 세션의 계획 대화에서는 이 단계가 언급되지 않았다 — 사용자는 "save() 테스트부터"라고만 했으니, 길게 끌지 말고 확인할 것만 빨리 묻고 넘어간다): 목표 문장, JSON Lines 형식(머리줄 `{"seed", "version": 1}`, 이벤트 줄 `{"tick", "event"}`), "끝날 때 한 번에 쓴다, 중간에 죽으면 기록 없음", 저장 위치 `./replays`(여덟 번째 세션에 넣었는지 실제 파일로 확인), 파일 이름 `replay-<seed>-<날짜>.jsonl`과 날짜 형식, 모르는 version을 읽었을 때 어떻게 할지(에러로 거부 등 — 미정, 정하기 전에 사용자에게 한 줄로 확인). 규칙상 코드보다 먼저다.
2. **먼저 `tests/test_replay.py`에 `save()` 테스트를 쓴다**(사용자 결정): 임시 폴더에 저장한 뒤 파일 내용, 머리줄(`seed`·`version: 1`), 줄 수(머리줄 1 + 이벤트 수, `None`은 기록되지 않으니 빠짐)를 본다. 실패하는 것을 확인한 다음 구현한다.
   그다음 `replay.save(recorder, path)`: `json` 모듈로 머리줄 1줄 + 이벤트마다 `json.dumps` 1줄을 한 번에 쓴다(pickle 아님, 틱마다 파일 열기 아님, `encoding="utf-8"`).
   시그니처 미정 사항: 지금 스텁은 `save(recorder, path)`인데, 아홉 번째 세션에 Claude는 "save()는 Recorder를 받아 ./replays에 ... 써요"라고 설명했다. `save`가 `paths.replay_dir()`을 직접 부를지, 경로는 호출하는 쪽(cli)이 정하고 `save`는 받은 `path`에만 쓸지 정하지 않았다. 테스트하기 쉬운 쪽은 `path`를 받는 지금 모양(테스트가 저장소에 `replays/`를 만들지 않음) — 바꾸려면 사용자에게 묻는다.
3. `replay.load(path)`: 머리줄에서 seed·version을 읽고 `(tick, event)` 목록을 돌려준다. save→load 왕복 테스트(`tests/test_replay.py` 새로 — 지난번 것은 지웠다). 머리줄에 version이 있는지도 테스트한다.
4. 리플레이 재생 테스트: 저장한 이벤트를 새 `Game`에 넣어 원래 판과 점수·목숨이 같은지.
5. cli에서 `Recorder`로 기록해 `paths.replay_dir()` 아래에 저장하는 옵션(그리고 재생). 이제 cli가 argparse라 옵션을 붙이기 쉽다. 12-20 데모에 사실상 필요해 보이지만 사용자와 정한 적 없음 — 하기 전에 모양(예: `--record`, `--replay PATH` 같은 인자 이름)을 물어본다.
6. 문서: `README.md`의 리플레이 한 줄을 save/load가 되면 실제 사용법으로 바꾼다. Layout 표에 `tinyrunner/replay.py`·`tinyrunner/paths.py` 줄 추가. `docs/changelog.md` Unreleased: **`save()` 커밋 때 리플레이 형식(JSON Lines) 항목을 같이 넣는다**(아홉 번째 세션 사용자 동의). cli `--seed`/`--ticks` 항목(지금 빠져 있음)과 저장 위치 `./replays` 항목도 넣는다(이 둘은 아홉 번째 세션에 따로 얘기하지 않았다 — 형식 항목을 넣을 때 같이 넣어도 되는지 한 줄로 알린다). 레벨 3 속도 항목은 사용자에게 알리고 그대로 둘지 묻는다.

### 남은 리스크·메모
- 재생 결정성은 단위 테스트(시도 당시 16개 OK)로는 안 잡혔고, 느린 환경에서 다시 돌려 봐서야 드러났다. 다음 행동 4번 재생 테스트는 "같은 seed·같은 이벤트 → 같은 점수·목숨"을 직접 비교하게 만든다.
- 테스트 속도: 사용자가 빠르게 할 수 없냐고 물었다(일곱 번째 세션). `time python3 -m unittest` → 15개 OK, real 0.21초 — 손볼 게 없다고 답했다. 다시 물으면 어느 테스트가 느린지부터 본다.
- 여섯 번째 세션의 `python3 -m unittest`(15개 OK)는 cli argparse 변경 **전**에 돌렸다. 변경 뒤에는 `python3 -m tinyrunner --seed 3 --ticks 50` 수동 실행만 했다. 다음 세션 시작 때 전체 테스트를 다시 돌린다. cli 인자 테스트는 없다.
- `test_obstacles`가 "가끔 실패한다"는 사용자 보고: 두 번째 세션에 5번 돌려 모두 OK, 테스트에 무작위 없음. 추정 원인은 전역 `random.seed` 시도(재현 못 함, 확인된 원인 아님). 다시 실패하면 출력과 실행 순서를 받아 본다.
- `test_level_order_is_stable`(`tests/test_levels.py`)은 전역 `random.shuffle`을 쓴다고 기록돼 있다. 단, 스냅샷의 `tests/test_levels.py`에는 이 테스트가 없다 — `test_speeds`·`test_unknown_level`·`test_last_level`뿐. 실제 저장소에서 확인한다.
- 윈도우: 사용자가 2027-01에 윈도우에서도 돌려 봐야 한다. 구체적인 건 그때 얘기하기로 했다. JSON Lines를 쓸 때·읽을 때 `open(..., encoding="utf-8")`을 명시해 두면 덜 꼬인다(Claude 메모, 사용자와 얘기 안 함). (CSV용 `newline=""` 메모는 형식 변경으로 필요 없어졌다.)
  (예전 `HOME`/`USERPROFILE` 걱정은 저장 위치가 `./replays`로 바뀌면서 없어졌다.)
- `replay_dir()`은 부를 때마다 **현재 작업 폴더**에 `replays/`를 만든다(부수 효과). 테스트에서 부르면 저장소에 폴더가 생기지 않게 임시 폴더로 `chdir`하고, 끝나면 원래 폴더로 돌아오게 한다(다른 테스트가 상대 경로를 쓰면 영향받음 — `tearDown`/`addCleanup`으로 복구하는지 확인).
- `./replays`는 실행한 폴더마다 따로 생긴다. 다른 폴더에서 실행하면 리플레이가 흩어진다 — 사용자가 고른 대가("찾기 쉽게")이니 바꾸지 말고, `--replay PATH` 같은 재생 옵션은 임의 경로를 받게 한다(Claude 메모).
- 남이 준 리플레이 파일을 읽게 되므로 `load()`는 이상한 입력(모르는 version, 모르는 event 값, 깨진 줄)에서 분명한 에러를 내는 편이 낫다(Claude 메모, 사용자와 얘기 안 함).
- 점수에 소수점이 있는지 사용자가 물었다(여덟 번째 세션). `grep -rn "float\|/ " tinyrunner/score.py` → 없음, "전부 정수 계산"이라고 답했다. `score.py`만 본 grep이라 가벼운 확인이다(`//`·`game.py` 쪽 계산은 안 봄). 콤보 배수를 넣을 때 배수가 소수(예: 1.5)가 되면 정수가 깨지니 design.md에 반올림 규칙을 먼저 정한다.
- 콤보 배수(`docs/design.md` "Combo")는 미구현: `Score.add_coin` 고정 10점, `Score.reset_combo`는 빈 메서드. cli 점수(`score=74`, `score=121`)는 콤보 없는 점수다 — 콤보를 넣으면 바뀐다.

### 검증
- 아홉 번째 세션 `python3 -m unittest`: 15개 OK(세션 시작 때, 아무것도 바꾸기 전). 그 뒤 코드 변경 없음.
- 이 파일을 쓸 때(아홉 번째 세션 끝) 본 스냅샷: `python3 -m unittest` 13개 OK, `git log` 최신 `4162103`(위 "시작할 때 먼저 확인" 참고).
- 여덟 번째 세션 `python3 -m unittest`: 15개 OK(`paths.py`·`test_paths.py`·`.gitignore` 변경 뒤, README·design.md 수정과 커밋 `7b8c9d0` 전). 그 뒤 테스트는 다시 돌리지 않았다(문서만 바뀜).
- 일곱 번째 세션 `python3 -m unittest`: 시각 기록을 넣었을 때 16개 OK(16번째가 무엇이었는지 기록 없음 — `replay.py`만 고쳤다고 돼 있다), 되돌린 뒤 `time python3 -m unittest` 15개 OK, 0.21초. `events.py` 독스트링 커밋 뒤에는 테스트를 돌리지 않았다(독스트링만 바뀜).
- 여섯 번째 세션 `python3 -m unittest`: 15개 OK(JSON Lines로 design.md·paths.py·test_paths.py를 고친 뒤, cli 변경 전).
- 여섯 번째 세션 `python3 -m tinyrunner --seed 3 --ticks 50` → `seed=3 ticks=50 score=121 coins=12 lives=2`.
- 다섯·네 번째 세션 마지막 `python3 -m unittest`: 15개 OK. 세 번째 세션: 14개 OK.
- 여덟 번째 세션 끝에 본 스냅샷에서는 `python3 -m unittest` 13개 OK(여섯·일곱 번째 세션 끝과 같음, 위 "시작할 때 먼저 확인" 참고).
