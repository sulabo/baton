# 06. 벤치마크 원본 — 가격·매출·유통 데이터

> 분석: Pickle (AI 비서) · 작성일: 2026-11-29
>
> English abstract: The raw benchmark set behind documents 01–05 — competitor pricing, AI coding tool list prices, payment-verified micro-SaaS cases, free-tier models, AEO tool prices, plugin directories, and baton's own current numbers — each with its source and read date, and with verified revenue separated from founder claims.

---

## 0. 읽는 법

- **가격은 2026-11-29에 읽은 값**입니다. 이 카테고리는 몇 주 단위로 바뀝니다(Profound는 2026-09에 $99/$399 셀프서브를 없앴고, Cursor는 요금제를 "The X Subscription"으로 개편했습니다). 결제·계약 전에 원문을 다시 확인하십시오.
- **매출 표기 구분**
  - **검증(verified)** = TrustMRR이 결제 대행사 API 키로 확인한 값
  - **자체 발표(self-reported)** = 창업자 글·인터뷰. 검증 아님
- **baton 수치**는 이 저장소(`README.md`, `docs/GUIDE.md`, `docs/research/LOOP_PLAN.md`)와 `sulabo/baton-demo/README.md`에서 인용했습니다.

---

## 1. 직접 경쟁 — 세션 간 기억·핸드오프

| 제품 | 가격 (읽은 날) | 검증 매출/규모 | 성격 | 출처 |
|---|---|---|---|---|
| **claude-mem** | 무료 엔진(Apache-2.0) · Cloud Sync **$12/월 / $99/년** · 호스팅 토큰 Pro **$30**, Heavy **$70**, Max **$100** | 디렉터리에 **84.3k 별**로 표시(2026-11-29), Product Hunt 61 upvote | 자동 캡처 + 압축 + 인덱스 주입, 다중 에이전트 | `cmem.ai/pricing` · `docs.claude-mem.ai/installation` · `claudemarket.ai/marketplaces` · `reveneau.com/ainews/claude-mem-cloud-sync-12-dollars-month-61-upvotes-product-hunt` |
| **Basic Memory** | 무료 로컬 · Cloud **$19** · Pro **$99** · Business **$249** (워크스페이스/월, 크레딧 1 = $0.01, 시트 과금 없음) | — | 마크다운 지식 베이스 + MCP, 팀 위키·감사 로그 | `basicmemory.com/pricing` · `docs.basicmemory.com/teams/seats-and-billing` |
| **Claude Code 내장** | Claude Pro **$20** / Max **$100** / Ultra **$200**에 포함 | — | `CLAUDE.md`, auto memory, `/compact`, `/resume` | `claude.com/pricing` · `support.claude.com` |
| **claude-handoff** | 오픈소스 | — | `/handoff:resume`가 git 상태·로그 확인 | `docs/GUIDE.md`의 비교 절(2026-11-22 확인) |

**같은 이름의 유사 프로젝트(카테고리 확인용, 2026-11-29 검색):**

`quantsquirrel/claude-handoff-baton` · `nightfury609/baton-plugin` · `mrshelll/baton` · `Kaseban/baton` · `itsobai07/Baton` · `codeprakhar25/agent-baton` · `niketkal/baton`

---

## 2. AI 코딩 도구 시세 — 고객의 지갑

| 제품 | 개인 | 팀 | 출처 |
|---|---|---|---|
| **Claude** | Pro **$20** (연 $17) · Max **$100** · Ultra **$200** | Team 좌석 **$25**/$125 (연 $20/$100) | `claude.com/pricing`, `urvanov.com/blog/claude-code-install-and-price` (2026-11-18) |
| **Cursor** | Free · Plus **$8** · Premium **$30** · Super **$100** · Ultra **$200** (연 $80/$300/$1,000/$2,000) | Teams **$30/$100/$200** per seat (구 레거시: Standard $40, Premium $120) | `cursor.com/pricing`, `cursor.com/docs/account/teams/pricing` |
| **Devin** | Free · Pro **$20** · Max **$200** | Teams **$80/월 최소** (2026-04 Core·Team $500 플랜 폐지) | `devin.ai/pricing`, `docs.devin.ai/admin/billing/self-serve`, `cognition.com/blog/new-self-serve-plans-for-devin` |

**해석에 쓴 것:** 개인 개발자의 "도구 하나 더" 심리 구간은 $8~30, 팀 좌석 예산은 $25~40.

---

## 3. TrustMRR 사례 — 마이크로 SaaS의 실제 숫자

