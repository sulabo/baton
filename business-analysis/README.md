# baton 사업 분석 — 사업 구조 · 월 구독 가격 · 홍보(GTM) 전략

> 분석: Pickle (AI 비서) · 작성일: 2026-11-29
>
> English abstract: An independent business analysis of baton (v1.0.4, MIT, public). It reads the code and docs in this repository, measures the current commercial position, and proposes an open-core structure, monthly pricing, a four-channel go-to-market playbook, and a Week 1 – Month 3 plan with KPIs. Every competitor price and revenue figure carries its source and the date it was read.

이 폴더는 저장소의 제품·기술 구조를 직접 읽고, 같은 시장의 실제 가격·매출 데이터와 결합해 **"baton을 어떻게 돈을 받는 제품으로 만들고, 첫 유료 고객 100명을 어디서 데려올지"** 를 정리한 분석입니다.

코드는 한 줄도 바꾸지 않았습니다. 이 폴더만 추가되었습니다.

---

## 한 장 요약

**1. 지금 위치 (사실)**

- `baton` v1.0.4 (2026-11-28), MIT, 공개 저장소. 별 0 · 포크 0 · 이슈 0 · 열린 PR 2(#4·#44) · 외부 사용자 기록 없음.
- 제품은 완성도가 높습니다. 8일 만에 beta.2 → 1.0.4까지 9개 릴리스, 훅·검사기·개념 지도·영/한 이중 언어까지 갖췄고, 모든 수치가 "사전 등록 → 측정 → 못 잰 것은 못 쟀다고 표기" 형식으로 남아 있습니다.
- 그런데 **매출을 만들 표면이 하나도 없습니다.** 계정·서버·결제·유료 기능·대기자 명단이 전부 없고, 로컬 훅만 돌아갑니다. 설치 수조차 관측되지 않습니다(플러그인 설치는 GitHub 통계에 안 잡힘).
- 반면 시장은 이미 움직였습니다. 같은 문제를 푸는 `claude-mem`은 무료 엔진 + **$12/월 Cloud Sync**(+ $30/$70/$100 호스팅 토큰)로 돈을 받고, `Basic Memory`는 무료 로컬 + **$19/$99/$249 워크스페이스**로 받습니다. "baton"이라는 이름의 유사 프로젝트도 최소 7개가 같은 카테고리에 있습니다.

**2. 구조 제안 (Open Core)**

| 층 | 무엇 | 유료 여부 | 왜 |
|---|---|---|---|
| 로컬 코어 | 인계서 주입·검사, 개념 지도, `/drift`·`/promote`·`/baton-*`, 무제한 저장소 | **영구 무료** (MIT 유지) | 신뢰·추천의 기반. 여기를 조이면 커뮤니티가 먼저 떠납니다 |
| 검증 게이트 | PR에서 인계서 검사하는 GitHub Action | **무료(공개 저장소) / Pro(비공개 1개) / Team(조직 전체)** | `lib/handoff_check.py` 재사용. 단독 상품이 아니라 티어에 포함된 기능으로 연다 |
| 개인 클라우드 | 기기 간 동기화, 인계서 이력·검색, MCP 읽기 엔드포인트 | **$6/월** | claude-mem Cloud Sync($12)의 **절반** — 후발주자로서 진입 허들을 낮춤 |
| 팀 | 공유 인계서·팀 개념 색인·정책·감사 로그 | **$15/시트/월** (최소 3시트) | 팀 도구 시세($25~$40/시트)보다 낮게, 에이전트 구독 위에 얹히는 도구라서 |
| 엔터프라이즈 | SSO/SAML, 셀프호스트, DPA, SLA | **$500/월부터** | 지금 만들지 않음. 문의가 오면 견적 |

**3. 가격 (확정)**

- Free **$0** — 로컬 전부, 계정 없음, 저장소 무제한. **영원히.**
- Pro **$6/월** 또는 **$60/년** (2개월분 할인) — 기기 3대, 이력 12개월, MCP 읽기.
- Team **$15/시트/월** (3시트부터, 연 $150/시트) — 공유 인계서, CI 게이트, 정책·감사, 30일 체험.
- Enterprise **$500/월~** — SSO, 셀프호스트, SLA.
- **역할 분담:** 개인 Pro는 **볼륨·깔때기**입니다. 원가 $0.10~0.40과 결제 수수료 $0.47을 빼도 총마진 85~90%가 남지만 금액이 작습니다. 실제 주력 매출은 법인카드로 결제되는 **Team($15/시트)**에서 나옵니다([03](03-pricing.md) 6절).
- 얼리버드: **평생권(LTD)은 권하지 않습니다.** 대신 "창립 팀 50좌 × 24개월" 같은 기간 한정으로. 이유는 [03-pricing.md](03-pricing.md) 4절.

**4. 홍보 (우선순위)**

| 순위 | 채널 | 근거가 되는 사례 | 이번 주에 할 일 |
|---|---|---|---|
| 1 | **커뮤니티 답글 + 15분 통화** | Landy AI — 작은 팀·무료 체험·$27~97로 255~264 구독($8.0k MRR). 다만 최근 30일 **−13~14%** = 유입만으로는 유지되지 않음 | `r/ClaudeAI`·`r/cursor`·HN에서 "컨텍스트 날아갔다" 글에 재현 데모 링크로 답글 |
| 2 | **결과물 숏폼 · 템플릿** | Vsub — YouTube로 $15k MRR / Playr — 유기 노출 300만 뷰로 173명 유료 | 같은 프롬프트 on/off 20초 화면 녹화 + `HANDOFF.md` 템플릿 배포 |
| 3 | **AEO/GEO 선점** | Tally — 신규 유입 43%가 AI 검색(자체 발표) | 질문 20개 고정, FAQ·비교 페이지·`llms.txt`·JSON-LD |
| 4 | **직접 아웃리치** | Tally·StoreRadar — 무료 진입 + 무계정 결제 | 유사 툴 스타·리뷰 남긴 개발자 100명, 2줄 개인화 DM |

**5. 현실적인 숫자**

- 100명 유료(개인 Pro) = **MRR $600**. 같은 매출을 Team 9곳(4.5시트, $67.5/팀)이 만듭니다. **MRR $1,000은 개인만으로 167명**이 필요하고, 개인 100 + 팀 6곳이면 $1,005입니다. 지금 트래픽(별 0, 유입 데이터 없음)에서 이건 **3주가 아니라 6~12개월** 일입니다.
- 그래서 1개월 목표는 "유료 100명"이 아니라 **설치 100 · 통화 5 · 대기자 10**입니다. 근거와 계산은 [05-roadmap-kpi.md](05-roadmap-kpi.md) 3절.

**6. 먼저 정해야 할 두 가지 (분석이 아니라 결정)**

1. **이름.** "baton"은 같은 일을 하는 다른 프로젝트가 최소 7개입니다. 검색·AI 인용에서 이기기 어렵고, 유료 브랜드를 얹기 전에 정리하는 편이 쌉니다. [01-product-and-market.md](01-product-and-market.md) 5절.
2. **이 폴더의 공개 여부.** 이 저장소는 공개입니다. 가격표와 채널 전략이 경쟁자에게도 보입니다. "빌드 인 퍼블릭" 자산으로 쓰는 선택도 좋지만, 그건 선택이지 기본값이 아닙니다.

---

## 목차

먼저 볼 네 문서 — 계획과 실행 현황이 여기서 시작합니다.

| 문서 | 내용 |
|---|---|
| [EXECUTION-PLAN.md](EXECUTION-PLAN.md) | **3개월 실행 계획 요약** — Day 0 진행 상황, Week 1 ~ Month 3 체크리스트, KPI 목표표, Go/No-Go 체크포인트 |
| [DIRECTORY-KIT.md](DIRECTORY-KIT.md) | **플러그인 디렉터리 등재 실사 & 복붙 키트** — 무료 디렉터리 6곳의 실제 제출 방식·필요 조건, 곳별 바로 붙여넣을 카피(이름·태그라인·설명·태그·설치 명령·링크), 등재 확인 방법 |
| [COMMUNITY-REPLIES.md](COMMUNITY-REPLIES.md) | **커뮤니티 답글 10개** — HN·GitHub Discussions에서 실제로 확인한 스레드 10곳, 스레드별 고민 요약과 영문 답글 초안, 게시 순서와 지킬 규칙(저자 표시·광고 금지) |
| [HANDOFF-TEMPLATES.md](HANDOFF-TEMPLATES.md) | **`HANDOFF.md` 실전 템플릿 5종** — 버그 수정·신규 기능·리팩토링·PR 리뷰·릴리스. 복사해서 바로 쓰는 완성 예시이고, 다섯 개 모두 `lib/handoff_check.py` 통과 확인 |

분석 본문 — 근거와 계산.

| 문서 | 내용 |
|---|---|
| [01-product-and-market.md](01-product-and-market.md) | 제품 진단 — 무엇을 푸는가, 실제 구조와 자산, 현재 상업적 위치, 경쟁 지형, 이름 문제, 사업화 제약 |
| [02-business-structure.md](02-business-structure.md) | 사업 구조 재설계 — Open Core 경계, 유료 표면 6개의 우열, 라이선스, Web3Forms형 vs Bazzly/Landy형 포지셔닝 비교 |
| [03-pricing.md](03-pricing.md) | 월 구독 가격 — 티어·가격표, 벤치마크 표, 무료 티어 한계, 전환 트리거, 연간·얼리버드·LTD 검토, 단위경제 |
| [04-gtm-playbook.md](04-gtm-playbook.md) | GTM 4패턴 대입 — 채널별 실행법·문구 예시·하지 말 것, AEO 질문 세트와 구조화 작업, 첫 100명 계산 |
| [05-roadmap-kpi.md](05-roadmap-kpi.md) | Week 1 ~ Month 3 로드맵, KPI 트리와 목표치, 계측 공백 메우기, 리스크와 대응 |
| [06-benchmarks.md](06-benchmarks.md) | 벤치마크 원본 — 경쟁·유사 제품 가격/매출, AI 개발 도구 시세, 디렉터리, TrustMRR 사례. 출처·확인일 포함 |

---

## 방법과 근거

- **제품 쪽 근거**: 이 저장소의 `README.md`·`docs/GUIDE.md`·`docs/NORTH_STAR.md`·`docs/research/ROADMAP.md`·`DECISIONS.md`·`CHANGELOG.md`, `lib/`·`hooks/`·`skills/` 코드, 릴리스 9개, PR 44개, 열린 PR 2개(#4·#44), 이슈 0개, 저장소 통계(2026-11-29 확인). 데모 수치는 `sulabo/baton-demo` README(2026-11-23 실행).
- **시장 쪽 근거**: 각 제품의 공식 가격 페이지와 TrustMRR 프로필을 2026-11-29에 읽었습니다. 표마다 "확인일"을 적었고, 매출은 **결제 데이터로 검증된 값(TrustMRR)** 과 **창업자 자체 발표**를 구분했습니다. 가격은 자주 바뀝니다 — 결제 전에 원문을 다시 보십시오.
- **구분 표기**: 이 문서에서
  - **사실** = 저장소·공식 페이지에서 직접 확인한 것
  - **추정** = 확인한 사실에서 계산·추론한 것 (계산식을 함께 적음)
  - **제안** = 분석자의 판단. 채택 여부는 소유자 결정

## 이 분석이 다루지 않는 것

- 코드 개선·버그 수정 (요청 범위 밖)
- 개인정보·사적 맥락 (저장소가 공개이므로 일절 포함하지 않음)
- 확정된 미래 매출 예측. 여기 숫자는 목표치와 가정이며 보장이 아님

## 함께 읽기

- 제품 문서: [`docs/GUIDE.md`](../docs/GUIDE.md) · [README](../README.md) · [CHANGELOG](../CHANGELOG.md)
- 설계 배경: [`docs/NORTH_STAR.md`](../docs/NORTH_STAR.md) · [`DECISIONS.md`](../DECISIONS.md)
- 실험 수치: [`docs/research/LOOP_PLAN.md`](../docs/research/LOOP_PLAN.md)
