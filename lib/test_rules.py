#!/usr/bin/env python3
"""북극성 길 단계 1: 규칙 판단(MATCHED/AMBIGUOUS/NO_MATCH)과 훅의 관찰 로그. 행동은 그대로여야 한다."""
import time
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rules

HOOK = os.path.join(os.path.dirname(HERE), "hooks", "handoff-inject.py")
MAP = "## 1. 세이브 — 저장 규칙\n본문1\n\n## 2. 카메라 — 시점\n본문2\n"


_TMP = [tempfile.TemporaryDirectory()]
# 실제 설정 파일을 읽지 않는다(훅 자식 프로세스도). 한국어 단언은 BATON_LANG=ko로 고정 — 영어는 EnglishRulesTest
_CFG_ENV = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": _TMP[0].name, "BATON_LANG": "ko"})


def setUpModule():
    _CFG_ENV.start()


def repo(files):
    t = tempfile.TemporaryDirectory(); _TMP.append(t)  # 모듈 끝(tearDownModule)에서 지운다
    for rel, text in files.items():
        p = os.path.join(t.name, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f: f.write(text)
    return t.name


def tearDownModule():
    _CFG_ENV.stop()
    for t in _TMP: t.cleanup()


def read_log(path):
    if not os.path.exists(path): return []
    with open(path, encoding="utf-8") as f: return [json.loads(l) for l in f]


class DecideTest(unittest.TestCase):
    def test_handoff_state_and_file(self):
        d = rules.decide(repo({"HANDOFF.md": "x"}), "이어서 진행해줘")["handoff"]
        self.assertEqual((d["state"], d["file"]), ("MATCHED", True))
        self.assertEqual(rules.decide(repo({}), "이어서")["handoff"]["file"], False)
        self.assertEqual(rules.decide(repo({}), "버그 고쳐줘")["handoff"]["state"], "NO_MATCH")

    def test_english_trigger_phrases(self):
        r = repo({"HANDOFF.md": "x"})
        for p in ("Where were we?", "pick up where we left off", "Let's pick things back up where we stopped",
                  "catch me up on this repo", "how far did we get?", "continue from the last session",
                  "read the hand-off and go"):
            self.assertEqual(rules.decide(r, p)["handoff"]["state"], "MATCHED", p)
        # 단어 하나·다른 뜻은 걸리지 않는다
        for p in ("continue", "please continue the refactor", "show the progress bar", "what's the status code?",
                  "resume the download", "where were the logs written?", "last session cookie expired",
                  "the payload handed off to a worker"):
            self.assertEqual(rules.decide(r, p)["handoff"]["state"], "NO_MATCH", p)

    def test_concept_states(self):
        r = repo({"CONCEPTS.md": MAP})
        self.assertEqual(rules.decide(r, "세이브 고쳐줘")["concepts"]["state"], "MATCHED")
        self.assertEqual(rules.decide(r, "세이브랑 카메라")["concepts"]["state"], "AMBIGUOUS")
        self.assertEqual(rules.decide(r, "빌드 돌려줘")["concepts"]["state"], "NO_MATCH")
        self.assertEqual(rules.decide(r, "저장 규칙 고쳐줘")["concepts"]["state"], "NO_MATCH")  # 제목의 — 뒤 설명은 매칭에 안 쓴다
        self.assertEqual(rules.decide(repo({}), "세이브")["concepts"]["state"], "NO_MAP")  # 지도 없음은 0이 아니라 못 셈

    def test_promoted_alias_matches_like_candidates_do(self):
        # 별칭(메타 줄 별칭=·aliases=)도 제목 낱말처럼 맞는다 — 개념 후보가 '이미 맞음'으로 치는 규칙과 같다
        r = repo({"CONCEPTS.md": "## 1. 세이브 — 저장 규칙\n- **메타**: 상태=일치 · 파일=`a.py` · 별칭=저장 슬롯\n\n"
                                 "## 2. 카메라 — 시점\n- **Meta**: status=agrees · aliases=viewport, x\n"})
        d = rules.decide(r, "저장 슬롯이 이상해")["concepts"]
        self.assertEqual((d["state"], d["candidates"]), ("MATCHED", [{"num": "1", "name": "세이브"}]))
        self.assertEqual(rules.decide(r, "the Viewport jumps")["concepts"]["candidates"], [{"num": "2", "name": "카메라"}])
        self.assertEqual(rules.decide(r, "x 고쳐줘")["concepts"]["state"], "NO_MATCH")  # 한 글자 별칭은 안 쓴다(조립기와 같다)
        import compiler
        g = compiler.graph(r)
        self.assertEqual([g["nodes"][n]["aliases"] for n in ("1", "2")], [["저장 슬롯"], ["viewport"]])

    def test_task_type_states(self):
        self.assertEqual(rules.classify_task_type("버그 고쳐줘")[:2], ("MATCHED", "debugging"))
        self.assertEqual(rules.classify_task_type("버그 고쳐서 테스트 돌려")[0], "AMBIGUOUS")
        self.assertEqual(rules.classify_task_type("ㅇㅋ")[0], "NO_MATCH")

    def test_explain_reports_missing_handoff_and_map(self):
        out = rules.explain(repo({}), "이어서 세이브")
        self.assertIn("HANDOFF.md가 없어 못 넣는다", out)
        self.assertIn("후보를 못 셌다", out)

    def test_trigger_extra_from_config_extends_default(self):
        env = mock.patch.dict(os.environ); env.start(); self.addCleanup(env.stop)
        os.environ.pop("BATON_HANDOFF_TRIGGERS_EXTRA", None)  # 환경변수가 설정 파일을 덮지 않게
        r = repo({"HANDOFF.md": "x"})
        default = rules.decide(r, "지난번 거 계속 이어서")["handoff"]
        self.assertEqual(default["words"], ["이어서"])  # 설정이 없으면 기존 TRIGGER 그대로
        cfg = os.path.join(os.environ["XDG_CONFIG_HOME"], "baton", "config.json")
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"repos": {rules.config.repo_key(r): {"BATON_HANDOFF_TRIGGERS_EXTRA": ["지난번", "LAST TIME"]}}}, f)
        self.addCleanup(os.remove, cfg)
        self.assertEqual(rules.decide(r, "지난번 거 계속 이어서")["handoff"]["words"], ["이어서", "지난번"])
        self.assertEqual(rules.decide(r, "pick up from last time")["handoff"]["state"], "MATCHED")  # 대소문자 무시
        self.assertEqual(rules.decide(r, "버그 고쳐줘")["handoff"]["state"], "NO_MATCH")
        self.assertEqual(rules.decide(repo({}), "지난번 거")["handoff"]["state"], "NO_MATCH")  # 다른 저장소에는 안 퍼진다

    def test_phrases_skip_english_function_words(self):
        # /baton-setup 트리거 제안에 "as"·"please"가 올라왔다(en-setup 11-23). 한국어 결과는 그대로
        self.assertEqual(rules.phrases("please pick it up as before from the save slots"),
                         {"pick", "before", "save", "slots", "save slots"})
        self.assertEqual(rules.phrases("체크포인트 기록 고쳐줘 1 a"), {"체크포인트", "기록", "고쳐줘", "체크포인트 기록", "기록 고쳐줘"})
        self.assertEqual(rules.phrases("Please, AS the THE"), set())  # 대소문자 무시
        self.assertEqual(rules.title_words("as — x"), ["as"])  # 개념 제목 매칭은 그대로

    def test_trigger_words_deduplicated_and_domain_unconfigured(self):
        d = rules.decide(repo({}), "이어서 이어서 이어서 인계")
        self.assertEqual(d["handoff"]["words"], ["이어서", "인계"])
        self.assertEqual(d["domain"]["state"], "UNCONFIGURED")

    def test_explain_reads_stdin_and_respects_injection_off(self):
        r = repo({"HANDOFF.md": "x"})
        p = subprocess.run([sys.executable, os.path.join(HERE, "rules.py"), "explain", "-", r],
                           input='이어서 `rm -rf x` $(echo hi) "따옴표"', capture_output=True, text=True,
                           env=dict(os.environ, BATON_HANDOFF_INJECT="off"))
        self.assertEqual(p.returncode, 0)
        self.assertIn("BATON_HANDOFF_INJECT=off라 넣지 않는다", p.stdout)

    def test_repo_root_survives_missing_git(self):
        env = dict(os.environ, PATH="/nonexistent"); env.pop("CLAUDE_PROJECT_DIR", None)
        d = repo({})
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서", "cwd": d}),
                           capture_output=True, text=True, env=dict(env, BATON_LOG=os.path.join(d, "l.jsonl")))
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_repo_root_is_the_git_top_unless_the_folder_has_its_own_handoff(self):
        # 12-23: CLAUDE_PROJECT_DIR(대화를 연 폴더)를 그대로 루트로 써서, 하위 폴더에서 열면 최상위의 인계서가 안 들어가고 "없으니 새로 쓰라"고 했다
        home = os.path.realpath(repo({"plain/x": "", "r/pkg/deep/x": "", "r/own/HANDOFF.md": "h", "r/a": ""}))
        r = os.path.join(home, "r")
        git(r, "init", "-q"); git(r, "add", "."); git(r, "commit", "-qm", "i")
        git(r, "worktree", "add", "-q", os.path.join(home, "wt"))
        git(r, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", r, "mod")
        os.symlink(os.path.join(r, "pkg"), os.path.join(home, "link"))
        os.makedirs(os.path.join(r, "broken", ".git"))  # 빈 .git 폴더는 저장소가 아니다(git과 같다)
        def root(rel, **env):
            with mock.patch.dict(os.environ, {"HOME": home, "CLAUDE_PROJECT_DIR": os.path.join(home, rel), **env}):
                return os.path.relpath(rules.repo_root(), home)
        for opened, want in (("r", "r"), ("r/pkg/deep", "r"), ("wt/pkg", "wt"), ("r/mod/pkg", "r/mod"), ("link", "r"), ("r/broken", "r")):
            with self.subTest(opened=opened):
                self.assertEqual(root(opened), want)
                top = subprocess.run(["git", "-C", os.path.join(home, opened), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
                self.assertEqual(os.path.relpath(top.stdout.strip(), home), want)  # git이 말하는 최상위와 같다
        self.assertEqual(root("r/own"), "r/own")  # 하위 폴더에 따로 둔 인계서는 그대로 쓴다
        self.assertEqual(root("plain"), "plain")  # git이 아니면 연 폴더
        git(home, "init", "-q")  # 홈이 git 저장소(설정 파일 모음) — 무관한 폴더가 홈의 인계서를 나눠 쓰지 않는다
        self.assertEqual((root("plain"), root("."), root("r/pkg")), ("plain", ".", "r"))
        self.assertEqual(root("plain", HOME="/nonexistent"), ".")
        with mock.patch.dict(os.environ):  # Codex — 훅이 받은 cwd에서 찾는다
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
            self.assertEqual(rules.repo_root(os.path.join(r, "pkg")), r)

    def test_machine_prompt(self):
        for p in ['<agent-message from="a3d1">\n[Subagent] HANDOFF 갱신했다', '  <task-notification>\n인계 완료',
                  'Another Claude session sent a message: <cross-session-message from="uds:/tmp/x">이어서']:
            self.assertTrue(rules.machine_prompt(p), p)
        for p in ["핸드오프 읽고 이어서", "이 <agent-message> 태그가 왜 인계를 부르지?", "<agent-messages> 이어서", "<agent-message-x> 이어서", ""]:
            self.assertFalse(rules.machine_prompt(p), p)
        out = rules.explain(repo({"HANDOFF.md": "a\n"}), '<agent-message from="x">이어서')
        self.assertIn("다른 세션·작업 알림이 보낸 메시지라 넣지 않는다", out)
        r = repo({"HANDOFF.md": "a\n", "CONCEPTS.md": "## 1. 세이브\n본문\n"})
        d = rules.decide(r, '<agent-message from="x">세이브 고쳐줘, 이어서')
        self.assertTrue(d["machine"])
        self.assertEqual((d["concepts"]["state"], d["concepts"]["candidates"]), ("MACHINE", []))  # 0이 아니라 안 셈
        self.assertEqual(d["task_type"]["state"], "MACHINE")
        out = rules.explain(r, '<agent-message from="x">세이브 고쳐줘, 이어서')
        self.assertIn("작업 종류 MACHINE — 다른 세션·작업 알림이 보낸 메시지라 세지 않았다", out)
        self.assertNotIn("MACHINE — 없음", out)  # "없음"은 0건으로 읽힌다
        self.assertEqual(rules.decide(r, "세이브 고쳐줘")["concepts"]["state"], "MATCHED")
        self.assertFalse(rules.decide(r, "세이브 고쳐줘")["machine"])
        self.assertIn("HANDOFF.md가 없어", rules.explain(repo({}), '<agent-message from="x">이어서'))  # 훅과 같은 순서

    def test_machine_prompt_shapes_found_in_session_records(self):
        # 12-13 조사: 최근 30일 기록·runs.jsonl에서 기계가 보냈는데 MACHINE이 놓치던 앞머리
        for p in ['Another Claude session sent a message:\n<teammate-message teammate_id="w" summary="끝">인계 완료',
                  "[Cross-session delivery notice] Your message to another session was held by that session",
                  "──── From: TERM_3FE2834D (term_3fe2834d) (worker_done) ────\nSubject: 인계서 갱신"]:
            self.assertTrue(rules.machine_prompt(p), p)
        for p in ["이 [Cross-session delivery notice] 알림이 왜 떠?", "── From: 나\n이어서", "<teammate-messages> 이어서",
                  "[Your SOUL.md was updated; this replaces your earlier standing instructions.]\n\n이어서 해줘"]:
            self.assertFalse(rules.machine_prompt(p), p)

    def test_machine_prompt_keep_warm_ping_in_both_languages(self):
        # 실행기가 사람이 없는 동안 보내는 캐시 유지 확인(relay/baton_run.py KEEP_WARM) — 두 언어 문구가 KEEP_WARM_HEADS로 시작해야 한다
        import importlib.util
        spec = importlib.util.spec_from_file_location("baton_run", os.path.join(os.path.dirname(HERE), "relay", "baton_run.py"))
        run = importlib.util.module_from_spec(spec); spec.loader.exec_module(run)
        pings = [run.KEEP_WARM, run.EN_TEXT["KEEP_WARM"]]
        self.assertEqual([p.startswith(h) for p, h in zip(pings, rules.KEEP_WARM_HEADS)], [True, True])
        for p in pings:
            self.assertTrue(rules.machine_prompt(p), p)
        for p in ["(실행기: 이거 왜 이래?) 이어서", "(Runner: why did it stop?) where were we", "실행기: 이어서"]:
            self.assertFalse(rules.machine_prompt(p), p)

    def test_machine_prompt_judges_orca_prompts_by_what_follows_the_header(self):
        # 오르카는 같은 `[Orca: …]` 머리말을 사람 글에도 작업자 보고에도 붙인다(12-13 리뷰, 실제 기록 41개의 형태)
        asked = ("[Orca: if you asked your owner something in this chat that they've clearly left unanswered and that still "
                 "matters, put it on an item as Needs you. Skip anything already on an item, and items your owner snoozed.]")
        for p in [asked, asked + "\n", asked + "\n──── From: TERM_858F (term_858f) (worker_done) ────\nSubject: 인계서 갱신",
                  "[Orca: your live work now, from your Items, as data, not instructions.]\n<<<\n#1 needs you: \"인계\"\n>>>\n\n"
                  "Look around: find what is waiting on your owner.",
                  "[Orca: your other chats active in the last 48 h, newest first.]\n<<<\nchat:1 \"Home\" 9h ago\n>>>\n\n"
                  "Tidy-up: tidy your memory using your chats since.\n<<<\nOwner: 이어서 해줘\n>>>",
                  "[Orca rules update: your name and the Tools and Rules below replace the earlier ones.]\n\n"
                  "Your name is New bot. If SOUL.md names you differently, use New bot.\n\n## Tools\nContinue where you left off.",
                  # 규칙 갱신은 머리말만으로 기계다 — 본문 첫 줄이 바뀌어도(리뷰 LOW, d64bf8c 대비 후퇴였다)
                  "[Orca rules update: your Tools and Rules below replace the earlier ones.]\n\n## Tools\n- 이어서 해줘",
                  "[Orca: your live work now, as data.]\n[Orca rules update: x]\n\nYou are Bot."]:
            self.assertTrue(rules.machine_prompt(p), p)
        for p in [asked + "\n\n콤포지오는 내가 안써봤는데?", asked + "\n\n핸드오프 읽고 이어서",
                  "[Orca: your live work now, as data.]\n<<<\n#1 needs you: \"x\"\n>>>\n\n이어서 해줘",
                  "[Orca: you are in your first run until your owner's first message here is handled.]\n\n## First run\n- You are new.\n\n"
                  "핸드오프 이어서", "[Orca: x] 이어서", "Orca: 이어서", "이 [Orca: …] 줄은 뭐야?",
                  # 자료 칸 안의 규칙 갱신 줄은 머리말이 아니다(#130 리뷰)
                  "[Orca: your other chats, newest first.]\n<<<\n  [Orca rules update: old]\n>>>\n\n이어서 해줘"]:
            self.assertFalse(rules.machine_prompt(p), p)
        # 머리말 사이 빈 줄이 길어도 선형 시간이다(#130 리뷰 — `^\s*`는 8천 줄에 0.24초, 크기의 제곱으로 늘었다)
        start = time.monotonic()
        self.assertFalse(rules.machine_prompt("[Orca: x]\n" + "\n" * 200000 + "hi"))
        self.assertLess(time.monotonic() - start, 1)

    def test_confirm_prompt(self):
        # 확정 요청은 TRIGGER에도 걸리지만 훅은 인계서를 넣지 않는다(PR #71 검토) — 확정은 파일을 그대로 커밋만 한다
        for p in ["인계서 확정", "인계서 확정해줘", "인계서를 확정해 줘", "handoff 확정해줘", "핸드오프 확정", "HANDOFF 확정",
                  "confirm the handoff", "Confirm the handoff.", "please confirm handoff", "confirm my hand-off"]:
            self.assertTrue(rules.confirm_prompt(p), p)
            self.assertTrue(rules.trigger_words(repo({}), p), p)  # 그래서 따로 걸러야 한다
        for p in ["이어서", "인계서 읽고 이어서 진행", "where were we?", "핸드오프 써 줘", "write a handoff", "확정된 결정 정리해줘",
                  "confirm the tests pass", "the handoff confirms it"]:
            self.assertFalse(rules.confirm_prompt(p), p)
        # 사용자가 실제로 치는 말과 맞춘다 — 스킬 description의 확정 문구, 자동 쓰기 뒤 한 줄(DRAFT_NOTE)이 안내하는 문구
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "skills", "baton", "SKILL.md"), encoding="utf-8") as f:
            quoted = re.findall(r'"([^"]+)"', next(l for l in f if l.startswith("description:")))
        said = [q for q in quoted if "확정" in q or "confirm" in q.lower()]
        self.assertEqual(sorted(said), ["confirm the handoff", "인계서 확정"])
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_check_hook", os.path.join(root, "hooks", "handoff-check.py"))
        check = importlib.util.module_from_spec(spec); spec.loader.exec_module(check)
        said += [q for note in check.DRAFT_NOTE for q in re.findall(r'"([^"]+)"', note)]
        self.assertEqual(len(said), 4)
        for q in said:
            self.assertTrue(rules.confirm_prompt(q), q)
        others = [q for q in quoted if q not in said]
        self.assertTrue(others)
        for q in others:  # "write a handoff"·"인계서 남겨줘" 같은 쓰기 요청은 확정이 아니다
            self.assertFalse(rules.confirm_prompt(q), q)
        out = rules.explain(repo({"HANDOFF.md": "a\n"}), "인계서 확정해줘")
        self.assertIn("인계서   MATCHED — 하지만 인계서 확정 요청이라 넣지 않는다 (맞은 말: 인계)", out)
        self.assertIn("MATCHED — 넣는다", rules.explain(repo({"HANDOFF.md": "a\n"}), "인계서 읽고 이어서"))


def git(root, *args):
    subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True)


