# 04. 홍보(GTM) 플레이북 — 첫 100명 유료 고객까지

> 분석: Pickle (AI 비서) · 작성일: 2026-11-29
>
> English abstract: A four-channel go-to-market playbook mapped onto real TrustMRR and OSS cases — community answers plus 15-minute calls, demo short-form and templates, targeted outbound, and answer-engine optimization — with message templates, channel rules, an honest funnel calculation, and a list of things not to do.

---

## 0. 출발점 — 지금 숫자가 말하는 것

| 항목 | 값 (2026-11-29) | 의미 |
|---|---|---|
| 별 / 포크 / 이슈 / 외부 PR | 0 / 0 / 0 / 0 | 사회적 증거 없음. 첫 10명은 **사람을 직접 만나서** 데려와야 함 |
| 저장소 유입 데이터 | **없음** (`traffic-data` 브랜치 미생성 — `TRAFFIC_TOKEN` 미등록) | 지금은 어떤 채널이 되는지 **알 수 없음** |
| 사이트 방문 계측 | 없음 | 랜딩 → 설치 전환도 측정 불가 |
| 설치 수 | **관측 불가** (플러그인 설치는 GitHub 통계에 안 잡힘) | "설치 몇 명"을 KPI로 쓸 수 없음 → 대체 지표 필요 |
| 디렉터리 등재 | 확인 안 됨 (claudepluginhub 404, 검색 결과 없음) | 가장 값싼 유통이 비어 있음 |

**결론.** 첫 3주는 "홍보"가 아니라 **"볼 수 있게 만드는 일"** 입니다. 계측 없이 채널을 돌리면 무엇이 효과 있었는지 모른 채 3개월을 씁니다.

---

## 1. 사전 정비 (Week 0 — 이게 없으면 나머지가 무의미)

| # | 할 일 | 왜 | 예상 |
|---|---|---|---|
| 1 | `TRAFFIC_TOKEN` 시크릿 등록 (fine-grained, Administration: Read-only) → `traffic-data` 브랜치 생성 확인 | 유입 경로·많이 본 페이지를 매일 쌓는 유일한 무료 계측. 지금은 0일치 | 30분 |
| 2 | `site/`에 프라이버시 우호 분석(GoatCounter/Plausible) 추가 + UTM 규칙 문서화 | 랜딩 → 설치 클릭 → 대기자 전환을 봐야 채널 비교 가능 | 1시간 |
| 3 | PR #4 머지(커뮤니티 파일·이슈 템플릿) + Settings에서 **private vulnerability reporting** 켜기 | 신뢰의 최소 요건. 보안 제보 경로가 없으면 개발자는 설치를 망설임 | 30분 |
| 4 | Discussions 켜기 + 고정 글 "What baton does not solve (yet)" | 반증을 먼저 꺼내는 저장소라는 인상을 만드는 것이 이 제품의 차별점 | 1시간 |
| 5 | 디렉터리 등재 5곳: `skills.branolabs.com`, `flowy.sh`, `claudemarket.ai`, `codeagent.directory`, `claudepluginhub.com` | 무료·상시 노출. 여기서 AI 검색이 인용할 3자 근거가 생김 | 2시간 |
| 6 | 표준 문구 1개로 통일 — 제목·H1·description·docs 첫 문장 | 지금은 세 가지 표현이 경쟁. **AEO의 0단계** | 1시간 |
| 7 | 대기자 페이지(가격 초안 + "알림 받기") | 얼리 유료 의사를 측정할 유일한 수단 | 반나절 |
| 8 | 설치 후 1문항 링크(`baton-doctor` 출력 끝에 "도움됐나요? 한 줄") | 설치 계측 공백의 대체 지표(자발적 응답) | 30분 |

> 1·6·7은 **이번 주에** 해야 합니다. 2·5는 다음 주. 4·8은 선택.

---

## 2. 패턴 ① — 커뮤니티 답글 + 직접 통화

