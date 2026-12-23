#!/usr/bin/env python3
# UserPromptSubmit 훅. 프롬프트가 인계나 진행 상황을 가리킬 때만 HANDOFF.md 전문을 컨텍스트로 넣는다.
#
# 왜 이 모양인가 (docs/research/LOOP_PLAN.md 루프 1, 게임 저장소 n=5):
#  - 상태 질문에 전문을 넣으면 입력 토큰 -45%, 턴 5→3. 인계서를 다시 여는 일이 5/5→0/5.
#  - 인계와 무관한 작업에 넣으면 +11%. 넣은 것이 매 턴 컨텍스트에 남기 때문이다.
#  - 세션 시작 훅은 프롬프트를 못 본다. 그래서 프롬프트 제출 시점에 가린다.
#
# 200줄과 LIMIT_CHARS(훅 출력 전체) 중 먼저 닿는 곳까지만 넣는다. 줄 상한은 소유자 결정(09-22).
# 글자 상한은 Claude Code 문서의 훅 출력 상한에 여유를 둔 값이다. https://code.claude.com/docs/en/hooks "JSON output"(2026-11-21 확인):
# "A hook's additionalContext, systemMessage, and initialUserMessage strings, and its plain stdout, are capped at 10,000
# characters" — 넘으면 세션 폴더의 파일로 저장하고 경로와 앞 2,000자 미리보기만 넘긴다. "this cap has no setting or environment
# variable to raise it". 실측(루프 2)도 같다: 8,995자는 그대로 들어갔고, 20,826자는 파일로 빠져 에이전트가 그 파일을 다시 cat했다.
# ponytail: 여유 400자. 문서의 "characters"가 UTF-16 단위인지는 확인 못 함 — 그렇다면 이모지처럼 BMP 밖 글자는 둘로 센다.
# Codex는 따로 자른다(이슈 #109, 0.179.0 소스 hooks/src/output_spill.rs·https://developers.openai.com/codex/hooks "Large hook output"): UTF-8
# 4바이트를 1토큰으로 세어 2,500토큰(한글 약 3,300자)을 넘으면 앞뒤만 남기고 전체는 임시 파일로 뺀다. hooks.codex.json이 이 훅의 상한을
# LIMIT_CHARS로 올린다 — 한 글자는 4바이트 이하라 어떤 글이든 들어간다. 그래도 잘리면(다른 호스트·상한 변경) 머리말이 파일을 열라고 한다.
# 인계서 본문 예산은 머리말·신선도 한 줄(최대 rules.FRESHNESS_MAX)·꼬리 안내 몫을 뺀 나머지다 — 최소 8,703자로(12-23 잘림 조건 추가 뒤)
# 검사기 상한 8,700자(PR #14)를 늘 넘는다. 영어는 머리말이 길어 신선도 상한이 rules.FRESHNESS_MAX_EN이고 최소 8,705자다.
# hooks/test_handoff_inject.py HookOutputBudgetTest가 두 언어의 셈을 묶는다.
# 넘치면 잘랐다는 것을 한 줄로 말한다 — 조용히 자르면 뒤쪽에 있는 다음 행동을 "없음"으로 읽는다.
# 필독 줄: "관련 파일·심볼" 절에서 (필독)·(must read) 표시가 붙은 항목(최대 3개)을 신선도 줄 바로 뒤 한 줄로 올린다
# (lib/handoff_check.py must_read_line) — 잘려도 남고 건너뛰지 않게. 검사기가 이 줄 길이까지 8,700자에 세므로 통과한 인계서는 그대로 전부 들어간다.
# 한 세션에 같은 인계서는 한 번만 넣는다 — 파일이 바뀌었거나 그 뒤 세션이 압축됐을 때만 다시 넣는다. 사람이 친 프롬프트가 아닌 것
# (다른 세션의 <agent-message>, <task-notification>)에는 넣지 않는다. 11-18 실사용 로그: 주입 263번 중 226번이 같은 세션의 재주입,
# 세션 기록과 대조하니 최소 152번은 다른 세션 메시지가 계기였다(한 세션에 41번, 매번 8~9천 자).
# 머리말 바로 뒤에 신선도 한 줄(작성일·며칠 전·그 뒤 커밋 수, lib/rules.py handoff_freshness)을 붙인다 — 인계서는 가설이다.
# "다시 열 필요 없다"는 그대로 둔다(재독 5/5→0/5, 루프 2). 2026-11-08 낡은 백업 폴더의 38일 된 인계서가
# "그대로 이어서 진행한다"와 함께 주입된 일로 그 뒷문장만 "주장 한두 개를 확인한 뒤 진행"으로 바꿨다(재독 영향 미측정).
# 신선도는 실제로 넣을 때만 센다(git 합계 rules.GIT_BUDGET 3초) — machine·already로 건너뛸 때는 git을 부르지 않는다.
# 훅 시한은 10초(hooks.json)다. 신선도는 훅 시작 + HOOK_DEADLINE(8.5초)을 넘겨 쓰지 않고, 시간이 없으면 못 셌다고 적고 넣는다.
# 그 앞의 config.repo_key(설정에 저장소 절이 있을 때)는 git이 멈추면 5초를 쓴다. repo_root는 git을 부르지 않는다(lib/reporoot.py, 12-23).
# HANDOFF.md에 커밋 안 한 변경이 있으면 신선도 줄 뒤에 "확정 전 초안" 한 줄을 붙인다(DRAFT_LINE 주석, 끄기 BATON_HANDOFF_DRAFT=off).
# 끄기: BATON_HANDOFF_INJECT=off. 이 스위치들과 추가 트리거 말은 환경변수 또는 설정 파일에서 읽는다(lib/config.py, /baton-setup).
# 개념 색인: 저장소에 CONCEPTS.md가 있으면 세션의 첫 사람 프롬프트에 한 번 개념 색인(lib/concepts.py index — 개념마다
# 이름·제목의 "—" 뒤 한 줄·주요 파일 한 줄, 최대 concepts.INDEX_LIMIT_CHARS자)을 인계서 뒤에 넣는다. 에이전트가 스스로 고른다(북극성 3절 기준선 ②).
# 인계서의 관련 파일·다음 행동 절에 대표 파일이 나오는 개념은 '(인계서에 나옴)'을 붙여 맨 앞에 둔다(handoff_focus, 로그 concept_index_focus).
# 같은 세션 기억 파일에 index_offset으로 따로 적어, 인계서와 색인이 각자 한 번씩 들어간다. 압축 뒤에는 인계서처럼 다시 넣는다.
# 예산: 색인 몫을 먼저 잡고 인계서 본문 예산을 그만큼 줄이되, HANDOFF_KEEP(검사기 상한 + 끝 줄바꿈) 밑으로는 줄이지 않는다 —
# 검사기를 통과한 인계서는 색인 때문에 더 잘리지 않는다. 둘 다 안 들어가면 색인을 줄이고, 그래도 안 되면 색인을 빼고 인계서를
# 예산을 덜지 않은 판으로 되돌린다(빠질 색인 때문에 인계서를 자르지 않는다). 끄기: BATON_CONCEPT_INDEX=off.
# 무엇이 터져도 색인만 빠진다(fail-open). 세션 기억을 쓸 수 없으면(세션 id 없음·캐시 폴더에 못 씀) 색인을 넣지 않는다 —
# 매 프롬프트 1,500자가 쌓이는 것보다 한 세션 색인을 잃는 쪽이 싸다(인계서는 예전처럼 매번 넣는다).
# ponytail: 같은 세션의 훅 둘이 동시에 기억을 읽고 쓰면 나중 쓴 쪽만 남아 다른 쪽 기억(sha 또는 index_offset)을 잃는다 — 그 내용이
# 한 번 더 들어갈 뿐이다. 잠금(fcntl)으로 올릴 수 있다.
# ponytail: 색인을 넣은 뒤에는 사람 프롬프트마다 세션 기록을 index_offset부터 끝까지 다시 훑어 압축을 찾는다(최대 SEEN_SCAN_MAX,
# 43MB 실측 30~112ms). 넘치면 다시 넣고 offset이 새로 잡힌다. 훑은 끝 위치를 기억해 이어 읽는 쪽으로 올릴 수 있다.
# 인계서 안내 한 줄(1.2.0): 트리거가 안 걸린 세션에도 HANDOFF.md가 있으면 그 세션 사람 프롬프트에 한 번만 "인계서가 있다 —
# 이전 작업을 잇는 말이면 먼저 읽고, 아니면 무시" 한 줄(약 150자)을 넣는다. 11-30 실험 D: 모델이 만든 이어가기 말 240개 중
# 트리거가 한국어 37%·영어 12%만 잡았다("어제 하던 거 마저 하자", "keep going on the migration"). 트리거 낱말을 넓히면
# 오발동이 늘어(시험 세트 ko +10%p) 대신 읽을지를 에이전트가 고르게 한다. 실험 T(12회): 무관한 작업 2개에서 이 줄을 받은
# 에이전트가 인계서를 따라가지 않았다. git을 부르지 않는다(첫 3줄 작성일만). 압축 뒤에는 다시 넣는다. 끄기: BATON_HANDOFF_POINTER=off.
# 실험: BATON_CONCEPT_INJECT=on 이면 프롬프트가 개념 제목을 가리킬 때 CONCEPTS.md의 해당 절만 넣는다.
#
# 인계서 갱신 요청(1.6.0, 소유자 결정 12-12 "답 전에 고치게"): Stop 훅이 인계서를 쓰게 하기로 정했으면 막지 않고 요청 글을
# 그 대화 몫 handoff-seen/<sid>/due로 남긴다(hooks/handoff-check.py due_file). 이 훅은 그 대화의 다음 사람 프롬프트에 그 글을
# 맥락 끝에 한 번 넣고(take_due) 출력을 다 낸 뒤 지운다 — 인계서 전문을 넣든 안 넣든. 그 전에 죽으면 남아 다음 프롬프트가 받는다.
# 저장을 기다리지도, 다른 대화로 넘기지도 않는다: 예전 Stop block도 한 번만 물었고, 바뀐 것은 때뿐이다. 넣지 않을 때는 지우지도 않고 다음 사람 프롬프트로 미룬다(리뷰 12-12 — 지우면
# 다시 묻지 않는다): 기계가 보낸 프롬프트(<task-notification> 등 — 넣으면 다시 앞 답 바로 밑에서 고친다) · "인계서 확정" 프롬프트
# (다시 쓰지 않고 커밋만 하는 길이라 부딪힌다) · Stop 쪽 스위치가 지금 꺼짐(BATON_HANDOFF_AUTO=off, 또는 BATON_HANDOFF_NUDGE·
# BATON_SPLIT_NOTICE 둘 다 off — due_on, 릴레이 keep-warm 핑이 이렇게 끈다). BATON_HANDOFF_INJECT를 꺼도 넣는다(Stop 쪽 스위치가 정한 일).
# 자리: 요청 몫을 먼저 빼고 나머지(LIMIT_CHARS − 요청)로 인계서·색인을 맞춘다 — 그때는 검사기를 통과한 인계서도 잘릴 수 있다
# (어차피 AI가 고치려고 파일을 연다).
# 한계: 요청을 남긴 뒤 다음 프롬프트 전에 /clear하거나 창을 닫으면 요청은 사라진다. 새 대화가 "이어서"로 시작하면 인계서 머리의
# 신선도 줄(작성일, 인계서가 커밋돼 있으면 그 뒤 커밋 수)은 그대로 보인다.
#
# 옛 판 창 알림(1.0.2): 플러그인은 Claude Code를 시작할 때만 읽혀, 오래 열어 둔 창은 업데이트 뒤에도 옛 판 훅을 돌린다(11-25 실사용:
# 한 폴더 대화 30개 중 29개가 11-05부터 열린 창의 beta.1). 이 훅의 판이 설치 기록의 판과 다르면 대화에 한 번 사용자에게 알린다(version_notice).
#
# 관찰(북극성 길 단계 1): 프롬프트마다 규칙 판단(lib/rules.py)과 실제로 넣은 것을 판단 로그에 한 줄 남긴다.
# 행동은 판단 때문에 바뀌지 않는다. 로그 위치는 BATON_LOG(기본 ~/.cache/baton/runs.jsonl) — 저장소마다 .baton/을 만들지 않으려고
# 사용자 캐시 한 곳에 저장소 이름을 붙여 쓴다(정본 43절은 .baton/runs.jsonl). 끄기: BATON_OBSERVE=off. 로그 실패는 조용히 넘긴다.
import difflib, hashlib, json, os, re, sys, time
from datetime import datetime

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
import concepts, config, handoff_check, i18n, person, reporoot, rules, runlog

