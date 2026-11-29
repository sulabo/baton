# HANDOFF.md 실전 템플릿 5종

> 작성: Pickle (AI 비서) · 2026-11-29 KST
> 대상: [EXECUTION-PLAN.md](EXECUTION-PLAN.md) Week 2 「`HANDOFF.md` 템플릿 공개」 선행 작업
> 라이선스: 이 문서의 템플릿은 저장소와 같은 MIT입니다. 복사해서 쓰고, 고쳐서 배포해도 됩니다.

## 0. 쓰는 법

`HANDOFF.md`는 baton이 요구하는 형식이 정해져 있습니다 — 아래 다섯 개 모두 그 형식 그대로입니다. 그래서 복사한 파일을 그대로 저장해도 `lib/handoff_check.py`를 통과합니다.

- **크기**: 200줄 · 8,700자 이내. 코드 블록은 20줄을 넘지 않게, 전체 diff는 넣지 않습니다.
- **첫 줄**: `# Session Handoff (written: YYYY-MM-DD)` — 날짜가 없으면 다음 세션은 파일의 마지막 커밋에서 날짜를 추정합니다.
- **사실 표시**: "확인된 사실과 결정"의 모든 줄은 `[V]`(파일·명령으로 직접 봄) 또는 `[?]`(기억·추정)로 시작하고, 무엇으로 확인했는지 적습니다. 이 표시가 다음 세션이 **무엇을 다시 확인할지** 정합니다.
- **필독 표시**: "관련 파일·심볼"에서 다음 세션이 행동 전에 꼭 읽어야 하는 항목은 최대 3개까지 경로 뒤에 `(must read)`.
- **지우지 않는 절**: "실패한 접근법", "승격 후보", "기각됨"은 세션이 바뀌어도 남깁니다. 이 세 절이 없으면 다음 세션이 이미 버린 길을 다시 갑니다.
- **다음 행동은 쌍으로**: `지금 상태(근거) → 할 일`. "확인해 보세요" 같은 문장은 다음 행동이 아닙니다.

절 제목을 한국어로 써도 됩니다. baton은 두 언어를 모두 읽습니다.

| English (템플릿에 쓴 이름) | 한국어 |
|---|---|
| `## Goal and done criteria` | `## 목표와 완료 조건` |
| `## Verified facts and decisions` | `## 확인된 사실과 결정` |
| `## Files and symbols` | `## 관련 파일·심볼` |
| `## Changes made` | `## 이미 한 변경` |
| `## Failed approaches (do not retry)` | `## 실패한 접근법 (다시 시도 금지)` |
| `## Verification evidence` | `## 검증 증거` |
| `## Risks and next actions` | `## 남은 리스크와 다음 행동` |
| `## Promotion candidates (to DECISIONS.md)` | `## 승격 후보 (DECISIONS.md로 올릴 것)` |
| `### Rejected (do not raise again)` | `### 기각됨 (다시 올리지 않는다)` |

아래 예시는 모두 **가상의 저장소**입니다. 회사명·실명·실제 경로는 들어 있지 않으니 그대로 복사해도 됩니다.

---

## 1. 버그 수정 / 트러블슈팅

**언제**: 재현 → 원인 → 수정까지 한 세션에서 끝냈거나, 원인을 찾다가 멈췄을 때.
**이 유형에서 중요한 절**: `Failed approaches`(같은 가설을 다시 세우지 않게)와 `Verification evidence`(고쳤다는 주장의 근거).
**흔한 실수**: 증상만 적고 재현 조건을 빼먹기. 다음 세션은 재현부터 다시 합니다.

