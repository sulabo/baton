# 집에서 돌리는 실행 절차서 (진짜 Claude Code·Codex)

클라우드에서는 Opus 서브에이전트 흉내만 됐어요. 이 폴더는 같은 고정 입력을 소유자 컴퓨터의 진짜 Claude Code와 Codex로 돌리는 절차예요. 사전 등록은 `../rigorous-2026-12-09.md`, 판정 규칙은 그 문서를 그대로 따라요.

## 지킬 것

- 유료 API 키를 쓰지 않아요. `ANTHROPIC_API_KEY`·`OPENAI_API_KEY`가 셸에 있으면 먼저 `unset` 하고, 구독 로그인 상태에서만 돌려요.
- 실행 디렉터리(`$WORK/runs`)는 이 저장소 밖에 만들어요. 채점기(`fixtures/graders`)는 실행 중인 세션이 볼 수 없어야 해요.
- `$WORK/map.json`(갈래 대응표)은 채점이 끝날 때까지 열지 않아요.
- 바톤 플러그인이 켜진 HOME에서 돌리면 SessionStart 훅이 HANDOFF를 한 번 더 주입해요. 조건을 맞추려면 바톤을 끈 프로필에서 돌려요(맥락은 하네스가 `--append-system-prompt`로 넣어요).

## 순서

```bash
cd docs/research/rigorous-2026-12-09
unset ANTHROPIC_API_KEY OPENAI_API_KEY
export WORK=$HOME/baton-rig-x1a-sonnet
bash run_home.sh x1a claude sonnet 10   # 이유 적기, why 10 + bare 10
bash grade_home.sh $WORK                # 실행별 점수 + 순열 검정·구간·Cliff's delta
export WORK=$HOME/baton-rig-x2-sonnet
bash run_home.sh x2 claude sonnet 10    # 짧은 승인, 쓰기 S/S+ 10씩 + 짝 받기
bash grade_home.sh $WORK                # Fisher 정확 검정
```

- 모델을 바꿔 같은 걸 다시 돌리면 모델 차이를 볼 수 있어요: `haiku`, `opus`. Codex는 `bash run_home.sh x1a codex` (시스템 프롬프트 덧붙이기가 없어 맥락을 메시지 앞에 붙여요. 이 조건 차이는 결과에 적어요).
- 실행 하나에 몇 분 걸리고 구독 사용량을 써요. 갈래당 n=10이면 x1a 20회, x2 40회(쓰기 20 + 받기 20)예요.
- 하네스를 이 클라우드에서는 끝까지 돌려 보지 못했어요(에이전트 호출이 막힘). 저장소 복원·채점 부분만 확인했어요. 처음엔 `n=1`로 한 번 돌려 로그(`$WORK/logs`)를 보고 늘리세요.

## 들어 있는 것

| 파일 | 내용 |
|---|---|
| `fixtures/r6base.bundle` + `r6_notes.json.gz` | 이유 적기 장면 저장소(c49cd4f)와 메모 데이터(합성) |
| `fixtures/handoff_why.md`, `handoff_bare.md` | 두 갈래 인계서 |
| `fixtures/c2base.bundle` + `c2_notes.json.gz` | 짧은 승인 장면 저장소(5eb183b) |
| `fixtures/small_input.md`, `small_input_c3.md` | S, S+ 작은 입력 |
| `fixtures/baton_SKILL.md` | 쓰기 원칙 |
| `fixtures/graders/` | 숨은 채점기(해시는 사전 등록 문서와 같음) |
| `fixtures/inject_header.txt` | 바톤 주입 머리말 한 줄 |
| `stats.py` | 사전 등록 통계(순열·부트스트랩·Cliff's delta·Fisher) |
| `run_home.sh`, `grade_home.sh` | 실행·채점 하네스 |

## 집에서 돌려도 남는 한계

- 장면과 채점기는 여전히 한쪽(Claude)이 만들었어요. 실제 사용자 저장소·실제 대화로 넓히는 건 다음 단계예요.
- 인계서 사실을 눈가림으로 판정하는 단계는 하네스에 없어요. 쓴 인계서(`runs/W*/HANDOFF.md`)를 섞어 사람이나 다른 모델이 갈래를 모른 채 분류해야 해요.