**왜 1순위인가.** 이 제품의 가치는 말로 설명하면 안 믿고, **자기 저장소에서 한 번 보면** 믿습니다. 커뮤니티 답글은 그 "한 번"을 가장 싸게 만드는 채널이고, 통화는 그걸 **고객의 숫자로** 바꿔 줍니다. 브리프가 든 Landy AI 사례에서 확인 가능한 부분은 "작은 팀·셀프서브·저가·유기 성장"이고, 최근 30일 MRR이 13~14% 하락한 것은 **가격과 유입만으로는 유지되지 않는다**는 것을 보여줍니다 — 그래서 통화가 획득이 아니라 **유지**의 도구이기도 합니다.

### 2-1. 어디서

| 채널 | 무엇을 찾나 | 주의 |
|---|---|---|
| `r/ClaudeAI`, `r/cursor`, `r/LocalLLaMA`, `r/ExperiencedDevs`, `r/SideProject` | "context", "handoff", "re-reading", "usage limit", "compact" | 서브레딧별 자기홍보 규칙 확인. 링크는 답이 되는 경우에만 |
| Hacker News (`Show HN`, 관련 스레드 댓글) | 에이전트·컨텍스트·토큰 비용 논의 | 투표 조작 절대 금지. 계정 하나로 |
| `anthropics/claude-code` Discussions·이슈 | "session", "compact", "memory", "CLAUDE.md too long" | 이슈에 홍보 댓글 금지. Discussions의 질문 글에만 |
| Claude Developers / Codex 커뮤니티 Discord | `#general`, `#tips` | 먼저 2주간 남의 질문에 답만 하기 |
| X | "wasted tokens", "context rot", "re-explain every session" | 검색 저장 후 매일 확인 |
| 한국: GeekNews, OKKY, velog, X | "클로드 코드 토큰", "컨텍스트 초기화", "이어서 작업" | 국문 자료가 거의 없음 → **경쟁이 가장 적은 채널** |

### 2-2. 답글 3줄 공식

1. **상대 문제를 먼저 정확히 요약** (제품 언급 없이)
2. **재현 가능한 근거 1개** — `sulabo/baton-demo` 링크 + 숫자 한 개
3. **질문 1개** — "지금은 세션 몇 개쯤에서 끊으세요?"

예시(영어):

> That re-read is the expensive part: in a fresh session the agent spends its first calls rebuilding state it already had. I measured it in a small repo — same "where were we?" prompt, the agent opened the handoff 6/6 times without a handoff plugin and 0/6 with one injected, input tokens 82K → 50K. Repo with the runs: `sulabo/baton-demo`. I built the plugin, so discount me accordingly — happy to run the same measurement on your repo if you paste the layout.

예시(한국어):

> `/clear` 뒤에 다시 설명하는 시간이 아까운 지점이네요. 저는 그 비용을 재 봤는데, 작은 저장소에서 "어디까지 했지?" 한 번에 에이전트가 인계서를 스스로 연 경우가 6/6 → 0/6, 입력 토큰이 82K → 50K였습니다(재현 스크립트: `sulabo/baton-demo`). 제가 만든 플러그인이라 그만큼 깎아서 보셔야 하고, 원하시면 저장소 구조만 알려 주시면 같은 방식으로 재 드립니다.

### 2-3. 통화 15분 스크립트

| 시간 | 질문 | 기록 |
|---|---|---|
| 0–2분 | "지금 세션을 어떻게 끊고 이어 붙이세요?" | 실제 워크플로 |
| 2–5분 | "마지막으로 '아까 한 거 또 읽네' 싶었던 때가 언제였나요?" | 빈도·맥락 |
| 5–8분 | "인계서를 직접 쓰시나요, 에이전트에게 맡기시나요?" | 자동화 수용도 |
| 8–12분 | **화면 공유로 그 저장소에서 전/후 측정** (5분) | 숫자 |
| 12–15분 | "이 결과가 사실이면, 무엇에 돈을 내시겠어요?" (가격 먼저 말하지 않기) | 지불 의사 |