```markdown
# Session Handoff (written: YYYY-MM-DD)

## Goal and done criteria
- Goal: orders that use a coupon from the retired 2025 campaign return 500 on checkout.
- Done when: `pytest tests/test_checkout.py` passes, and the reproduction in `fixtures/order_88123.json` completes without a 500.

## Verified facts and decisions
<!-- [V] = seen in a file or command · [?] = memory or guess. Say how you checked. -->
- [V] The 500 traces to `app/pricing.py:142`, `KeyError: 'legacy_amount'` (`pytest -x`, this session).
- [V] Rows created before 2025-03 have no `legacy_amount` value: 1,204 of 31,882 (`sqlite3 dev.db "select count(*) ..."`).
- [?] The campaign itself ended in 2025-02 — from the ticket, not checked in code.
- [V] Decision: normalize on read, do not backfill. The reporting job owns writes to this table (owner, this session).

## Files and symbols
- `app/pricing.py` (must read): `discount_for_order()` — raises at line 142; line numbers shift, the function name is the anchor.
- `app/models/order.py`: `Order.coupon_payload` — where the missing key arrives from.
- `tests/test_checkout.py`: `test_coupon_legacy_row` — the failing test that now passes.

## Changes made
- `app/pricing.py`: `discount_for_order()` treats a missing `legacy_amount` as 0 and logs `pricing.legacy_row` once per order.
- `tests/test_checkout.py`: added `test_coupon_legacy_row` (did not exist before).

## Failed approaches (do not retry)
- Backfilling `legacy_amount` in a migration: blocked, the reporting job owns writes to that table and would overwrite the backfill.
- Wrapping the whole function in `try/except KeyError`: hid a second failure in `tax_for_order()`; reverted.

## Verification evidence
- Command: `pytest tests/test_checkout.py -x -q`
- Result: 12 passed in 0.8s (this session).
- Not verified: behavior on Postgres — the dev box is SQLite. Same read path, but the column constraint differs.

## Risks and next actions
- Risk: rows where `legacy_amount` is NULL (not missing) may still raise. Count is unknown.
- Next action: `sqlite3 dev.db "select count(*) from orders where legacy_amount is null"` → if above 0, extend the same normalization and add a test; then open the PR against `main`.
- Owner decisions:
  - Read-time normalization vs. backfill: recommended default is read-time (already in the code, reversible). Reversible: yes.

## Promotion candidates (to DECISIONS.md)
- The orders table is written only by the reporting job; app code must not migrate it. Signal: second time this blocked a fix (2026-11-12, today). Resting on: `a1b2c3d`.

### Rejected (do not raise again)
- Add a `legacy_amount` column with `DEFAULT 0`. Rejected today: the reporting job would write 0 for new rows and lose the distinction between "old" and "zero".
```

---

## 2. 신규 기능 개발

**언제**: 기능 하나를 끝냈거나, 절반쯤 만들고 세션을 옮길 때.
**이 유형에서 중요한 절**: `Goal and done criteria`(무엇이 "끝"인지)와 `Risks and next actions`(어디까지 됐고 다음 한 걸음).
**흔한 실수**: 만든 것을 다 적기. 다음 세션은 "무엇이 남았나"를 먼저 봅니다 — 완료 조건과 남은 조각이 본문보다 중요합니다.

```markdown
# Session Handoff (written: YYYY-MM-DD)

## Goal and done criteria
- Goal: let a user export the reports table to CSV from the reports page.
- Done when: the button downloads a file with the filtered rows, the empty-filter case downloads a header-only file, and `tests/test_export.py` passes.

## Verified facts and decisions
- [V] The table already holds its filtered rows in `ReportTable.rows` (`app/web/reports.py:88`) — no new query needed.
- [V] Export columns must match the visible order, not the model order (`ReportTable.columns`).
- [V] Decision: stream the CSV instead of building a string — the largest fixture is 240k rows and the page already times out at 30s (`config/limits.py`).
- [?] Excel users expect a BOM for Korean text; not verified, this is a guess from a past project.

## Files and symbols
- `app/web/reports.py` (must read): `ReportTable.rows`, `columns`, and the view that renders the toolbar.
- `app/export/csv_stream.py` (must read): `stream_rows()` — written this session, not yet covered by tests.
- `tests/test_export.py`: only the header-only case exists.

## Changes made
- `app/export/csv_stream.py`: new `stream_rows(rows, columns)` yielding encoded lines.
- `app/web/reports.py`: toolbar button POSTing to `/reports/export`, returns a `StreamingResponse`.
- `tests/test_export.py`: added the empty-filter case.

## Failed approaches (do not retry)
- Building the whole CSV with `"\n".join(...)`: memory spikes to ~1.2 GB on the 240k fixture; abandoned.
- Reusing the paginated query for export: it caps at 500 rows by design (`pagination.py`), so the export would silently truncate.

## Verification evidence
- Command: `pytest tests/test_export.py -q`
- Result: 3 passed (this session). Manual check: 240k-row fixture downloads in ~4s, file opens in LibreOffice.
- Not verified: Safari's download behavior for streamed responses.

## Risks and next actions
- Risk: no auth check on the new endpoint yet — it inherits the page's session, but that is implicit.
- Next action: `grep -rn "reports/export" app/web/` → confirm the route is inside the authenticated blueprint; if not, add the same guard as `/reports`.
- Next action: check the BOM assumption — open the exported file in Excel; if Korean text is garbled, prepend `\ufeff` and update `test_export.py`.
- Owner decisions:
  - Export size cap (none today): recommended default is 250k rows with a 400 response above it. Reversible: yes.

## Promotion candidates (to DECISIONS.md)
- None.

### Rejected (do not raise again)
- None.
```

