# baton 무료 플러그인 디렉터리 등재 키트

> 작성: Pickle (AI 비서) · 기준일: 2026-11-29

`business-analysis/01-product-and-market.md` 5-3절에 적힌 6곳을 실제로 확인한 결과와, 로그인이 필요한 곳에 그대로 붙여넣을 카피입니다.

## 0. 결론 먼저

**6곳 중 계정이나 돈 없이 지금 바로 제출할 수 있는 곳은 없습니다.**

| 디렉터리 | 방식 | 제출에 필요한 것 | 지금 상태 |
|---|---|---|---|
| `claudepluginhub.com` | 공개 저장소 URL을 큐에 넣고 매니페스트 검증 | **GitHub 로그인** ("Sign in to submit") | 로그인 전에는 폼이 열리지 않음. 공개 플러그인은 자동 발견도 됨(단, GitHub 색인이 며칠 걸릴 수 있음) |
| `flowy.sh` | 제출 폼 없음. GitHub 크롤러가 주기적으로 다시 읽음 | 없음 | baton 미등재(`/listings/sulabo-baton` 404). 크롤러가 잡으면 자동 등재 |
| `claudemarket.ai` | 링크를 붙이면 목록을 채워 주는 유료 등재 | **$29 1회 결제** (48시간 내 게시, 환불 보장) | 미등재. 결제 결정 필요 |
| `codeagent.directory` | 자동 수집. 마켓플레이스는 저장소를, 스킬·서브에이전트·MCP는 **별 50개 이상** 저장소만 | 없음 | 마켓플레이스(.claude-plugin/marketplace.json)는 크롤 대상. 스킬 목록은 별 0개라 자격 미달 |
| `skills.branolabs.com` | Anthropic·OpenAI·GitHub 공식 카탈로그 7개만 인덱싱 | Anthropic community/official 카탈로그에 들어가야 함 | 경로는 `claude.com/marketplace/plugins` 등재뿐 |
| `claude.com/marketplace/plugins` | Anthropic 디렉터리. claude.ai 개발자 포털에서 제출 | **유료 Claude 플랜**(Pro/Max/Ultra/Team/Enterprise) + 조직 소유. Free 계정은 제출 불가 | 저장소 소유자 계정이 Free라 막혀 있음. 미러 저장소 PR은 자동으로 닫힘(내부 심사 파이프라인에서만 반영) |

**바로 할 수 있는 일은 두 가지입니다.** ① 저장소 소유자가 GitHub로 `claudepluginhub`에 로그인해 URL 한 줄 넣기(30초). ② `claudemarket.ai` $29를 살지 정하기. 나머지는 자동 수집을 기다리거나, Claude 유료 플랜이 생기면 Anthropic 디렉터리에 제출하는 것입니다.

---

## 1. 공통 카피 — 어디에 넣든 이 값을 씁니다

이름은 항상 수식어와 붙여 씁니다(같은 이름 프로젝트가 7개 이상이라 "baton"만 쓰면 검색에서 섞입니다).

**Name**
```
baton — session handoff for Claude Code and Codex
```

**Tagline (한 줄, 44자)**
```
Stop your agent from re-reading your project every session.
```

**Short description (≤60자)**
```
A checked one-page handoff for Claude Code and Codex.
```

**Short description (≤160자)**
```
Stops your AI agent from re-reading your project every new session: a one-page HANDOFF.md, checked for secrets and gaps when saved, with its age and commit count on the first line.
```

**Long description (영문, 그대로 붙여넣기)**
```
baton is a free, MIT-licensed plugin for Claude Code and Codex that carries the state of a piece of work from one session to the next, as one checked file.

When work ends, the agent writes HANDOFF.md — at most 200 lines and 8,700 characters, eight short sections, first line the date. A rule check runs the moment the file is saved: size, missing sections, secrets, absolute home paths and private words are caught before the commit, and the value it flags is never printed. It also warns when lines from the last committed version disappeared, so a failed approach or a decision does not drop out silently.

In the next session, ask "where were we?" and the page goes in once — never into subagent messages — with a first line that says how old it is and how many commits came after it. A concept map (CONCEPTS.md) ties each concept to its files and the commit it was last checked at, so /drift lists only what changed.

No account, no server, no network calls: hooks read git history and local files and write only under ~/.cache/baton/. Slash commands in Claude Code; skills on Codex.

Honest limits: in snapshot runs progress questions used 40–54% fewer input tokens, but in the author's real sessions first-call context went up, so baton does not claim a token saving. It is not a memory or recall product; it is the page a person keeps, reads, checks, and can hand to a teammate.
```

