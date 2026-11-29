# 커뮤니티 답글 10개 — 실제 스레드와 맞춤 초안

> 작성: Pickle (AI 비서) · 2026-11-29 KST
> 대상: [EXECUTION-PLAN.md](EXECUTION-PLAN.md) Week 1 「커뮤니티 답글 10개」 · [04-gtm-playbook.md](04-gtm-playbook.md) 채널 1
> 상태: **초안만.** 이 문서의 어떤 답글도 아직 게시되지 않았습니다. 게시는 소유자 결정입니다.

## 0. 먼저 읽을 것 — 이 문서를 쓰는 방법

**찾은 방법.** 각 플랫폼의 공개 API에서 직접 읽었습니다 — Hacker News는 Algolia/Firebase API, GitHub는 GraphQL `search(type: DISCUSSION)`. 본문·댓글·작성일은 2026-11-29에 조회한 값입니다. 검색 스니펫이나 기억으로 쓴 항목은 없습니다.

**못 밝힌 곳.** Reddit은 이 작업 환경의 네트워크에서 전부 막혔습니다(`r/ClaudeAI` 검색 `.json`·`.rss` → HTTP 403, 브라우저 → 로봇 확인 후 "You've been blocked by network security"). Dev.to는 검색 API가 호출 한도로 403을 돌려줘 글 본문까지 확인한 항목이 없습니다. 그래서 아래 10개는 **HN 4개 + GitHub Discussions 6개**입니다. Reddit용 답글은 사람이 직접 브라우저로 열어 써야 하고, 그때 이 문서의 초안 1·3·4번은 문장만 조금 고쳐 그대로 쓸 수 있습니다(같은 고민이 r/ClaudeAI에 매일 올라옵니다).

**게시 규칙 (지킬 것).**

1. **한 번에 다 올리지 마세요.** 주 2개 이하, 서로 다른 날. 같은 문장이 여러 스레드에 보이면 그 순간 광고가 됩니다. 스레드마다 첫 두 문장은 그 글에만 해당하는 내용이어야 합니다.
2. **저자임을 밝히세요.** 초안에 "I maintain baton" 한 줄이 들어 있습니다. 이건 빼지 않는 편이 낫습니다 — 밝히면 신뢰를 얻고, 숨기면 들켰을 때 잃습니다. 도구를 아예 빼고 팁만 남겨도 됩니다(그 경우 마지막 문단만 삭제).
3. **수를 약속하지 마세요.** "토큰 40% 절약" 같은 단정은 쓰지 않았습니다. baton의 수치는 조건이 붙은 것만, 필요한 경우에만 씁니다.
4. **링크는 답글당 1개까지.** HN은 특히 링크 위주 댓글을 싫어합니다. 본문에 값이 다 들어 있으니 링크는 "if you want the check" 정도로만.
5. **답을 먼저 줍니다.** 아래 초안은 모두 "도구 없이 오늘 할 수 있는 일"로 시작합니다. 이 순서를 뒤집으면(도구 먼저) 이 스레드들에서는 묻힙니다.

**스레드 선정 기준.** ① 2026-09 이후 작성, 마지막 활동이 2026-11 ② 글쓴이가 실제로 자기 문제를 물었거나 토론을 열었음 ③ 아직 답이 비어 있거나, 답이 도구 홍보뿐임 ④ 답글이 규칙에 걸리지 않는 공개 공간.

---

## 1. 요약표