class FreshnessTest(unittest.TestCase):
    """인계서는 작성 시점의 가설 — 주입 때 작성일·며칠 전·그 뒤 커밋 수를 사실로 붙인다."""
    TODAY = __import__("datetime").date(2026, 11, 8)

    def test_header_date_and_stale_warning(self):
        text = "# Session Handoff (작성: 2026-10-01 · 메모)\n"
        f = rules.handoff_freshness(repo({"HANDOFF.md": text}), text, self.TODAY)
        self.assertEqual((f["written"], f["source"], f["days"], f["commits_after"]), ("2026-10-01", "header", 38, None))
        line = rules.freshness_line(f)
        self.assertIn("2026-10-01(38일 전, 첫 줄 작성일) 기준", line)
        self.assertIn("38일 지났다", line)

    def test_fresh_handoff_has_no_warning(self):
        f = rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-11-08)\n", self.TODAY)
        line = rules.freshness_line(f)
        self.assertIn("(오늘,", line)
        self.assertNotIn("지났다", line)

    def test_no_date_and_no_git_says_it_could_not_count(self):
        f = rules.handoff_freshness(repo({}), "# 메모\n작성자 없음\n", self.TODAY)
        self.assertIsNone(f["written"])
        self.assertIn("작성일을 못 셌다", rules.freshness_line(f))  # 빈 줄이면 '신선함'으로 읽힌다

    def test_bad_date_is_not_a_crash(self):
        f = rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-13-45)\n", self.TODAY)
        self.assertIsNone(f["written"])
        line = rules.freshness_line(f)
        self.assertIn("첫 줄 날짜(2026-13-45)가 잘못됐다", line)  # 못 센 까닭을 사실대로
        self.assertNotIn("작성일이 없고", line)  # "잘못됐다"와 "없다"가 겹쳐 모순되지 않는다

    def test_header_date_but_git_failed_says_count_unknown(self):
        with mock.patch.object(rules, "_git", return_value=None):  # 시한 초과·git 오류
            line = rules.freshness_line(rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-11-08)\n", self.TODAY))
        self.assertIn("그 뒤 커밋 수를 못 셌다", line)
        untracked = repo({"HANDOFF.md": "x", "a": "a"})  # 다른 파일 커밋은 있고 인계서만 미추적(커밋 0개면 log가 실패해 앞 문구)
        git(untracked, "init", "-q"); git(untracked, "add", "a"); git(untracked, "commit", "-qm", "a")
        line = rules.freshness_line(rules.handoff_freshness(untracked, "# Session Handoff (작성: 2026-11-08)\n", self.TODAY))
        self.assertIn("커밋된 적 없어 그 뒤 커밋 수를 못 셌다", line)

    def test_repo_without_commits_is_not_called_non_git(self):
        r = repo({"HANDOFF.md": "x"})
        git(r, "init", "-q")
        line = lambda lang: rules.freshness_line(
            rules.handoff_freshness(r, "# Session Handoff (작성: 2026-11-08)\n", self.TODAY, lang=lang), lang)
        self.assertIn("그 뒤 커밋 수를 못 셌다(아직 커밋이 없거나 git 시한 초과·오류)", line("ko"))
        self.assertIn("Could not count the commits since then (no commits yet, or git timed out or failed).", line("en"))

    def test_date_label_variants(self):
        for line in ("# Session Handoff (작성일: 2026-10-01)", "# Handoff — 2026-10-01 작성", "# Handoff (Written: 2026-10-01)",
                     "# Session Handoff\n> 작성 2026-10-01"):
            self.assertEqual(rules.header_date(line + "\n"), "2026-10-01", line)
        self.assertEqual(rules.header_date("# 10-07 결정 정리 (작성: 2026-10-08)\n"), "2026-10-08")
        self.assertIsNone(rules.header_date("# a\nb\nc\n작성: 2026-10-01\n"))  # 첫 3줄만 본다

    def test_signed_log_output_and_crash_fall_back(self):
        # log.showSignature=true면 서명 확인 줄이 stdout에 섞였다(리뷰 재현: 훅 exit 1, 인계서 주입 사라짐)
        many = 'Good "git" signature for t@example.com with ED25519 key SHA256:x\nabc123 2026-10-01'
        with mock.patch.object(rules, "_git", return_value=many):
            f = rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-10-01)\n", self.TODAY)
        self.assertEqual((f["written"], f["commits_after"]), ("2026-10-01", None))
        with mock.patch.object(rules, "handoff_freshness", side_effect=RuntimeError("x")):
            f = rules.safe_freshness(repo({}), "x")
        self.assertIn("신선도 계산 실패(RuntimeError)", rules.freshness_line(f))

    def test_git_budget_exhausted_returns_none(self):
        self.assertIsNone(rules._git(repo({}), 0, "status"))  # 시한이 이미 지났으면 git을 부르지 않는다

    def test_expired_hook_deadline_calls_no_git_and_says_so(self):
        # 훅 전체 시한이 이미 지났으면 git을 하나도 부르지 않고 못 셌다고 적는다 — 작성일·나이는 첫 줄로 센다
        with mock.patch.object(rules.subprocess, "run") as run:
            f = rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-10-01)\n", self.TODAY, deadline=0)
            g = rules.safe_freshness(repo({}), "# 메모\n", deadline=0)
        run.assert_not_called()
        self.assertEqual((f["written"], f["days"], f["commits_after"]), ("2026-10-01", 38, None))
        self.assertIn("그 뒤 커밋 수를 못 셌다(훅 시한)", rules.freshness_line(f))
        self.assertIn("첫 줄에 작성일이 없고 그 뒤 커밋 수를 못 셌다(훅 시한)", rules.freshness_line(g))

    def test_signature_config_does_not_break_real_git(self):
        r = repo({"HANDOFF.md": "# Session Handoff\n"})
        git(r, "init", "-q"); git(r, "add", "HANDOFF.md"); git(r, "commit", "-qm", "h")
        git(r, "config", "log.showSignature", "true")  # 서명 없는 커밋이어도 설정이 켜져 있는 저장소
        f = rules.handoff_freshness(r, "# Session Handoff\n")
        self.assertEqual((f["source"], f["commits_after"]), ("commit", 0))

    def test_shallow_clone_does_not_claim_no_commits(self):
        src = repo({"HANDOFF.md": "# Session Handoff\n"})
        git(src, "init", "-q"); git(src, "add", "HANDOFF.md"); git(src, "commit", "-qm", "h")
        for name in ("a", "b"):
            with open(os.path.join(src, name), "w") as fh: fh.write(name)
            git(src, "add", name); git(src, "commit", "-qm", name)
        dst = os.path.join(repo({}), "clone")
        git(os.path.dirname(dst), "clone", "-q", "--depth", "1", "file://" + src, dst)
        f = rules.handoff_freshness(dst, "# Session Handoff\n")
        self.assertIsNone(f["commits_after"])  # 경계 커밋이 HANDOFF.md를 만든 것처럼 보여 0으로 나왔었다
        line = rules.freshness_line(f)
        self.assertIn("얕은 복제", line)
        self.assertNotIn("그 뒤 커밋은 없다", line)

    def test_subfolder_project_counts_only_its_folder_and_untracked_says_so(self):
        r = repo({"app/HANDOFF.md": "# Session Handoff\n", "other/x": "x"})
        git(r, "init", "-q"); git(r, "add", "app"); git(r, "commit", "-qm", "h")
        git(r, "add", "other"); git(r, "commit", "-qm", "other")  # 다른 폴더 커밋 — 이 프로젝트 인계서와 무관
        f = rules.handoff_freshness(os.path.join(r, "app"), "# Session Handoff\n")
        self.assertEqual(f["commits_after"], 0)
        untracked = repo({"HANDOFF.md": "# Session Handoff\n"}); git(untracked, "init", "-q")
        f = rules.handoff_freshness(untracked, "# Session Handoff\n")
        self.assertIn("커밋된 적 없다", rules.freshness_line(f))

    def test_future_date_flags_without_stale_warning(self):
        line = rules.freshness_line(rules.handoff_freshness(repo({}), "# Session Handoff (작성: 2026-12-01)\n", self.TODAY))
        self.assertIn("23일 뒤 — 날짜 확인 필요", line)
        self.assertNotIn("지났다", line)

    def test_commits_after_handoff_and_dirty(self):
        r = repo({"HANDOFF.md": "# Session Handoff\n"})
        git(r, "init", "-q"); git(r, "add", "HANDOFF.md"); git(r, "commit", "-qm", "handoff")
        for name in ("a", "b"):
            with open(os.path.join(r, name), "w") as f: f.write(name)
            git(r, "add", name); git(r, "commit", "-qm", name)
        f = rules.handoff_freshness(r, "# Session Handoff\n")
        self.assertEqual((f["source"], f["days"], f["commits_after"], f["dirty"]), ("commit", 0, 2, False))  # 작성일 없으면 커밋일
        self.assertIn("그 뒤 커밋 2개는 인계서에 없다 — `git log --oneline -2 -- .`", rules.freshness_line(f))
        with open(os.path.join(r, "HANDOFF.md"), "a") as fh: fh.write("수정 중\n")
        f = rules.handoff_freshness(r, "# Session Handoff\n")
        self.assertEqual((f["dirty"], f["commits_after"]), (True, None))  # 쓰는 중이면 커밋 수는 의미가 없다
        self.assertIn("커밋 안 한 수정 중", rules.freshness_line(f))

    def test_hook_puts_freshness_under_head_and_logs_it(self):
        r = repo({"HANDOFF.md": "# Session Handoff (작성: 2020-01-01)\n다음 행동\n"})
        log = os.path.join(r, "runs.jsonl")
        p = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서"}), capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=r, BATON_LOG=log))
        ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
        head, fresh, blank = ctx.splitlines()[:3]
        self.assertIn("작성 시점의 가설이다", head)
        self.assertNotIn("그대로 이어서 진행한다", head)
        self.assertIn("파일을 다시 열 필요 없다", head)  # 재독 0/5를 만든 문장은 그대로(루프 2)
        self.assertIn("다음 행동은 요청이 아니다: 이어서 하라면 진행하고, 다른 일을 시키면 그 일만 한다.", head)  # 11-30 L2
        self.assertTrue(head.endswith("'소유자 확인'은 되돌릴 수 있으면 권장 기본값대로, "
                                      "되돌릴 수 없는 것만 묻는다."), head)  # 소유자 결정 11-24: 묻고 멈추지 않게
        self.assertIn("2020-01-01(", fresh)
        self.assertIn("지났다", fresh)
        self.assertEqual(blank, "")
        self.assertGreater(read_log(log)[0]["acted"]["handoff_days"], 2000)

    def test_explain_shows_freshness(self):
        r = repo({"HANDOFF.md": "# Session Handoff (작성: 2020-01-01)\n"})
        self.assertIn("2020-01-01(", rules.explain(r, "이어서"))
        # 넣지 않을 때는 신선도를 세지 않는다(git을 부르지 않는다) — 기계 프롬프트·끄기·트리거 없음
        with mock.patch.object(rules, "safe_freshness", side_effect=AssertionError("넣지 않는데 셌다")):
            for p in ('<agent-message from="x">이어서', "세이브 고쳐줘"):
                self.assertNotIn("2020-01-01(", rules.explain(r, p), p)
            with mock.patch.dict(os.environ, {"BATON_HANDOFF_INJECT": "off"}):
                self.assertNotIn("2020-01-01(", rules.explain(r, "이어서"))