| 제품 | 가격 | MRR | 구독 수 | 30일 매출 | 검증 | 특징 |
|---|---|---|---|---|---|---|
| **Bazzly** | **$199/월** 단일 + 크레딧(1크레딧=$1) | **$43,050** (2026-11-29) | 218 | $56,035 | Stripe 검증 | 레딧 마케팅 자동화. $19 MRR → 12개월 $40k(창업자 발표), $10k에서 가격 2배 |
| **Landy AI** | Free Tester · **$27/$47/$97** + 크레딧 팩 $8~ | **$8,025** | 255 | $7,814 | Polar 검증 | 랜딩페이지 생성. 30일 **−13~14%**. 2026-11-22 $190k 매물 등록. DR 49, 7,400 방문/30일, 방문당 $1.08 |
| **Vsub** | **$99 / $199 / $499** (영상 분량) | **$15,360** (11-26 $23,900 → 11-27 $15,000) | 194 | $31,839 | Lemon Squeezy 검증 | YouTube가 주 채널. **Lemon Squeezy 2027-03-31 결제 종료** 공지로 매물 등록 |
| **Playr (AI Soccer Coach)** | **$9.99/월 · $47.88/년** | $960 | 173 | $1,580 | RevenueCat 검증 | 10,400 사용자, 유기 인스타·틱톡 300만+ 뷰 |
| **StoreRadar** | **$149 일회** · **$399/년** · Daily Feed $19/월 | $475 (대부분 일회 결제) | 16 | **$4,354** | Stripe 검증 | "계정 필요 없음" 결제, MCP 서버 제공, DR·3.7M 스토어 |
| **Wireflow AI** | Free · **$36 / $59 / $299** | $4,581 | 91 | $8,829 | Whop 검증 | 유기 검색이 주 유입, DR 52, 상위 3위 키워드 260+ |

출처: `trustmrr.com/startup/{bazzly,landy,vsub,playr-ai-soccer-coach,storeradar,wireflow-ai}`, `bazzly.ai/pricing`, `storeradar.io/pricing`, `wireflow.ai/pricing`, `vsub.io/pricing`, `theaireceipts.com/case-studies/{landy-ai,vsub}` / `oddig.com/reports/bazzly-revenue-teardown` / `ventureherald.com/news/bazzly-says-hit-40k-mrr`.

**이 표에서 뽑은 것**

- 단일 고가($199)는 **고객의 매출을 만드는 도구**에서만 성립(Bazzly). 비용 절감 도구에는 안 통함.
- 저가 사다리($27/$47/$97)도 **지속 가치가 약하면 하락**한다(Landy −13~14%).
- 유통은 **유기 검색·영상**이 반복적으로 등장(Wireflow, Landy, Vsub, Playr). 유료 광고 사례는 없음.
- **결제 대행사 리스크는 실재**한다(Vsub의 Lemon Squeezy 이전 사태).

---

## 4. 무료 진입 · 프리미엄 전환 모델

| 제품 | 무료 | 유료 | 전환/규모 | 출처 |
|---|---|---|---|---|
| **Web3Forms** | 250건/월, 폼·도메인 무제한, 카드 불필요 | Pro **$15/월 · $149/년** (10,000건), Agency **$39/월 · $399/년** | — | `web3forms.com/pricing`, `web3forms.com/llms.txt`, `agentdeals.dev/vendor/web3forms` |
| **Tally** | 폼·응답 **무제한 무료** | Pro **$24~29/월**, Business **$74~89/월** | **무료의 약 3%가 유료**(2023, 공동창업자 발표), 2024년 $150k MRR·40만 사용자, 2026년 **약 $501k MRR**(자체 발표), **신규 유입 43%가 AI 검색**(자체 발표) | `tally.so/pricing`, `blog.tally.so/bootstrapping-to-150k-mrr-by-doing-less-better/`, `getlatka.com/companies/tally-forms/interviews/...`, `wlad.me/blog/2026-09-28` |

**교훈 3개**
1. 무료가 **진짜 제품**이면 유료 전환은 3% 안팎에서도 큰 매출이 된다(Tally 40만 사용자).
2. 할인 캠페인은 지원·환불을 끌어와 역효과가 날 수 있다(Tally 자사 블로그의 자기 반성).
3. AI 검색 유입은 이미 신규의 40%대가 될 수 있다(Tally 자체 발표) — AEO를 무시할 수 없는 이유.

---

## 5. AEO/GEO 도구 가격 — 측정 비용

| 도구 | 진입 | 상위 | 참고 |
|---|---|---|---|
| **Otterly.AI** | Lite **$29/월** (4엔진 15프롬프트) | Standard **$189**, Premium **$489** | 엔진 추가 과금(Claude $29/$109/$439 등), 연 15% 할인 |
| **Peec AI** | Starter **$95/월** (3모델 50프롬프트) | Pro **$245**, Advanced **$495** | 추가 모델 $35/$85/$165 |
| **Profound** | 무료 7일 체험 | **Enterprise 견적만**(2026-09에 $99/$399 폐지, 업계 보고 기준 월 $2,000선) | 셀프서브 없음 |

출처: `otterly.ai`(도움말 가격표 2026-11-10), `peec.ai`, `tryprofound.com/pricing`, `aboutmartech.com/blog/ai-visibility-tool-pricing/`(2026-11-23), `citelity.com/blog/ai-visibility-tools-pricing`(2026-11-01), `aeolabs.ai/blog/profound-review`.