LIMIT = 200
LIMIT_CHARS = 9600  # 훅 출력 전체(문서 상한 10,000자 − 여유 400). 바꾸면 hooks.codex.json의 additionalContextLimit도 이 값 이상으로
TAIL_RESERVE = 200  # 잘렸을 때 붙이는 꼬리 안내 몫
CONCEPT_LIMIT_CHARS = 2000
HANDOFF_KEEP = handoff_check.MAX_CHARS + 1  # 색인 몫 때문에 인계서 본문 예산을 이 밑으로 줄이지 않는다 — 검사기 상한 + 끝 줄바꿈
# (검사기 8,700자 → 8,701. 상수를 따로 두면 검사기와 갈라진다 — 리뷰 MEDIUM-1)
TRIGGER = rules.TRIGGER
SEEN_SCAN_MAX = 64 * 1024 * 1024  # 넣은 뒤 세션 기록이 이보다 많이 자랐으면 읽지 않고 다시 넣는다(43MB 세션 기록 실측, 11-18)
SEEN_KEEP_DAYS = 7
HOOK_DEADLINE = 8.5  # 훅 시작부터 이 초 뒤에는 신선도 git을 부르지 않는다(훅 시한 10초 — 출력·로그 몫을 남긴다)
# 세션 기록의 압축 경계 줄 — Claude Code `"subtype":"compact_boundary"`(11-18 실제 기록 27개 파일 84건),
# Codex `"type":"compacted"`(~/.codex/sessions 실제 기록 확인). 본문 속 같은 글자는 JSON 이스케이프(\")라 걸리지 않는다.
# ponytail: /rewind·다른 훅의 block으로 넣은 맥락이 빠져도 기록 크기는 그대로라 알아채지 못한다 — 다음 "이어서"에서 안 넣는다.
# 그때는 에이전트가 파일을 직접 읽는다(baton 전 동작). 넣은 줄(hook_additional_context)이 실제로 기록됐는지 보는 쪽으로 올릴 수 있다
COMPACT_MARKS = (b'"subtype":"compact_boundary"', b'"type":"compacted"')
HEAD = ("[baton] 아래는 이 저장소 HANDOFF.md의 전문이다. "
        "파일을 다시 열 필요 없다 — 잘림 표시(truncated·saved to)가 있으면 연다. 인계서는 작성 시점의 가설이다 — 다음 행동이 기대는 주장 한두 개만 git·파일로 확인한다. "
        "다음 행동은 요청이 아니다: 이어서 하라면 진행하고, 다른 일을 시키면 그 일만 한다. "
        "'소유자 확인'은 되돌릴 수 있으면 권장 기본값대로, 되돌릴 수 없는 것만 묻는다.")
# 마지막 문장(소유자 결정 11-24): compact 맞대기 실험에서 인계서 갈래에서 실패한 경우가 모두 "사용자에게 확인할 것"을 묻고 멈춘 새 대화였다.
# "요청이 아니다" 문장(11-30): 7세션 장기 시험(L2)에서 다른 일을 시킨 세션이 인계서의 다음 행동(빌드·릴리스)을 요청 전에 해 버렸다
# — 3체인 중 빌드 2, 릴리스 3. 이어서 하라는 요청에서는 그대로 묻지 않고 진행하므로 11-24 문장과 부딪히지 않는다.
# 영어판은 한국어보다 길어 신선도 한 줄 상한을 rules.FRESHNESS_MAX_EN으로 줄인다 — 두 언어 모두 머리말 + 신선도 상한 + 검사기 상한
# + 꼬리 몫이 LIMIT_CHARS 안이다(HookOutputBudgetTest). 문장을 더하면서 영어 머리말을 줄여 썼다(docs/GUIDE.md 예시도 바꿔야 한다)
HEAD_EN = ("[baton] Below is this repo's full HANDOFF.md. "
           "No need to reopen it unless this output is truncated or saved to a file: then read it. It is a hypothesis from when written: check the claims the next step depends on. "
           "Next actions are not requests: do them only if asked to continue, else do just what was asked. "
           "Owner decisions: default if reversible; ask only if irreversible.")