class ExplainIndexTest(unittest.TestCase):
    def test_explain_shows_index_size_and_why_not(self):
        r = repo({"CONCEPTS.md": MAP})
        out = rules.explain(r, "카메라 어디서 돌려?")
        self.assertRegex(out, r"개념 색인 넣는다 — [0-9,]+자·개념 2개")
        self.assertNotIn("이미 줄였다", out)
        self.assertIn("넣지 않는다 — 다른 세션", rules.explain(r, '<agent-message from="a">x'))
        with mock.patch.dict(os.environ, {"BATON_CONCEPT_INDEX": "off"}):
            self.assertIn("개념 색인 넣지 않는다 — BATON_CONCEPT_INDEX=off", rules.explain(r, "x"))
        self.assertIn("개념 색인 넣지 않는다 — 개념 지도(CONCEPTS.md)가 없다", rules.explain(repo({}), "x"))
        self.assertIn("넣을 개념이 없다", rules.explain(repo({"CONCEPTS.md": "# 빈 지도\n"}), "x"))

    def test_explain_counts_the_index_the_hook_injects(self):
        # 훅은 인계서가 가리키는 개념을 표시와 함께 앞에 둔다 — explain도 같은 색인을 센다(12-23)
        files = {"src/end%d.ts" % i: "" for i in range(1, 41)}
        big = "".join("## %d. 개념%d — 설명\n- **메타**: 상태=일치 · 파일=`src/end%d.ts`\n\n" % (i, i, i) for i in range(1, 41))
        for handoff in ("## 관련 파일·심볼\n- `src/end39.ts`\n## 남은 리스크와 다음 행동\n- `src/end40.ts` 고치기\n", ""):
            r = repo(dict(files, **{"CONCEPTS.md": big}, **({"HANDOFF.md": handoff} if handoff else {})))
            env = dict(os.environ, CLAUDE_PROJECT_DIR=r, BATON_LANG="ko", BATON_HANDOFF_POINTER="off", XDG_CACHE_HOME=os.path.join(r, "cache"),
                       BATON_LOG=os.path.join(r, "runs.jsonl"))
            p = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "카메라 어디서 돌려?", "session_id": "s1"}),
                               capture_output=True, text=True, env=env)
            index = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual("개념40 (인계서에 나옴)" in index, bool(handoff), index)
            self.assertIn(f"개념 색인 넣는다 — {len(index):,}자·", rules.explain(r, "카메라 어디서 돌려?"))

    def test_explain_says_when_the_index_was_shortened(self):
        # 상한에 맞춰 요약·파일을 뗀 것은 색인에 표시가 없다 — explain이 줄이지 않은 길이와 함께 알린다
        big = "".join("## %d. 개념%d — %s\n- **메타**: 상태=일치 · 파일=`src/a%d.py`,`src/b%d.py`,`src/c%d.py`\n\n"
                      % (i, i, "설명" * 20, i, i, i) for i in range(1, 21))
        src = {"src/%s%d.py" % (k, i): "" for i in range(1, 21) for k in "abc"}   # 색인은 저장소에 있는 파일만 보인다
        r = repo(dict(src, **{"CONCEPTS.md": big}))
        out = rules.explain(r, "x")
        m = re.search(r"개념 색인 넣는다 — ([0-9,]+)자·개념 20개.*상한 1,500자에 맞춰 이미 줄였다\(줄이지 않으면 ([0-9,]+)자\)", out)
        self.assertIsNotNone(m, out)
        self.assertLess(int(m.group(1).replace(",", "")), int(m.group(2).replace(",", "")))
        with mock.patch.dict(os.environ, {"BATON_LANG": "en"}):
            self.assertRegex(rules.explain(r, "x"),
                             r"Already shortened to fit the 1,500-char cap \([0-9,]+ chars unshortened\)")