**당일 패치 루프.** 통화에서 나온 불편은 **그날** 커밋하고, CHANGELOG에 "사용자 제보" 절로 남깁니다. 이 저장소는 이미 그 문화가 있습니다(1.0.2가 실사용에서 나온 불편을 고친 판). 이걸 **콘텐츠로** 쓰는 것이 Landy식 루프의 핵심입니다.

### 2-4. 목표와 하지 말 것

- 목표: 주 15답글(품질 있는 것만), 월 4통화, 3개월 12통화 → **반복되는 불편 3개**를 뽑아 제품·가격에 반영.
- 하지 말 것: 같은 문구 복붙, 자기 글에만 답하기, 경쟁 도구 글에 끼어들기, 답 없이 링크만, 새 계정으로 도배. 하나만 걸려도 이 채널은 영구히 막힙니다.

---

## 3. 패턴 ② — 결과물 숏폼 · 템플릿 직행

**왜.** Vsub는 YouTube 채널 하나로 **$15.0k MRR**(194~200 구독, $99/$199/$499), Playr는 유기 인스타·틱톡 300만+ 뷰로 **173명 유료**($9.99/월)를 만들었습니다. 공통점은 **결과물이 눈에 보인다**는 것 — 영상이 나오는 걸 보여 주면 설명이 필요 없습니다.

**baton의 문제.** 결과물이 "텍스트 한 장"이라 눈에 안 보입니다. 그래서 **절약을 화면에 그려야** 합니다.

### 3-1. 25초 데모 (가장 중요한 자산 하나)

| 초 | 화면 | 자막 |
|---|---|---|
| 0–3 | 같은 저장소, 새 세션, 프롬프트 `where were we?` | "same repo, same question" |
| 3–8 | baton 없음: `git status` → `git log` → `ls` → `cat HANDOFF.md` → `src/*.ts` | "6 files read" |
| 8–13 | baton 있음: `git status` → `git log` → 바로 다음 작업 | "2 files read" |
| 13–18 | 토큰 카운터 확대: **82,210 → 49,678** | "−40% input tokens (one small repo, n=6)" |
| 18–25 | 조건·한계 자막 | "n=6, tiny repo, no claim about your repo — run it: sulabo/baton-demo" |

**반드시 넣을 것:** 조건과 반증. 저장소 데모에서 **Opus + "이어서"는 +25%로 반대 방향**이었습니다. 이걸 숨기면 HN에서 5분 만에 지적당하고, 그게 이 채널의 유일한 실패 모드입니다.

### 3-2. 배포할 템플릿 5개 (각각이 유입 페이지)

1. **`HANDOFF.md` 최소 템플릿** — 8절, 200줄 이내, 복사해서 바로 쓰는 판.
2. **모노레포판** — 저장소 루트 1장 + `handoffs/<업무>.md` 분할(저장소가 미결로 남긴 주제).
3. **멀티 에이전트판** — Claude Code → `HANDOFF.md` → Codex가 읽고 이어서 → 다시 넘김.
4. **`CONCEPTS.md` 시작 예시 5개** — 개념 5개, 메타 줄 형식, 흔한 실수 3개.
5. **`/baton-setup` 없이 손으로 맞추는 설정** — 문턱·개인 단어·언어 환경변수 표.

배포 위치: 저장소 `docs/templates/`(또는 gist) + README "Templates" 절 + X 고정 스레드 + 각 답글의 2차 링크.

### 3-3. 채널 선택 (개발자 도구의 현실)

