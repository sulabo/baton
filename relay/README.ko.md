# 릴레이 엔진: 빠른 시작

[English](README.md) · 전체 안내: [docs/GUIDE.ko.md](../docs/GUIDE.ko.md#릴레이-엔진)

`relay/baton`은 저장소에서 `claude` 대신 여는 대화창이에요. 맥락이 무거워지면 Claude에게 인계서를 쓰게 하고 그걸로 새 세션을 열어요. Claude가 사용 한도에 닿으면 같은 인계서를 Codex에게 넘기고, 나중에 새 Claude 세션으로 돌아와요. 나는 대화창 하나에 계속 입력하면 돼요.

## 1. 필요한 것

- `git`, `python3` 3.9 이상, 로그인한 `claude` CLI.
- Codex는 있으면 좋아요(먼저 `codex login`). 없으면 `--solo`를 붙인 것처럼 Claude만 쓰고, 한도에서는 창이 다시 열릴 때까지 기다려요.
- git 저장소. 내 가지는 건드리지 않아요. 커밋은 새 가지 `baton/<시각>`에 가요.

## 2. 시작

```bash
git clone https://github.com/sulabo/baton ~/baton-relay
cd 내-저장소-경로
~/baton-relay/relay/baton
```

`claude`에서처럼 입력하면 돼요. `/status`는 상태와 쓴 돈, `/exit`는 마지막 인계서를 쓰고 끝, Ctrl-C는 인계서 없이 끝이에요.

## 3. 진짜 한도를 기다리지 않고 넘기는 장면 보기

```bash
~/baton-relay/relay/baton --simulate-limit-after 2 --budget 2
```

두 번째 요청 뒤에 대화창이 Claude가 사용 한도에 닿은 것처럼 움직여요. Claude가 `HANDOFF.md`를 쓰고, 실행기가 검사해 커밋하고, `↻`로 시작하는 줄이 Codex로 넘어갔다고 알려요. 다음 요청은 같은 `HANDOFF.md`에서 시작하는 Codex가 받고, 그다음 요청은 새 Claude 세션으로 돌아와요. 진짜 한도에 가까울 필요는 없어요. Codex 로그인이 필요하고, Claude 호출은 실제 호출이라 `--budget`이 그 비용의 상한이에요.

## 4. 먼저 묻는 것

내 컴퓨터 밖으로 나가거나 되돌리기 어려운 일(push, 네트워크, 배포, 저장소 밖이나 저장소의 Claude 설정에 쓰기)은 그 턴을 멈추고 물어요. `y` 이번만, `a` 이번 실행 내내, `n` 거절.

## 5. 끝낼 때

마지막 줄에 작업 가지가 나오고, 가지 위에서 시작했으면 가져올 `git merge` 줄도 나와요. `python3 ~/baton-relay/relay/baton_run.py status --repo .`는 지난 실행에서 한 일을 보여 줘요. 모든 옵션: `~/baton-relay/relay/baton -h`.