**Long description (국문, 한국 디렉터리·블로그용)**
```
baton은 AI 코딩 에이전트가 새 대화마다 프로젝트를 처음부터 다시 읽지 않게 하는 무료(MIT) 플러그인입니다. Claude Code와 Codex에서 씁니다.

작업이 끝나면 에이전트가 HANDOFF.md를 씁니다. 200줄·8,700자 이내, 여덟 칸, 첫 줄은 작성일입니다. 저장하는 순간 검사가 돌아 비밀값·홈 경로·길이·필수 항목·개인 단어를 커밋 전에 걸러 내고, 찾은 값은 다시 출력하지 않습니다. 마지막 커밋 판에 있던 줄이 사라지면 알려 줘서 실패한 방법이나 결정이 말없이 빠지지 않게 합니다.

다음 대화에서 "어디까지 했지?"라고 물으면 그 한 장이 한 번 들어갑니다. 서브에이전트 메시지에는 넣지 않습니다. 첫 줄에 며칠 전 인계서인지, 그 뒤 커밋이 몇 개인지 붙습니다. 개념 지도(CONCEPTS.md)가 개념마다 파일과 마지막 확인 커밋을 기록해서, /drift는 바뀐 개념만 보여 줍니다.

계정도, 서버도, 네트워크 호출도 없습니다. 훅은 git 기록과 로컬 파일만 읽고 ~/.cache/baton/ 아래에만 씁니다.

정직한 한계: 실험(스냅숏)에서는 진행 상황 질문의 입력 토큰이 40~54% 줄었지만, 실제 사용에서는 첫 호출 맥락이 오히려 늘어 토큰 절감을 주장하지 않습니다. 자동 기억 도구가 아니라, 사람이 읽고 검사하고 동료에게 건넬 수 있는 한 장입니다.
```

**Tags / keywords**
```
claude-code, claude-code-plugin, codex, handoff, session-handoff, context, context-engineering, ai-agents, memory, developer-tools, mit
```

**Category 제안**
- claudepluginhub: Productivity / Development
- claude.ai directory: Developer tools
- codeagent.directory: Development
- flowy: Development

**Install (Claude Code)**
```
/plugin marketplace add sulabo/baton
/plugin install baton@baton
```

**Install (Codex)**
```
codex plugin marketplace add sulabo/baton
codex plugin add baton@baton
```

**Links**
```
GitHub        https://github.com/sulabo/baton
Site          https://sulabo.github.io/baton/
Korean site   https://sulabo.github.io/baton/ko/
llms.txt      https://sulabo.github.io/baton/llms.txt
README        https://github.com/sulabo/baton/blob/main/README.md
Changelog     https://github.com/sulabo/baton/blob/main/CHANGELOG.md
```

**Metadata**
```
Version      1.0.4
License      MIT
Language     Python (hooks) + Markdown (skills)
Requires     git, python3; Claude Code, or Codex 0.155+
Runs         locally, no network, no account
```

**GitHub 저장소 메타(이미 설정됨, 확인만)**
- description: "Stop your AI agent from re-reading your project every new session — a one-page handoff and a concept map for Claude Code and Codex. AI가 새 대화마다 프로젝트를 처음부터 다시 읽지 않게."
- homepage: https://sulabo.github.io/baton/
- topics: ai-agents, claude-code, claude-code-plugin, codex, context-engineering, handoff

---

## 2. 사이트별 절차

### 2-1. claudepluginhub.com — GitHub 로그인 필요
1. https://www.claudepluginhub.com/tools/submit-plugin
2. "Sign in to continue" → GitHub 계정(`sulabo`)으로 로그인
3. 붙여넣을 값: `https://github.com/sulabo/baton`
4. 매니페스트 검증 후 인덱싱. 통과하면 `/plugins/sulabo-baton` 형태로 노출
5. 로그인한 소유자에게는 **Verified owner** 배지와 설명 수정·재동기화 권한이 생김(`/tools/claim-plugin`)

확인일 기준: 자동화 브라우저에서는 Cloudflare 챌린지가 떠 폼에 도달하지 못했습니다. 로그인만 하면 사람이 쓰는 브라우저에서는 바로 될 가능성이 높습니다.