# 바뀐 줄만(1.5.0 다음 판, 소유자 결정 12-10): 같은 대화에서 인계서가 바뀌면 전문 대신 바뀐 줄만 넣는다. 만든 사람의 14일 기록에서 전문 주입
# 72번 중 26번이 압축 없이 파일만 바뀌어 다시 넣은 것이었고, 커밋된 인계서 47판 사이에 바뀐 글자는 중앙값 11%(사분위 4·11·30%)였다.
# 전문으로 돌아가는 때: 압축 뒤 · 세션 기록을 못 읽어 압축을 확인할 수 없음 · 앞서 넣은 글을 기억하지 못함 · 앞서 잘려 들어감 ·
# 새 글이 상한(LIMIT줄·HANDOFF_KEEP자)을 넘음 · 줄 순서가 바뀜 · 바뀐 줄이 새 글의 DELTA_MAX_RATIO를 넘음 · 자리(LIMIT_CHARS)가 모자람.
# 빈 줄·줄 끝 공백만 바뀌었으면 아무것도 넣지 않는다(already). 신선도·초안·필독 줄은 다시 붙이지 않는다. 앞서 넣은 글은 세션 기억 파일(600)에 둔다.
# ponytail: 문턱 0.5는 위 기록을 보고 정한 기본값이다 — 관찰 로그의 acted.handoff_delta(넣은 글자 수)와 handoff_total로 실제 크기를 보고 고친다.
# ponytail: /rewind·다른 훅의 block으로 앞서 넣은 전문이 빠진 것은 알아채지 못한다(아래 already와 같은 한계) — 머리말이 그때 파일을 열라고 한다.
DELTA_MAX_RATIO = 0.5
DELTA_HEAD = ("[baton] 이 대화에 넣은 HANDOFF.md가 그 뒤 바뀌었다. 아래는 바뀐 줄만이다(절 제목 아래 `+` 더하거나 고친 줄, `-` 지운 줄, 표시 없는 줄은 그 앞의 그대로인 줄). "
              "나머지는 앞서 넣은 그대로다. 앞서 넣은 전문이 맥락에 없거나 잘렸으면 파일을 연다.")
DELTA_HEAD_EN = ("[baton] The HANDOFF.md injected earlier in this conversation has changed. Below are only the changed lines "
                 "(under their section heading: `+` added or edited, `-` removed, unmarked = the unchanged line just before). "
                 "The rest is as injected before. If that full text is no longer in context or was cut off, open the file.")
POINTER = ("[baton] 이 저장소에 지난 세션 인계서 {name}가 있다{when}. "
           "이 메시지가 이전 작업을 잇는 것이면 먼저 읽고, 아니면 이 줄은 무시한다.")
POINTER_EN = ("[baton] This repo has a session handoff, {name}{when}. "
              "If this message continues earlier work, read it first; otherwise ignore this line.")
# 초안 한 줄(BATON_HANDOFF_DRAFT, 기본 켬 — 소유자 결정 12-01 "세션 끝 인계서 자동 초안 + 사람이 고쳐서 확정"): HANDOFF.md에 커밋 안 한
# 변경이 있으면(git status --porcelain이 무엇이든 내면 — 고침·스테이지·미추적, 무시된 파일은 아님) 신선도 줄 바로 뒤에 붙인다.
# 사람이 아직 확정하지 않은 판이라는 것만 알린다. git을 못 부르면 말하지 않는다(draft_line). 예산: 신선도 줄과 합쳐 신선도 상한
# (rules.FRESHNESS_MAX·FRESHNESS_MAX_EN) 안일 때만 붙인다 — 그래서 머리말 + 신선도 상한 + 검사기 상한 + 꼬리 몫 셈(HookOutputBudgetTest)이
# 그대로 성립한다. 커밋 안 한 판의 신선도 줄은 커밋 수 문장이 빠져 짧다(hooks/test_handoff_inject.py DraftLineTest가 실제 조합으로 잰다).
# 신선도 줄의 "커밋 안 한 수정 중이다"는 그대로 둔다(끄면 예전과 똑같게). 사람 판 알림(person_edit — 지운 줄을 되살리지 말 것)과
# 자리를 다투면 초안 줄이 빠진다(main) — 상한까지 찬 인계서를 사람이 고쳤을 때 영어에서 알림이 밀려나던 것(1.0.4 테스트)을 지킨다.
DRAFT_LINE = ("[baton] 확정 전 초안이다(커밋 안 됨) — 사람이 아직 읽고 고치지 않았을 수 있다.",
              "[baton] Unconfirmed draft (not committed): the person may not have reviewed it.")
CONCEPT_HEAD = ("[baton] 아래는 이 저장소 {path}에서 프롬프트와 맞은 개념 한 절이다"
                "(실험 기능 BATON_CONCEPT_INJECT=on). 개념은 탐색 앵커다. 실제 동작은 필요한 경우 코드로 확인한다.")
CONCEPT_HEAD_EN = ("[baton] Below is the one concept section in this repo's {path} that matches the prompt "
                   "(experimental feature BATON_CONCEPT_INJECT=on). A concept is a starting point for finding things. "
                   "Check the code when you need the actual behavior.")


def read_input():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def on(name, repo):
    return config.get(name, repo).strip().lower() in ("on", "1", "true", "yes")


off = config.off


def concept_text(num, name, body):
    return "\n".join(["## %s. %s" % (num, name)] + body).rstrip() + "\n"


def inject_concept(repo, prompt):
    """넣을 텍스트와 개념 번호. 안 넣으면 ("", None)."""
    if not on("BATON_CONCEPT_INJECT", repo):
        return "", None
    _, rel = rules.concept_path(repo)
    sections = rules.concept_sections(repo)
    if not sections:
        return "", None
    hits = [s for s in sections if rules.concept_hits([s], prompt)]
    if len(hits) != 1:
        return "", None
    num, name, body = hits[0]
    text = concept_text(num, name, body)
    head = i18n.pick(repo, CONCEPT_HEAD, CONCEPT_HEAD_EN).format(path=rel)
    if len(text) + len(head) + 2 > CONCEPT_LIMIT_CHARS:
        return "", None
    return head + "\n\n" + text + "\n", num


def seen_path(session_id):
    """이 세션에 넣은 인계서를 기억하는 파일. 세션 id가 없거나 캐시 폴더를 못 정하면 None(기억 안 함 — 매번 넣는다)."""
    base = runlog.cache_dir()
    if not base or not isinstance(session_id, str) or not session_id:
        return None
    return os.path.join(base, "injected", hashlib.sha1(session_id.encode("utf-8", "surrogatepass")).hexdigest()[:16] + ".json")


def compacted_since(transcript, offset):
    """넣은 뒤 이 세션이 압축됐나. 압축되면 넣은 인계서가 요약 속으로 사라지므로 다시 넣는다.
    세션 기록을 못 읽으면 False(같은 내용을 또 넣지 않는 쪽). 기록이 줄었거나 너무 많이 자랐으면 True(확인 못 함 — 넣는 쪽)."""
    try:
        size = os.path.getsize(transcript)
        if offset < 0 or size < offset or size - offset > SEEN_SCAN_MAX:  # 음수 offset은 깨진 기억 — 넣는다
            return True
        with open(transcript, "rb") as f:
            f.seek(offset)
            data = f.read()  # ponytail: 한 번에 읽는다(최대 SEEN_SCAN_MAX, 43MB 실측 30~112ms). 메모리가 문제면 겹치는 조각 읽기로
            return any(m in data for m in COMPACT_MARKS)
    except (OSError, TypeError, ValueError):
        return False


def read_seen(data):
    """(기억 파일 경로 또는 None, 기억 dict). 못 읽거나 깨졌으면 빈 dict — 넣는 쪽."""
    p = seen_path(data.get("session_id"))
    if not p:
        return None, {}
    try:
        with open(p, encoding="utf-8") as f:
            seen = json.load(f)
        return p, seen if isinstance(seen, dict) else {}
    except Exception:
        return p, {}


def already_injected(data, sha):
    p, seen = read_seen(data)
    if not p or "sha" not in seen:
        return False
    try:
        return seen.get("sha") == sha and not compacted_since(data.get("transcript_path"), int(seen.get("offset", 0)))
    except Exception:
        return False  # 기억을 못 읽으면 넣는다 — 예전 동작