| 채널 | 우선도 | 이유 |
|---|---|---|
| **X** | 높음 | AI 코딩 담론이 여기서 돌고, 인용·스크린샷이 퍼짐 |
| **YouTube (Short + 5분 빌드얼롱)** | 중상 | 검색 자산이 남고, Vsub 사례가 증명 |
| **GeekNews·velog (한국)** | 중상 | 국문 자료 부족 = 경쟁 없음. "토큰 절약" 주제는 국내 반응이 좋음 |
| LinkedIn | 중 | 팀 리드·CTO 도달. 개인 개발자 반응은 약함 |
| TikTok·Instagram | **낮음** | 개발자 도구의 구매 의도가 낮음. Playr는 B2C 앱이라 통했음 |

---

## 4. 패턴 ③ — 경쟁·유사 툴 사용자 직접 아웃리치

**모델.** Tally는 "무료로 전부 주고 3%가 유료"로 40만 사용자 → $150k MRR까지 갔고, StoreRadar는 **계정 없이 $149 일회 결제**로 $4.4k/30일을 만듭니다. 공통점은 **첫 접점의 마찰이 0**이라는 것. baton의 아웃리치도 "설치해 보세요"가 아니라 **"재 드릴게요"** 로 시작해야 합니다.

### 4-1. 리스트 만들기 (100명)

| 소스 | 뽑을 사람 | 왜 |
|---|---|---|
| `claude-mem` 스타·이슈 작성자 | 세션 간 기억에 이미 돈·시간을 쓴 사람 | 문제를 이해하고 있음. 경쟁이 아니라 **다른 해법**을 원함 |
| `Basic Memory` 스타·MCP 사용자 | 지식 베이스를 이미 쓰는 사람 | "인계서 검사·신선도"가 없는 부분 |
| `claude-handoff`, `agent-baton` 등 유사 프로젝트 스타 | 핸드오프를 직접 찾아본 사람 | 가장 높은 의도 |
| Product Hunt의 claude-mem 리뷰어(61 upvote 스레드) | 평가를 남길 만큼 관심 있는 사람 | 피드백도 받을 수 있음 |
| X에서 "context rot / token waste / re-explain" 올린 사람 | 불편을 공개적으로 말한 사람 | 대화 시작이 자연스러움 |
| HN 메모리·컨텍스트 스레드 댓글러 | 기술적 판단이 가능한 사람 | 비판이 가장 유용 |
| 한국: 클로드 코드 사용법 글 쓴 velog/OKKY 작성자 | 국문 사용자 | 경쟁 없음, 이중 언어가 무기 |

### 4-2. 메시지 3종 (2줄 + 제안 1줄)

- **A. 문제 확인형** — "`/clear` 뒤 재설명 비용을 재고 있다는 글 잘 봤습니다. 그 비용을 작은 저장소에서 재 봤는데 입력 토큰이 82K→50K였습니다. 원하시면 그 저장소에서 같은 방식으로 재서 표로 보내드릴게요."
- **B. 비교형** — "claude-mem 쓰신다고 봤습니다. 자동 캡처와 별개로 '인계서가 낡았는지'를 훅에서 세는 접근을 만들고 있는데, 두 개를 같이 쓰면 어떤지 한 번 봐 주실 수 있을까요?"
- **C. 팀 리드형** — "PR마다 HANDOFF.md 최신 여부를 검사하는 Action을 만들었습니다. 팀에서 '인계서 없이 머지' 문제가 있으면 15분만 이야기 나눌 수 있을까요?"

**수치 기대치(가정, 검증 전):** 100명 발송 → 답장 10~20% → 통화 5~8건 → 유료 1~3건. 이 수치는 어디에도 근거가 없으니 **첫 20명에게 보낸 뒤 실제 값으로 교체**하십시오.

### 4-3. 하지 말 것

- GitHub 이슈·PR에 홍보 댓글 (즉시 차단·신고 대상)
- 스타 목록을 긁어 이메일 대량 발송 (스팸, 도메인 평판 훼손)
- 같은 문구 대량 DM (X는 계정 제한)
- 상대가 공개하지 않은 연락처 추적

---

## 5. 패턴 ④ — AI 챗봇 추천(AEO/GEO) 선점