### 2-2. flowy.sh — 할 일 없음(자동)
- 자사 FAQ: "A crawler finds public Claude Code plugins and re-reads them on a schedule, so a push to a repo reaches its listing without anyone submitting it."
- 별도 제출 폼이 없습니다. baton은 `.claude-plugin/marketplace.json`이 있는 공개 저장소라 크롤러가 잡으면 자동 등재됩니다.
- 확인 URL: `https://www.flowy.sh/listings/sulabo-baton` (2026-11-29 현재 404)

### 2-3. claudemarket.ai — $29 결제 필요
1. https://www.claudemarket.ai/submit
2. 링크 붙여넣기 → 목록 자동 채움, **$29 1회**, 48시간 내 게시(안 되면 환불)
3. 결제 주체·카드 결정이 필요해 대신 진행하지 않았습니다. 광고·스폰서 슬롯은 별도(`/advertise`).

### 2-4. codeagent.directory — 할 일 없음(자동, 별 조건 있음)
- 마켓플레이스 3,069곳을 저장소 기준으로 수집합니다. baton의 `.claude-plugin/marketplace.json`이 크롤 대상입니다.
- 스킬·서브에이전트·MCP 목록은 **별 50개 이상** 저장소만 넣습니다. 현재 baton은 별 0개라 그 목록에는 못 들어갑니다.
- 제출 폼 대신 하단 "Report Issue"만 있습니다.

### 2-5. skills.branolabs.com — Anthropic 카탈로그 경유
- 방법론 페이지: 공개 GitHub 저장소 7개 카탈로그(Anthropic official/community, OpenAI plugins, K-Dense, awesome-copilot)만 읽습니다. "다른 서드파티 마켓플레이스는 아직 건너뜀"이라고 명시.
- 즉 **Anthropic community 디렉터리에 들어가면 자동으로 다음 동기화에 반영**됩니다.

### 2-6. claude.com/marketplace/plugins (Anthropic 디렉터리) — 유료 플랜 필요
1. https://claude.ai/directory/manage → Submit new → Plugin bundle
2. 계정 요건: **Pro/Max/Ultra/Team/Enterprise**. Free 계정은 제출 불가. Team/Enterprise는 Owner 권한 필요
3. 공개 GitHub 저장소의 플러그인 폴더가 대상이며, 같은 저장소·폴더는 먼저 제출한 조직이 소유권을 가집니다 → **개인 계정이 아니라 org(`sulabo`)로 제출**하는 편이 맞습니다.
4. 제출 후 자동 검증 + 보안 스캔, 새 목록은 사람이 한 번 검토. PR을 미러 저장소(`anthropics/claude-plugins-community`)에 직접 열면 자동으로 닫힙니다.
5. 통과하면 community 마켓플레이스 미러에 반영되고, `skills.branolabs.com`·`codeagent`류가 이를 다시 읽습니다.

**제출 전 준비물 체크** (이미 충족: 공개 저장소, `.claude-plugin/plugin.json`, CI의 `plugin validate --strict` 통과)
- 개인정보 없는 공개 저장소 ✅
- 설명·라이선스·버전 일치 ✅ (1.0.4, MIT)
- 훅이 네트워크를 쓰지 않는다는 설명 ✅ (README·GUIDE·llms.txt)
- 문의 창구: GitHub Issues (이메일 없음)

---

## 3. 등재 여부 확인 방법 (며칠 뒤)

```bash
# claudepluginhub (로그인 없이 확인 가능)
curl -s -o /dev/null -w "%{http_code}\n" https://www.claudepluginhub.com/plugins/sulabo-baton
# flowy
curl -s -o /dev/null -w "%{http_code}\n" https://www.flowy.sh/listings/sulabo-baton
```
`codeagent.directory`는 사이트 검색에서 `baton` 또는 `sulabo`, `claude.ai/directory`는 Claude 앱/웹의 디렉터리에서 `baton`으로 확인합니다.

## 4. 하지 말 것
- 같은 URL을 여러 계정으로 반복 제출(스팸 처리)
- 별·설치 수를 사는 것 (codeagent의 50★ 조건은 유기적으로 넘겨야 의미가 있음)
- 유료 슬롯(flowy "labelled placements", claudemarket 스폰서)을 지금 사는 것 — 전환 데이터가 없습니다