def changed_lines(old, new):
    """(바뀐 줄 글, 줄 수) 또는 None(순서만 바뀐 줄이 있어 바뀐 줄만으로는 못 전한다).
    묶음마다 그 줄이 속한 `## ` 절 제목과 바로 앞의 그대로인 줄 하나(`  `, 어디에 끼었는지)를 두고, `+ `(더하거나 고침)·`- `(지움)를 붙인다.
    줄 끝 공백과 빈 줄의 변화는 세지 않는다."""
    a, b = [ln.rstrip() for ln in old.splitlines()], [ln.rstrip() for ln in new.splitlines()]
    out, shown, n, gone, came = [], None, 0, set(), set()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        minus, plus = [ln for ln in a[i1:i2] if ln], [ln for ln in b[j1:j2] if ln]
        if tag == "equal" or not (minus or plus):
            continue
        section = next((ln for ln in reversed(b[:j1]) if ln.startswith("## ")), "")
        if section and section != shown:
            out.append(section)
        shown = section
        before = next((ln for ln in reversed(b[:j1]) if ln), "")
        if before and before != section:
            out.append("  " + before)
        out += ["- " + ln for ln in minus] + ["+ " + ln for ln in plus]
        n += len(minus) + len(plus)
        gone.update(minus); came.update(plus)
    if gone & came:  # 같은 줄이 지워지고 더해졌다 — 순서가 바뀐 것. `+`·`-`가 서로 지워져 "그대로"로 읽힌다
        return None
    return "\n".join(out), n


def handoff_delta(data, text, lang, budget):
    """같은 대화에 앞서 넣은 인계서가 바뀌었으면 (바뀐 줄만 담은 출력, 줄 수), 전문을 넣어야 하면 None. 줄 수 0은 빈 줄·줄 끝 공백만 바뀐 것."""
    p, seen = read_seen(data)
    old = seen.get("text")
    if not p or not isinstance(old, str) or len(text) > HANDOFF_KEEP or len(text.splitlines()) > LIMIT:
        return None  # 상한을 넘은 글은 전문 쪽이 자르고 알린다
    tr = data.get("transcript_path")
    if not isinstance(tr, str) or not os.path.isfile(tr) or compacted_since(tr, int(seen["offset"])):
        return None  # 압축을 확인할 수 없으면 전문 — 앞서 넣은 글이 맥락에 남았는지 모른다
    d = changed_lines(old, text)
    if d is None:
        return None
    body, n = d
    if not n:
        return "", 0
    out = (DELTA_HEAD if lang == "ko" else DELTA_HEAD_EN) + "\n\n" + body + "\n"
    if len(body) > DELTA_MAX_RATIO * len(text) or len(out) > budget:
        return None
    return out, n


# 목표가 바뀔 때(소유자 선택 12-14 — 세 기둥 '작업 중 맥락 갱신'의 둘째 장면, 첫째는 hooks/stale-test.py): 이 대화에 인계서 전문을
# 넣은 뒤 그 파일의 목표·다음 행동 절이 이 대화 밖에서 바뀌면(릴레이 일꾼·다른 창·사람), 트리거 말이 없는 사람 프롬프트에도 그 두 절의
# 바뀐 줄만 한 번 넣는다 — 앞서 넣은 목표·다음 행동이 맥락에 남아 지금 기준처럼 읽히지 않게. 트리거가 걸리면 위의 바뀐 줄 주입이 전한다.
# 이 대화(본선)가 넣은 뒤 그 파일을 Read·Edit·Write로 만졌으면 넣지 않는다 — Claude Code가 "changed on disk since you last read it"을
# 스스로 붙인다(12-14 대화 기록 60개에 edited_text_file 첨부 112번). Bash로 만진 것은 그 결과가 파일 수정 시각 뒤면 지금 판을 본 것으로 친다.
# 다른 절만 바뀌었으면 넣지 않는다. 견주는 글은 마지막으로 알린 두 절(seen.goal_text), 없으면 앞서 넣은 전문의 두 절이다 — 다른 절만
# 또 바뀌어도, 목표가 두 번 바뀌어도 이미 알린 줄을 다시 넣지 않는다(리뷰 12-14). 전문·바뀐 줄을 다시 넣으면 goal_text를 지운다.
# Claude Code에서만 켠다(CLAUDE_PROJECT_DIR가 있을 때) — Codex 기록은 도구 호출 모양이 달라 AI가 직접 고친 것을 "밖에서 바뀜"으로 읽는다(리뷰 12-14).
# ponytail: 셸에 CLAUDE_PROJECT_DIR를 전역으로 둔 사용자는 Codex에서도 켜진다. 기록 모양(Codex response_item)으로 가리면 막을 수 있다.
# 끄기: BATON_GOAL_SHIFT=off(BATON_HANDOFF_INJECT=off도 끈다).
# ponytail: 대화 기록은 넣은 때(offset)부터만 본다 — 그 전에 Read로 만졌으면 Claude Code 알림과 겹쳐 한 번 더 알린다.
# ponytail: 이 대화가 HANDOFF를 말하지 않는 Bash(git pull·checkout)로 바꾼 것도 "밖에서 바뀜"으로 친다 — 내용은 대개 남이 쓴 것이다.
# ponytail: Bash는 명령 글에 "handoff.md"가 있으면 어느 폴더의 파일이든 본 것으로 친다(12-14 실제 기록: "handoff"만 보면 handoff-inject.py
# 같은 경로에 걸려 baton 개발 대화에서 늘 빠졌다). 알리지 않는 쪽으로 틀린다. 명령의 작업 폴더로 경로를 풀면 좁힐 수 있다.
GOAL_SPECS = [handoff_check.SECTIONS[0][:2], handoff_check.SECTIONS[6][:2]]  # 목표와 완료 조건 · 남은 리스크와 다음 행동
GOAL_MAX = 3000  # 12-14 실제 기록의 두 절 1,380자 + 머리말이 1,500을 넘었다. 같은 출력의 색인(2,000)·갱신 요청과 합쳐도 LIMIT_CHARS 안
GOAL_HEAD = ("[baton] 이 대화에 앞서 넣은 HANDOFF.md의 목표·다음 행동이 그 뒤 이 대화 밖에서 바뀌었다(다른 대화·릴레이 일꾼·사람). "
             "아래 바뀐 줄이 지금 판이고(`+` 더하거나 고친 줄, `-` 지운 줄), 앞서 넣은 줄 중 `-` 줄은 지난 것이다. "
             "다음 행동은 요청이 아니다 — 지금 받은 지시가 먼저다. 다른 절의 변경은 파일에 있다.")
GOAL_HEAD_EN = ("[baton] The goal or next actions of the HANDOFF.md injected earlier in this conversation have since changed outside "
                "it (another conversation, a relay worker or a person). The changed lines below are current (`+` added or edited, "
                "`-` removed); the `-` lines injected earlier no longer hold. Next actions are not requests — the instruction you "
                "just got comes first. Changes to other sections are in the file.")
GOAL_WHOLE = "바뀐 줄이 많아 지금 두 절을 통째로 넣는다(표시 없음). 앞서 넣은 두 절은 지난 것이다."
GOAL_WHOLE_EN = "So many lines changed that both sections follow whole (no marks). The two sections injected earlier no longer hold."
GOAL_BIG = "바뀐 줄이 많아 여기 넣지 않았다 — 필요하면 HANDOFF.md의 그 두 절을 연다."
GOAL_BIG_EN = "Too many lines changed to put here — open those two sections of HANDOFF.md if you need them."
TOUCH_TOOLS = ("Read", "Edit", "Write", "MultiEdit")
RESULT_ID = re.compile(rb'"tool_use_id": ?"([^"]+)"')


def goal_sections(text):
    """목표·다음 행동 `## ` 절(제목 줄 포함)만 남긴 글. 더 깊은 제목(###)은 그 절 안으로 본다."""
    out, keep = [], False
    for ln in text.splitlines():
        if ln.startswith("## "):
            title = handoff_check.HEADING.match(ln).group(1)
            keep = any(handoff_check.has_section([title], ko, en) for ko, en in GOAL_SPECS)
        if keep:
            out.append(ln)
    return "\n".join(out)