**판단:** 지금 baton에 유료 AEO 도구는 불필요. 20개 질문 × 4개 엔진을 **월 1회 수동**으로 확인하면 한 시간이고, 그 표가 곧 KPI입니다.

---

## 6. 유통 — 플러그인 디렉터리 생태계

| 디렉터리 | 규모(표시값) | 비고 |
|---|---|---|
| `skills.branolabs.com` | **3,557** 스킬·플러그인 (7개 카탈로그) | 공식·커뮤니티 카탈로그 통합 인덱스, GitHub 동기화 |
| `flowy.sh/marketplace` | **4,356** 플러그인 | "labelled placements" 판매(유료 노출 존재), 감사·인증 없음 |
| `claudemarket.ai/marketplaces` | **1,038** 마켓플레이스 / 3,316 플러그인 | 별 순위 |
| `codeagent.directory` | **3,070** 마켓플레이스 / 14,000 플러그인 | 일 단위 갱신 |
| `claudepluginhub.com` | **128,067** 플러그인 인덱싱 | 설치 명령·랭킹 |
| `claude.com/marketplace/plugins` | Anthropic 공식(검증 배지) | "Anthropic verified" 별도 트랙 |

**baton 상태:** 위 어디에서도 확인되지 않음(2026-11-29. `claudepluginhub.com/plugins/sulabo-baton` 404, 검색 결과 없음). **등재 자체가 0원짜리 유통 작업**입니다.

---

## 7. baton 자체 지표 (2026-11-29)

| 항목 | 값 |
|---|---|
| 저장소 | `sulabo/baton`, **공개**, 기본 브랜치 `main`, 생성 2026-10-01 |
| 최신 릴리스 | **v1.0.4** (2026-11-28) — beta.2(11-21)부터 9개 릴리스 |
| 별 / 포크 / 워치 / 이슈 | **0 / 0 / 0 / 0** |
| PR | 43개 머지, **1개 열림**(#4 커뮤니티 파일·이슈 템플릿) |
| 규모 | 138개 파일, 약 2.1MB |
| 트래픽 | `traffic-data` 브랜치 **없음** → `TRAFFIC_TOKEN` 미등록 |
| 라이선스 | MIT |
| 데모 저장소 | `sulabo/baton-demo` — 재현 가능한 on/off 실험(2026-11-23, Claude Code 2.1.330) |

**측정 수치(저장소·데모 인용)**

| 실험 | 결과 | 조건 |
|---|---|---|
| 상태 질문, 입력 토큰 | **−40~54%**, 턴 5~6 → 3 | 스냅숏, 저장소 3곳, 조건당 3~5회 |
| 데모 "Where were we?" Sonnet | 82,210 → **49,678** (−40%), 호출 3.5 → 2, 인계서 자체 열람 6/6 → 0/6 | 소형 저장소, n=6 |
| 데모 "Where were we?" Opus | 97,589 → **50,187** (−49%) | n=3 |
| 데모 "이어서" Sonnet | 122,764 → **104,389** (−15%), 정답 6/6 동일 | n=6, 영·한 동일 |
| 데모 "이어서" Opus | 154,439 → **193,764** (**+25%**) | n=3 — **반대 방향, 원인 미분리** |
| 실사용 재독 | 41/42 → **3/11** | 저자 실사용 세션 |
| 무관한 작업에 주입 | **+11%** 입력 토큰 | 스냅숏, 저장소 1곳 |
| 인계서 쓰기(1.0.1→1.0.3) | 호출 5→3·6→4, 비용 −5~7% | 사전 기준 10% 미달 → "싸졌다" 주장 안 함 |
| `/compact` 대비 | **결론 없음** (2개 저장소 필요, 1곳 오염) | 3차: 전날 밤 압축 대비 1.32배, 다음 날 아침 대비 차이 못 봄 |
| 실사용 첫 호출 맥락 | 61~71K → **77~87K** | 주별 중앙값. 다른 플러그인 고정분과 분리 불가 |

---

## 8. 확인하지 못한 것 (다음 분석에서)

- **baton의 실제 설치 수·사용자 수** — 관측 자체가 불가능(플러그인 설치 미집계).
- **경쟁 도구의 전환율** — 공개된 것은 Tally의 3%(2023)뿐.
- **"커뮤니티 답글 + 통화"의 전환율** — 공개 데이터 없음. 이 문서의 10~20% 답장률은 **가정**입니다.
- **개발자 도구의 TikTok·인스타 효율** — 확인된 사례 없음(Playr는 B2C 앱).
- **상표·도메인 가용성** — `baton` 관련 도메인·상표는 조사하지 않았습니다. 개명을 검토한다면 별도 조사가 필요합니다.
- **한국 시장 규모** — 국내 Claude Code 사용자 수에 대한 신뢰할 출처를 찾지 못했습니다.
