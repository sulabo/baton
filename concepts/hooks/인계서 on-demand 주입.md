---
no: 7
summary: "북극성 2절의 \"git을 못 찾으면 traceback\"을 실제 동작대로 고쳤다"
aliases: []
status: "해소됨(2026-11-21)"
severity: "—"
checked: 2026-12-05
checked_commit: "fc44d93"
files: ["hooks/handoff-inject.py", "lib/rules.py", "hooks/hooks.json"]
docs: ["README.md", "README.ko.md", "docs/GUIDE.md", "docs/GUIDE.ko.md", "docs/NORTH_STAR.md", "skills/baton/SKILL.md"]
---
# 인계서 on-demand 주입

- **정해진 것**: `DECISIONS.md` 09-27 "인계서 주입은 on-demand, 200줄·9,000자"(세션 판정, 200줄은 09-22 소유자 결정). 글자 상한은 2026-11-21에 문서 상한 10,000자를 근거로 훅 출력 9,600자로 올렸다(개념 9) — 결정 기록은 고치지 않았다.
- **실제 동작**:
  - `UserPromptSubmit`에서 프롬프트가 트리거 말(`lib/rules.py:22`, 설정의 추가 말 포함 — PR #10부터 "where were we" 같은 영어 구도 들어간다)에 맞을 때만 주입(`hooks/handoff-inject.py:534` `inject_handoff`, `hooks/handoff-inject.py:543`). 무관한 프롬프트에는 전문을 넣지 않는다. 대신 1.1.1 뒤(`0622bec`)부터는 트리거가 안 걸린 세션에 `HANDOFF.md`가 있으면 "이 저장소에 지난 세션 인계서 HANDOFF.md가 있다(작성 …). 이 메시지가 이전 작업을 잇는 것이면 먼저 읽고, 아니면 이 줄은 무시한다." 한 줄을 세션에 한 번 넣는다(`hooks/handoff-inject.py:118` `POINTER`, `hooks/handoff-inject.py:429` `handoff_pointer`, 끄기 `BATON_HANDOFF_POINTER=off`, 세션 기억을 못 쓰면 넣지 않는다). "인계서 확정"·"confirm the handoff" 요청(`lib/rules.py:36` `CONFIRM`)에는 넣지 않는다 — 스킬이 지금 파일을 그대로 커밋하는 길이다.
  - 한 세션에 같은 인계서는 한 번만 넣는다. 세션 id별로 넣은 내용의 해시와 그때 세션 기록 크기를 캐시 `injected/`에 남기고(`hooks/handoff-inject.py:461` `remember_injected`, 파일 600, 7일 지난 것은 지움), 같은 내용이면 그 뒤 세션 기록에 압축 경계(Claude Code `"subtype":"compact_boundary"`, Codex `"type":"compacted"`)가 생겼거나 기록이 줄었거나 64MB 넘게 자랐을 때만 다시 넣는다(`hooks/handoff-inject.py:212` `already_injected`). 세션 기록을 못 읽으면 다시 넣지 않고, 세션 id가 없거나 기억 파일이 깨졌으면 예전처럼 넣는다. 사람이 친 프롬프트가 아닌 것(`lib/rules.py:50` `MACHINE`)에는 인계서도 개념도 넣지 않는다(`hooks/handoff-inject.py:734`). 파일을 못 읽으면(권한 등, 11-25 실사용 macOS `~/Documents`) 오류 없이 건너뛴다(`unreadable`, `2d762db`). 근거: 11-18 실사용 로그 주입 263번 중 226번이 같은 세션 재주입, 최소 152번이 다른 세션 메시지 계기.
  - 인계서를 "작성 시점의 가설"로 넣는다. 머리말은 "다시 열 필요 없다"를 그대로 두고 "그대로 이어서 진행한다"를 "다음 행동이 기대는 주장 한두 개를 확인한 뒤 진행"으로 바꿨다(`hooks/handoff-inject.py:92`). 2026-11-24(beta.5)에 한 문장을 더했다 — "'소유자 확인' 항목은 되돌릴 수 있으면 권장 기본값대로 진행하고, 되돌릴 수 없는 것만 묻는다." 계기: compact 맞대기 실험 1차에서 인계서 갈래에서 실패한 경우가 모두 새 대화가 질문만 하고 멈춘 경우였다. 2026-11-30(`5ce51bc`)에 "다음 행동은 요청이 아니다: 이어서 하라면 진행하고, 다른 일을 시키면 그 일만 한다."를 더했다 — 7세션 장기 시험에서 다른 일을 시킨 세션이 인계서의 다음 행동(빌드·릴리스)을 먼저 해 버렸다. 바로 아래 신선도 한 줄 — 작성일·며칠 전·HANDOFF.md 마지막 커밋 뒤 이 폴더 커밋 수·못 센 까닭(`lib/rules.py:355` `handoff_freshness`, `lib/rules.py:412` `freshness_line`). 작성일은 첫 3줄(`lib/rules.py:333` `header_date`, `작성:`·`written:` 둘 다), 없으면 HANDOFF.md 마지막 커밋의 author 날짜. 커밋 안 한 수정 중이거나 얕은 복제면 커밋 수를 세지 않고 못 셌다고 적는다. 12-01부터(`1105b07`) `HANDOFF.md`에 커밋 안 한 변경이 있으면 신선도 줄 뒤에 "확정 전 초안이다(커밋 안 됨) — 사람이 아직 읽고 고치지 않았을 수 있다." 한 줄을 붙인다(`hooks/handoff-inject.py:129` `DRAFT_LINE`, `hooks/handoff-inject.py:498` `draft_line`, 신선도 상한 안일 때만, 끄기 `BATON_HANDOFF_DRAFT=off`). 1.0.4부터 파일이 마지막 AI 저장판과 다르면(사람이 고쳤을 수 있다) "고친 내용을 그대로 이어 쓰고, 지운 줄은 되살리지 않는다" 한 줄을 인계서 앞에 붙인다(`hooks/handoff-inject.py:703` `person_edit`, 300자 상한 — 인계서 검사와 제안 절의 `lib/person.py`). git은 `--no-optional-locks`·`log.showSignature=false`로, 합계 3초(`lib/rules.py:304` `GIT_BUDGET`). 묵은 기준 `STALE_DAYS = 7`은 근거 없는 기본값. 실제로 넣을 때만 센다(`hooks/handoff-inject.py:572`) — `machine`·`already`로 건너뛸 때는 git을 부르지 않는다. 계산이 터져도 주입은 산다(`lib/rules.py:472` `safe_freshness`). 훅 시한은 10초(`hooks/hooks.json:108`). 신선도는 훅 시작 + 8.5초(`hooks/handoff-inject.py:86` `HOOK_DEADLINE`)를 넘겨 git을 부르지 않는다 — 시간이 없으면 "못 셌다(훅 시한)"라고 적고 넣는다. 다만 그 앞의 저장소 루트 계산(Codex만, `lib/rules.py:485`)과 설정 저장소 절 키(`lib/config.py:55` `repo_key`, 설정에 `repos`가 있을 때)는 git이 멈추면 각 5초라 그 둘만으로 10초에 닿을 수 있다 — 이 기능 전부터 있던 문제(리뷰 실측: PR #16 기준 Codex+설정 10.1초, 이 기능에 훅 공통 시한을 넣기 전 13.1초)이고 이 PR에서 고치지 않았다. 훅이 시한에 죽으면 인계서는 조용히 안 들어간다. 느린 git(호출당 1초) 실측은 테스트 `test_slow_git_hook_stays_under_timeout`. 계기: 2026-11-08 낡은 백업 폴더의 38일 된 인계서가 "그대로 이어서 진행한다"와 함께 주입됐다. 머리말 변경이 재독에 주는 영향은 안 쟀다.
  - 2026-11-23(beta.4) **필독 줄**: 인계서 "관련 파일·심볼"(`Files and symbols`) 절에서 `(필독)`·`(must read)` 표시가 붙은 항목을 앞에서 3개까지(항목마다 120자) 신선도 줄 바로 뒤 한 줄로 올린다(`hooks/handoff-inject.py:584`, `lib/handoff_check.py:446` `must_read_line`). 잘려도 남고, 그 줄이 깨져도 인계서는 그대로 넣는다(`hooks/handoff-inject.py:586`).
  - 2026-11-23(beta.4) **언어**: 머리말·신선도 줄·필독 줄·잘림 안내가 출력 언어를 따른다(영어 머리말 `hooks/handoff-inject.py:101` `HEAD_EN`, 영어 신선도 줄 `lib/rules.py:441`, 영어 잘림 안내 `hooks/handoff-inject.py:600`). 영어 머리말이 길어 신선도 줄 상한이 따로 있다(개념 9). 트리거 말은 언어 설정과 상관없이 두 언어 다 본다.
  - 2026-12-14 **목표가 바뀔 때**: 전문을 넣은 대화에서 그 뒤 인계서의 목표·다음 행동 절이 대화 밖에서 바뀌면, 트리거가 안 걸린 사람 프롬프트에도 두 절의 바뀐 줄만 한 번 넣는다(`hooks/handoff-inject.py:352` `goal_shift`). 본선이 넣은 뒤 Read·Edit·Write로 그 파일을 만졌거나 HANDOFF를 말한 Bash 결과가 파일 수정 뒤면 넣지 않는다(`hooks/handoff-inject.py:311` `knows_current` — Claude Code가 바뀐 파일을 스스로 알린다). 알린 두 절을 기억 파일 `goal_text`에 두고 그것과 견준다 — 다른 절만 또 바뀌면 다시 알리지 않는다. Claude Code에서만(`CLAUDE_PROJECT_DIR`). 끄기 `BATON_GOAL_SHIFT=off`.
  - 출력은 Claude Code·Codex 둘 다 받는 JSON `additionalContext`(`hooks/handoff-inject.py:807`). 1.0.2부터 열어 둔 창이 업데이트 전 훅을 돌리고 있으면 사용자에게만 보이는 `systemMessage`로 대화에 한 번 알린다(`hooks/handoff-inject.py:666` `version_notice`, `9d5bbec` — Claude Code 플러그인 폴더에서 돌 때만).
  - git이 없을 때: 저장소 루트 계산이 예외를 삼키고 폴더 기준으로 넘어간다(`lib/rules.py:485`, `lib/rules.py:491`). git이 없는 `PATH`로 `handoff-inject.py`·`split-notice.py`·`handoff-check.py`를 돌렸을 때 셋 다 종료 코드 0, stderr 없음(2026-11-21, 2026-11-23 다시 실행. 2026-12-03에는 다시 돌리지 않았다).
  - 테스트 `hooks/test_handoff_inject.py` 56개 중 55개 통과·1개 건너뜀(실험 스냅샷은 소유자 로컬에만 있다, 2026-12-03 실행 — 영어 주입 `EnglishInjectTest` 6개, 초안 줄 `DraftLineTest` 6개 포함. 11-23에는 41개). 신선도 자체는 `lib/test_rules.py` `FreshnessTest`.
- **설명된 곳**: `docs/GUIDE.md:70`·`docs/GUIDE.md:72`·`docs/GUIDE.md:73`·`docs/GUIDE.md:74`, `docs/GUIDE.ko.md:60`·`docs/GUIDE.ko.md:62`·`docs/GUIDE.ko.md:63`·`docs/GUIDE.ko.md:64` — 코드와 일치. `docs/NORTH_STAR.md:83`. 쓰는 쪽 규칙(첫 줄 작성일, "지금 상태(근거) → 할 일", 확인 방법, 필독 표시)은 1.0.3부터 스킬 본문을 줄이며 `skills/baton/REFERENCE.md`로 옮겼다 — "A handoff is a hypothesis from the time it was written, not a fact"(`skills/baton/REFERENCE.md:176`), "Must-read marks"(`skills/baton/REFERENCE.md:170`). 스킬 본문에는 필독 표시 규칙 한 줄만 남았다(`skills/baton/SKILL.md:41`).
- **어긋남**: 북극성 2절 표 Fallback 칸(`docs/NORTH_STAR.md:83`)이 "다만 조용하지는 않다 — git을 못 찾으면 traceback을 낸다"고 적는다. 위 실행으로는 traceback이 나지 않는다. **낡은 문서**(낮음) → 해소됨(2026-11-21, `6b51162`). 규칙 판단 절에 적은 것과 같은 표, 같은 원인이다.

## 이웃
- 정본: [[규칙 판단과 관찰 로그]]
- 정본: [[인계서 상한 200줄·9,000자]]
- 전제: [[설정 파일과 우선순위]]
- 전제: [[개념 색인 — 에이전트가 고를 개념 목록]]