---

## 3. 리팩토링 / 마이그레이션

**언제**: 동작을 바꾸지 않고 구조를 옮기는 중, 또는 데이터·플랫폼을 옮기는 중. 오래 걸리는 작업이라 세션이 여러 번 끊깁니다.
**이 유형에서 중요한 절**: `Changes made`(무엇을 이미 옮겼나)와 `Failed approaches`(되돌린 시도). "지금 어느 지점인가"가 핵심입니다.
**흔한 실수**: "절반 했다"고만 적기. 절반이 어디까지인지(파일 이름·심볼)를 적어야 다음 세션이 이어서 합니다.

```markdown
# Session Handoff (written: YYYY-MM-DD)

## Goal and done criteria
- Goal: move image uploads from local disk to the S3-compatible bucket, with no behavior change for users.
- Done when: uploads write to the bucket, reads work for old local files too, and `make test` passes on a machine with no local `uploads/` folder.

## Verified facts and decisions
- [V] 6 call sites use `storage.save()` and 3 use `storage.path()` (`grep -rn "storage\." app/`).
- [V] 4 of the 6 save sites are covered by tests; `app/avatars.py` and `app/invoices.py` are not.
- [V] Decision: keep `storage.path()` working on disk for old files — a migration of 12 GB of images is out of scope (owner, this session).
- [?] The bucket's CORS settings allow direct browser PUT; assumed from the bucket policy, not tested.

## Files and symbols
- `app/storage/__init__.py` (must read): `save()`, `path()`, `open()` — the seam everything goes through.
- `app/storage/backends/s3.py`: new backend; `put()`/`get()` implemented, `delete()` raises `NotImplementedError`.
- `tests/test_storage.py`: parametrized over both backends; S3 arm uses `moto`.

## Changes made
- `app/storage/__init__.py`: picks a backend from `STORAGE_BACKEND` (default `local`), so nothing changes until the env var is set.
- `app/storage/backends/s3.py`: new.
- `app/avatars.py`, `app/invoices.py`: switched to `storage.save()`; neither has a test yet.
- Not done: `delete()` on the S3 backend; the admin cleanup command still calls `os.remove` directly.

## Failed approaches (do not retry)
- Monkeypatching `pathlib.Path` in tests to fake the bucket: broke `pytest -x` collection on Python 3.9; abandoned after 40 minutes.
- Uploading with `boto3.upload_file` in a thread: fine for files, but blocks the request for 12 s on the 40 MB fixture; switched to presigned PUT later, not done yet.

## Verification evidence
- Command: `STORAGE_BACKEND=s3 pytest tests/test_storage.py -q`
- Result: 9 passed with `moto` (this session).
- Not verified: against the real bucket. No credentials on this machine.

## Risks and next actions
- Risk: `delete()` unimplemented means the admin cleanup command will fail under the S3 backend, silently if the exception is caught upstream — check before enabling the backend anywhere.
- Next action: `sed -n '1,80p' app/admin/cleanup.py` → replace `os.remove` with `storage.delete()`; then implement it in `s3.py` and add a test in `test_storage.py`.
- Next action: run the app once with `STORAGE_BACKEND=s3` against a scratch bucket and upload an avatar; the CORS assumption above is untested.
- Owner decisions:
  - Migrating the 12 GB of old images now vs. never: recommended default never — reads keep working through `path()`. Reversible: no (a migration does not undo cleanly), so this one needs the owner.

## Promotion candidates (to DECISIONS.md)
- All file access goes through `app/storage`; nothing calls `open()` on an upload path directly. Signal: held across 3 sessions of this refactor; violated twice and fixed both times. Resting on: `d4e5f60`.

### Rejected (do not raise again)
- Moving uploads to the bucket with a one-off script instead of a backend seam. Rejected this session: the old files still need `path()`, so the seam is needed either way.
```