| # | 플랫폼 | 제목 | 작성 | 규모(2026-11-29) | 한 줄 |
|---|---|---|---|---:|---|
| 1 | Hacker News | Ask HN: How do you manage your AI agents' context across clients and projects? | 2026-11-07 | 103점 · 댓글 75 | 클라이언트를 바꿀 때마다 같은 프로젝트를 다시 설명한다 |
| 2 | Hacker News | Ask HN: What do you all use to share context with team mates? | 2026-11-12 | 댓글 6 | 팀에서 맥락을 어떻게 공유하나 |
| 3 | Hacker News | Ask HN: What is your best hack to keep your agent's context in sync? | 2026-10-30 | 댓글 1 (답이 사실상 비어 있음) | 여러 에이전트가 같은 메모리에 쓰면 덮어쓴다 |
| 4 | Hacker News | Ask HN: How do you handle hitting AI coding agent usage limits? | 2026-09-30 | 댓글 3 | 한도에 걸려 다른 도구로 옮길 때 작업이 끊긴다 |
| 5 | GitHub · openai/codex | Keeping long-running Codex conversations on track while exploring related topics | 2026-11-27 | 댓글 2 | 긴 대화에서 목표·진행이 흐려진다 |
| 6 | GitHub · openai/codex | Feature Proposal: Automatic Task Resumption After Usage Limit Reset | 2026-11-15 | 댓글 1 | 한도가 풀린 뒤 자동으로 이어지면 좋겠다 |
| 7 | GitHub · microsoft/vscode-discussions | How to Make AI Agents Cooperate Without Copying and Pasting Context Between Tools | 2026-11-23 | 댓글 3 | 여러 에이전트 사이에서 맥락을 손으로 옮긴다 |
| 8 | GitHub · orgs/community | Feature request: repo-level memory so AI agents keep context across sessions and tools | 2026-11-08 | 댓글 6 | 새 세션마다 0에서 시작하고, 에이전트가 예전 수정을 되돌린다 |
| 9 | GitHub · joao-afonso-p/hoku | How do you keep context when switching between AI coding projects and agents? | 2026-10-21 | 댓글 2 | 프로젝트를 옮길 때 머릿속 맥락을 다시 세운다 |
| 10 | GitHub · Michael-A-Kuykendall/openstate | What does your coding agent keep forgetting between sessions? | 2026-11-16 | 댓글 1 | 에이전트가 세션 사이에 무엇을 잊나 |

예비 후보(본문 확인 완료, 위 10개 중 반응이 없을 때): `charmbracelet/crush#4028`(2026-10-05, 압축 품질 제안), `pingdotgg/t3code#38689`(2026-11-18, 인계가 스레드 이력의 0.2%만 넘긴다는 실측), `zed-industries/zed#67068`(2026-11-16, 한도 뒤 세션 자동 재개).

---

## 2. 답글 초안

### 1. HN — Ask HN: How do you manage your AI agents' context across clients and projects?
- **플랫폼·링크**: Hacker News · https://news.ycombinator.com/item?id=50403153
- **작성 시점**: 2026-11-07 (103점, 댓글 75 — 2026-11-29 조회, 마지막 댓글 11-21)
- **글쓴이의 고민**: Claude Code·Codex·Cursor를 번갈아 쓰는데, 새 도구를 열 때마다 같은 프로젝트를 다시 설명해야 하고 도구마다 기억이 따로 논다.
- **초안 (English)**

> The thing that fixed this for me was moving the memory out of the clients and into the repo. One file at the repo root (`HANDOFF.md`), rewritten at the end of each session and committed with the work: goal, what changed and why, what failed, the exact next action, and which facts I actually checked versus only remembered. Any client that can read a file can pick it up, so moving from Claude Code to Codex stops being a re-onboarding.
>
> Two habits made it hold: rewrite the file instead of appending to it (it stays under a page), and keep decisions in a separate append-only file so the state page doesn't grow into a wiki nobody reads.
>
> Full disclosure, I maintain baton (MIT, free), which is this loop with hooks and a check when the file is saved. But the file plus the convention is the part that matters, and you can have it today with two files and one line in `CLAUDE.md`/`AGENTS.md`.

- **왜 이렇게 썼나**: 이 스레드에는 이미 "내 도구를 쓰라"는 댓글이 여럿 붙었습니다. 반응을 얻으려면 도구 없이 재현 가능한 답이 먼저여야 합니다. '클라이언트 밖으로 기억을 뺀다'는 이 질문에 대한 직접적인 답입니다.

---