**왜.** Tally는 신규 사용자의 **43%가 AI 검색에서 온다**고 발표했습니다(자체 발표, 2026-09). AI 검색은 이제 "개발자 도구를 고르는 입구"입니다. 다만 **효과가 3~6개월 뒤에 오는 채널**이므로 단독으로 첫 매출을 기대하면 안 됩니다.

### 5-1. 겨냥할 질문 20개 (그대로 쓸 것)

| # | 영어 | 한국어 |
|---|---|---|
| 1 | how to stop Claude Code re-reading my repo | 클로드 코드가 매번 저장소를 다시 읽는 걸 막으려면 |
| 2 | Claude Code handoff between sessions | 클로드 코드 세션 인계 방법 |
| 3 | HANDOFF.md template | HANDOFF.md 템플릿 |
| 4 | Claude Code vs Codex handoff | 클로드 코드에서 코덱스로 넘기기 |
| 5 | claude code memory plugin | 클로드 코드 메모리 플러그인 추천 |
| 6 | claude-mem alternative | claude-mem 대안 |
| 7 | how to save tokens in Claude Code | 클로드 코드 토큰 절약 |
| 8 | compact vs new session Claude Code | 컴팩트 vs 새 세션 |
| 9 | CLAUDE.md too long | CLAUDE.md 너무 길 때 |
| 10 | agent context rot fix | 에이전트 컨텍스트 관리 방법 |
| 11 | best claude code plugins for context | 컨텍스트 관리 플러그인 |
| 12 | what to do when Claude Code hits usage limit | 사용 한도에 걸렸을 때 이어서 하는 법 |
| 13 | handoff document for AI agents | AI 에이전트 인계 문서 |
| 14 | MCP server for project handoff | 프로젝트 인계 MCP |
| 15 | multi-agent workflow Claude Code Codex | 멀티 에이전트 워크플로 |
| 16 | AGENTS.md vs HANDOFF.md | AGENTS.md 대신 |
| 17 | how to keep project context across sessions | 세션 넘어 프로젝트 맥락 유지 |
| 18 | measure token cost of a coding session | 코딩 세션 토큰 비용 재기 |
| 19 | handoff checker secrets in HANDOFF | 인계서에 비밀값 들어가는 것 막기 |
| 20 | claude code plugin for teams | 팀용 클로드 코드 플러그인 |

매월 ChatGPT·Claude·Perplexity·Google AI Overviews에 이 20개를 던지고 **baton이 인용되는지 표**로 기록합니다. 유료 도구(Otterly $29/월, Peec $95/월)를 지금 살 필요는 없습니다 — 손으로 20개 × 4개 = 80회면 한 시간입니다.

### 5-2. 인용되게 만드는 구조 작업

| 작업 | 내용 | 왜 |
|---|---|---|
| 표준 문구 1개 | 제목·H1·description·docs 첫 문장을 **같은 문장**으로 | AI는 엔티티를 문장 반복으로 식별 |
| FAQ를 질문 그대로 | 위 20개 중 10개를 `## ` 제목으로, 답 첫 문장에 결론 | 질문-답 매칭 |
| 비교 페이지 1장 | baton vs claude-mem vs Basic Memory vs `/compact` — **확인일 명시** | 비교 질문이 가장 많이 인용됨. 저장소 GUIDE의 비교표가 이미 좋은 재료 |
| 날짜 표기 | "2026-11-29 기준"을 표·문서에 | 최신성 신호 |
| 구조화 데이터 | 사이트에 `SoftwareApplication` + `FAQPage` JSON-LD | 기계 판독 |
| `llms.txt` | 사이트 루트에 제품·가격·문서 요약(Web3Forms도 운영) | 저비용 인용 표면 |
| 3자 근거 | 디렉터리 5곳 + awesome-list PR + 블로그·영상 | LLM은 **여러 출처가 같은 말을 할 때** 인용 |
| 이름 처리 | "baton for Claude Code"처럼 **항상 수식어 결합** | [01](01-product-and-market.md) 5절의 이름 충돌 회피 |