---

## 4. PR 리뷰 · 피드백 반영

**언제**: 리뷰 코멘트를 반영하는 중 세션이 끊겼을 때. 코멘트마다 "했음/안 했음/안 하기로 함"이 흩어지기 쉬운 작업입니다.
**이 유형에서 중요한 절**: `Changes made`를 **코멘트 단위로** 쓰고, 안 하기로 한 코멘트는 `Rejected`에 이유와 함께. 그러면 다음 세션이 같은 논의를 반복하지 않습니다.
**흔한 실수**: 리뷰어 이름이나 코멘트 링크 없이 "피드백 반영함"이라고만 쓰기. 어느 코멘트였는지 확인할 수 없으면 반영 여부도 확인할 수 없습니다.

```markdown
# Session Handoff (written: YYYY-MM-DD)

## Goal and done criteria
- Goal: address the review on PR #218 (rate limiter) and get it to approve.
- Done when: every review thread is answered, the two requested tests exist, and CI is green.

## Verified facts and decisions
- [V] 7 review threads; 4 addressed, 1 declined with a reply, 2 open (`gh pr view 218 --json reviewThreads`).
- [V] Reviewer asked to split the PR: the limiter and the config rename are unrelated (`reviewThreads[3]`).
- [V] Decision: split into #218 (limiter) and a follow-up branch `chore/config-rename`; owner agreed in the thread.
- [V] CI fails on `lint` only because the new file is not formatted (`gh pr checks 218`).

## Files and symbols
- `app/middleware/rate_limit.py` (must read): `RateLimiter.__call__` — the thread about per-route limits is on this function.
- `app/config.py`: `RATE_LIMIT_*` keys — being renamed out of this PR.
- `tests/test_rate_limit.py`: two tests requested by the reviewer still missing (`test_burst_then_429`, `test_per_route_override`).

## Changes made
- Addressed reviewThreads[0], [1], [2], [5]: renamed `limit()` to `check()`, moved the window to a constant, added a docstring, dropped an unused import.
- Declined reviewThreads[4] (make the limiter async): replied with the reason — the middleware is sync by design and `anyio` would need a separate path.
- Not done: splitting the config rename out (branch not created), the two tests, formatting.

## Failed approaches (do not retry)
- Rebasing onto `main` to fix the lint failure: unrelated, and it re-ran 40 minutes of CI for nothing.

## Verification evidence
- Command: `gh pr checks 218` and `pytest tests/test_rate_limit.py -q`
- Result: 6 passed locally; CI red on `lint` only (this session).

## Risks and next actions
- Risk: the split will touch `app/config.py` again; if it happens after the follow-up opens, both PRs conflict on the same keys.
- Next action: `git switch -c chore/config-rename main` → move the `RATE_LIMIT_*` rename commit there (`git cherry-pick`), open a draft follow-up, and drop that commit from #218.
- Next action: write `test_burst_then_429` and `test_per_route_override`, run `ruff format app/middleware/rate_limit.py`, push, then `gh pr checks 218 --watch`.
- Next action: reply in reviewThreads[6] with the split plan and the commit hash so the reviewer can see the work moved rather than vanished.
- Owner decisions:
  - None.

## Promotion candidates (to DECISIONS.md)
- Rate limiting stays a sync middleware; async paths get their own limiter if needed. Signal: declined twice (this PR, and #196 in October). Resting on: `9f8e7d6`.

### Rejected (do not raise again)
- Making the limiter async in this PR. Rejected today: needs a second code path and an `anyio` dependency; the reviewer accepted the reply.
- Squashing the review fixes into the original commit. Rejected today: the reviewer asked to keep them separate while the split is pending.
```

---

## 5. 릴리스 · 배포 준비

