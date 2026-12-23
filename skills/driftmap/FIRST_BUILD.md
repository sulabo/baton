# Ontology skill — first build

Mode ① only. Steps 3–5 are in `MAP.md`, 6–7 in `WRITING.md`.

### 1. Survey the terrain

Read `DECISIONS.md` and `AGENTS.md` (or `CLAUDE.md`) first to see **what is binding**.
If the project already set rules for document status (for example, step 1 decision > step 2 code > step 3 reference docs),
**follow those rules as they are.** Don't make new rules.

Skim the doc list and the source structure. Don't read everything; focus on file names, type names and key constants.

### 2. Pick concepts — 8–12

The criterion is not "is it a concept?" but **"would a mismatch actually cost a lot?"**
Split into 30 and it can't be maintained. Start from the costliest, 8–12 of them.

Good candidates: numbers repeated in several docs, on/off flags, core rules, structure definitions,
banned wording, attribution and source rules.

## Skeleton of a new `CONCEPTS.md` (step 6)

An English skeleton:

```markdown
# Concept map — <project>

Written 2026-11-23. This map is a navigation anchor; where it differs from the code or the decisions, they are right.

## Summary

| # | Concept | Status | Severity | One line |
|---|---|---|---|---|
| 3 | levels | not built yet | high | the decision says 30 levels; the code has 12 |
| 9 | determinism | agrees | — | the same seed gives the same run |

## 3. levels — level list and order

- **Meta**: status=not built yet · checked=2026-09-07(`a1b2c3d`) · files=`src/game/levels.ts` · neighbors=Concept 9(premise) · docs=`ROADMAP.md`

- **Decided**: …
- **Actual behavior**: … (`src/game/levels.ts:12`)
- **Described in**: …
- **Mismatch**: …

## 9. determinism

- **Meta**: status=agrees · checked=2026-09-07(`a1b2c3d`) · files=`src/game/rng.ts` · neighbors=Concept 3(premise)

## Confirmed to agree

## Retired concepts

## Not checked

## Maintenance rules
```

The same skeleton in Korean:

```markdown
# 개념 지도 — <프로젝트>

작성 2026-11-23. 이 지도는 탐색 앵커다. 실제 코드·결정과 다르면 실제가 정답이다.

## 요약

| # | 개념 | 상태 | 심각도 | 한 줄 |
|---|---|---|---|---|
| 3 | 레벨 | 미구현 | 높음 | 결정은 30개, 코드는 12개 |
| 9 | 결정론 | 일치 | — | 같은 시드면 같은 판이 나온다 |

## 3. 레벨 — 레벨 목록과 순서

- **메타**: 상태=미구현 · 확인=2026-09-07(`a1b2c3d`) · 파일=`src/game/levels.ts` · 이웃=개념 9(전제) · 문서=`ROADMAP.md`

- **정해진 것**: …
- **실제 동작**: … (`src/game/levels.ts:12`)
- **설명된 곳**: …
- **어긋남**: …

## 9. 결정론

- **메타**: 상태=일치 · 확인=2026-09-07(`a1b2c3d`) · 파일=`src/game/rng.ts` · 이웃=개념 3(전제)

## 일치 확인된 것

## 폐기된 개념

## 확인하지 못한 것

## 유지 규칙
```