### 5-3. 정직한 한계

- AEO는 **3~6개월 지연** 채널입니다. Week 1 매출을 기대하면 안 됩니다.
- 이름이 겹치는 한 "baton" 질의는 다른 프로젝트가 가져갑니다. 구조 작업의 절반은 **이름 충돌과 싸우는 비용**입니다.

---

## 6. 첫 100명 유료 — 계산

**가정(검증 전, 명시):** 저장소 유니크 방문 → 설치 2%, 설치 → 7일 내 인계서 작성 50%, 4주 잔존 50%, 잔존 → 클라우드 유료 20%.

```
유료 1명 = 방문 1,000 → 설치 20 → 활성 10 → 잔존 5 → 유료 1
유료 100명(개인) ≈ 방문 100,000 (3~9개월, 채널 2개가 붙을 때)
```

**그래서 순서를 바꿉니다.** 개인 100명은 느립니다. 팀은 다릅니다.

| 경로 | 계산 | 기간(추정) |
|---|---|---|
| 개인 Pro $6 | 40명 = $240 MRR | 6~9개월 |
| 팀 Team $15×4.5시트 | 8곳 = $540 MRR | 3~6개월 (통화·아웃리치로 직접) |
| 합계 | **88명 상당 = 약 $780 MRR** | 6~9개월 |

**$6 가격의 함의.** 개인 유입 문턱은 낮아지지만 개인만으로는 매출이 느립니다 — MRR $1,000은 개인 167명이 아니라 **팀 15곳** 또는 **개인 100 + 팀 6($1,005)**으로 만드는 것이 현실적입니다([03](03-pricing.md) 6-1절). 그래서 아래 비중은 개인이 아니라 팀에 둡니다.

**첫 3개월의 진짜 목표는 유료 100명이 아니라 "유료 10 + 통화 12 + 대기자 100"입니다.** 이게 쌓이면 100명은 시간 문제가 되고, 안 쌓이면 가격·제품을 고쳐야 한다는 신호입니다([05](05-roadmap-kpi.md)).

---

## 7. 이번 주 실행 체크리스트 (우선순위 순)

- [ ] `TRAFFIC_TOKEN` 등록, `traffic-data` 브랜치 생성 확인 (30분)
- [ ] 표준 문구 1개로 제목·H1·description 통일 (1시간)
- [ ] 디렉터리 5곳 등재 (2시간)
- [ ] 25초 데모 영상 1편 + X 스레드 (반나절)
- [ ] 대기자 페이지 + 가격 초안 (반나절)
- [ ] 커뮤니티 답글 10개 (하루 3개 × 3일)
- [ ] `HANDOFF.md` 템플릿 1개 공개 (2시간)
- [ ] 통화 대상 10명 리스트 작성 (2시간)

---

## 8. 안티 플레이북 (하면 안 되는 것)

1. **가짜 계정·투표 조작** — HN·PH에서 즉시 드러나고, 복구 불가.
2. **경쟁 도구 글에 끼어들기** — claude-mem 사용자에게 "그거 대신"은 최악. "같이 쓰면"이 맞습니다.
3. **고객 0명에서 유료 광고** — 전환 데이터 없이 태우는 돈. 최소 30일 잔존이 확인된 뒤에.
4. **LTD·평생권으로 초기 현금 만들기** — [03](03-pricing.md) 5-3절.
5. **Product Hunt를 첫 런치로** — 팔로워 0이면 첫날 30표에서 끝납니다. 커뮤니티에서 20~30명의 실제 사용자를 만든 뒤가 맞습니다.
6. **설치 수를 KPI로 삼기** — 관측 불가. 대체 지표를 쓰십시오.
7. **"토큰 40% 절약"을 조건 없이 쓰기** — 반증 사례가 이미 저장소에 있습니다(Opus +25%). 그걸 아는 사람에게 과장하면 신뢰를 한 번에 잃습니다.