### 2. HN — Ask HN: What do you all use to share context with team mates?
- **플랫폼·링크**: Hacker News · https://news.ycombinator.com/item?id=50472301
- **작성 시점**: 2026-11-12 (댓글 6, 마지막 댓글 11-18)
- **글쓴이의 고민**: 팀원끼리 같은 맥락을 어떻게 공유하나 — 대화를 붙여넣는 방식 말고.
- **초안 (English)**

> The version that survives people, not just sessions, is a file in the repo. One short page per piece of work, rewritten at the end: what we were doing, what changed and why, what's still open, and the first action for whoever picks it up next. It goes through the same PR as the code, so a teammate reads it without a meeting and a stale claim shows up in the diff.
>
> Two things I'd add. Separate the state from the decisions: the state page is rewritten every time, decisions are append-only, one line each with the reason, because a reversed decision and its replacement both need to stay readable. And when the reason is really about a piece of code, put it in the commit message — a commit outlives a chat.
>
> I'm the author of baton, which keeps that split and checks the handoff when it saves (size, missing sections, secrets). The convention is the useful half, though.

- **왜 이렇게 썼나**: 이 스레드 답변 상당수가 "우리 제품 쓰면 된다"입니다. 팀 맥락 공유는 리뷰 흐름에 얹는 것이 핵심이라 그 이야기를 먼저 했습니다.

---

### 3. HN — Ask HN: What is your best hack to keep your agent's context in sync?
- **플랫폼·링크**: Hacker News · https://news.ycombinator.com/item?id=50305638
- **작성 시점**: 2026-10-30 (댓글 1, 2026-10-30 작성 — bbor의 답 하나뿐)
- **글쓴이의 고민**: 여러 에이전트가 공용 메모리에 동시에 쓰면 흔적 없이 덮어써진다. 신뢰할 만한 방법이 있나.
- **초안 (English)**

> What you're describing — two agents writing one memory with no trace — is a write-conflict problem before it's a tooling problem. Two rules fix most of it: one owner per file, and a write that either replaces the whole page or fails loudly.
>
> In practice: one file per piece of work at the repo root, rewritten (never appended) at the end of a session, committed — so git is the trace and you can diff what an agent changed. Anything that must survive a rewrite (rejected approaches, decisions with reasons) goes into a second file that is append-only. And never let two agents own the same file: split by topic, or serialize the writes.
>
> The cheap addition that pays for itself is a check on save — required sections, a size limit, no secrets — so a bad write is rejected and the agent fixes it instead of clobbering. That's the part baton adds on top of the file convention (I'm its author), but the one-owner rule is what prevents the overwrite.

- **왜 이렇게 썼나**: 질문의 핵심이 "도구"가 아니라 "동시 쓰기"입니다. 그 문제를 먼저 이름 붙이고 규칙으로 답한 뒤 도구를 붙였습니다.

---

### 4. HN — Ask HN: How do you handle hitting AI coding agent usage limits?
- **플랫폼·링크**: Hacker News · https://news.ycombinator.com/item?id=49904074
- **작성 시점**: 2026-09-30 (댓글 3, 마지막 답 10-01)
- **글쓴이의 고민**: Codex 한도에 걸리면 Claude Code로 옮기는데, 그때 진행 중인 작업 맥락을 잃지 않고 넘어가는 방법.
- **초안 (English)**