def knows_current(tr, offset, path):
    """넣은 뒤 이 대화 본선이 그 인계서를 도구로 만졌나 — Read·Edit·Write·MultiEdit(Claude Code가 바뀐 것을 알린다) 또는
    HANDOFF를 말한 Bash의 결과가 파일 수정 시각 뒤. 기록을 못 읽으면 True(알리지 않는 쪽)."""
    try:
        mtime, size = os.path.getmtime(path), os.path.getsize(tr)
        if offset < 0 or size < offset or size - offset > SEEN_SCAN_MAX:
            return True
        with open(tr, "rb") as f:
            f.seek(offset)
            raw = f.read().splitlines()
    except (OSError, TypeError, ValueError):
        return True
    real, ids = os.path.realpath(path).casefold(), set()  # macOS 기본 파일 시스템은 대소문자를 가리지 않는다
    for ln in raw:
        if b'"tool_use"' not in ln or b"handoff.md" not in ln.lower():
            continue
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        msg = rec.get("message") if isinstance(rec, dict) and not rec.get("isSidechain") else None
        for b in msg.get("content") if isinstance(msg, dict) and isinstance(msg.get("content"), list) else []:
            inp = b.get("input") if isinstance(b, dict) and b.get("type") == "tool_use" else None
            if not isinstance(inp, dict):
                continue
            if b.get("name") in TOUCH_TOOLS and isinstance(inp.get("file_path"), str) \
                    and os.path.realpath(os.path.expanduser(inp["file_path"])).casefold() == real:
                return True
            if b.get("name") == "Bash" and "handoff.md" in str(inp.get("command")).lower() and isinstance(b.get("id"), str):
                ids.add(b["id"].encode())
    for ln in raw:  # 결과 줄의 id를 뽑아 집합으로 찾는다 — 줄마다 id를 다 훑으면 큰 기록에서 훅 시한을 넘는다(리뷰 12-14: 300개·60MB 10초)
        if ids and b'"tool_result"' in ln and ids.intersection(RESULT_ID.findall(ln)):
            try:
                ts = json.loads(ln).get("timestamp")
                if datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() >= mtime - 1:
                    return True
            except (ValueError, AttributeError, TypeError):
                continue
    return False


def goal_shift(repo, data, machine, room):
    """(넣을 글, 건너뛴 이유, 기억할 두 절 글). 트리거가 안 걸린 사람 프롬프트에서만 부른다(main).
    이유: machine · off · seen(이 대화가 지금 판을 안다) · budget. 조용히 지나가는 경우(전문을 넣은 적 없음·같은 판·압축됨·두 절 그대로)는 None."""
    p, seen = read_seen(data)
    old, tr, path = seen.get("text"), data.get("transcript_path"), os.path.join(repo, "HANDOFF.md")
    if not p or not isinstance(old, str) or "offset" not in seen or not isinstance(tr, str) or not os.path.isfile(tr):
        return "", None, None  # 전문을 넣은 적 없는 대화 — 까닭도 남기지 않는다(로그 잡음)
    if machine:
        return "", "machine", None
    if off("BATON_HANDOFF_INJECT", repo) or off("BATON_GOAL_SHIFT", repo) or not os.environ.get("CLAUDE_PROJECT_DIR"):
        return "", "off", None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return "", None, None
    base, now = seen.get("goal_text"), goal_sections(text)
    base = base if isinstance(base, str) else goal_sections(old)
    offset = int(seen["offset"])
    if now == base or compacted_since(tr, offset):
        return "", None, None
    d = changed_lines(base, now)
    if not d or not d[1]:  # None은 줄 순서만 바뀐 것, 0은 빈 줄·줄 끝 공백만 — 목표가 바뀐 것은 아니다
        return "", None, None
    if knows_current(tr, offset, path):
        return "", "seen", now
    lang = i18n.lang(repo)
    head = GOAL_HEAD if lang == "ko" else GOAL_HEAD_EN
    out = head + "\n\n" + d[0] + "\n"
    if len(d[0]) > len(now):  # 바뀐 줄이 지금 두 절보다 길다(12-14 실제 기록: 1,589자 대 1,380자) — 두 절을 통째로
        out = head + " " + (GOAL_WHOLE if lang == "ko" else GOAL_WHOLE_EN) + "\n\n" + now + "\n"
    if len(out) > min(GOAL_MAX, room):
        out = head + " " + (GOAL_BIG if lang == "ko" else GOAL_BIG_EN)
    if len(out) > room:
        return "", "budget", None
    return out, None, now


def index_injected(data):
    """이 세션에 개념 색인을 이미 넣었나(그 뒤 압축되지 않았나). 기억이 없거나 깨졌으면 False — 넣는다."""
    p, seen = read_seen(data)
    if not p or "index_offset" not in seen:
        return False
    try:
        return not compacted_since(data.get("transcript_path"), int(seen["index_offset"]))
    except Exception:
        return False


def memory_writable(data):
    """이 세션의 기억 파일을 쓸 수 있나. 세션 id가 없거나 캐시 폴더를 만들거나 쓸 수 없으면 False."""
    p = seen_path(data.get("session_id"))
    if not p:
        return False
    try:
        d = os.path.dirname(p)
        os.makedirs(d, mode=0o700, exist_ok=True)
        return os.access(d, os.W_OK) and (not os.path.exists(p) or os.access(p, os.W_OK))
    except OSError:
        return False


def pointer_skip(data):
    """이 세션에 인계서 전문이나 안내 한 줄을 이미 넣었나(그 뒤 압축되지 않았나). 기억이 없거나 깨졌으면 False."""
    p, seen = read_seen(data)
    if not p:
        return False
    for key in ("offset", "pointer_offset"):  # offset = 전문을 넣었을 때
        if key in seen:
            try:
                if not compacted_since(data.get("transcript_path"), int(seen[key])):
                    return True
            except Exception:
                pass
    return False