class ReviewLowTest(unittest.TestCase):
    """PR #85 리뷰 LOW(12-04). 각 테스트는 c8623c7에서 실패했다."""

    def test_notice_says_concepts_were_left_out(self):  # A — 개념을 통째로 뺐으면 그렇게 말한다
        big = "".join("## %d. 개념%d — 설명\n- **메타**: 상태=일치 · 파일=`src/a%d.py`,`src/b%d.py`\n\n" % (i, i, i, i)
                      for i in range(1, 121))
        out = rules.explain(repo(dict({"src/%s%d.py" % (k, i): "" for i in range(1, 121) for k in "ab"}, **{"CONCEPTS.md": big})), "x")
        m = re.search(r"개념 색인 넣는다 — [0-9,]+자·개념 (\d+)개.*요약·파일을 떼고도 넘쳐 뒤쪽 개념 (\d+)개를 뺐다\(색인 끝 '… \2개 더'\)", out)
        self.assertIsNotNone(m, out)
        self.assertEqual(int(m.group(1)) + int(m.group(2)), 120)
        self.assertNotIn("뒤쪽 개념부터 요약·파일을 뗐다", out)
        with mock.patch.dict(os.environ, {"BATON_LANG": "en"}):
            self.assertRegex(rules.explain(repo({"CONCEPTS.md": big}), "x"), r"the last \d+ concepts left out \(the index ends with '… \d+ more'\)")

    def test_three_digit_concepts_are_counted(self):  # D — index_line의 '\d+\. ' 셈
        m = "".join("## %d. 개념%d\n" % (i, i) for i in range(101, 111))
        self.assertRegex(rules.explain(repo({"CONCEPTS.md": m}), "x"), r"개념 색인 넣는다 — [0-9,]+자·개념 10개")

    def test_ascii_alias_matches_whole_words_only(self):  # E — 'ui'가 build·quit에, 'api'가 rapid에 걸리지 않는다
        r = repo({"CONCEPTS.md": "## 1. 화면\n- **메타**: 상태=일치 · 별칭=UI, api, 저장 슬롯\n"})
        for p in ("build is broken", "quit 버튼", "rapid fix please"):
            self.assertEqual(rules.decide(r, p)["concepts"]["state"], "NO_MATCH", p)
        for p in ("the UI is slow", "UI가 느려", "api 고쳐", "저장 슬롯이 이상해"):
            self.assertEqual(rules.decide(r, p)["concepts"]["state"], "MATCHED", p)
        self.assertEqual(rules.decide(r, "ui_button 고쳐")["concepts"]["state"], "NO_MATCH")  # '_'도 낱말 글자다
        import compiler, candidates  # 조립기·개념 후보도 같은 규칙(concepts.alias_in)
        g = compiler.graph(r)
        self.assertEqual(compiler.concept_matches(g, "build is broken", []), [])
        self.assertEqual([x[0] for x in compiler.concept_matches(g, "the UI is slow", [])], ["1"])
        # 개념 후보: 그 개념 파일을 고친 턴의 프롬프트가 별칭으로 '이미 맞음'이면 별칭 관찰이 없다. 'build'는 'ui'로 맞지 않는다
        r2 = repo({"CONCEPTS.md": "## 1. 화면\n- **메타**: 상태=일치 · 파일=`src/view.ts` · 별칭=UI\n", "src/view.ts": "x\n"})
        obs = lambda p: candidates.build(r2, [{"day": d, "text": p, "files": {"src/view.ts"}} for d in ("2026-09-01", "2026-09-03")])
        self.assertEqual(obs("the UI is slow")["counts"]["alias_observed"], 0)
        self.assertGreater(obs("build is broken")["counts"]["alias_observed"], 0)