> The cheapest version that works: before you switch, have the agent write the state into a file in the repo, then open the other tool and say "read HANDOFF.md and continue". Write it for a reader who was never there: current state with its evidence, what you tried and rejected (so the next agent doesn't re-try it), the exact next action, and mark anything you didn't verify as unverified.
>
> One detail that made the difference for me: write it when you notice you're burning context, not when the limit hits — at the limit there may not be room left to write a good one. And keep it under a page; a long handoff gets skimmed exactly like a long prompt.
>
> I wrote baton for this loop (MIT, free, plain `HANDOFF.md`, hooks ask for the handoff at set thresholds). It doesn't have to be baton: the file plus a "continue from it" prompt is most of the win.

- **왜 이렇게 썼나**: 이 스레드의 답 중 하나가 이미 비슷한 도구를 소개했으니, 차별점은 "언제 쓰느냐"(한도에 걸린 뒤가 아니라 그 전)와 "읽는 사람을 기준으로 쓴다"는 실행 요령입니다.
- **게시 전 확인**: 이 스레드는 2개월 지났습니다. 뒤늦은 답글은 "지금도 겪는 사람"에게만 값이 있으니, 4번보다 1·5·6번을 먼저 올리는 편이 좋습니다.

---

### 5. GitHub · openai/codex #64264 — Keeping long-running Codex conversations on track while exploring related topics
- **플랫폼·링크**: https://github.com/openai/codex/discussions/64264
- **작성 시점**: 2026-11-27 (댓글 2, 마지막 11-28)
- **글쓴이의 고민**: 긴 대화에서 곁가지를 파다 보면 원래 목표와 우선순위가 대화 기록에서 사라진다. 계속 바뀌는 작업 계획을 붙잡을 방법이 필요하다.
- **초안 (English)**

> Your "persistent task panel" instinct is right, and I'd make it a file rather than a panel — the conversation is the worst place to keep the state precisely because it's chronological and exploratory.
>
> The shape that has held up for me across months of Codex and Claude Code work is one page with eight short sections: goal and done criteria, verified facts (each marked as checked in a command or only remembered), files and symbols, changes made, failed approaches, verification evidence, risks and next action, and promotion candidates for the decisions file. The two that do the work in your scenario are *failed approaches* — a side exploration that was dropped stays dropped — and a single *next action* written as current state → what to do, so a fresh session starts moving instead of re-deriving the plan.
>
> I maintain baton, which is that page as a plugin with a check on save, but the format is the portable part; it works with any harness that can read a file.

- **왜 이렇게 썼나**: 제안글이라 "동의 + 구체적 형식"이 가장 쓸모 있습니다. 여기서는 도구 소개를 마지막 한 문장으로 줄였습니다.

---

### 6. GitHub · openai/codex #61614 — Feature Proposal: Automatic Task Resumption After Usage Limit Reset
- **플랫폼·링크**: https://github.com/openai/codex/discussions/61614
- **작성 시점**: 2026-11-15 (댓글 1, 11-27)
- **글쓴이의 고민**: 한도에 걸려 멈춘 작업을, 한도가 풀린 뒤 자동으로 이어가고 싶다.
- **초안 (English)**

> Until a scheduled resume exists, the manual version gets most of the value: have Codex write a handoff into the repo as you approach the limit (a stop-event hook, or just ask), and when the quota resets open the session with "read HANDOFF.md and continue". What you can't automate away is the judgment in the middle — is the next step still valid an hour later? That's one `git log`/`git status` and one line in the handoff ("next action: current state → what to do"), not a re-run of the task.
>
> If I were asking the product for something, it would be narrower than auto-resume: a resume that shows the handoff's age and the commits since it was written. I build baton around that idea — it puts "written 3 days ago, 4 commits since" on the first line — because a resume that silently trusts a stale plan is worse than no resume.

- **왜 이렇게 썼나**: 기능 요청 스레드에서 "지금 당장 되는 우회"와 "정말 필요한 기능은 더 좁다"를 구분해 주는 답이 반응을 얻습니다. 이 스레드엔 이미 경쟁 제품 댓글이 하나 있습니다.

---

### 7. GitHub · microsoft/vscode-discussions #3197 — How to Make AI Agents Cooperate Without Copying and Pasting Context Between Tools
- **플랫폼·링크**: https://github.com/microsoft/vscode-discussions/discussions/3197
- **작성 시점**: 2026-11-23 (댓글 3, 마지막 11-27)
- **글쓴이의 고민**: 리서치→기획→코딩→테스트→문서 에이전트 사이에서 맥락을 손으로 복사·붙여넣기하고 있다. 도구 사이를 자동으로 넘기는 방법.
- **초안 (English)**

> The version of this that has survived contact with real work: plain markdown in one git repo, one owner per file, and no agent-to-agent message passing at all. Research writes `findings.md`, planning writes `plan.md`, the coding agent rewrites `handoff.md`, QA appends to `evidence.md`, docs reads the handoff. Every agent reads from the repo; nobody copies from a chat.
>
> Two rules made it hold. State files are rewritten, never appended — otherwise each agent adds a paragraph and they slowly diverge. And anything that must survive a rewrite (decisions, rejected approaches) lives in an append-only file, one line per decision with the reason. Then a cheap check in CI — sections present, size, no secrets — catches a wrong write before the next agent inherits it.
>
> Disclosure: I maintain baton, which is that convention with hooks and a save-time check for Claude Code and Codex. Git-managed markdown is most of the benefit, though; the check is what keeps it honest.

- **왜 이렇게 썼나**: 이미 "git으로 관리하는 마크다운"이라는 답이 달려 있습니다. 같은 결론을 반복하지 않으려면 **한 파일에 한 주인**, **덮어쓰기 vs 덧붙이기**라는 두 규칙을 더해야 값이 생깁니다.

---

### 8. GitHub · orgs/community #212396 — Feature request: repo-level memory so AI agents keep context across sessions and tools
- **플랫폼·링크**: https://github.com/orgs/community/discussions/212396
- **작성 시점**: 2026-11-08 (댓글 6, 마지막 11-25)
- **글쓴이의 고민**: 새 세션마다 0에서 시작해 매일 아침 프로젝트를 다시 설명하고, 에이전트가 이틀 전 수정을 이유도 모른 채 되돌린다. GitHub가 저장소 단위 인계를 지원해 주길 바란다.
- **초안 (English)**

> Until GitHub ships this, the convention is small enough to adopt today and maps almost 1:1 onto your list: `HANDOFF.md` at the repo root, rewritten at the end of each session — goal, current state, decisions with the why, open tasks, exact values such as ports, branches and ticket ids — committed with the work so it's reviewed with the diff. A separate append-only `DECISIONS.md` keeps the state page from growing into a wiki.
>
> The piece that makes it trustworthy is a check on save: required sections, a size limit, no secrets or home paths, and every fact marked as seen in a command or only remembered. Without that the file rots quietly and agents trust it more than they should — which is exactly the "agent undid my fix" failure you describe.
>
> What I'd ask GitHub for is smaller than a memory service: render the handoff on the repo page, and let CI fail a PR whose handoff is stale or missing. (I maintain baton, a local plugin that does the first half of this for Claude Code and Codex.)
>
> On the "undid a fix" case specifically: the reason belongs next to the code in the commit message, not only in the handoff. A session brief is for state; commits are for why.

- **왜 이렇게 썼나**: 제품 피드백 스레드라 "지금 되는 우회"와 "정말 필요한 기능은 더 작다"를 함께 주는 것이 맞습니다. 마지막 문단은 이 스레드에서 실제로 반복된 실패 사례에 대한 답입니다.

---

### 9. GitHub · joao-afonso-p/hoku #40 — How do you keep context when switching between AI coding projects and agents?
- **플랫폼·링크**: https://github.com/joao-afonso-p/hoku/discussions/40
- **작성 시점**: 2026-10-21 (댓글 2, 마지막 10-27)
- **글쓴이의 고민**: 프로젝트·도구를 옮길 때 "무엇을 하던 중이었는지"를 머릿속에서 다시 세우는 시간이 아깝다. 만들고 있는 앱(Hoku)에 무엇이 필요한지 듣고 있다.
- **초안 (English)**

> Answering your first two questions from how I work.
>
> When I come back to a project I need three things, in this order: what is unfinished, the one decision or constraint that shapes it, and the exact next action. Everything else is context I can fetch in a minute. If a tool shows me activity instead, I still have to do that reduction myself.
>
> Across agents, one file per repo in the worktree, rewritten at the end of a session — the agent that opens next reads the same page the last one wrote. The transcript is for me; the file is for the agent.
>
> For Hoku, the feature I'd actually use isn't activity, it's disagreement: show me where the handoff's claims no longer match git — a file it says changed that didn't, commits it doesn't mention, a branch that moved. That's the part of "where was I" that a tool can verify rather than summarize. (I maintain baton, which takes the file route and puts the handoff's age and commits-since on its first line for the same reason.)