def handoff_pointer(repo, data, machine):
    """(안내 한 줄, 건너뛴 이유). 트리거가 안 걸려 전문을 넣지 않은 세션에, HANDOFF.md가 있으면 한 번만.
    이유: off · no_handoff · machine · already · no_memory(기억을 못 쓰면 매 프롬프트에 쌓이므로 넣지 않는다)."""
    if off("BATON_HANDOFF_INJECT", repo) or off("BATON_HANDOFF_POINTER", repo):
        return "", "off"
    path = os.path.join(repo, "HANDOFF.md")
    if not os.path.isfile(path):
        return "", "no_handoff"
    if machine:
        return "", "machine"
    if pointer_skip(data):
        return "", "already"
    if not memory_writable(data):
        return "", "no_memory"
    import datetime
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            day = rules.header_date("".join(f.readline() for _ in range(3)))
        days = (datetime.date.today() - datetime.date.fromisoformat(day)).days if day else None
    except (OSError, ValueError, TypeError):
        day, days = None, None
    lang, name = i18n.lang(repo), reporoot.handoff_name(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    if lang == "ko":
        when = f"(작성 {day}, {'오늘' if days == 0 else f'{days}일 전'})" if day and days is not None and days >= 0 else ""
        return POINTER.format(name=name, when=when), None
    if day and days is not None and days >= 0:
        when = f" (written {day}, " + ("today)" if days == 0 else f"{days} day{'' if days == 1 else 's'} ago)")
    else:
        when = ""
    return POINTER_EN.format(name=name, when=when), None


def remember_injected(data, sha=None, index=False, pointer=False, text=None, goal=None):
    """넣은 인계서의 해시와 그때의 세션 기록 크기(offset), 색인을 넣었으면 그때의 크기(index_offset)를 남긴다.
    한 파일에 둘을 같이 두고 안 넣은 쪽 기억은 그대로 둔다. 실패는 조용히 넘긴다(다음에 또 넣을 뿐)."""
    p, seen = read_seen(data)
    if not p:
        return
    try:
        try:
            offset = os.path.getsize(data.get("transcript_path"))
        except (OSError, TypeError):
            offset = 0
        if sha is not None:
            seen.update(sha=sha, offset=offset, text=text)  # text가 None이면(잘려 들어감) 다음에 바뀌어도 전문을 넣는다
            seen.pop("goal_text", None)  # 인계서를 다시 넣었다 — 목표 알림의 기준도 새 글이다
        if index:
            seen["index_offset"] = offset
        if pointer:
            seen["pointer_offset"] = offset
        if goal is not None:
            seen["goal_text"] = goal  # 목표 알림을 냈거나 이 대화가 지금 판을 안다 — 같은 두 절에 다시 알리지 않는다
        d = os.path.dirname(p)
        os.makedirs(d, mode=0o700, exist_ok=True)
        cut = time.time() - SEEN_KEEP_DAYS * 86400
        for e in os.scandir(d):  # 끝난 세션의 기억은 며칠 뒤 지운다. 주입할 때만 돌아 비용이 작다
            try:
                if e.stat().st_mtime < cut:
                    os.remove(e.path)
            except OSError:
                pass
        tmp = f"{p}.{os.getpid()}.tmp"
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(seen, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


def draft_line(repo, fresh, lang, deadline):
    """HANDOFF.md에 커밋 안 한 변경이 있으면 초안 한 줄(DRAFT_LINE), 아니면 "". 신선도가 이미 git status를 봤으면(fresh["dirty"]) 그것을 쓰고,
    못 봤으면(커밋된 적 없는 인계서 — 신선도는 그때 status를 부르지 않는다) 남은 시한 안에서 한 번 부른다. git이 없거나 시한을 넘기거나
    오류면 None이라 말하지 않는다. BATON_HANDOFF_DRAFT=off면 "".
    ponytail: 무시된(.gitignore) HANDOFF.md는 status가 비어 초안으로 치지 않는다 — 커밋하지 않기로 한 저장소에서 늘 초안이라 하지 않게."""
    if off("BATON_HANDOFF_DRAFT", repo):
        return ""
    dirty = fresh.get("dirty")
    if dirty is None:
        status = rules._git(repo, time.monotonic() + rules.GIT_BUDGET if deadline is None else deadline,
                            "status", "--porcelain", "--", "HANDOFF.md")
        dirty = bool(status) if status is not None else None
    return DRAFT_LINE[0 if lang == "ko" else 1] if dirty else ""


def due_on(repo):
    """Stop이 지금 인계서 갱신 요청을 남길 수 있나 — 남길 수 없게 끈 스위치면 남은 요청도 넣지 않는다(리뷰 12-12 MEDIUM)."""
    return not off("BATON_HANDOFF_AUTO", repo) and not (off("BATON_HANDOFF_NUDGE", repo) and off("BATON_SPLIT_NOTICE", repo))


def take_due(data, prompt, repo, machine):
    """이 대화에 남은 인계서 갱신 요청을 읽는다 — (넣을 글, 파일 경로), 없거나 넣지 않을 때는 ("", None). 지우기는 main이 출력 뒤에 한다.
    기계가 보낸 프롬프트·확정 프롬프트·스위치 꺼짐이면 읽지 않아 다음 사람 프롬프트가 받는다(리뷰 12-12)."""
    if machine or rules.confirm_prompt(prompt) or not due_on(repo):
        return "", None
    d = runlog.session_dir("handoff-seen", data.get("session_id"))
    if not d:
        return "", None
    p = os.path.join(d, "due")
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read().strip(), p
    except OSError:
        return "", None


def opened_below(repo, room):
    """저장소 하위 폴더에서 연 대화면 머리말 첫 문장 끝에 붙일 인계서의 실제 경로(" (…)"), 아니면 "" — 이름만 보고 `HANDOFF.md`로 고쳐 쓰면
    하위 폴더에 새 파일이 생기고, 그 뒤로는 그것이 최상위의 인계서를 가린다(리뷰 12-23). 신선도 줄이 남긴 자리(room자) 안에서만
    쓴다: 절대 경로가 넘치면 대화를 연 폴더 기준 경로, 그것도 넘치면 뺀다(인계서가 잘리지 않는 쪽). room은 인계서 전문을 넣고 남는 자리도 넘지 않는다."""
    opened = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    name = reporoot.handoff_name(opened)
    if name != os.path.join(repo, "HANDOFF.md"):
        return ""
    return next((f" ({x})" for x in (name, os.path.relpath(name, os.path.realpath(opened))) if len(x) + 3 <= room), "")


def inject_handoff(repo, prompt, data, machine=False, hook_deadline=None, reserve=0, limit=LIMIT_CHARS):
    """(넣을 텍스트, 넣은 것 dict, 건너뛴 이유). 조건이 안 맞으면 ("", None, None).
    limit은 이 출력이 쓸 수 있는 글자 수 — 인계서 갱신 요청이 있으면 그 몫을 뺀 값(main).
    넣을 조건인데 건너뛰면 이유를 남긴다: machine(사람이 친 프롬프트가 아님) · already(이 세션에 같은 내용을 이미 넣음) ·
    confirm(인계서 확정 요청 — rules.CONFIRM) · unreadable(파일을 못 읽음).
    reserve는 같은 출력에 뒤따를 개념 색인 몫 — 본문 예산을 그만큼 줄이되 HANDOFF_KEEP 밑으로는 줄이지 않는다.
    reserve 때문에 더 잘렸으면 넣은 것 dict의 "unreserved"에 예산을 덜지 않은 판 (텍스트, 줄 수)를 둔다 — 색인이 결국 빠지면 그것으로 되돌린다."""
    if off("BATON_HANDOFF_INJECT", repo):
        return "", None, None
    if not rules.trigger_words(repo, prompt):
        return "", None, None
    path = os.path.join(repo, "HANDOFF.md")
    if not os.path.isfile(path):
        return "", None, None
    if machine:
        return "", None, "machine"
    if rules.confirm_prompt(prompt):
        return "", None, "confirm"
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:  # 권한·잠깐 막힌 접근(11-25 실사용: macOS ~/Documents). traceback·exit 1로 프롬프트를 막지 않고 건너뛴다
        return "", None, "unreadable"
    sha = hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
    if already_injected(data, sha):
        return "", None, "already"
    lines = text.splitlines()
    lang = i18n.lang(repo)
    try:
        delta = handoff_delta(data, text, lang, limit - reserve)
    except Exception:
        delta = None  # 바뀐 줄 계산이 깨지면 전문을 넣는다 — 예전 동작
    if delta and not delta[1]:
        return "", None, "already"
    if delta:
        return delta[0], {"lines": delta[1], "total": len(lines), "sha": sha, "days": None, "commits_after": None,
                          "draft_line": "", "delta": len(delta[0]), "text": text}, None
    deadline = None if hook_deadline is None else min(time.monotonic() + rules.GIT_BUDGET, hook_deadline)
    fresh = rules.safe_freshness(repo, text, deadline, lang)
    fline = rules.freshness_line(fresh, lang)
    cap = rules.FRESHNESS_MAX if lang == "ko" else rules.FRESHNESS_MAX_EN
    try:
        dline = draft_line(repo, fresh, lang, deadline)
    except Exception:
        dline = ""  # 초안 줄이 깨져도 인계서는 그대로 넣는다
    if dline and len(fline) + 1 + len(dline) <= cap:
        fline += "\n" + dline
    else:
        dline = ""
    try:
        must = handoff_check.must_read_line(text, lang)
    except Exception:
        must = ""  # 필독 줄이 깨져도 인계서는 그대로 넣는다
    head = (HEAD if lang == "ko" else HEAD_EN) + "\n" + fline + ("\n" + must if must else "")
    # 경로는 초안 줄 다음 순서 — 긴 절대 경로가 "확정 안 된 초안"도 인계서 끝도 밀어내지 않게. 경로를 빼도 전문이 안 들어가면 그대로 둔다
    spare = limit - len(head) - TAIL_RESERVE - (len(text) + 1)
    try:
        where = opened_below(repo, min(cap - len(fline), spare if spare >= 0 else cap))
    except Exception:
        where = ""  # 경로를 못 구해도 인계서는 그대로 넣는다
    head = head.replace(". ", where + ". ", 1)
    full = limit - len(head) - TAIL_RESERVE  # 신선도 한 줄을 먼저 만들고 실제 길이를 뺀다

    def cut(budget):
        keep, used = 0, 0
        for ln in lines[:LIMIT]:
            if used + len(ln) + 1 > budget: break
            keep += 1; used += len(ln) + 1
        out = head + "\n\n" + "\n".join(lines[:keep]) + "\n"
        if keep < len(lines) and lang == "ko":
            out += (f"\n[baton] 인계서가 {len(lines)}줄이라 {keep}줄까지만 넣었다(상한 {LIMIT}줄·{LIMIT_CHARS}자). "
                    f"나머지는 HANDOFF.md {keep + 1}줄부터 — 필요하면 그 부분만 읽는다. 인계서는 짧게 유지한다.\n")
        elif keep < len(lines):
            out += (f"\n[baton] HANDOFF.md has {len(lines)} lines; only the first {keep} went in (limit {LIMIT} lines, "
                    f"{LIMIT_CHARS:,} chars). The rest starts at line {keep + 1}: read only that part if you need it. "
                    f"Keep the handoff short.\n")
        return out, keep

    out, keep = cut(max(min(full, HANDOFF_KEEP), full - reserve))
    h = {"lines": keep, "total": len(lines), "sha": sha, "days": fresh["days"], "commits_after": fresh["commits_after"],
         "draft_line": dline, "text": text}  # main이 사람 판 알림 자리가 모자랄 때 draft_line을 뺀다. text는 기억 몫
    if reserve:
        whole = cut(full)
        if whole[1] != keep:
            h["unreserved"] = whole
    return out, h, None


def concept_index(repo, data, machine):
    """(CONCEPTS.md 본문, 상대 경로, 건너뛴 이유). 넣을 조건이면 이유 None. 이유: off · no_map · machine · already · no_memory."""
    if off("BATON_CONCEPT_INDEX", repo):
        return "", "", "off"
    path, rel = rules.concept_path(repo)
    if not path:
        return "", "", "no_map"
    if machine:
        return "", "", "machine"
    if index_injected(data):
        return "", "", "already"
    if not memory_writable(data):
        return "", "", "no_memory"
    return concepts.read_text(path), rel, None


FOCUS_SECTIONS = [handoff_check.SECTIONS[2][:2], handoff_check.SECTIONS[6][:2]]  # 관련 파일·심볼, 남은 리스크와 다음 행동


def handoff_focus(repo):
    """색인에서 앞에 둘 개념을 고를 인계서 글(concepts.index focus) — 관련 파일·다음 행동 절의 줄(목록 아닌 글도). 두 절의 제목이
    모두 없는 인계서(다른 양식)면 본문 전체. 없거나 크면 "" — 그러면 예전 순서 그대로. 사실·지난 변경 절은 보지 않는다: 지난 길이지 갈 길이 아니다.
    전문을 넣지 않는 프롬프트에도 쓴다: 인계서가 있으면 AI는 대개 그 길로 간다(12-18 baton 대화 31개 중 26개가 '이어서')."""
    path = os.path.join(repo, "HANDOFF.md")
    try:
        if os.path.getsize(path) > person.READ_MAX:
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    out, depth = None, 0  # depth: 지금 든 절의 제목 단계. 그보다 깊은 제목(### 하위 절)은 절 안이다
    for ln in text.splitlines():
        d, h = handoff_check.DEPTH.match(ln), handoff_check.HEADING.match(ln)
        if d:
            if h and any(h.group(1).startswith(ko) or h.group(1).casefold().startswith(en) for ko, en in FOCUS_SECTIONS):
                out, depth = (out or []), len(d.group(1))
                continue
            if depth and len(d.group(1)) <= depth:
                depth = 0
        if depth:
            out.append(ln)
    return text if out is None else "\n".join(out)


def observe(repo, prompt, data, handoff, concept, skip=None, index_chars=None, index_skip=None, pointer=None, due=None,
            goal=None, goal_skip=None, index_focus=None):
    h = handoff or {}
    try:
        runlog.append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": "prompt", "session_id": data.get("session_id"),
            "repo": repo, "prompt_sha1": hashlib.sha1(prompt.encode("utf-8", "surrogatepass")).hexdigest()[:12],
            "prompt_chars": len(prompt), "decision": rules.decide(repo, prompt),
            "acted": {"handoff_lines": h.get("lines", 0), "handoff_total": h.get("total"),
                      "handoff_days": h.get("days"), "handoff_commits_after": h.get("commits_after"),
                      "handoff_skip": skip, "handoff_delta": h.get("delta"), "concept": concept,
                      "concept_index": index_chars, "concept_index_skip": index_skip, "concept_index_focus": index_focus,
                      "handoff_pointer": pointer, "handoff_due": due, "goal_shift": goal, "goal_shift_skip": goal_skip},
        })
    except Exception:
        pass  # 관찰이 실패해도 주입과 프롬프트는 그대로 간다