**언제**: 버전을 올리고 태그·배포 직전, 또는 배포가 중간에 멈췄을 때.
**이 유형에서 중요한 절**: `Verification evidence`(무엇을 실제로 돌렸나)와 `Risks and next actions`(되돌리는 방법 포함). 배포는 되돌리기 어려운 쪽이라 "지금 어디까지 나갔나"가 가장 중요합니다.
**흔한 실수**: "배포 완료"라고 적고 태그·이미지 digest·마이그레이션 적용 여부를 빼기. 다음 세션(또는 사람)이 실제 상태를 확인할 수 없습니다.

```markdown
# Session Handoff (written: YYYY-MM-DD)

## Goal and done criteria
- Goal: ship `2.4.0` (billing export + the rate limiter fix) to production.
- Done when: the tag is pushed, the image digest is recorded here, the migration has run, and the smoke check passes against production.

## Verified facts and decisions
- [V] `CHANGELOG.md` top section is `2.4.0`; `tools/check_versions.py` passes (this session).
- [V] Migration `0042_add_export_audit` is additive; no column drops (`migrations/0042_*.sql`).
- [V] Decision: deploy in the low-traffic window 02:00–04:00 KST; owner chose it over a same-day deploy (this session).
- [?] Rollback is a tag re-deploy of `2.3.4`; the migration is not reversed by it — assumed, not tried.

## Files and symbols
- `CHANGELOG.md` (must read): the `2.4.0` section — the release note text is what users see.
- `deploy/release.sh` (must read): `tag`, `build`, `migrate`, `smoke` — the four steps, no `--force` path.
- `migrations/0042_add_export_audit.sql`: new table only.

## Changes made
- `CHANGELOG.md`: `2.4.0` section added (export, limiter fix, one deprecation).
- `version.txt`, `app/__init__.py`: bumped to `2.4.0`.
- Not done: the tag, the image build, the migration, the smoke check.

## Failed approaches (do not retry)
- `deploy/release.sh --all` locally: it pushes the tag before the build finishes, so a failed build leaves a tag on a broken commit. Run the four steps one at a time.

## Verification evidence
- Command: `pytest -q` and `tools/check_versions.py`
- Result: 214 passed, versions agree, CHANGELOG top is `2.4.0` (this session).
- Not verified: the production smoke check has not run — nothing has been deployed yet.

## Risks and next actions
- Risk: the export feature reads the new audit table; deploying the app before the migration would 500 on first export. Order matters: migrate, then app.
- Next action: `git tag -a v2.4.0 -m "2.4.0"` and push it → then run `deploy/release.sh build` and record the image digest here.
- Next action: run `deploy/release.sh migrate` before the app deploy; if it fails, stop and record the SQL error here instead of retrying.
- Next action: `deploy/release.sh smoke` against production → paste the four check results into this section.
- Owner decisions:
  - If the smoke check fails after the migration: roll the app back to `2.3.4` and leave the table (recommended default), or reverse the migration. Reversible: no, so ask the owner before reversing.

## Promotion candidates (to DECISIONS.md)
- Deploy order is always migration → app; the app never ships ahead of its schema. Signal: held across 4 releases; this is the second handoff that has to state it. Resting on: `c3d2e1f`.

### Rejected (do not raise again)
- Deploying from the release branch instead of `main`. Rejected this session: the branch is 3 commits behind and the tag must point at `main`.
```

---

## 6. 템플릿을 쓸 때 마지막 확인

저장 전에 이 다섯 줄만 보면 검사에서 걸리지 않습니다.

1. 첫 줄이 `# Session Handoff (written: YYYY-MM-DD)`인가.
2. 8개 절이 다 있는가 (제목이 조금 달라도 앞 단어가 맞으면 통과합니다).
3. "확인된 사실과 결정"의 모든 줄이 `[V]` 또는 `[?]`로 시작하는가.
4. `(must read)`가 3개 이하인가. 코드 블록이 20줄을 넘지 않는가.
5. 200줄 · 8,700자 이내인가. 절대 경로(`/Users/...`, `C:\...`)와 비밀값이 없는가.

한국어로 쓸 때는 0장의 표대로 절 제목만 바꾸고, 첫 줄은 `# Session Handoff (작성: YYYY-MM-DD)`로 씁니다.