- **왜 이렇게 썼나**: 글쓴이가 명시적으로 질문 4개를 던졌으니 그 형식에 맞춰 답했습니다. 마지막 문단은 상대 제품에 대한 구체적 제안이라 "광고"가 아니라 대화가 됩니다.

---

### 10. GitHub · Michael-A-Kuykendall/openstate #5 — What does your coding agent keep forgetting between sessions?
- **플랫폼·링크**: https://github.com/Michael-A-Kuykendall/openstate/discussions/5
- **작성 시점**: 2026-11-16 (댓글 1, 11-19)
- **글쓴이의 고민**: 세션 사이에 에이전트가 잊는 실제 실패 유형을 모으고 있다 — 결정, 테스트 결과, 실패한 명령, 열려 있는 파일 중 무엇인지, 지금은 어떻게 복구하는지.
- **초안 (English)**

> Failure modes, in the order they've cost me:
>
> 1. Rejected approaches. It doesn't forget the code; it forgets that we tried X and dropped it because Y, and then proposes X again with confidence.
> 2. The reason behind a rule. The rule survives in a notes file, the why doesn't, so the next session "improves" it away.
> 3. Values that live in the environment: ports, branch names, the ticket id, which test command is the real one.
>
> What I do today: a short handoff page rewritten each session with a "failed approaches (do not retry)" section that is never pruned; decisions in a separate append-only file, one line each with the reason; and every fact marked as seen-in-a-command or remembered. The marker matters more than it sounds — it tells the next session which two things to re-check before acting, instead of trusting the whole page.
>
> I'm the author of baton, which does that for Claude Code and Codex. OpenState is attacking a neighbouring part of it, and the thing I'd want to know is whether it captures rejections, not just events — events tell you what happened, not what was ruled out.