def installed_versions(plugins):
    """Claude Code 설치 기록(plugins/installed_plugins.json)의 baton 항목들 [(version, installPath 또는 None)]. 못 읽거나 모양이 다르면 []."""
    try:
        with open(os.path.join(plugins, "installed_plugins.json"), encoding="utf-8") as f:
            rec = json.load(f)
        out = []
        for key, val in rec["plugins"].items():
            if isinstance(key, str) and key.split("@", 1)[0] == "baton":
                for e in val if isinstance(val, list) else [val]:
                    if isinstance(e, dict) and isinstance(e.get("version"), str):
                        out.append((e["version"], e["installPath"] if isinstance(e.get("installPath"), str) else None))
        return out
    except Exception:
        return []


def version_notice(data, lang):
    """이 훅의 플러그인 판이 설치 기록의 판과 다르면 사용자에게 보일 한 줄(대화에 한 번), 아니면 "". 같으면 기억하지 않는다 —
    대화 중에 업데이트해도 다음 프롬프트에서 알아챈다. 한 번만이라는 약속을 못 지키면(세션 id 없음·캐시에 못 씀) 말하지 않는다.
    ponytail: 설치 기록은 Claude Code의 <설정 폴더(CLAUDE_CONFIG_DIR, 없으면 ~/.claude)>/plugins/installed_plugins.json에서
    plugins → "baton@…" → 항목의 version·installPath만 읽는다. 공개 문서에 없는 형식이라 파일이 없거나 모양이 다르면 조용히 꺼진다.
    이 훅이 그 plugins 폴더 밖에서 돌면(Codex 설치본·--plugin-dir 개발판) 비교하지 않는다. 판이 다르다는 것만 보고 어느 쪽이 새것인지는 안 본다."""
    sid = data.get("session_id")
    # 경로 글자로만 먼저 가른다 — plugins 폴더 밖(개발판·테스트)에서는 설정 폴더를 건드리지 않는다
    plugins = os.path.abspath(os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "plugins"))
    if not isinstance(sid, str) or not sid or not PLUGIN.startswith(plugins + os.sep):
        return ""
    try:
        with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            mine = json.load(f)["version"]
    except Exception:
        return ""
    found = installed_versions(plugins)
    if not isinstance(mine, str) or not found or mine in {v for v, _ in found} \
            or any(p and os.path.realpath(p) == os.path.realpath(PLUGIN) for _, p in found):
        return ""
    mark = os.path.join(runlog.cache_dir(), "version-notice", hashlib.sha1(sid.encode("utf-8", "surrogatepass")).hexdigest()[:16])
    try:
        os.makedirs(os.path.dirname(mark), mode=0o700, exist_ok=True)
        os.close(os.open(mark, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:  # 이미 알렸거나(FileExistsError) 기억을 못 남긴다
        return ""
    installed = ", ".join(sorted({v for v, _ in found}))
    if lang == "ko":
        return (f"[baton] 이 창의 baton({mine})이 설치된 버전({installed})과 달라요. 설치된 버전을 쓰려면 Claude Code를 다시 시작하세요. "
                f"이 알림은 한 대화에 한 번만 나와요.")
    return (f"[baton] The baton running in this window ({mine}) differs from the installed version ({installed}). Restart Claude "
            f"Code to use the installed version. You'll see this notice only once per conversation.")


PERSON_NOTE_MAX = 300  # 사람이 고친 인계서 알림 한 줄의 상한 — LIMIT_CHARS 여유(400자) 안에 든다


def person_edit(repo):
    """1.0.4: HANDOFF.md가 마지막 AI 저장판과 다르면 — 사람이 편집기로 고쳤거나 git이 바꿨다 — 사람 판으로 기억한다(lib/person.py).
    그러면 저장 검사의 빠진 줄 경고가 사람이 지운 줄을 되살리라고 하지 않는다. 지금 내용이 사람 판이면 인계서와 함께 넣을 한 줄을 돌려준다:
    고친 내용을 이어 쓰고 지운 줄을 되살리지 말 것, 그리고 저장 검사를 거치지 않았으니 남은 문제(크기·필수 절 등)."""
    path = os.path.join(repo, "HANDOFF.md")
    if off("BATON_HANDOFF_CHECK", repo) or not os.path.isfile(path) or os.path.getsize(path) > person.READ_MAX:
        return None  # 저장 검사가 꺼져 있으면 이것도 끈다(그동안의 AI 쓰기는 Stop이 AI 판으로 남긴다)
    text = handoff_check.read(path)
    person.note(path, text, lambda: handoff_check.text_line_keys(text), lambda: handoff_check.committed(path, 1.0),
                handoff_check.DROP_KEEP)
    if not person.is_person(path, text):
        return None
    lang = i18n.lang(repo)
    t = handoff_check.tr(lang)
    line = t("[baton] 이 인계서는 마지막 AI 저장 뒤 바깥에서 고쳐졌다(사람이 고쳤을 수 있다) — 고친 내용을 그대로 이어 쓰고, 지운 줄은 되살리지 않는다.",
             "[baton] This handoff was changed outside the AI after its last save (a person may have edited it) — carry the edits "
             "forward and do not restore removed lines.")
    probs = handoff_check.check_file(path, strict=False, text=text, lang=lang, terms=config.terms("private_terms", repo))
    full = line + (t(" 저장 검사를 거치지 않아 남은 문제(다음에 쓸 때 고친다): ", " It skipped the save-time check; problems to fix when "
                     "you next write it: ") + "; ".join(probs[:2]) if probs else "")
    return (full if len(full) <= PERSON_NOTE_MAX else full[:PERSON_NOTE_MAX - 1] + "…"), line


def main():
    t0 = time.monotonic()
    data = read_input()
    prompt = data.get("prompt", "")
    if not isinstance(prompt, str) or not prompt:
        return
    repo = rules.repo_root()  # 대화를 연 폴더에서 찾는다(Claude Code는 CLAUDE_PROJECT_DIR, Codex는 훅을 돌리는 세션 cwd)
    # 다른 세션·작업 알림이 보낸 메시지에는 인계서도 개념도 넣지 않는다 — 사람이 부른 것이 아니다
    machine = rules.machine_prompt(prompt)
    # 새 턴 — 저장 검사의 크기 막기 표지(턴에 한 번, hooks/handoff-check.py block_once)를 지운다. 끊긴 턴은 Stop이 없다.
    # 기계가 보낸 프롬프트(작업 알림 등)도 턴을 연다 — 지워서 드는 값은 크기로 한 번 더 막는 것뿐이다(리뷰 11-26)
    d = runlog.session_dir("handoff-seen", data.get("session_id"))
    try:
        if d:
            os.remove(os.path.join(d, "blocked"))
    except OSError:
        pass
    try:  # 인계서 갱신 요청 — 그 몫을 먼저 뺀다. 무엇이 터져도 이 요청만 빠진다
        due, due_path = take_due(data, prompt, repo, machine)
    except Exception:
        due, due_path = "", None
    limit = LIMIT_CHARS - (len(due) + 1 if due else 0)
    # 개념 색인 몫을 먼저 잡는다 — 무엇이 터져도 색인만 빠지고 인계서는 그대로 간다
    itext, iskip = "", None
    try:
        mtext, rel, iskip = concept_index(repo, data, machine)
        if iskip is None:
            ilang = i18n.lang(repo)
            iroot = concepts.path_root(os.path.dirname(os.path.join(repo, rel)), repo)  # 지도 경로는 git 최상위 기준
            try:  # 인계서를 못 읽어도 색인은 예전 순서로 간다
                ifocus = handoff_focus(repo)
            except Exception:
                ifocus = ""
            itext = concepts.index(mtext, concepts.INDEX_LIMIT_CHARS, rel, lang=ilang, root=iroot, focus=ifocus)
            iskip = None if itext else "empty"
    except Exception:
        mtext, itext, iskip = "", "", "error"
    try:  # 사람이 친 프롬프트에만. 무엇이 터져도 이 한 줄과 기억만 빠진다
        pnote, pbase = ("", "") if machine else person_edit(repo) or ("", "")
    except Exception:
        pnote, pbase = "", ""
    htext, handoff, skip = inject_handoff(repo, prompt, data, machine, t0 + HOOK_DEADLINE,
                                          (len(itext) + 1 if itext else 0) + (len(pnote) + 1 if pnote else 0), limit)
    unreserved = handoff.pop("unreserved", None) if handoff else None
    ptext = ""
    if not htext and handoff is None and skip is None:  # 트리거가 안 걸렸다 — 인계서가 있다는 한 줄만(세션에 한 번)
        try:
            ptext, _ = handoff_pointer(repo, data, machine)
        except Exception:
            ptext = ""  # 무엇이 터져도 이 한 줄만 빠진다
    gtext, gskip, gsha = "", None, None
    if not htext and handoff is None and skip is None:  # 트리거가 안 걸렸다 — 앞서 넣은 목표·다음 행동이 밖에서 바뀌었나
        try:
            gtext, gskip, gsha = goal_shift(repo, data, machine, limit - (len(ptext) + 1 if ptext else 0))
        except Exception:
            gtext, gskip, gsha = "", "error", None  # 무엇이 터져도 이 알림만 빠진다
    dline = handoff.pop("draft_line", "") if handoff else ""
    ctext, concept = ("", None) if machine else inject_concept(repo, prompt)
    if itext:
        try:  # 인계서·개념 절 뒤에 남은 자리만 쓴다. 안 맞으면 색인을 줄이고, 그래도 안 되면 뺀다
            sep = 1 if htext else 0
            room = (limit - len(htext) - len(ctext) - sep - (1 if ctext else 0) - (len(pnote) + 1 if htext and pnote else 0)
                    - (len(ptext) + 1 if ptext else 0) - (len(gtext) + 1 if gtext else 0))
            if len(itext) > room:
                itext = concepts.index(mtext, room, rel, lang=i18n.lang(repo), root=iroot, focus=ifocus) if room > 0 else ""
                iskip = None if itext else "budget"
        except Exception:
            itext, iskip = "", "error"
    if unreserved and not itext and not pnote:  # 색인이 빠졌다 — 색인 몫 때문에 더 자른 인계서를 되돌린다(사람 판 알림이 있으면 그 몫으로 둔다)
        htext, handoff["lines"] = unreserved
    rest = len(htext) + 1 + (len(itext) + 1 if itext else 0) + (len(ctext) + 1 if ctext else 0)
    pline = next((x for x in (pnote, pbase) if x and rest + len(x) <= limit), "") if htext else ""
    if htext and dline and not pline and (pnote or pbase):  # 사람 판 알림(지운 줄을 되살리지 말 것)이 초안 줄보다 먼저다 — 초안 줄을 빼서 자리를 만든다
        bare = htext.replace("\n" + dline, "", 1)
        pline = next((x for x in (pnote, pbase) if x and rest - (len(htext) - len(bare)) + len(x) <= limit), "")
        htext = bare if pline else htext
    if pline:  # 자리가 모자라면 문제 목록을 떼고 기본 문장만(리뷰 11-28: 영어에서 통째로 빠지던 것), 그래도 안 되면 뺀다
        htext = pline + "\n" + htext  # 인계서를 넣을 때만, 맨 앞에. 몫은 위(reserve·색인 room)에서 잡았다
    try:  # 사람이 친 프롬프트에만. 무엇이 터져도 알림만 빠진다
        note = "" if machine else version_notice(data, i18n.lang(repo))
    except Exception:
        note = ""
    if htext or ptext or gtext or itext or ctext or due or note:
        # 일반 stdout은 Claude Code만 맥락에 넣는다. Codex는 additionalContext만 받는다(10-01 실제 Codex 세션 확인) — 둘 다 받는 JSON으로 낸다
        ctx = "\n".join(x for x in (htext, ptext, gtext, itext, ctext, due) if x)
        out = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}} if ctx else {}
        out.update({"systemMessage": note} if note else {})  # 사용자에게만 보이는 줄
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
        sys.stdout.flush()
    observe(repo, prompt, data, handoff, concept, skip, len(itext) if itext else None, iskip, len(ptext) if ptext else None,
            len(due) if due else None, len(gtext) if gtext else None, gskip,
            len(re.findall(re.escape(concepts.FOCUS_MARK[i18n.lang(repo) == "ko"]) + " [·—]", itext)) if itext else None)
    if handoff or itext or ptext or gsha is not None:
        # 맨 끝에 기억한다 — 출력 뒤에 훅이 죽으면 출력이 버려질 수 있다. 그때 기억이 없어야 다음에 다시 넣는다
        whole = handoff and (handoff.get("delta") or handoff["lines"] == handoff["total"])  # 잘려 들어간 글은 기억하지 않는다
        remember_injected(data, handoff["sha"] if handoff else None, bool(itext), bool(ptext), handoff["text"] if whole else None, gsha)
    if due_path:  # 같은 까닭으로 요청도 맨 끝에 지운다
        # ponytail: 같은 세션을 두 창에서 이어 가면 take_due가 읽은 뒤·여기서 지우기 전에 다른 창의 Stop이 쓴 새 요청도 함께 지운다
        # (#125부터 있던 경합, 12-13 리뷰 LOW). 고치려면 읽은 내용과 같을 때만 지운다
        try:
            os.remove(due_path)
        except OSError:  # 못 지우면 비워 둔다 — take_due는 빈 글을 넣지 않는다. 남겨 두면 매 프롬프트에 같은 요청이 다시 간다(리뷰 12-13)
            try:
                open(due_path, "w").close()
            except OSError:
                pass


if __name__ == "__main__":
    main()