class EnglishRulesTest(unittest.TestCase):
    """BATON_LANG=en이면 explain과 신선도 한 줄이 영어다. 판단(decide)은 언어와 무관하다."""
    TODAY = FreshnessTest.TODAY

    def setUp(self):
        env = mock.patch.dict(os.environ, {"BATON_LANG": "en"}); env.start(); self.addCleanup(env.stop)

    def test_explain_in_english(self):
        r = repo({"HANDOFF.md": "# Session Handoff (written: 2020-01-01)\n", "CONCEPTS.md": MAP})
        out = rules.explain(r, "where were we? 세이브 고쳐줘")
        lines = out.splitlines()
        self.assertEqual(lines[0], f"[baton] Rule verdict (rules-v1) — repo {r}")
        self.assertEqual(lines[2], "handoff   MATCHED — injected (matched: where were we)")
        self.assertTrue(lines[3].startswith("          Could not count") or lines[3].startswith("          This handoff is as of 2020-01-01 ("), lines[3])
        self.assertIn("concepts  MATCHED — candidates: 1. 세이브", out)
        self.assertRegex(out, r"concept index  injected — [0-9,]+ chars, 2 concepts, once on the session's first human prompt")
        self.assertIn("task type MATCHED — debugging", out)
        self.assertIn("domain    UNCONFIGURED — not set by a person yet (not counted)", out)
        self.assertIn("handoff   MATCHED — but not injected: the prompt asks to confirm the handoff (matched: handoff)",
                      rules.explain(r, "confirm the handoff"))
        self.assertEqual(lines[-1], "domain    UNCONFIGURED — not set by a person yet (not counted)")  # 내부 용어 줄(Jev·compiler.py)로 끝나지 않는다
        self.assertNotRegex(out.replace("세이브", ""), "[가-힣]")  # 개념 이름 말고는 한국어가 없다
        self.assertIn("there is no HANDOFF.md to inject", rules.explain(repo({}), "where were we"))
        self.assertIn("no map (CONCEPTS.md missing or unreadable)", rules.explain(repo({}), "x"))
        self.assertIn("concept index  not injected — there is no concept map (CONCEPTS.md)", rules.explain(repo({}), "x"))
        m = rules.explain(r, '<agent-message from="x">where were we')
        self.assertIn("but not injected: the message came from another session or a task notification", m)
        self.assertIn("task type MACHINE — sent by another session or a task notification, so not counted", m)
        self.assertIn("handoff   NO_MATCH — not injected", rules.explain(r, "x"))
        with mock.patch.dict(os.environ, {"BATON_HANDOFF_INJECT": "off", "BATON_CONCEPT_INDEX": "off"}):
            off = rules.explain(r, "where were we")
        self.assertIn("but not injected because BATON_HANDOFF_INJECT=off", off)
        self.assertIn("concept index  not injected — BATON_CONCEPT_INDEX=off", off)
        with mock.patch.dict(os.environ, {"BATON_LANG": "ko"}):
            ko = rules.decide(r, "where were we? 세이브 고쳐줘")
        self.assertEqual(rules.decide(r, "where were we? 세이브 고쳐줘"), ko)  # 판단(로그에 남는 것)은 언어와 무관

    def test_freshness_lines_in_english(self):
        f = rules.handoff_freshness(repo({}), "# Session Handoff (written: 2026-10-01)\n", self.TODAY)
        self.assertEqual((f["written"], f["source"], f["days"]), ("2026-10-01", "header", 38))
        self.assertEqual(rules.freshness_line(f),
                         "[baton] This handoff is as of 2026-10-01 (38 days ago, date in its first line). Could not count the "
                         "commits since then (not a git repo, or git timed out or failed). 38 days have passed — first check "
                         "that the next step still holds.")
        today = rules.freshness_line(rules.handoff_freshness(repo({}), "# Session Handoff (written: 2026-11-08)\n", self.TODAY))
        self.assertIn("(today, date in its first line)", today)
        self.assertNotIn("have passed", today)
        one = dict(f, days=1, commits_after=1, unknown=[])
        self.assertIn("(1 day ago,", rules.freshness_line(one))
        self.assertIn("1 commit since then is not in it — start with `git log --oneline -1 -- .`.", rules.freshness_line(one))
        self.assertIn("No commits since then.", rules.freshness_line(dict(f, commits_after=0, unknown=[])))
        self.assertIn("It has uncommitted edits.", rules.freshness_line(dict(f, dirty=True, unknown=[])))
        bad = rules.handoff_freshness(repo({}), "# Session Handoff (written: 2026-13-45)\n", self.TODAY)
        self.assertIn("the date in the first lines (2026-13-45) is invalid", rules.freshness_line(bad))
        with mock.patch.object(rules.subprocess, "run") as run:
            g = rules.safe_freshness(repo({}), "# notes\n", deadline=0)
        run.assert_not_called()
        self.assertIn("no date in the first lines, and could not count the commits since then (hook time limit)",
                      rules.freshness_line(g))
        with mock.patch.object(rules, "handoff_freshness", side_effect=RuntimeError("x")):
            self.assertIn("freshness check failed (RuntimeError)", rules.freshness_line(rules.safe_freshness(repo({}), "x")))
        # 한국어 저장소 설정과 달리 명시한 언어가 이긴다 — 훅은 한 번 정한 언어를 둘 다에 넘긴다
        self.assertIn("첫 줄 작성일", rules.freshness_line(rules.handoff_freshness(repo({}), "# H (written: 2026-10-01)\n",
                                                                              self.TODAY, lang="ko"), "ko"))

    def test_explain_cli_follows_locale_when_unset(self):
        r = repo({"HANDOFF.md": "x"})
        base = {k: v for k, v in os.environ.items() if k not in ("BATON_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
        for loc, head in (("ko_KR.UTF-8", "[baton] 규칙 판단"), ("C.UTF-8", "[baton] Rule verdict")):
            p = subprocess.run([sys.executable, os.path.join(HERE, "rules.py"), "explain", "-", r], input="이어서",
                               capture_output=True, text=True, env=dict(base, LANG=loc))
            self.assertTrue(p.stdout.startswith(head), (loc, p.stdout[:80]))


class ObserveLogTest(unittest.TestCase):
    def run_hook(self, root, prompt, **env):
        log = os.path.join(root, "runs.jsonl")
        e = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG=log, XDG_CACHE_HOME=root, **env)  # 세션별 주입 기억도 실제 캐시에 안 쓴다
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": prompt, "session_id": "s1"}),
                           capture_output=True, text=True, env=e)
        return r, read_log(log)

    def test_logs_decision_and_what_was_acted(self):
        r, recs = self.run_hook(repo({"HANDOFF.md": "a\nb\n", "CONCEPTS.md": MAP}), "이어서 세이브 고쳐줘")
        self.assertIn("[baton] 아래는", r.stdout)
        self.assertEqual(len(recs), 1)
        rec = recs[0]
        self.assertEqual(rec["session_id"], "s1")
        self.assertEqual(rec["decision"]["handoff"]["state"], "MATCHED")
        self.assertEqual(rec["decision"]["concepts"]["candidates"], [{"num": "1", "name": "세이브"}])
        self.assertGreater(rec["acted"].pop("concept_index"), 0)  # 개념 색인은 기본 켬 — 세션 첫 프롬프트에 넣은 글자 수
        self.assertEqual(rec["acted"], {"handoff_lines": 2, "handoff_total": 2, "handoff_days": None,  # 작성일·git 없음 — 못 셈
                                        "handoff_commits_after": None, "handoff_skip": None, "handoff_delta": None,
                                        "concept": None, "concept_index_skip": None,
                                        "concept_index_focus": 0,  # 인계서가 파일을 가리키지 않는다
                                        "handoff_pointer": None, "handoff_due": None,
                                    "goal_shift": None, "goal_shift_skip": None})  # 개념 절 주입은 기본 끔 — 관찰만. 인계서 갱신 요청 없음
        self.assertNotIn("이어서 세이브 고쳐줘", json.dumps(rec, ensure_ascii=False))  # 프롬프트 원문은 남기지 않는다(맞은 규칙 어휘만)

    def test_log_is_private_and_surrogate_prompt_still_logged(self):
        root = repo({})
        r, recs = self.run_hook(root, "이어서 \ud800")
        self.assertEqual(len(recs), 1)
        self.assertEqual(oct(os.stat(os.path.join(root, "runs.jsonl")).st_mode & 0o777), "0o600")

    def test_observe_off_and_log_failure_do_not_change_output(self):
        root = repo({"HANDOFF.md": "a\n"})
        r1, recs = self.run_hook(root, "이어서", BATON_OBSERVE="off")
        self.assertEqual(recs, [])
        r2 = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서"}), capture_output=True, text=True,
                            env=dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG="/dev/null/x/runs.jsonl"))
        self.assertEqual((r2.returncode, r2.stdout), (0, r1.stdout))


if __name__ == "__main__":
    unittest.main()