- **왜 이렇게 썼나**: 상대가 설문처럼 물었으니 목록으로 답하는 것이 가장 자연스럽고, 마지막에 상대 제품에 대한 진짜 질문을 남겨 대화를 이어 갈 여지를 만들었습니다.

---

## 3. 게시 순서 제안

| 주 | 올릴 곳 | 이유 |
|---|---|---|
| 이번 주 (Week 1) | #5 (codex 64264), #7 (vscode 3197) | 지금도 댓글이 붙는 활성 스레드. 최근 글에 답해야 보입니다 |
| 다음 주 | #1 (HN Ask HN 50403153), #9 (hoku 40) | 규모가 큰 스레드는 한 번에 하나. HN은 계정 karma가 낮으면 묻히므로 첫 답글은 #1 하나만 |
| 3주 차 | #6 (codex 61614), #8 (community 212396), #10 (openstate 5) | 기능 요청·피드백 스레드는 늦게 달아도 읽힙니다 |
| 반응 보고 결정 | #2, #3, #4 | 한 달 이상 지난 스레드(4번은 두 달). 답글이 붙은 곳이 하나라도 있으면 계속, 없으면 Reddit·GeekNews로 채널 이동 |

**Go/No-Go (EXECUTION-PLAN Week 2)**: 위 10개 중 **답글이나 반응이 2건 이상** 붙으면 카피 유지, 아니면 "토큰 절약"이 아니라 **"낡은 인계서·재설명 비용"** 쪽으로 카피를 바꿉니다.

## 4. 다음 작업 (사람이 해야 하는 것)

- **게시** — 이 문서는 초안입니다. HN·GitHub에 글을 올리는 것은 소유자 계정으로 나가는 일이라 여기서 하지 않았습니다.
- **Reddit** — 이 네트워크에서 막혀 있어(403·로봇 차단) 스레드 발굴과 게시 모두 브라우저에서 직접. 초안 1·3·4는 문장만 다듬어 재사용 가능.
- **Dev.to** — API 호출 한도(403)로 본문 확인 실패. 다음 실행에서 다시 시도할 것.
