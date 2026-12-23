#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(__file__)
HOOK = os.path.join(HERE, "handoff-inject.py")
REPO = os.path.dirname(HERE)


_CFG = tempfile.TemporaryDirectory()  # 실제 설정 파일(~/.config/baton/config.json)을 읽지 않는다 — 훅 자식 프로세스도 이 환경을 물려받는다
_CFG_ENV = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": _CFG.name, "BATON_LANG": "ko"})  # 한국어 단언은 ko로 고정. 영어는 EnglishInjectTest


def setUpModule():
    _CFG_ENV.start()


def tearDownModule():
    _CFG_ENV.stop(); _CFG.cleanup()


class HandoffInjectTest(unittest.TestCase):
    def run_hook(self, root, prompt, extra_env=None, raw_stdin=None, **data):
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = root
        env["BATON_LOG"] = os.path.join(root, ".test-runs.jsonl")  # 실제 캐시에 쓰지 않는다
        env["XDG_CACHE_HOME"] = os.path.join(root, ".cache")  # 세션별 주입 기억도
        if extra_env:
            env.update(extra_env)
        stdin = raw_stdin if raw_stdin is not None else json.dumps(dict(data, prompt=prompt))
        r = subprocess.run(
            [sys.executable, HOOK],
            input=stdin,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        if r.stdout.strip():  # 넣을 것이 있으면 JSON 하나 — 테스트는 그 안의 맥락 텍스트를 본다
            out = json.loads(r.stdout)["hookSpecificOutput"]
            self.assertEqual(out["hookEventName"], "UserPromptSubmit")
            r.stdout = out["additionalContext"]
        return r

    def write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_handoff_injection_still_works(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            result = self.run_hook(root, "핸드오프 읽고 이어서 진행")
        self.assertEqual(result.returncode, 0)
        self.assertIn("HANDOFF.md의 전문", result.stdout)
        self.assertIn("다음 행동", result.stdout)

    def last_acted(self, root):
        with open(os.path.join(root, ".test-runs.jsonl"), encoding="utf-8") as f:
            return json.loads(f.read().splitlines()[-1])["acted"]

    def test_machine_prompts_get_nothing(self):
        # 11-18 실사용: 다른 세션 메시지 본문의 "handoff"·"인계"가 트리거에 걸려 인계서가 들어갔다
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            self.write(root, "CONCEPTS.md", "## 1. 엔딩 판정\n본문.\n")
            on = {"BATON_CONCEPT_INJECT": "on"}
            for p in ['<agent-message from="a3d1">\n[Subagent] HANDOFF 갱신, 엔딩 판정 이어서', "<task-notification>\n인계 엔딩 판정",
                      'Another Claude session sent a message:\n<agent-message from="a6f2">\n[Subagent hand-back] handoff 이어서']:
                r = self.run_hook(root, p, on, session_id="s1")
                self.assertEqual((r.returncode, r.stdout), (0, ""), p)
                self.assertEqual(self.last_acted(root)["handoff_skip"], "machine")
            r = self.run_hook(root, "다른 세션이 보낸 <agent-message>에 인계라고 써 있던데 이어서 해줘", session_id="s1")
            self.assertIn("다음 행동", r.stdout)  # 사람이 그 태그를 말한 것은 막지 않는다
            self.assertIsNone(self.last_acted(root)["handoff_skip"])

    def test_confirm_prompt_gets_no_handoff(self):
        # PR #71 검토: "인계서 확정"은 트리거에 걸려 전문·"이어서 진행" 머리말·초안 줄이 같이 들어갔다 — 확정은 그대로 커밋만 한다
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            for i, p in enumerate(["인계서 확정", "handoff 확정해줘", "인계서를 확정해 줘"]):
                r = self.run_hook(root, p, session_id=f"c{i}")
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), p)
                self.assertEqual(self.last_acted(root)["handoff_skip"], "confirm")
            r = self.run_hook(root, "이어서", session_id="c9")  # 평범한 "이어서"는 그대로 넣는다
            self.assertIn("다음 행동", r.stdout)
            self.assertIsNone(self.last_acted(root)["handoff_skip"])

    def test_unreadable_handoff_is_skipped_without_traceback(self):
        # 11-25 실사용: macOS ~/Documents 접근이 잠깐 막혀 open이 PermissionError — traceback, exit 1이었다
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_inject_hook", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            with mock.patch("builtins.open", side_effect=PermissionError("막힘")):  # root로 돌려도 막히게 프로세스 안에서
                self.assertEqual(hook.inject_handoff(root, "이어서", {}), ("", None, "unreadable"))
            p = os.path.join(root, "HANDOFF.md")
            os.chmod(p, 0)
            if not os.access(p, os.R_OK):  # 실제 훅 프로세스로도(root는 권한을 무시해 이 부분을 못 본다)
                r = self.run_hook(root, "이어서 해줘", session_id="s1")
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
                self.assertEqual(self.last_acted(root)["handoff_skip"], "unreadable")

    def test_same_session_gets_same_handoff_once(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            first = self.run_hook(root, "핸드오프 읽고 이어서", session_id="s1")
            again = self.run_hook(root, "인계서대로 이어서", session_id="s1")
            other = self.run_hook(root, "이어서", session_id="s2")
            no_id = [self.run_hook(root, "이어서") for _ in range(2)]  # 세션 id가 없으면 예전처럼 매번 넣는다
            self.assertIn("다음 행동", first.stdout)
            self.assertEqual((again.returncode, again.stdout), (0, ""))
            self.assertIn("다음 행동", other.stdout)
            self.assertTrue(all("다음 행동" in r.stdout for r in no_id))
            self.write(root, "HANDOFF.md", "새 다음 행동\n")
            changed = self.run_hook(root, "이어서", session_id="s1")
            self.assertIn("새 다음 행동", changed.stdout)  # 파일이 바뀌면 다시 넣는다
            self.run_hook(root, "이어서", session_id="s1")
            self.assertEqual(self.last_acted(root)["handoff_skip"], "already")
            seen = os.path.join(root, ".cache", "baton", "injected")
            self.assertEqual({oct(os.stat(os.path.join(seen, n)).st_mode & 0o777) for n in os.listdir(seen)}, {"0o600"})

    BASE = "# 인계서\n\n## 확인된 사실\n" + "".join(f"- 사실 {i}번은 그대로다\n" for i in range(12)) + "\n## 다음 행동\n- 출시\n- 정리\n"

    def session(self, root, sid="s1"):
        tr = os.path.join(root, sid + ".jsonl")
        self.write(root, sid + ".jsonl", '{"type":"user"}\n')
        return {"session_id": sid, "transcript_path": tr}

    def test_changed_handoff_in_same_session_gets_changed_lines_only(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.session(root)
            self.write(root, "HANDOFF.md", self.BASE)
            self.assertIn("HANDOFF.md의 전문", self.run_hook(root, "이어서", **d).stdout)
            self.write(root, "HANDOFF.md", self.BASE.replace("- 출시\n", "- 출시 끝\n- 새 일\n"))
            out = self.run_hook(root, "이어서", **d).stdout
            self.assertIn("바뀐 줄만", out)
            self.assertNotIn("HANDOFF.md의 전문", out)
            self.assertEqual(out.split("\n\n", 1)[1], "## 다음 행동\n- - 출시\n+ - 출시 끝\n+ - 새 일\n")  # 절 제목 + 지운 줄 + 더한 줄만
            acted = self.last_acted(root)
            self.assertEqual((acted["handoff_delta"], acted["handoff_lines"], acted["handoff_skip"]), (len(out), 3, None))
            self.assertEqual(self.run_hook(root, "이어서", **d).stdout, "")  # 바뀐 줄을 넣은 뒤 같은 내용은 다시 안 넣는다
            # 두 번째 변경은 첫 변경 뒤의 글과 견준다 — 이미 알린 줄을 또 넣지 않는다. 앞의 그대로인 줄 하나가 자리를 알린다
            self.write(root, "HANDOFF.md", self.BASE.replace("- 출시\n", "- 출시 끝\n- 새 일\n").replace("- 정리\n", ""))
            out = self.run_hook(root, "이어서", **d).stdout
            self.assertEqual(out.split("\n\n", 1)[1], "## 다음 행동\n  - 새 일\n- - 정리\n")
            # 다른 대화는 전문을 받는다
            self.assertIn("HANDOFF.md의 전문", self.run_hook(root, "이어서", **self.session(root, "s2")).stdout)
            self.assertIsNone(self.last_acted(root)["handoff_delta"])

    def test_blank_line_and_trailing_space_changes_inject_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.session(root)
            self.write(root, "HANDOFF.md", self.BASE)
            self.run_hook(root, "이어서", **d)
            self.write(root, "HANDOFF.md", self.BASE.replace("- 출시\n", "- 출시  \n\n") + "\n")
            self.assertEqual(self.run_hook(root, "이어서", **d).stdout, "")
            self.assertEqual(self.last_acted(root)["handoff_skip"], "already")

    def test_changed_handoff_goes_in_whole_when_changed_lines_would_mislead(self):
        small = self.BASE.replace("- 출시\n", "- 출시 끝\n")

        def second(root, first, changed, d=None, between=None):
            d = d or self.session(root)
            self.write(root, "HANDOFF.md", first)
            self.run_hook(root, "이어서", **d)
            if between:
                between(d)
            self.write(root, "HANDOFF.md", changed)
            return self.run_hook(root, "이어서", **d).stdout

        def whole(out):
            self.assertIn("HANDOFF.md의 전문", out)
            self.assertNotIn("바뀐 줄만", out)

        with tempfile.TemporaryDirectory() as root:  # 대조: 같은 작은 변경이 보통은 바뀐 줄만으로 간다
            self.assertIn("바뀐 줄만", second(root, self.BASE, small))
        with tempfile.TemporaryDirectory() as root:  # 압축 뒤: 앞서 넣은 글이 요약 속으로 사라졌다
            def compact(d):
                with open(d["transcript_path"], "a", encoding="utf-8") as f:
                    f.write('{"type":"system","subtype":"compact_boundary","content":"Conversation compacted"}\n')
            out = second(root, self.BASE, small, between=compact)
            whole(out)
            self.assertIn("사실 3번은 그대로다", out)
        with tempfile.TemporaryDirectory() as root:  # 세션 기록 경로가 없다 — 압축을 확인할 수 없다
            whole(second(root, self.BASE, small, d={"session_id": "s1"}))
        with tempfile.TemporaryDirectory() as root:  # 세션 기록이 사라졌다
            whole(second(root, self.BASE, small, between=lambda d: os.remove(d["transcript_path"])))
        with tempfile.TemporaryDirectory() as root:  # 줄 순서만 바뀜 — `+`·`-`가 같은 줄이라 그대로로 읽힌다
            whole(second(root, self.BASE, self.BASE.replace("- 출시\n- 정리\n", "- 정리\n- 출시\n")))
        with tempfile.TemporaryDirectory() as root:  # 옛 판이 남긴 기억(글 없음)
            def forget(d):
                seen = os.path.join(root, ".cache", "baton", "injected")
                p = os.path.join(seen, os.listdir(seen)[0])
                with open(p, encoding="utf-8") as f:
                    m = json.load(f)
                self.assertEqual(m.pop("text"), self.BASE)
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(m, f)
            whole(second(root, self.BASE, small, between=forget))
        with tempfile.TemporaryDirectory() as root:  # 앞서 잘려 들어감 — AI가 못 본 줄이 "그대로"로 남으면 안 된다
            long = self.BASE + "".join(f"- 긴 줄 {i} " + "가" * 60 + "\n" for i in range(250))
            self.write(root, "HANDOFF.md", long)
            d = self.session(root)
            self.assertIn("줄까지만 넣었다", self.run_hook(root, "이어서", **d).stdout)
            self.write(root, "HANDOFF.md", long.replace("- 출시\n", "- 출시 끝\n"))
            whole(self.run_hook(root, "이어서", **d).stdout)
        with tempfile.TemporaryDirectory() as root:  # 바뀌면서 상한(200줄)을 넘었다 — 전문 쪽이 자르고 알린다
            out = second(root, self.BASE, self.BASE + "\n" * 150 + "- 끝\n" + "\n" * 50)
            whole(out)
            self.assertIn("줄까지만 넣었다", out)
        with tempfile.TemporaryDirectory() as root:  # 영어 저장소
            en = "# Handoff\n\n## Facts\n" + "".join(f"- fact {i} stays the same\n" for i in range(12)) + "\n## Next\n- ship\n"
            d = self.session(root)
            self.write(root, "HANDOFF.md", en)
            self.run_hook(root, "continue the handoff", {"BATON_LANG": "en"}, **d)
            self.write(root, "HANDOFF.md", en.replace("- ship\n", "- shipped\n"))
            out = self.run_hook(root, "continue the handoff", {"BATON_LANG": "en"}, **d).stdout
            self.assertIn("only the changed lines", out)
            self.assertNotIn("fact 3", out)

    def test_changed_lines_limits(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_inject_delta", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        new = self.BASE.replace("- 출시\n", "- 출시 끝\n")
        with tempfile.NamedTemporaryFile() as tr, mock.patch.object(hook, "compacted_since", return_value=False):
            d = {"transcript_path": tr.name}
            with mock.patch.object(hook, "read_seen", return_value=("p", {"text": self.BASE, "offset": 0})):
                out, n = hook.handoff_delta(d, new, "ko", hook.LIMIT_CHARS)
                self.assertEqual(n, 2)
                self.assertIsNone(hook.handoff_delta(d, new, "ko", len(out) - 1))  # 훅 출력 상한에 안 들어가면 전문 쪽(거기서 잘라 넣는다)
                self.assertEqual(hook.handoff_delta(d, self.BASE + "\n", "ko", hook.LIMIT_CHARS), ("", 0))
            for seen in ({"text": 3, "offset": 0}, {"text": self.BASE}, {"text": self.BASE, "offset": "x"}):  # 깨진 기억은 전문 쪽
                with mock.patch.object(hook, "read_seen", return_value=("p", seen)), tempfile.TemporaryDirectory() as root:
                    self.write(root, "HANDOFF.md", new)
                    text, h, skip = hook.inject_handoff(root, "이어서", d)
                    self.assertIn("HANDOFF.md의 전문", text)
                    self.assertIsNone(h.get("delta"))
            # 절 제목은 새 글의 것을 쓴다(제목이 바뀐 절 아래의 변경)
            renamed = self.BASE.replace("## 확인된 사실", "## 확인한 사실").replace("- 사실 11번은 그대로다", "- 사실 11번이 바뀌었다")
            self.assertIn("## 확인한 사실", hook.changed_lines(self.BASE, renamed)[0].split("\n"))
            self.assertNotIn("## 확인된 사실", hook.changed_lines(self.BASE, renamed)[0].split("\n"))
            # 문턱: 바뀐 줄(표시·자리 줄 포함)이 새 글의 절반을 넘으면 전문
            old = "## 절\n" + "".join(f"- {i:03d} " + "가" * 20 + "\n" for i in range(20))
            for k, small in ((4, True), (5, False)):
                changed = old.replace("가", "나", 20 * k)
                body, _ = hook.changed_lines(old, changed)
                self.assertEqual(len(body) <= hook.DELTA_MAX_RATIO * len(changed), small)
                with mock.patch.object(hook, "read_seen", return_value=("p", {"text": old, "offset": 0})):
                    self.assertEqual(hook.handoff_delta(d, changed, "ko", hook.LIMIT_CHARS) is not None, small)

    def test_reinjects_after_compaction_only(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            tr = os.path.join(root, "t.jsonl")
            self.write(root, "t.jsonl", '{"type":"user"}\n')
            d = {"session_id": "s1", "transcript_path": tr}
            self.assertIn("다음 행동", self.run_hook(root, "이어서", **d).stdout)
            with open(tr, "a", encoding="utf-8") as f:  # 인계서 본문에 그 말이 있어도(JSON 안이라 따옴표가 이스케이프된다) 압축이 아니다
                f.write(json.dumps({"type": "user", "message": {"content": '"subtype":"compact_boundary"'}}) + "\n")
            self.assertEqual(self.run_hook(root, "이어서", **d).stdout, "")
            with open(tr, "a", encoding="utf-8") as f:
                f.write('{"type":"system","subtype":"compact_boundary","content":"Conversation compacted"}\n')
            self.assertIn("다음 행동", self.run_hook(root, "이어서", **d).stdout)
            self.assertEqual(self.run_hook(root, "이어서", **d).stdout, "")  # 압축 뒤 다시 넣었으면 그 시점부터 다시 센다
            with open(tr, "a", encoding="utf-8") as f:  # Codex 세션 기록의 압축 줄
                f.write('{"timestamp":"t","ordinal":9,"type":"compacted","payload":{}}\n')
            self.assertIn("다음 행동", self.run_hook(root, "이어서", **d).stdout)
            self.write(root, "t.jsonl", "{}\n")  # 기록이 줄었다 — 다시 쓰였으니 확인 못 함, 넣는 쪽
            self.assertIn("다음 행동", self.run_hook(root, "이어서", **d).stdout)
            gone = dict(d, transcript_path=os.path.join(root, "없음.jsonl"))
            self.assertEqual(self.run_hook(root, "이어서", **gone).stdout, "")  # 기록을 못 읽으면 또 넣지 않는 쪽

    def test_old_session_memories_are_pruned_and_bad_memory_fails_open(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            seen = os.path.join(root, ".cache", "baton", "injected")
            self.write(root, ".cache/baton/injected/old.json", "{}")
            os.utime(os.path.join(seen, "old.json"), (0, 0))
            self.run_hook(root, "이어서", session_id="s0")
            self.run_hook(root, "이어서", session_id="s1")
            self.assertNotIn("old.json", os.listdir(seen))
            self.assertEqual(self.run_hook(root, "이어서", session_id="s0").stdout, "")  # 다른 세션의 최근 기억은 남는다
            for name in os.listdir(seen):
                self.write(root, os.path.join(".cache/baton/injected", name), "{깨진")
            self.assertIn("다음 행동", self.run_hook(root, "이어서", session_id="s1").stdout)

    def test_freshness_only_when_injected(self):
        # 신선도는 git을 최대 3초 부른다 — machine·already로 건너뛸 때는 세지 않고, 로그도 null
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "# Session Handoff (작성: 2020-01-01)\n다음 행동\n")
            first = self.run_hook(root, "이어서", session_id="s1")
            self.assertIn("2020-01-01(", first.stdout.splitlines()[1])
            acted = self.last_acted(root)
            self.assertGreater(acted["handoff_days"], 2000)
            self.assertIsNone(acted["handoff_commits_after"])  # git 저장소가 아니다 — 못 셈
            for p in ("이어서", '<agent-message from="a">이어서'):
                self.assertEqual(self.run_hook(root, p, session_id="s1").stdout, "")
                acted = self.last_acted(root)
                self.assertIn(acted["handoff_skip"], ("already", "machine"))
                self.assertEqual((acted["handoff_days"], acted["handoff_commits_after"]), (None, None))
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            with mock.patch.object(hook.rules, "safe_freshness", side_effect=AssertionError("건너뛰는데 셌다")):
                self.assertEqual(hook.inject_handoff(root, "이어서", {}, machine=True), ("", None, "machine"))
                with mock.patch.object(hook, "already_injected", return_value=True):
                    self.assertEqual(hook.inject_handoff(root, "이어서", {}), ("", None, "already"))

    def slow_git_repo(self, root, sleep):
        """HANDOFF.md를 커밋한 저장소와, 부를 때마다 sleep초 쉬고 진짜 git을 부르는 가짜 git 폴더."""
        import shutil
        real = shutil.which("git")
        if not real or not shutil.which("bash"):
            self.skipTest("git·bash 필요")
        repo = os.path.join(root, "repo")
        self.write(repo, "HANDOFF.md", "# Session Handoff (작성: 2020-01-01)\n다음 행동\n")
        for args in (["init", "-q"], ["add", "HANDOFF.md"], ["commit", "-qm", "h"]):
            subprocess.run([real, "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True)
        self.write(root, "bin/git", f'#!/bin/bash\nsleep {sleep}\nexec "{real}" "$@"\n')
        os.chmod(os.path.join(root, "bin", "git"), 0o755)
        return repo, os.path.join(root, "bin")

    def test_freshness_stops_at_hook_deadline(self):
        # 훅 시한(시작 + HOOK_DEADLINE)이 거의 다 됐으면 신선도는 남은 만큼만 쓰고, 못 셌다고 적고 인계서는 넣는다
        import importlib.util, time
        spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as root:
            repo, bin_dir = self.slow_git_repo(root, 5)
            with mock.patch.dict(os.environ, {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")}):
                t = time.monotonic()
                out, h, skip = hook.inject_handoff(repo, "이어서", {}, hook_deadline=time.monotonic() + 0.4)
                took = time.monotonic() - t
        self.assertLess(took, 1.5)  # 시한이 없으면 git 하나에 5초를 기다렸다
        self.assertIsNone(skip)
        self.assertIn("다음 행동", out)
        self.assertIn("못 셌다", out.splitlines()[1])
        self.assertIsNone(h["commits_after"])

    def test_slow_git_hook_stays_under_timeout(self):
        # Codex(CLAUDE_PROJECT_DIR 없음)·설정에 저장소 절 — repo_root·repo_key·신선도가 모두 git을 부르는 가장 긴 길
        import time
        with tempfile.TemporaryDirectory() as root:
            repo, bin_dir = self.slow_git_repo(root, 1)
            self.write(root, "cfg/baton/config.json", json.dumps({"repos": {"/elsewhere": {}}}))
            env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
            env.update(PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""), XDG_CONFIG_HOME=os.path.join(root, "cfg"),
                       XDG_CACHE_HOME=os.path.join(root, "cache"), BATON_LOG=os.path.join(root, "runs.jsonl"))
            t = time.monotonic()
            r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서", "session_id": "s1"}),
                               capture_output=True, text=True, cwd=repo, env=env)
            took = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(took, 9.5)
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("다음 행동", ctx)
        self.assertIn("2020-01-01(", ctx.splitlines()[1])

    def test_compacted_since_edges(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "t.jsonl")
            with open(path, "wb") as f:
                f.write(b"x" * 100)
            self.assertFalse(hook.compacted_since(path, 0))
            self.assertTrue(hook.compacted_since(path, -5))  # 깨진 기억은 넣는 쪽
            self.assertTrue(hook.compacted_since(path, 200))  # 기록이 줄었다
            with mock.patch.object(hook, "SEEN_SCAN_MAX", 50):
                self.assertTrue(hook.compacted_since(path, 0))  # 너무 많이 자랐으면 읽지 않고 넣는다
            self.assertFalse(hook.compacted_since(None, 0))  # 기록 경로가 없으면 같은 내용을 또 넣지 않는다

    def test_concept_injection_is_opt_in(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", "## 1. 엔딩 판정\n현재 빌드 기준.\n")
            result = self.run_hook(root, "엔딩 판정 확인", session_id="s1")  # 색인은 세션 기억을 쓸 수 있을 때만
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("현재 빌드 기준.", result.stdout)  # 개념 절은 넣지 않는다 — 기본 켬인 색인 한 줄만
        self.assertIn("1. 엔딩 판정", result.stdout)

    def test_concept_injection_matches_one_full_root_section(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(
                root,
                "CONCEPTS.md",
                "## 1. 엔딩 판정\n현재 빌드 기준.\n\n## 2. 저장 슬롯\n다른 절.\n",
            )
            result = self.run_hook(root, "엔딩 판정 확인", {"BATON_CONCEPT_INJECT": "on"})
        self.assertEqual(result.returncode, 0)
        self.assertIn("CONCEPTS.md에서 프롬프트와 맞은 개념 한 절", result.stdout)
        self.assertIn("## 1. 엔딩 판정", result.stdout)
        self.assertIn("현재 빌드 기준.", result.stdout)
        self.assertNotIn("## 2. 저장 슬롯", result.stdout)
        self.assertIn("실제 동작은 필요한 경우 코드로 확인한다", result.stdout)

    @unittest.skipUnless(os.path.isfile(os.path.join(REPO, ".data", "snapshots", "game-map", "CONCEPTS.md")),
                         "실험 스냅샷(.data/, gitignore)은 소유자 로컬에만 있다")
    def test_real_snapshot_prompt_matches_title_word_before_em_dash(self):
        root = os.path.join(REPO, ".data", "snapshots", "game-map")
        prompt = "GAME-GUIDE.md의 엔딩 설명이 최신 결정과 맞는지 확인하고, 안 맞으면 고쳐줘."
        result = self.run_hook(root, prompt, {"BATON_CONCEPT_INJECT": "on"})
        self.assertEqual(result.returncode, 0)
        self.assertIn("## 1. 엔딩 판정 — 무엇이 결말을 가르는가", result.stdout)
        self.assertIn("GAME-GUIDE.md", result.stdout)
        self.assertNotIn("## 2. 방·챕터 구조", result.stdout)

    def test_concept_injection_uses_docs_concepts_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "docs/CONCEPTS.md", "## 1. 생각 연결\n문서 아래 지도.\n")
            result = self.run_hook(root, "생각 연결", {"BATON_CONCEPT_INJECT": "on"})
        self.assertEqual(result.returncode, 0)
        self.assertIn("docs/CONCEPTS.md", result.stdout)
        self.assertIn("## 1. 생각 연결", result.stdout)

    def test_ambiguous_concept_matches_are_skipped(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(
                root,
                "CONCEPTS.md",
                "## 1. 엔딩 판정\n첫 절.\n\n## 2. 엔딩 판정 규칙\n둘째 절.\n",
            )
            result = self.run_hook(root, "엔딩 판정 확인", {"BATON_CONCEPT_INJECT": "on", "BATON_CONCEPT_INDEX": "off"})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_oversized_concept_section_is_not_truncated(self):
        with tempfile.TemporaryDirectory() as root:
            long_body = "긴문장 " * 500
            self.write(root, "CONCEPTS.md", "## 1. 엔딩 판정\n" + long_body + "\n")
            result = self.run_hook(root, "엔딩 판정 확인", {"BATON_CONCEPT_INJECT": "on", "BATON_CONCEPT_INDEX": "off"})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_malformed_json_and_non_string_prompt_fail_soft(self):
        with tempfile.TemporaryDirectory() as root:
            bad = self.run_hook(root, "", {"BATON_CONCEPT_INJECT": "on"}, raw_stdin="{")
            non_string = self.run_hook(root, "", {"BATON_CONCEPT_INJECT": "on"}, raw_stdin=json.dumps({"prompt": 123}))
        self.assertEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, "")
        self.assertEqual(non_string.returncode, 0)
        self.assertEqual(non_string.stdout, "")


class ConceptIndexHookTest(unittest.TestCase):
    """개념 색인: 세션의 첫 사람 프롬프트에 한 번, 압축 뒤 다시. 인계서와 따로 기억한다."""
    run_hook, write, last_acted = HandoffInjectTest.run_hook, HandoffInjectTest.write, HandoffInjectTest.last_acted
    MAP = "## 1. 엔딩 판정\n- **메타**: 상태=일치 · 파일=`src/end.ts`\n\n## 2. 저장 슬롯\n- **메타**: 상태=일치 · 파일=`src/save.ts`\n"
    INDEX_HEAD = "[baton] 이 저장소 개념 지도(CONCEPTS.md) 색인이다."

    def test_first_human_prompt_only_then_after_compaction(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "src/save.ts", "")  # 색인은 저장소에 있는 파일만 보인다
            tr = os.path.join(root, "t.jsonl")
            self.write(root, "t.jsonl", '{"type":"user"}\n')
            d = {"session_id": "s1", "transcript_path": tr}
            r = self.run_hook(root, '<agent-message from="a">작업 끝', **d)
            self.assertEqual(r.stdout, "")
            self.assertEqual((self.last_acted(root)["concept_index"], self.last_acted(root)["concept_index_skip"]), (None, "machine"))
            first = self.run_hook(root, "세이브 어디서 해?", **d)
            self.assertTrue(first.stdout.startswith(self.INDEX_HEAD), first.stdout)
            self.assertIn("2. 저장 슬롯 · 파일: src/save.ts", first.stdout)
            self.assertEqual(self.last_acted(root)["concept_index"], len(first.stdout))
            again = self.run_hook(root, "엔딩은?", **d)
            self.assertEqual(again.stdout, "")
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "already")
            self.assertIn(self.INDEX_HEAD, self.run_hook(root, "엔딩은?", session_id="s2").stdout)  # 다른 세션은 따로
            with open(tr, "a", encoding="utf-8") as f:
                f.write('{"type":"system","subtype":"compact_boundary"}\n')
            self.assertIn(self.INDEX_HEAD, self.run_hook(root, "엔딩은?", **d).stdout)
            self.assertEqual(self.run_hook(root, "엔딩은?", **d).stdout, "")

    def test_handoff_and_index_are_remembered_separately(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "HANDOFF.md", "다음 행동\n")
            first = self.run_hook(root, "이어서", session_id="s1").stdout
            self.assertIn("다음 행동", first)
            self.assertLess(first.index("다음 행동"), first.index(self.INDEX_HEAD))  # 인계서 뒤에 색인
            self.assertEqual(self.run_hook(root, "이어서", session_id="s1").stdout, "")
            self.write(root, "HANDOFF.md", "새 다음 행동\n")
            changed = self.run_hook(root, "이어서", session_id="s1").stdout
            self.assertIn("새 다음 행동", changed)
            self.assertNotIn(self.INDEX_HEAD, changed)  # 인계서가 바뀌어도 색인은 세션에 한 번
        with tempfile.TemporaryDirectory() as root:  # 색인을 먼저 넣고, 나중 프롬프트에서 인계서
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "HANDOFF.md", "다음 행동\n")
            self.assertNotIn("다음 행동", self.run_hook(root, "세이브 고쳐줘", session_id="s1").stdout)
            later = self.run_hook(root, "이어서", session_id="s1").stdout
            self.assertIn("다음 행동", later)
            self.assertNotIn(self.INDEX_HEAD, later)

    def test_index_follows_output_language(self):  # 색인 머리말·항목 낱말도 BATON_LANG을 따른다(지도 언어와 무관)
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "src/save.ts", "")
            en = self.run_hook(root, "fix the save slot", {"BATON_LANG": "en"}, session_id="s-en").stdout
            self.assertTrue(en.startswith("[baton] Index of this repo's concept map (CONCEPTS.md)."), en)
            self.assertIn("files: src/save.ts", en)
            self.assertNotIn(self.INDEX_HEAD, en)
            ko = self.run_hook(root, "세이브 어디서 해?", {"BATON_LANG": "ko"}, session_id="s-ko").stdout
            self.assertTrue(ko.startswith(self.INDEX_HEAD), ko)

    def test_handoff_files_put_their_concept_first(self):
        # 인계서가 길을 이끈다(12-18) — 인계서가 짚은 파일이 든 개념을 색인 앞에, 표시와 함께. 전문을 안 넣는 프롬프트에도
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "src/end.ts", "")
            self.write(root, "src/save.ts", "")
            self.write(root, "HANDOFF.md", "# 인계\n다음 행동: `src/save.ts`의 슬롯 수를 고친다\n")
            for prompt, sid in (("이어서", "s1"), ("세이브 어디서 해?", "s2")):
                out = self.run_hook(root, prompt, session_id=sid).stdout
                self.assertLess(out.index("2. 저장 슬롯 (인계서에 나옴) · 파일: src/save.ts\n"), out.index("1. 엔딩 판정"), out)
                self.assertEqual(self.last_acted(root)["concept_index_focus"], 1)
            # 양식대로 쓴 인계서는 관련 파일·다음 행동 절만 본다 — 지난 사실에 나온 파일은 갈 길이 아니다
            self.write(root, "HANDOFF.md", "# 인계\n## 확인된 사실과 결정\n- [V] `src/end.ts` 고침\n"
                                           "## 남은 리스크와 다음 행동\n- `src/save.ts` 슬롯 수\n")
            out = self.run_hook(root, "세이브 어디서 해?", session_id="s4").stdout
            self.assertIn("2. 저장 슬롯 (인계서에 나옴)", out)
            self.assertIn("1. 엔딩 판정 · 파일", out)
            self.write(root, "CONCEPTS.md", self.MAP.replace("## 2. 저장 슬롯", "## 2. 저장 슬롯 — 슬롯 셋"))  # 요약 뒤 표시도 센다
            self.run_hook(root, "세이브 어디서 해?", session_id="s6")
            self.assertEqual(self.last_acted(root)["concept_index_focus"], 1)
            self.write(root, "CONCEPTS.md", self.MAP)
            # 검토(12-18): 다음 행동을 목록 아닌 글로 써도 그 절만 본다 — 본문 전체로 넘어가 지난 사실을 짚지 않는다
            self.write(root, "HANDOFF.md", "# 인계\n## 확인된 사실과 결정\n- [V] `src/end.ts` 고침\n"
                                           "## 관련 파일·심볼\n- 없음\n## 남은 리스크와 다음 행동\n다음은 `src/save.ts` 슬롯 수.\n")
            out = self.run_hook(root, "세이브 어디서 해?", session_id="s5").stdout
            self.assertIn("2. 저장 슬롯 (인계서에 나옴)", out)
            self.assertIn("1. 엔딩 판정 · 파일", out)
            os.remove(os.path.join(root, "HANDOFF.md"))
            out = self.run_hook(root, "세이브 어디서 해?", session_id="s3").stdout
            self.assertLess(out.index("1. 엔딩 판정"), out.index("2. 저장 슬롯 · 파일"))  # 인계서가 없으면 지도 순서
            self.assertEqual(self.last_acted(root)["concept_index_focus"], 0)

    def test_gone_files_are_not_sent(self):
        # 실사용(12-18): 지도가 이미 없어진 파일을 가리켰다 — AI를 없는 파일로 보내지 않고, 그 개념에 표시만 남긴다
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "src/end.ts", "")
            out = self.run_hook(root, "세이브 어디서 해?", session_id="s1").stdout
            self.assertIn("1. 엔딩 판정 · 파일: src/end.ts\n", out)
            self.assertIn("2. 저장 슬롯 (없는 파일 1개)\n", out)
            self.assertNotIn("src/save.ts", out)
        with tempfile.TemporaryDirectory() as root:  # docs/ 아래 지도도 경로는 저장소 루트 기준
            self.write(root, "docs/CONCEPTS.md", self.MAP)
            self.write(root, "src/end.ts", "")
            self.write(root, "src/save.ts", "")
            out = self.run_hook(root, "세이브 어디서 해?", session_id="s1").stdout
            self.assertIn("2. 저장 슬롯 · 파일: src/save.ts\n", out)
            self.assertNotIn("없는 파일", out)

    def test_paths_resolve_from_git_top_even_when_the_project_dir_is_a_subfolder(self):
        # 검토(12-18): CLAUDE_PROJECT_DIR가 모노레포의 하위 폴더면 그 폴더를 기준으로 봐서 있는 파일을 모두 '없는 파일'로 셌다.
        # 지도 경로는 git 최상위 기준이다(lib/fresh.sh·check.sh와 같다)
        with tempfile.TemporaryDirectory() as top:
            subprocess.run(["git", "init", "-q", top], check=True)
            app = os.path.join(top, "app")
            self.write(app, "CONCEPTS.md", "## 1. 저장 슬롯\n- **메타**: 상태=일치 · 파일=`app/src/save.ts`\n")
            self.write(app, "src/save.ts", "")
            out = self.run_hook(app, "세이브 어디서 해?", session_id="s1").stdout
            self.assertIn("1. 저장 슬롯 · 파일: app/src/save.ts\n", out)
            self.assertNotIn("없는 파일", out)
            self.write(top, "CONCEPTS.md", "## 1. 카메라\n- **메타**: 상태=일치 · 파일=`app/src/save.ts`\n")
            self.write(top, "web/x", "")
            self.assertIn("1. 카메라", self.run_hook(os.path.join(top, "web"), "세이브", session_id="s2").stdout)  # 12-23: 최상위 지도도 찾는다
            self.assertIn("1. 저장 슬롯", self.run_hook(app, "세이브", session_id="s3").stdout)  # 연 폴더에 둔 지도가 먼저다

    def test_off_switch_and_no_map(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(self.run_hook(root, "세이브", session_id="s1").stdout, "")
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "no_map")
            self.write(root, "CONCEPTS.md", self.MAP)
            self.assertEqual(self.run_hook(root, "세이브", {"BATON_CONCEPT_INDEX": "off"}, session_id="s1").stdout, "")
            self.assertEqual((self.last_acted(root)["concept_index"], self.last_acted(root)["concept_index_skip"]), (None, "off"))
            self.write(root, "cfg/baton/config.json", json.dumps({"global": {"BATON_CONCEPT_INDEX": "off"}}))
            self.assertEqual(self.run_hook(root, "세이브", {"XDG_CONFIG_HOME": os.path.join(root, "cfg")}, session_id="s1").stdout, "")
            self.assertIn(self.INDEX_HEAD, self.run_hook(root, "세이브", session_id="s1").stdout)  # 끈 동안은 기억하지 않는다
            self.write(root, "CONCEPTS.md", "# 빈 지도\n")
            self.assertEqual(self.run_hook(root, "세이브", session_id="s9").stdout, "")
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "empty")

    def test_no_memory_means_no_index_but_handoff_still_goes_in(self):
        # 기억을 못 쓰면 색인은 매 프롬프트가 아니라 아예 안 넣는다 — 인계서는 예전처럼 넣는다
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "CONCEPTS.md", self.MAP)
            self.write(root, "HANDOFF.md", "다음 행동\n")
            r = self.run_hook(root, "이어서")  # 세션 id 없음
            self.assertIn("다음 행동", r.stdout)
            self.assertNotIn(self.INDEX_HEAD, r.stdout)
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "no_memory")
            self.write(root, "cachefile", "x")  # 캐시 자리가 파일이라 폴더를 못 만든다
            r = self.run_hook(root, "세이브", {"XDG_CACHE_HOME": os.path.join(root, "cachefile")}, session_id="s1")
            self.assertEqual(r.stdout, "")
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "no_memory")

    def test_fail_open_handoff_still_goes_in(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            self.write(root, "CONCEPTS.md", self.MAP)
            os.chmod(os.path.join(root, "CONCEPTS.md"), 0)
            try:
                if os.access(os.path.join(root, "CONCEPTS.md"), os.R_OK):
                    self.skipTest("권한을 무시하는 사용자(root)")
                r = self.run_hook(root, "이어서", session_id="s1")
            finally:
                os.chmod(os.path.join(root, "CONCEPTS.md"), 0o600)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("다음 행동", r.stdout)
            self.assertNotIn(self.INDEX_HEAD, r.stdout)
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "error")
            self.assertIn(self.INDEX_HEAD, self.run_hook(root, "세이브", session_id="s1").stdout)  # 실패는 기억하지 않는다

    def test_index_builder_crash_fails_open(self):
        import importlib.util, io
        spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "HANDOFF.md", "다음 행동\n")
            self.write(root, "CONCEPTS.md", self.MAP)
            out = io.StringIO()
            env = {"CLAUDE_PROJECT_DIR": root, "BATON_LOG": os.path.join(root, ".test-runs.jsonl"),
                   "XDG_CACHE_HOME": os.path.join(root, ".cache")}
            with mock.patch.dict(os.environ, env), mock.patch.object(hook.concepts, "index", side_effect=RuntimeError("x")), \
                    mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"prompt": "이어서", "session_id": "s1"}))), \
                    mock.patch.object(sys, "stdout", out):
                hook.main()
            ctx = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
            self.assertIn("다음 행동", ctx)
            self.assertNotIn(self.INDEX_HEAD, ctx)
            self.assertEqual(self.last_acted(root)["concept_index_skip"], "error")


class HookOutputBudgetTest(unittest.TestCase):
    """훅 출력은 Claude Code 문서 상한 10,000자 안이고, 신선도 한 줄이 가장 길어도 검사기를 통과한 인계서(8,700자)는 전부 들어간다."""
    DOC_CAP, MARGIN = 10000, 400  # https://code.claude.com/docs/en/hooks "JSON output"
    CHECKER_MAX = 8700  # PR #14가 정하는 lib/handoff_check.MAX_CHARS

    def load(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        return hook

    def test_longest_freshness_line_is_bounded(self):
        hook = self.load()
        rules = hook.rules
        reasons = ["첫 줄 날짜(2026-13-45)가 잘못됐다", "얕은 복제라 그 뒤 커밋 수를 못 셌다", "그 뒤 커밋 수를 못 셌다(git 시한 초과 또는 오류)",
                   "HANDOFF.md가 커밋된 적 없어 그 뒤 커밋 수를 못 셌다", "그 뒤 커밋 수를 못 셌다(git 저장소가 아니거나 시한 초과·오류)",
                   "첫 줄에 작성일이 없고 HANDOFF.md가 커밋된 적 없다", "첫 줄에 작성일이 없고 git 기록도 못 읽었다",
                   "첫 줄에 작성일이 없고 그 뒤 커밋 수를 못 셌다(훅 시한)", "신선도 계산 실패(UnicodeDecodeError)"]
        # 실제로는 함께 나올 수 없는 것까지 전부 붙인 과대 추정 — 묵은 경고·커밋 안내·까닭 모두
        worst = {"written": "2026-01-01", "source": "commit", "days": 9999999, "dirty": False, "commits_after": 9999999,
                 "unknown": reasons}
        line = rules.freshness_line(worst)
        self.assertLessEqual(len(line), rules.FRESHNESS_MAX)
        self.assertFalse(line.endswith("…"), len(line))  # 과대 추정도 자르지 않는다 — 실제 줄은 잘리지 않는다
        for part in ("9999999일 지났다", "`git log --oneline -20 -- .`", reasons[-1]):
            self.assertIn(part, line)
        huge = dict(worst, unknown=["x" * 5000])  # 그래도 넘으면 잘라서 상한을 지킨다
        self.assertEqual(len(rules.freshness_line(huge)), rules.FRESHNESS_MAX)
        self.assertLessEqual(len(rules.freshness_line(dict(worst, written=None, unknown=["x" * 5000]))), rules.FRESHNESS_MAX)

    def codex_limit(self):
        """Codex가 이 훅의 additionalContext를 자르지 않는 토큰 수(UTF-8 4바이트 = 1토큰). 안 적으면 2,500 — https://developers.openai.com/codex/hooks "Large hook output"."""
        with open(os.path.join(os.path.dirname(HOOK), "hooks.codex.json"), encoding="utf-8") as f:
            handler = json.load(f)["hooks"]["UserPromptSubmit"][0]["hooks"][0]
        return handler.get("additionalContextLimit", 2500)

    def test_codex_does_not_cut_a_handoff_that_passes_the_checker(self):
        # 이슈 #109: Codex가 가운데를 잘라 놓고 머리말은 "전문이라 다시 열 필요 없다"고 했다
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Session Handoff (작성: 2026-01-01)\n" + ("가" * 99 + "\n") * 86)
            env = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LANG="ko", BATON_LOG=os.path.join(root, "runs.jsonl"))
            r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서"}), capture_output=True, text=True, env=env)
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(ctx.count("가" * 99), 86)
        self.assertLessEqual(-(-len(ctx.encode("utf-8")) // 4), self.codex_limit())
        self.assertGreaterEqual(self.codex_limit(), self.load().LIMIT_CHARS)  # 한 글자는 4바이트 이하 — 어떤 글로 채워도 든다

    def test_head_says_reopen_when_the_host_cut_the_output(self):
        # 호스트가 자르면 훅은 모른다. Claude Code는 앞 2,000자, Codex는 앞뒤만 남긴다 — 둘 다 남는 머리말이 말해야 한다(끝 표시 줄은
        # Codex에서 잘려도 남는다). 표시 글자는 호스트가 붙이는 것: Codex "Warning: truncated output"·"Full hook output saved to: ", Claude Code "saved to"
        hook = self.load()
        for head, keep, then in ((hook.HEAD, "파일을 다시 열 필요 없다", "있으면 연다"), (hook.HEAD_EN, "No need to reopen it", "then read it")):
            rule = head[head.index(keep):head.index(then)]
            self.assertLess(len(rule), 120, head)  # 조건이 "다시 열 필요 없다" 바로 옆에 있다
            for mark in ("truncated", "saved to"):
                self.assertIn(mark, rule)
        for head, cut in ((hook.DELTA_HEAD, "잘렸으면 파일을 연다"), (hook.DELTA_HEAD_EN, "was cut off, open the file")):
            self.assertIn(cut, head)

    def test_budget_arithmetic(self):
        hook = self.load()
        head_max = len(hook.HEAD) + 1 + hook.rules.FRESHNESS_MAX
        self.assertLessEqual(head_max + (self.CHECKER_MAX + 1) + hook.TAIL_RESERVE, hook.LIMIT_CHARS)
        self.assertLessEqual(hook.LIMIT_CHARS, self.DOC_CAP - self.MARGIN)
        self.assertEqual(hook.LIMIT, 200)  # 줄 상한은 그대로(소유자 결정 09-22)

    def write_handoff(self, root, chars):
        last = "- 마지막 줄: 다음 행동\n"
        room = chars - len(last)
        text = ("가" * 79 + "\n") * (room // 80) + "나" * (room % 80 - 1) + "\n" + last if room % 80 else ("가" * 79 + "\n") * (room // 80) + last
        self.assertEqual(len(text), chars)
        with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write(text)
        return text, last

    def test_largest_handoff_goes_in_whole_with_longest_freshness_line(self):
        hook = self.load()
        with tempfile.TemporaryDirectory() as root:
            text, last = self.write_handoff(root, self.CHECKER_MAX)
            self.assertLessEqual(text.count("\n"), hook.LIMIT)
            longest = "F" * hook.rules.FRESHNESS_MAX
            with mock.patch.object(hook.rules, "freshness_line", return_value=longest):
                out, h, _ = hook.inject_handoff(root, "이어서", {})
            self.assertIn(longest + "\n\n" + text, out)
            self.assertNotIn("까지만 넣었다", out)
            self.assertEqual(h["lines"], h["total"])
            self.assertLessEqual(len(out), hook.LIMIT_CHARS)

    def big_map(self, n=30):
        return "\n".join("## %d. 개념%02d — 이 개념의 한 줄 요약이다 조금 길게\n- **메타**: 상태=일치 · 파일=%s\n"
                         % (i, i, ",".join("`src/mod%02d/file%d.py`" % (i, k) for k in range(4))) for i in range(1, n + 1))

    def test_largest_handoff_still_whole_with_index_reserved(self):
        # 색인 몫을 먼저 잡아도 8,700자 인계서는 신선도 한 줄이 가장 길 때도 전부 들어간다 — 줄어드는 것은 색인이다
        hook = self.load()
        with tempfile.TemporaryDirectory() as root:
            text, _ = self.write_handoff(root, self.CHECKER_MAX)
            longest = "F" * hook.rules.FRESHNESS_MAX
            with mock.patch.object(hook.rules, "freshness_line", return_value=longest):
                out, h, _ = hook.inject_handoff(root, "이어서", {}, reserve=hook.concepts.INDEX_LIMIT_CHARS + 1)
            self.assertIn(longest + "\n\n" + text, out)
            self.assertEqual(h["lines"], h["total"])
            # 짧은 인계서는 색인 몫을 빼고도 남는다 — 긴 인계서만 잘릴 때 색인 몫을 양보한다
            self.write_handoff(root, 30000)
            with mock.patch.object(hook.rules, "freshness_line", return_value="F" * 100):
                plain, _, _ = hook.inject_handoff(root, "이어서", {})
                reserved, _, _ = hook.inject_handoff(root, "이어서", {}, reserve=1000)
            self.assertLess(len(reserved), len(plain))
            self.assertGreaterEqual(len(reserved) - len(hook.HEAD) - 1 - 100 - hook.TAIL_RESERVE, hook.HANDOFF_KEEP - 1000)

    def run_hook(self, root, prompt):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG=os.path.join(root, "runs.jsonl"),
                   XDG_CACHE_HOME=os.path.join(root, ".cache"))
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": prompt, "session_id": "s1"}),
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(root, "runs.jsonl"), encoding="utf-8") as f:
            acted = json.loads(f.read().splitlines()[-1])["acted"]
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"], acted

    def test_keep_follows_the_checker_cap(self):
        # 검사기를 통과한 인계서(8,700자)는 색인 몫 때문에 잘리지 않는다. 9,000자는 검사기 상한이 바뀌어도 같은지 보는 값
        hook = self.load()
        self.assertEqual(hook.HANDOFF_KEEP, hook.handoff_check.MAX_CHARS + 1)
        for cap in (8700, 9000):
            with tempfile.TemporaryDirectory() as root, mock.patch.object(hook, "HANDOFF_KEEP", cap + 1):
                text, _ = self.write_handoff(root, cap)
                with mock.patch.object(hook.rules, "freshness_line", return_value="F" * 100):
                    out, h, _ = hook.inject_handoff(root, "이어서", {}, reserve=hook.concepts.INDEX_LIMIT_CHARS + 1)
                self.assertIn(text, out, cap)
                self.assertEqual(h["lines"], h["total"], cap)
                self.assertNotIn("unreserved", h)

    def test_handoff_is_not_cut_for_an_index_that_is_dropped(self):
        # 실험 개념 절까지 같이 들어가 색인 자리가 없으면 색인을 빼고, 색인 몫 때문에 자른 인계서는 되돌린다
        hook = self.load()
        with tempfile.TemporaryDirectory() as root:
            text, last = self.write_handoff(root, 9600)  # 검사기 상한을 넘는다 — 색인 몫을 잡으면 더 잘린다
            section = "## 1. 엔딩 판정\n" + "본문 " * 300 + "\n"
            with open(os.path.join(root, "CONCEPTS.md"), "w", encoding="utf-8") as f:
                f.write(section + "\n" + self.big_map())
            env = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG=os.path.join(root, "runs.jsonl"),
                       XDG_CACHE_HOME=os.path.join(root, ".cache"), BATON_CONCEPT_INJECT="on")
            r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": "이어서 엔딩 판정", "session_id": "s1"}),
                               capture_output=True, text=True, env=env)
            ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
            with open(os.path.join(root, "runs.jsonl"), encoding="utf-8") as f:
                acted = json.loads(f.read().splitlines()[-1])["acted"]
            self.assertEqual(acted["concept"], "1")
            self.assertEqual((acted["concept_index"], acted["concept_index_skip"]), (None, "budget"))
            plain, h, _ = hook.inject_handoff(root, "이어서", {})  # 색인 없이 만든 인계서와 같은 줄 수
            self.assertEqual(acted["handoff_lines"], h["lines"])
            self.assertIn("\n".join(text.splitlines()[:h["lines"]]), ctx)

    def test_hook_output_with_big_handoff_and_index_stays_under_limit(self):
        hook = self.load()
        for chars in (self.CHECKER_MAX, 30000, 200):
            with tempfile.TemporaryDirectory() as root:
                text, last = self.write_handoff(root, chars)
                with open(os.path.join(root, "CONCEPTS.md"), "w", encoding="utf-8") as f:
                    f.write(self.big_map())
                ctx, acted = self.run_hook(root, "이어서")
                self.assertLessEqual(len(ctx), hook.LIMIT_CHARS, chars)
                if chars <= self.CHECKER_MAX:
                    self.assertIn(text, ctx)  # 인계서는 줄지 않는다
                    self.assertEqual(acted["handoff_lines"], acted["handoff_total"])
                if acted["concept_index"]:
                    self.assertTrue(ctx[-acted["concept_index"]:].startswith(ConceptIndexHookTest.INDEX_HEAD))  # 맨 뒤에 색인
                    self.assertLessEqual(acted["concept_index"], hook.concepts.INDEX_LIMIT_CHARS)
                else:
                    self.assertEqual(acted["concept_index_skip"], "budget")
                if chars == 200:
                    self.assertTrue(acted["concept_index"])

    def test_cut_handoff_output_stays_under_limit(self):
        hook = self.load()
        with tempfile.TemporaryDirectory() as root:
            self.write_handoff(root, 30000)  # 200줄도 넘는다 — 글자 예산에서 먼저 잘린다
            with mock.patch.object(hook.rules, "freshness_line", return_value="F" * hook.rules.FRESHNESS_MAX):
                out, h, _ = hook.inject_handoff(root, "이어서", {})
            self.assertIn("까지만 넣었다", out)
            self.assertLessEqual(len(out), hook.LIMIT_CHARS)
            self.assertLess(h["lines"], h["total"])

    # 영어 — 머리말이 길어 신선도 상한이 rules.FRESHNESS_MAX_EN이다. 같은 9,600자 안에 검사기 상한 8,700자가 전부 들어가야 한다
    def test_budget_arithmetic_in_english(self):
        hook = self.load()
        head_max = len(hook.HEAD_EN) + 1 + hook.rules.FRESHNESS_MAX_EN
        self.assertLessEqual(head_max + (self.CHECKER_MAX + 1) + hook.TAIL_RESERVE, hook.LIMIT_CHARS)

    def test_longest_real_english_freshness_line_is_bounded(self):
        # 영어는 한국어판처럼 모든 까닭을 다 붙인 과대 추정이 상한에 안 든다 — 실제로 나올 수 있는 조합만 센다(rules.handoff_freshness):
        # 첫 줄 날짜가 잘못됐으면(bad_date) 그 뒤에 git 쪽 까닭이 하나 붙을 수 있고, 그때는 커밋 수를 못 센 것이라 커밋 안내가 없다.
        # 커밋 수를 셌으면 까닭은 bad_date뿐. "no date ..." 앞말은 첫 줄에 날짜가 없을 때만이라 bad_date와 같이 나오지 않고 작성일도 없다.
        # 숫자는 7자리(9999999)로 부풀린다
        rules = self.load().rules
        git_keys = [k for k in rules.WHY if k not in ("bad_date", "crash")]
        bad = rules.unknown_reason("bad_date", "en", "2026-13-45")
        base = {"written": "2026-01-01", "source": "commit", "days": 9999999, "dirty": False, "commits_after": None}
        cases = [dict(base, commits_after=9999999, unknown=[bad]), dict(base, days=-9999999, commits_after=9999999, unknown=[bad]),
                 dict(base, dirty=True, unknown=[bad]),
                 dict(base, written=None, unknown=[rules.unknown_reason("crash", "en", "UnicodeDecodeError")])]
        cases += [dict(base, unknown=[bad, rules.unknown_reason(k, "en")]) for k in git_keys]
        cases += [dict(base, written=None, unknown=[bad, rules.unknown_reason(k, "en")]) for k in git_keys]
        cases += [dict(base, written=None, unknown=[rules.unknown_reason(k, "en", no_date=True)]) for k in git_keys]
        for f in cases:
            line = rules.freshness_line(f, "en")
            self.assertLessEqual(len(line), rules.FRESHNESS_MAX_EN, line)
            self.assertFalse(line.endswith("…"), line)
        line = rules.freshness_line(cases[0], "en")
        for part in ("9999999 days have passed", "`git log --oneline -20 -- .`", "The date in the first lines (2026-13-45) is invalid"):
            self.assertIn(part, line)
        self.assertEqual(len(rules.freshness_line(dict(base, unknown=["x" * 5000]), "en")), rules.FRESHNESS_MAX_EN)  # 넘으면 자른다
        self.assertLessEqual(len(rules.freshness_line(dict(base, written=None, unknown=["x" * 5000]), "en")), rules.FRESHNESS_MAX_EN)

    def test_largest_handoff_goes_in_whole_in_english(self):
        hook = self.load()
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {"BATON_LANG": "en"}):
            text, _ = self.write_handoff(root, self.CHECKER_MAX)
            longest = "F" * hook.rules.FRESHNESS_MAX_EN
            with mock.patch.object(hook.rules, "freshness_line", return_value=longest):
                out, h, _ = hook.inject_handoff(root, "where were we", {})
                reserved, h2, _ = hook.inject_handoff(root, "where were we", {}, reserve=hook.concepts.INDEX_LIMIT_CHARS + 1)
            self.assertTrue(out.startswith(hook.HEAD_EN + "\n" + longest + "\n\n" + text), out[:400])
            self.assertEqual((h["lines"], h2["lines"]), (h["total"], h2["total"]))
            self.assertIn(text, reserved)
            self.assertLessEqual(len(out), hook.LIMIT_CHARS)

    def test_subfolder_path_never_cuts_the_largest_handoff(self):
        # 하위 폴더에서 연 대화의 머리말에는 인계서 경로가 붙는다 — 신선도 줄이 남긴 자리에서만 써서 8,700자 인계서가 그대로 다 들어간다
        hook = self.load()
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            subprocess.run(["git", "init", "-q", root], check=True)
            sub = os.path.join(root, "a" * 60, "b" * 60)
            os.makedirs(sub)
            text, _ = self.write_handoff(root, self.CHECKER_MAX)
            for lang, top in (("ko", hook.rules.FRESHNESS_MAX), ("en", hook.rules.FRESHNESS_MAX_EN)):
                for spare, want in ((400 if lang == "ko" else 300, f" ({root}/HANDOFF.md). "), (25, " (../../HANDOFF.md). "), (0, "HANDOFF.md")):
                    with self.subTest(lang=lang, spare=spare), mock.patch.dict(os.environ, {"BATON_LANG": lang, "CLAUDE_PROJECT_DIR": sub}), \
                            mock.patch.object(hook.rules, "freshness_line", return_value="F" * (top - spare)):
                        out, h, _ = hook.inject_handoff(root, "이어서" if lang == "ko" else "where were we", {})
                        self.assertIn(want, out[:120 + len(root)])
                        self.assertIn("\n\n" + text, out)
                        self.assertEqual(h["lines"], h["total"])
                        self.assertLessEqual(len(out), hook.LIMIT_CHARS)

    def test_subfolder_path_gives_way_before_the_handoff_end(self):
        # 인계서 갱신 요청이 자리를 쓰면(limit) 검사기를 통과한 인계서도 빠듯하다 — 끝을 자르기 전에 경로부터 줄이고 뺀다
        hook = self.load()
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            subprocess.run(["git", "init", "-q", root], check=True)
            sub = os.path.join(root, "a" * 60, "b" * 60)
            os.makedirs(sub)
            for lang, prompt in (("ko", "이어서"), ("en", "where were we")):
                text = self.must_handoff(root, hook.handoff_check.MAX_CHARS, lang)
                head = hook.HEAD if lang == "ko" else hook.HEAD_EN
                need = len("\n".join((head, "F" * 100, hook.handoff_check.must_read_line(text, lang)))) + len(text) + 1 + hook.TAIL_RESERVE
                for spare, want in ((400, f" ({root}/HANDOFF.md). "), (25, " (../../HANDOFF.md). "), (0, "HANDOFF.md"), (-1, f" ({root}/HANDOFF.md). ")):
                    with self.subTest(lang=lang, spare=spare), mock.patch.dict(os.environ, {"BATON_LANG": lang, "CLAUDE_PROJECT_DIR": sub, "BATON_HANDOFF_DRAFT": "off"}), \
                            mock.patch.object(hook.rules, "freshness_line", return_value="F" * 100):
                        out, h, _ = hook.inject_handoff(root, prompt, {}, limit=need + spare)
                        self.assertIn(want, out[:120 + len(root)])
                        if spare >= 0:
                            self.assertEqual(h["lines"], h["total"])
                            self.assertIn("\n\n" + text, out)
                        else:  # 경로를 빼도 안 들어가면 경로는 남긴다
                            self.assertLess(h["lines"], h["total"])

    def test_subfolder_path_leaves_room_for_the_draft_line(self):
        hook = self.load()
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            subprocess.run(["git", "init", "-q", root], check=True)
            sub = os.path.join(root, "a" * 60)
            os.makedirs(sub)
            self.write_handoff(root, 500)  # 커밋 안 한 판이라 초안 줄이 붙어야 한다
            for i, (lang, top) in enumerate((("ko", hook.rules.FRESHNESS_MAX), ("en", hook.rules.FRESHNESS_MAX_EN))):
                fline = "F" * (top - 1 - len(hook.DRAFT_LINE[i]))
                with self.subTest(lang=lang), mock.patch.dict(os.environ, {"BATON_LANG": lang, "CLAUDE_PROJECT_DIR": sub}), \
                        mock.patch.object(hook.rules, "freshness_line", return_value=fline):
                    out, _, _ = hook.inject_handoff(root, "이어서" if lang == "ko" else "where were we", {})
                    self.assertIn(hook.DRAFT_LINE[i], out)

    def must_handoff(self, root, chars, lang):
        """필독 항목 3개(각 MUST_ENTRY자를 넘겨 잘리는 길이)를 단 인계서 — 검사기 상한(필독 줄 몫 포함)을 꽉 채운다."""
        hc = self.load().handoff_check
        files = "## 관련 파일·심볼\n" + "".join(f"- `src/f{i}.py` (필독): {'가' * 200}\n" for i in range(3))
        last = "- 마지막 줄: 다음 행동\n"
        extra = max(len(hc.must_read_line(files, "ko")), len(hc.must_read_line(files, "en"))) + 1
        room = hc.MAX_CHARS - extra - len(files) - len(last)
        text = files + ("나" * 79 + "\n") * (room // 80) + ("다" * (room % 80 - 1) + "\n" if room % 80 else "") + last
        self.assertFalse(any("자 — 상한" in x for x in hc.check(text, lang="ko")), len(text))
        self.assertTrue(any("자 — 상한" in x for x in hc.check(text + "a", lang="ko")))  # 꽉 찼다
        with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write(text)
        return text

    def test_largest_handoff_with_must_read_goes_in_whole_in_both_languages(self):
        # 필독 줄은 머리말에 한 번 더 들어간다 — 검사기가 그 몫까지 세므로 통과한 인계서는 신선도 줄이 가장 길어도 전부 들어간다
        hook = self.load()
        for lang, cap in (("ko", hook.rules.FRESHNESS_MAX), ("en", hook.rules.FRESHNESS_MAX_EN)):
            with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {"BATON_LANG": lang}):
                text = self.must_handoff(root, hook.handoff_check.MAX_CHARS, lang)
                longest = "F" * cap
                with mock.patch.object(hook.rules, "freshness_line", return_value=longest):
                    out, h, _ = hook.inject_handoff(root, "이어서", {})
                    reserved, h2, _ = hook.inject_handoff(root, "이어서", {}, reserve=hook.concepts.INDEX_LIMIT_CHARS + 1)
                must = hook.handoff_check.must_read_line(text, lang)
                self.assertTrue(out.startswith((hook.HEAD if lang == "ko" else hook.HEAD_EN) + "\n" + longest + "\n" + must
                                               + "\n\n" + text), lang)
                self.assertEqual((h["lines"], h2["lines"]), (h["total"], h2["total"]), lang)
                self.assertLessEqual(len(out), hook.LIMIT_CHARS, lang)

    def test_truncation_note_fits_its_reserve_in_both_languages(self):
        hook = self.load()
        for lang, mark in (("ko", "까지만 넣었다"), ("en", "went in (limit 200 lines, 9,600 chars)")):
            with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {"BATON_LANG": lang}):
                self.write_handoff(root, 30000)
                with mock.patch.object(hook.rules, "freshness_line", return_value="F" * 100):
                    out, h, _ = hook.inject_handoff(root, "이어서", {})
                body = out.split("F" * 100 + "\n\n", 1)[1]
                note = body[body.rindex("\n[baton] "):]
                self.assertIn(mark, note)
                self.assertLessEqual(len(note), hook.TAIL_RESERVE)
                # 줄 수가 아주 커도(7자리) 꼬리 몫 안이다
                with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as fh:
                    fh.write("x\n" * 9999999)
                with mock.patch.object(hook.rules, "freshness_line", return_value="F" * 100):
                    out, _, _ = hook.inject_handoff(root, "이어서", {})
                self.assertLessEqual(len(out[out.rindex("\n[baton] "):]), hook.TAIL_RESERVE, lang)


class EnglishInjectTest(unittest.TestCase):
    """BATON_LANG=en이면 머리말·신선도 한 줄·잘림 안내·개념 절 머리말이 영어다. 인계서 본문은 언어와 무관하게 그대로."""

    def run_hook(self, root, prompt, **env):
        e = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG=os.path.join(root, "runs.jsonl"),
                 XDG_CACHE_HOME=os.path.join(root, ".cache"), BATON_CONCEPT_INDEX="off", **env)
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": prompt}), capture_output=True, text=True, env=e)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def git(self, root, *args):
        subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                        *args], check=True, capture_output=True)

    def test_header_and_freshness_line_in_english(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Session Handoff (written: 2020-01-01)\n- Next action: x\n")
            self.git(root, "init", "-q"); self.git(root, "add", "HANDOFF.md"); self.git(root, "commit", "-qm", "h")
            for name in ("a", "b"):
                with open(os.path.join(root, name), "w") as f:
                    f.write(name)
                self.git(root, "add", name); self.git(root, "commit", "-qm", name)
            ctx = self.run_hook(root, "where were we?", BATON_LANG="en")
            head, fresh, blank, first = ctx.splitlines()[:4]
            self.assertEqual(head, "[baton] Below is this repo's full HANDOFF.md. No need to reopen it unless this output is "
                                   "truncated or saved to a file: then read it. It is a hypothesis from when written: check the "
                                   "claims the next step depends on. Next actions are not requests: do them only if asked to "
                                   "continue, else do just what was asked. Owner decisions: default if reversible; ask only if "
                                   "irreversible.")
            self.assertRegex(fresh, r"^\[baton\] This handoff is as of 2020-01-01 \(\d+ days ago, date in its first line\)\. "
                                    r"2 commits since then are not in it — start with `git log --oneline -2 -- \.`\. "
                                    r"\d+ days have passed — first check that the next step still holds\.$")
            self.assertEqual((blank, first), ("", "# Session Handoff (written: 2020-01-01)"))
            ko = self.run_hook(root, "where were we?", BATON_LANG="ko")  # 영어 인계서의 작성일은 한국어 설정에서도 읽는다
            self.assertIn("2020-01-01(", ko.splitlines()[1])
            self.assertIn("첫 줄 작성일", ko.splitlines()[1])

    def test_freshness_reasons_in_english(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Notes\nno date here\n")
            fresh = self.run_hook(root, "catch me up", BATON_LANG="en").splitlines()[1]
            self.assertEqual(fresh, "[baton] Could not tell when this handoff was written (no date in the first lines, and "
                                    "could not read the git history either) — first check the facts the next step depends on.")
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Session Handoff (written: 2999-01-01)\n")
            fresh = self.run_hook(root, "catch me up", BATON_LANG="en").splitlines()[1]
            self.assertIn("days in the future — check the date", fresh)
            self.assertIn("Could not count the commits since then (not a git repo, or git timed out or failed).", fresh)

    def test_concept_section_head_in_english(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "CONCEPTS.md"), "w", encoding="utf-8") as f:
                f.write("## 1. Ending verdict — what decides the ending\nBased on the current build.\n\n## 2. Save slots\nbody\n")
            ctx = self.run_hook(root, "fix the ending verdict", BATON_LANG="en", BATON_CONCEPT_INJECT="on")
            self.assertTrue(ctx.startswith("[baton] Below is the one concept section in this repo's CONCEPTS.md that matches "
                                           "the prompt (experimental feature BATON_CONCEPT_INJECT=on)."), ctx)
            self.assertIn("## 1. Ending verdict", ctx)
            self.assertNotIn("Save slots", ctx)

    def test_must_read_line_follows_freshness_line(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Session Handoff (written: 2026-11-23)\n\n## Files and symbols\n- `lib/rules.py` (must read): freshness_line\n"
                        "- `lib/x.py`: other\n\n## Risks and next actions\n- Next action: x\n")
            lines = self.run_hook(root, "where were we", BATON_LANG="en").splitlines()
            self.assertEqual(lines[2], "[baton] Read before acting (marked must read in the handoff): `lib/rules.py`: freshness_line")
            self.assertEqual((lines[3], lines[4]), ("", "# Session Handoff (written: 2026-11-23)"))
            ko = self.run_hook(root, "이어서", BATON_LANG="ko").splitlines()
            self.assertEqual(ko[2], "[baton] 행동 전에 먼저 읽는다(인계서의 필독 표시): `lib/rules.py`: freshness_line")
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("# Session Handoff\n- `x` (must read) 다른 절의 표시\n")
            self.assertEqual(self.run_hook(root, "where were we", BATON_LANG="en").splitlines()[2], "")  # 필독 줄 없음

    def test_locale_fallback_reaches_the_hook(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("next\n")
            env = mock.patch.dict(os.environ); env.start(); self.addCleanup(env.stop)
            for k in ("BATON_LANG", "LC_ALL", "LC_MESSAGES"):
                os.environ.pop(k, None)
            self.assertTrue(self.run_hook(root, "이어서", LANG="ko_KR.UTF-8").startswith("[baton] 아래는 이 저장소 HANDOFF.md의 전문이다"))
            self.assertTrue(self.run_hook(root, "이어서", LANG="C.UTF-8").startswith("[baton] Below is this repo's full HANDOFF.md"))

    def test_confirm_prompt_gets_no_handoff(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write("- Next action: x\n")
            for p in ("confirm the handoff", "Confirm the handoff, please."):
                self.assertEqual(self.run_hook(root, p, BATON_LANG="en"), "", p)
                with open(os.path.join(root, "runs.jsonl"), encoding="utf-8") as f:
                    self.assertEqual(json.loads(f.read().splitlines()[-1])["acted"]["handoff_skip"], "confirm")
            self.assertIn("- Next action: x", self.run_hook(root, "where were we?", BATON_LANG="en"))


class DraftLineTest(unittest.TestCase):
    """HANDOFF.md에 커밋 안 한 변경이 있으면 신선도 줄 바로 뒤에 초안 한 줄(DRAFT_LINE)이 붙는다 — 고침·스테이지·미추적은 붙고, 커밋된 그대로·
    무시된 파일·git을 못 부를 때는 붙지 않는다. BATON_HANDOFF_DRAFT=off면 예전 출력 그대로. 신선도 줄과 합쳐 신선도 상한 안일 때만 붙는다."""
    TEXT = "# Session Handoff (작성: 2026-12-01)\n- 다음 행동: x\n"

    def run_hook(self, root, prompt="이어서", **env):
        e = dict(os.environ, CLAUDE_PROJECT_DIR=root, BATON_LOG=os.path.join(root, ".git", "runs.jsonl"),
                 XDG_CACHE_HOME=os.path.join(root, ".git", "cache"), BATON_CONCEPT_INDEX="off", **env)
        if "BATON_HANDOFF_DRAFT" not in env:
            e.pop("BATON_HANDOFF_DRAFT", None)  # 테스트를 돌리는 셸의 값이 섞이지 않게
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({"prompt": prompt}), capture_output=True, text=True, env=e)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def git(self, root, *args):
        subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                        *args], check=True, capture_output=True)

    def repo(self, root, commit=True):
        self.git(root, "init", "-q")
        with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write(self.TEXT)
        if commit:
            self.git(root, "add", "HANDOFF.md"); self.git(root, "commit", "-qm", "handoff")
        else:  # 다른 커밋은 있는 저장소(커밋이 하나도 없으면 git log가 실패해 신선도 까닭이 달라진다)
            self.git(root, "commit", "-q", "--allow-empty", "-m", "init")

    def head(self, ctx):
        return ctx.split("\n\n", 1)[0].splitlines()  # 머리말·신선도·(초안)·(필독) 줄

    def edit(self, root):
        with open(os.path.join(root, "HANDOFF.md"), "a", encoding="utf-8") as f:
            f.write("- 사람이 고친 줄\n")

    def test_draft_line_only_with_uncommitted_changes(self):
        hook = load_inject()
        with tempfile.TemporaryDirectory() as root:
            self.repo(root)
            self.assertNotIn(hook.DRAFT_LINE[0], self.run_hook(root))  # 커밋된 그대로
            self.edit(root)
            lines = self.head(self.run_hook(root))
            self.assertIn("커밋 안 한 수정 중이다.", lines[1])  # 신선도 줄은 그대로
            self.assertEqual(lines[2], hook.DRAFT_LINE[0])  # 신선도 줄 바로 뒤
            self.git(root, "add", "HANDOFF.md")  # 스테이지만 해도 아직 커밋 전
            self.assertEqual(self.head(self.run_hook(root))[2], hook.DRAFT_LINE[0])
            en = self.head(self.run_hook(root, "where were we", BATON_LANG="en"))
            self.assertEqual(en[2], hook.DRAFT_LINE[1])
            self.git(root, "commit", "-qm", "handoff: confirm")
            self.assertNotIn(hook.DRAFT_LINE[0], self.run_hook(root))  # 확정(커밋)하면 사라진다

    def test_untracked_is_a_draft_ignored_is_not(self):
        hook = load_inject()
        with tempfile.TemporaryDirectory() as root:
            self.repo(root, commit=False)  # /seed 초안처럼 커밋된 적 없는 인계서
            lines = self.head(self.run_hook(root))
            self.assertIn("커밋된 적 없어", lines[1])
            self.assertEqual(lines[2], hook.DRAFT_LINE[0])
            with open(os.path.join(root, ".gitignore"), "w") as f:
                f.write("HANDOFF.md\n")
            self.assertNotIn(hook.DRAFT_LINE[0], self.run_hook(root))  # 커밋하지 않기로 한 저장소 — 늘 초안이라 하지 않는다

    def test_no_git_says_nothing(self):
        hook = load_inject()
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as empty:
            self.repo(root)
            self.edit(root)
            ctx = self.run_hook(root, PATH=empty)  # git을 못 찾는다 — 커밋 안 한 변경이 있어도 말하지 않는다
            self.assertIn("HANDOFF.md의 전문", ctx)
            self.assertNotIn(hook.DRAFT_LINE[0], ctx)
        with tempfile.TemporaryDirectory() as root:  # git 저장소가 아님
            with open(os.path.join(root, "HANDOFF.md"), "w", encoding="utf-8") as f:
                f.write(self.TEXT)
            self.assertNotIn(hook.DRAFT_LINE[0], self.run_hook(root))

    def test_off_switch_keeps_the_old_output(self):
        hook = load_inject()
        with tempfile.TemporaryDirectory() as root:
            self.repo(root)
            self.edit(root)
            for lang, prompt in (("ko", "이어서"), ("en", "where were we")):
                on = self.run_hook(root, prompt, BATON_LANG=lang)
                off = self.run_hook(root, prompt, BATON_LANG=lang, BATON_HANDOFF_DRAFT="off")
                line = hook.DRAFT_LINE[0 if lang == "ko" else 1]
                self.assertIn(line, on)
                self.assertNotIn(line, off)
                self.assertEqual(on.replace("\n" + line, "", 1), off)  # 다른 것은 바뀌지 않는다

    def test_draft_line_fits_the_freshness_cap(self):
        # 예산(HookOutputBudgetTest)은 머리말 + 신선도 상한으로 셈한다 — 초안 줄은 신선도 줄과 합쳐 그 상한 안일 때만 붙는다.
        # 커밋 안 한 판에서 실제로 나올 수 있는 신선도 줄(rules.handoff_freshness): 고친 판(dirty)은 커밋 수 문장이 없고 까닭은
        # 얕은 복제뿐(잘못된 첫 줄 날짜가 함께일 수 있다), 커밋된 적 없는 판은 "커밋된 적 없다" 까닭 하나(첫 줄 날짜가 잘못됐으면 둘)
        hook = load_inject()
        rules = hook.rules
        for i, (lang, cap) in enumerate((("ko", rules.FRESHNESS_MAX), ("en", rules.FRESHNESS_MAX_EN))):
            bad = rules.unknown_reason("bad_date", lang, "2026-13-45")
            base = {"written": "2026-01-01", "source": "header", "days": 999, "dirty": True, "commits_after": None, "unknown": []}
            fits = [base, dict(base, unknown=[rules.unknown_reason("shallow", lang)]),
                    dict(base, dirty=None, unknown=[rules.unknown_reason("uncommitted", lang)]),
                    dict(base, dirty=None, written=None, unknown=[rules.unknown_reason("never", lang, no_date=True)]),
                    dict(base, dirty=None, written=None, unknown=[bad, rules.unknown_reason("never", lang)])]
            for f in fits:  # 흔한 조합(세 자리 날 수까지)은 초안 줄이 들어간다
                self.assertLessEqual(len(rules.freshness_line(f, lang)) + 1 + len(hook.DRAFT_LINE[i]), cap, (lang, f))
            with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {"BATON_LANG": lang}):
                self.repo(root)
                self.edit(root)
                longest = "F" * cap  # 신선도 줄이 상한을 꽉 채우면 초안 줄은 빠지고 머리말은 예전 길이 그대로
                with mock.patch.object(rules, "freshness_line", return_value=longest):
                    out, _, _ = hook.inject_handoff(root, "이어서", {})
                self.assertNotIn(hook.DRAFT_LINE[i], out)
                self.assertTrue(out.startswith((hook.HEAD if lang == "ko" else hook.HEAD_EN) + "\n" + longest + "\n\n"), lang)
                short = "F" * (cap - 1 - len(hook.DRAFT_LINE[i]))  # 딱 맞으면 들어간다
                with mock.patch.object(rules, "freshness_line", return_value=short):
                    out, _, _ = hook.inject_handoff(root, "이어서", {})
                self.assertIn(short + "\n" + hook.DRAFT_LINE[i] + "\n\n", out)

    def test_largest_handoff_goes_in_whole_with_draft_line(self):
        # 검사기 상한(8,700자)을 꽉 채운 인계서가 커밋 안 한 채여도 초안 줄과 함께 전부 들어간다(두 언어)
        hook = load_inject()
        for i, lang in enumerate(("ko", "en")):
            with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {"BATON_LANG": lang}):
                self.repo(root)
                text, _ = HookOutputBudgetTest.write_handoff(self, root, hook.handoff_check.MAX_CHARS)
                out, h, _ = hook.inject_handoff(root, "이어서", {})
                self.assertIn(hook.DRAFT_LINE[i] + "\n\n" + text, out)
                self.assertEqual(h["lines"], h["total"])
                self.assertLessEqual(len(out), hook.LIMIT_CHARS)


def load_inject():
    import importlib.util
    spec = importlib.util.spec_from_file_location("handoff_inject", HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


class VersionNoticeTest(unittest.TestCase):
    """1.0.2: 플러그인은 Claude Code를 시작할 때만 읽혀, 오래 연 창은 업데이트 뒤에도 옛 판 훅을 돌린다(11-25 실사용: 한 폴더 대화 30개 중
    29개가 11-05부터 열린 창의 beta.1). 이 훅의 판이 설치 기록과 다르면 대화에 한 번 사용자에게 알린다. 기록이 없거나 모양이 다르면 조용하다.
    실제 ~/.claude는 읽지 않는다 — 임시 폴더에 설정 폴더(CLAUDE_CONFIG_DIR)와 그 안의 설치본을 만든다."""

    def setUp(self):
        import shutil
        self.tmp = tempfile.TemporaryDirectory()
        self.claude = os.path.join(self.tmp.name, "claude")
        self.plugin = os.path.join(self.claude, "plugins", "cache", "baton", "baton", "1.0.1")  # 이 창이 읽은 옛 판
        os.makedirs(os.path.join(self.plugin, "hooks"))
        os.makedirs(os.path.join(self.plugin, ".claude-plugin"))
        shutil.copy(HOOK, os.path.join(self.plugin, "hooks"))
        os.symlink(os.path.join(os.path.abspath(REPO), "lib"), os.path.join(self.plugin, "lib"))
        with open(os.path.join(self.plugin, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "baton", "version": "1.0.1"}, f)
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        new = os.path.join(self.claude, "plugins", "cache", "baton", "baton", "1.0.2")
        self.record({"version": 2, "plugins": {"baton@baton": [{"scope": "user", "installPath": new, "version": "1.0.2"}],
                                               "other@x": [{"version": "9.9.9"}]}})

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, data):
        with open(os.path.join(self.claude, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def hook(self, prompt="고쳐 줘", sid="s1", lang="ko", script=None):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.claude, CLAUDE_PROJECT_DIR=self.repo, BATON_LANG=lang,
                   XDG_CACHE_HOME=os.path.join(self.tmp.name, "cache"), BATON_LOG=os.path.join(self.tmp.name, "runs.jsonl"))
        r = subprocess.run([sys.executable, script or os.path.join(self.plugin, "hooks", "handoff-inject.py")],
                           input=json.dumps({"prompt": prompt, "session_id": sid}), text=True, capture_output=True, env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_old_window_is_told_once_per_conversation(self):
        self.assertEqual(self.hook(), {"systemMessage": "[baton] 이 창의 baton(1.0.1)이 설치된 버전(1.0.2)과 달라요. 설치된 버전을 쓰려면 "
                                                        "Claude Code를 다시 시작하세요. 이 알림은 한 대화에 한 번만 나와요."})
        self.assertIsNone(self.hook())  # 같은 대화에 다시 안 나온다
        self.assertEqual(self.hook(sid="s2", lang="en")["systemMessage"],
                         "[baton] The baton running in this window (1.0.1) differs from the installed version (1.0.2). Restart "
                         "Claude Code to use the installed version. You'll see this notice only once per conversation.")
        self.assertIsNone(self.hook("<task-notification>끝남</task-notification>", sid="s3"))  # 사람이 친 프롬프트에만
        with open(os.path.join(self.repo, "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write("다음 행동\n")
        both = self.hook("이어서", sid="s4")  # 인계서와 함께면 한 JSON에 둘 다
        self.assertIn("다음 행동", both["hookSpecificOutput"]["additionalContext"])
        self.assertIn("이 창의 baton(1.0.1)", both["systemMessage"])
        self.record({"plugins": {"baton@baton": {"version": "1.0.3"}}})  # 예전 모양(항목 하나)도 읽는다
        self.assertIn("설치된 버전(1.0.3)", self.hook(sid="s5")["systemMessage"])

    def test_same_version_missing_or_odd_record_is_silent(self):
        for i, rec in enumerate(({"version": 2, "plugins": {"baton@baton": [{"version": "1.0.1", "installPath": "/x"}]}},
                                 {"version": 2, "plugins": {"baton@baton": [{"version": "9", "installPath": self.plugin}]}},
                                 "{깨진", {"plugins": []}, {"plugins": {"baton@baton": [{"ver": "1.0.2"}]}}, {"x": 1}, [])):
            with self.subTest(rec=rec):
                self.record(rec)
                self.assertIsNone(self.hook(sid=f"q{i}"))
        os.remove(os.path.join(self.claude, "plugins", "installed_plugins.json"))
        self.assertIsNone(self.hook(sid="none"))
        self.record({"version": 2, "plugins": {"baton@baton": [{"version": "1.0.2"}]}})
        self.assertIsNone(self.hook(sid="dev", script=HOOK))  # plugins 폴더 밖(개발판·Codex)에서 돌면 비교하지 않는다
        self.assertIsNotNone(self.hook(sid="dev"))


class HandoffPointerTest(unittest.TestCase):
    """트리거가 안 걸린 세션에 HANDOFF.md가 있으면 세션에 한 번 "인계서가 있다" 한 줄(11-30 실험 D·T)."""
    run_hook, write, last_acted = HandoffInjectTest.run_hook, HandoffInjectTest.write, HandoffInjectTest.last_acted

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.tr = os.path.join(self.root, "t.jsonl")
        self.write(self.root, "t.jsonl", '{"type":"user"}\n')
        self.d = {"session_id": "s1", "transcript_path": self.tr}

    def tearDown(self):
        self.tmp.cleanup()

    def test_once_per_session_with_date_then_full_handoff_on_trigger(self):
        self.write(self.root, "HANDOFF.md", "# Session Handoff (작성: 2020-01-02)\n다음 행동\n")
        r = self.run_hook(self.root, "어제 하던 거 마저 하자", **self.d)
        self.assertIn("인계서 HANDOFF.md가 있다(작성 2020-01-02, ", r.stdout)
        self.assertIn("아니면 이 줄은 무시한다", r.stdout)
        self.assertNotIn("다음 행동", r.stdout)  # 전문이 아니라 한 줄
        self.assertLess(len(r.stdout), 200)
        self.assertEqual(self.last_acted(self.root)["handoff_pointer"], len(r.stdout))
        self.assertEqual(self.run_hook(self.root, "테스트 돌려줘", **self.d).stdout, "")  # 같은 세션에 다시 넣지 않는다
        self.assertIn("다음 행동", self.run_hook(self.root, "이어서 해줘", **self.d).stdout)  # 트리거가 걸리면 전문은 그대로
        other = dict(self.d, session_id="s2")
        self.assertIn("HANDOFF.md가 있다", self.run_hook(self.root, "README 고쳐줘", **other).stdout)  # 새 세션에는 다시

    def test_opened_in_a_subfolder_finds_the_handoff_at_the_git_top(self):
        # 12-23: 저장소 하위 폴더에서 열면 "where were we?"에도 아무것도 안 들어갔고, 인계서가 있다는 한 줄도 없었다
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.write(self.root, "HANDOFF.md", "# Session Handoff\n최상위 다음 행동\n")
        self.write(self.root, "pkg/a.py", "")
        self.write(self.root, "own/HANDOFF.md", "# Session Handoff\n하위 다음 행동\n")
        pkg, own = os.path.join(self.root, "pkg"), os.path.join(self.root, "own")
        self.assertIn(f"인계서 {os.path.realpath(self.root)}/HANDOFF.md가 있다", self.run_hook(pkg, "README 고쳐줘", **self.d).stdout)
        out = self.run_hook(pkg, "이어서", **self.d).stdout
        self.assertIn("최상위 다음 행동", out)
        # 머리말이 실제 경로를 말한다 — `HANDOFF.md`로만 고쳐 쓰면 pkg/에 새 파일이 생겨 최상위 것을 가린다(리뷰 12-23)
        self.assertIn(f"아래는 이 저장소 HANDOFF.md의 전문이다 ({os.path.realpath(self.root)}/HANDOFF.md). 파일을 다시", out)
        out = self.run_hook(pkg, "이어서", {"BATON_LANG": "en"}, session_id="s3").stdout  # 초안 줄이 먼저라 경로가 길면 상대 경로로 적는다
        self.assertRegex(out, r"Below is this repo's full HANDOFF\.md \((?:%s|\.\.)/HANDOFF\.md\)\. No need" % re.escape(os.path.realpath(self.root)))
        self.assertIn("HANDOFF.md의 전문이다. 파일을 다시", self.run_hook(self.root, "이어서", session_id="s4").stdout)  # 최상위에서 열면 그대로
        out = self.run_hook(own, "이어서", session_id="s2").stdout  # 하위 폴더에 따로 둔 인계서가 먼저다
        self.assertIn("하위 다음 행동", out)
        self.assertNotIn("최상위 다음 행동", out)

    def test_trigger_word_deep_in_a_long_prompt_gets_the_pointer_not_the_full_handoff(self):
        # 12-23 기록: 하루 두 번 도는 2,144자 지시문 끝의 "글 준비가 이어서 돈다"에 전문(약 9,300자)이 10번 들어갔다
        self.write(self.root, "HANDOFF.md", "# Session Handoff\n다음 행동\n")
        n = [0]
        def ctx(prompt, **env):
            n[0] += 1
            return self.run_hook(self.root, prompt, env, session_id=f"long{n[0]}", transcript_path=self.tr).stdout
        for prompt in ("# 소식 수집 (자동 실행용 지시)\n" + "가" * 2080 + "\n알림은 보내지 않는다(글 준비가 이어서 돈다).",
                       "가" * 1100 + "\n이어서 해 줘"):  # 사람이 긴 글 뒤에 부탁한 것도 첫 프롬프트의 한 줄은 받는다
            out = ctx(prompt)
            self.assertNotIn("다음 행동", out)
            self.assertIn("HANDOFF.md가 있다", out)
        self.assertNotIn("다음 행동", ctx("가" * 1100 + " 마저 하자", BATON_HANDOFF_TRIGGERS_EXTRA="마저 하자"))  # 사용자가 더한 말도 같다
        for prompt in ("이어서 해 줘. 참고 자료:\n" + "가" * 2000,  # 앞머리에서 부르면 긴 글이어도 전문
                       "가" * 990 + "\n이어서",  # 1,000자까지는 예전 그대로
                       "[Orca: 새 메시지]\n<<<\n" + "가" * 1100 + "\n>>>\n이어서 해 줘"):  # 오르카가 붙인 자료 칸은 사람 글이 아니다
            self.assertIn("다음 행동", ctx(prompt))

    def test_no_pointer_after_full_handoff_and_again_after_compaction(self):
        self.write(self.root, "HANDOFF.md", "다음 행동\n")
        self.assertIn("다음 행동", self.run_hook(self.root, "이어서", **self.d).stdout)
        self.assertEqual(self.run_hook(self.root, "README 고쳐줘", **self.d).stdout, "")
        with open(self.tr, "a", encoding="utf-8") as f:
            f.write('{"type":"system","subtype":"compact_boundary","content":"Conversation compacted"}\n')
        r = self.run_hook(self.root, "README 고쳐줘", **self.d)
        self.assertIn("HANDOFF.md가 있다.", r.stdout)  # 작성일이 없으면 괄호 없이
        self.assertEqual(self.run_hook(self.root, "README 고쳐줘", **self.d).stdout, "")

    def test_nothing_without_handoff_off_switch_machine_or_memory(self):
        self.assertEqual(self.run_hook(self.root, "README 고쳐줘", **self.d).stdout, "")  # 인계서 없음
        self.write(self.root, "HANDOFF.md", "다음 행동\n")
        for env in ({"BATON_HANDOFF_POINTER": "off"}, {"BATON_HANDOFF_INJECT": "off"}):
            self.assertEqual(self.run_hook(self.root, "README 고쳐줘", env, **self.d).stdout, "", env)
        r = self.run_hook(self.root, '<agent-message from="a1">\nREADME 고쳐줘', **self.d)
        self.assertEqual(r.stdout, "")
        self.assertEqual(self.run_hook(self.root, "README 고쳐줘").stdout, "")  # 세션 id가 없으면 기억을 못 해 매번 쌓이므로 안 넣는다
        self.assertIn("HANDOFF.md가 있다", self.run_hook(self.root, "README 고쳐줘", **self.d).stdout)  # 위 셋은 기억을 남기지 않았다

    def test_english(self):
        day = "2020-01-02"  # 고정 날짜 — "어제"를 계산하면 자정 근처에 훅과 테스트의 날짜가 어긋난다
        self.write(self.root, "HANDOFF.md", f"# Session Handoff (written: {day})\nnext\n")
        r = self.run_hook(self.root, "keep going on the migration", {"BATON_LANG": "en"}, **self.d)
        self.assertRegex(r.stdout, rf"This repo has a session handoff, HANDOFF\.md \(written {day}, \d+ days ago\)\. If this message continues")


class HandoffDueTest(unittest.TestCase):
    """Stop 훅이 인계서를 쓰게 하기로 정하면 막지 않고(hooks/handoff-check.py), 그 대화의 다음 프롬프트에 이 훅이 "이번 턴의 답을 쓰기
    전에 인계서부터"를 맥락 끝에 한 번 넣는다(소유자 결정 12-12). 인계서 전문을 넣는 프롬프트에서도 함께 가고, 합쳐서 출력 상한 안이다."""
    run_hook, write, last_acted = HandoffInjectTest.run_hook, HandoffInjectTest.write, HandoffInjectTest.last_acted

    def stop(self, root, sid="s1"):
        """root에서 파일 3개를 고친 대화의 Stop — 아무것도 내지 않아야 한다(막지 않는다)."""
        tr = os.path.join(root, "s.jsonl")
        with open(tr, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": os.path.join(root, n)}}]}}) for n in ("a.py", "b.py", "c.py")))
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root, XDG_CACHE_HOME=os.path.join(root, ".cache"),
                   BATON_LOG=os.path.join(root, ".test-runs.jsonl"), CLAUDE_CONFIG_DIR=os.path.join(root, "claude"))
        for k in ("BATON_HANDOFF_AUTO", "BATON_HANDOFF_NUDGE", "BATON_HANDOFF_NUDGE_FILES", "BATON_SPLIT_NOTICE"):
            env.pop(k, None)
        r = subprocess.run([sys.executable, os.path.join(HERE, "handoff-check.py")], text=True, capture_output=True, env=env,
                           input=json.dumps({"hook_event_name": "Stop", "transcript_path": tr, "session_id": sid, "cwd": root}))
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_request_goes_after_the_full_handoff_within_the_limit(self):
        hook = HookOutputBudgetTest.load(self)
        with tempfile.TemporaryDirectory() as root:
            self.stop(root)  # 인계서가 없을 때 정했다 — 그 뒤 가장 큰 인계서가 생겼다
            HookOutputBudgetTest.write_handoff(self, root, hook.handoff_check.MAX_CHARS)
            ctx = self.run_hook(root, "이어서", session_id="s1").stdout
            self.assertTrue(ctx.startswith("[baton] 아래는 이 저장소 HANDOFF.md의 전문이다"), ctx[:80])
            due = ctx[ctx.index("[baton] 이 세션에서 인계서"):]
            self.assertIn("이번 턴의 최종 답을 쓰기 전에", due)
            self.assertTrue(due.endswith("이 요청은 세션에 한 번만 나온다."), due[-80:])
            self.assertLessEqual(len(ctx), hook.LIMIT_CHARS)  # 요청 몫만큼 인계서를 덜 넣는다(어차피 고치려고 연다)
            self.assertIn("줄까지만 넣었다", ctx)
            self.assertEqual(self.last_acted(root)["handoff_due"], len(due))

    def test_request_goes_in_without_a_trigger(self):
        with tempfile.TemporaryDirectory() as root:
            self.stop(root)
            due = self.run_hook(root, "고마워", session_id="s1").stdout
            self.assertTrue(due.startswith("[baton] 이 세션에서 인계서"), due)
            self.assertEqual(self.run_hook(root, "고마워", session_id="s1").stdout, "")  # 한 번 넣었다
            self.write(root, "HANDOFF.md", "# Session Handoff (작성: 2026-12-12)\n- 다음 행동\n")
            self.stop(root, "s2")  # 이번에는 인계서가 있다 — 요청에 남은 자리 한 줄이 붙는다
            pointer, req = self.run_hook(root, "고마워", session_id="s2").stdout.split("\n", 1)
            self.assertTrue(pointer.startswith("[baton] 이 저장소에 지난 세션 인계서 HANDOFF.md가 있다"), pointer)  # 안내 한 줄 뒤에
            self.assertTrue(req.startswith("[baton] 이 세션에서 인계서") and req.endswith("이 요청은 세션에 한 번만 나온다."), req)
            self.stop(root, "s3")
            off = self.run_hook(root, "고마워", session_id="s3", extra_env={"BATON_HANDOFF_INJECT": "off"}).stdout
            self.assertEqual(off, req)  # 주입을 꺼도 요청은 간다(Stop 쪽 스위치가 정한 일)

    def test_request_survives_a_crash_before_it_is_written_out(self):
        # 12-12 #125 검토 LOW: 요청 파일을 읽자마자 지워, 그 뒤 인계서 주입이나 출력에서 죽으면 요청이 맥락에 못 가고 사라졌다
        import io
        hook = HookOutputBudgetTest.load(self)
        with tempfile.TemporaryDirectory() as root:
            env = {"CLAUDE_PROJECT_DIR": root, "XDG_CACHE_HOME": os.path.join(root, ".cache"),
                   "BATON_LOG": os.path.join(root, ".test-runs.jsonl")}
            due = os.path.join(root, ".cache", "baton", "handoff-seen", "s1", "due")
            self.write(root, os.path.relpath(due, root), "[baton] 요청\n")
            broken = mock.Mock(write=mock.Mock(side_effect=BrokenPipeError))
            crashes = (mock.patch.object(hook, "inject_handoff", side_effect=RuntimeError),
                       mock.patch.object(hook.sys, "stdout", broken))
            with mock.patch.dict(os.environ, env), mock.patch.object(hook, "read_input", lambda: {"prompt": "고마워", "session_id": "s1"}):
                for k in ("BATON_HANDOFF_AUTO", "BATON_HANDOFF_NUDGE", "BATON_SPLIT_NOTICE"):
                    os.environ.pop(k, None)
                for crash in crashes:
                    with crash, self.assertRaises(Exception):
                        hook.main()
                    self.assertTrue(os.path.exists(due), crash)  # 다음 사람 프롬프트가 받는다
                out = io.StringIO()
                with mock.patch.object(hook.sys, "stdout", out):
                    hook.main()
            self.assertIn("[baton] 요청", out.getvalue())
            self.assertFalse(os.path.exists(due))  # 실린 뒤에만 지운다

    def test_request_goes_in_once_when_it_cannot_be_deleted(self):
        # 12-13 리뷰 LOW: 출력 뒤 지우기가 실패하면 매 프롬프트에 같은 요청이 다시 들어갔다 — 비워 두면 take_due가 넣지 않는다
        import io
        hook = HookOutputBudgetTest.load(self)
        with tempfile.TemporaryDirectory() as root:
            env = {"CLAUDE_PROJECT_DIR": root, "XDG_CACHE_HOME": os.path.join(root, ".cache"),
                   "BATON_LOG": os.path.join(root, ".test-runs.jsonl")}
            due = os.path.join(root, ".cache", "baton", "handoff-seen", "s1", "due")
            self.write(root, os.path.relpath(due, root), "[baton] 요청\n")
            outs = []
            with mock.patch.dict(os.environ, env), mock.patch.object(hook, "read_input", lambda: {"prompt": "고마워", "session_id": "s1"}), \
                    mock.patch.object(hook.os, "remove", side_effect=PermissionError):
                for k in ("BATON_HANDOFF_AUTO", "BATON_HANDOFF_NUDGE", "BATON_SPLIT_NOTICE"):
                    os.environ.pop(k, None)
                for _ in range(2):
                    out = io.StringIO()
                    with mock.patch.object(hook.sys, "stdout", out):
                        hook.main()
                    outs.append(out.getvalue())
            self.assertIn("[baton] 요청", outs[0])
            self.assertNotIn("[baton] 요청", outs[1])
            with open(due, encoding="utf-8") as f:
                self.assertEqual(f.read(), "")


class GoalShiftTest(unittest.TestCase):
    """앞서 넣은 인계서의 목표·다음 행동이 이 대화 밖에서 바뀌면, 트리거 말이 없는 사람 프롬프트에도 그 두 절의 바뀐 줄만 한 번 넣는다."""
    run_hook, write, session, last_acted = (HandoffInjectTest.run_hook, HandoffInjectTest.write, HandoffInjectTest.session,
                                            HandoffInjectTest.last_acted)
    BASE = ("# 인계서\n\n## 목표와 완료 조건\n- 로그인 고치기\n\n## 확인된 사실과 결정\n- 사실 하나\n\n"
            "## 남은 리스크와 다음 행동\n- 테스트 돌리기\n")
    NEW_GOAL = BASE.replace("- 로그인 고치기\n", "- 결제 고치기\n").replace("- 사실 하나\n", "- 사실 둘\n")

    def start(self, root):
        d = self.session(root)
        self.write(root, "HANDOFF.md", self.BASE)
        self.assertIn("HANDOFF.md의 전문", self.run_hook(root, "이어서", **d).stdout)
        return d

    def append(self, d, *recs):
        with open(d["transcript_path"], "a", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, separators=(",", ":")) + "\n")  # 실제 기록처럼 공백 없이 — 압축 표지를 그 모양으로 찾는다

    def bash(self, d, cmd, result_ts):
        self.append(d, {"type": "assistant", "message": {"content": [
                        {"type": "tool_use", "id": "toolu_b1", "name": "Bash", "input": {"command": cmd}}]}},
                    {"type": "user", "timestamp": result_ts, "message": {"content": [
                        {"type": "tool_result", "tool_use_id": "toolu_b1", "content": "ok"}]}})

    def test_goal_change_outside_goes_in_once_without_trigger(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            out = self.run_hook(root, "로그 화면 봐 줘", **d).stdout
            self.assertIn("목표·다음 행동이", out)
            self.assertEqual(out.split("\n\n", 1)[1], "## 목표와 완료 조건\n- - 로그인 고치기\n+ - 결제 고치기\n")  # 다른 절 변경은 안 넣는다
            self.assertEqual(self.last_acted(root)["goal_shift"], len(out))
            self.assertEqual(self.run_hook(root, "계속", **d).stdout, "")  # 같은 판은 한 번만
            self.assertIsNone(self.last_acted(root).get("goal_shift"))
            # 트리거가 걸리면 기존 주입이 앞서 넣은 전문과 견줘 다른 절 변경까지 전한다(이 작은 글은 바뀐 줄이 절반을 넘어 전문)
            self.assertIn("- 사실 둘", self.run_hook(root, "이어서", **d).stdout)

    def test_other_sections_only_inject_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.BASE.replace("- 사실 하나\n", "- 사실 둘\n"))
            self.assertEqual(self.run_hook(root, "로그 화면 봐 줘", **d).stdout, "")

    def test_next_action_change_goes_in(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.BASE.replace("- 테스트 돌리기\n", "- 출시\n"))
            out = self.run_hook(root, "로그 화면 봐 줘", **d).stdout
            self.assertEqual(out.split("\n\n", 1)[1], "## 남은 리스크와 다음 행동\n- - 테스트 돌리기\n+ - 출시\n")

    def test_no_note_when_this_conversation_touched_the_file(self):
        with tempfile.TemporaryDirectory() as root:  # Read·Edit·Write로 만졌다 — Claude Code가 바뀐 것을 스스로 알린다
            d = self.start(root)
            self.append(d, {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "toolu_r1", "name": "Read", "input": {"file_path": os.path.join(root, "HANDOFF.md")}}]}})
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertEqual(self.run_hook(root, "로그 화면 봐 줘", **d).stdout, "")
            self.assertEqual(self.last_acted(root)["goal_shift_skip"], "seen")
        with tempfile.TemporaryDirectory() as root:  # Bash로 쓴 결과가 파일 수정 뒤 — 이 대화가 지금 판을 안다
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.bash(d, "python3 fix.py HANDOFF.md", "2099-01-01T00:00:00.000Z")
            self.assertEqual(self.run_hook(root, "로그 화면 봐 줘", **d).stdout, "")
        with tempfile.TemporaryDirectory() as root:  # Bash로 읽은 것이 바뀌기 전 — 알린다
            d = self.start(root)
            self.bash(d, "cat HANDOFF.md", "2000-01-01T00:00:00.000Z")
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertIn("목표·다음 행동이", self.run_hook(root, "로그 화면 봐 줘", **d).stdout)
        with tempfile.TemporaryDirectory() as root:  # 서브에이전트(사이드체인)가 읽은 것은 본선이 안 본 것이다
            d = self.start(root)
            self.append(d, {"type": "assistant", "isSidechain": True, "message": {"content": [
                {"type": "tool_use", "id": "toolu_r2", "name": "Read", "input": {"file_path": os.path.join(root, "HANDOFF.md")}}]}})
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertIn("목표·다음 행동이", self.run_hook(root, "로그 화면 봐 줘", **d).stdout)

    def test_no_note_for_machine_off_compacted_or_never_injected(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertEqual(self.run_hook(root, "<task-notification>\n<status>completed</status>\n</task-notification>", **d).stdout, "")
            self.assertEqual(self.run_hook(root, "로그 화면 봐 줘", {"BATON_GOAL_SHIFT": "off"}, **d).stdout, "")
            self.append(d, {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"})
            self.assertNotIn("목표·다음 행동이", self.run_hook(root, "로그 화면 봐 줘", **d).stdout)  # 압축 뒤엔 안내 한 줄만 다시 간다
        with tempfile.TemporaryDirectory() as root:  # 전문을 넣은 적 없는 대화(안내 한 줄만) — 앞서 넣은 목표가 없다
            d = self.session(root)
            self.write(root, "HANDOFF.md", self.BASE)
            self.assertIn("인계서 HANDOFF.md가 있다", self.run_hook(root, "로그 화면 봐 줘", **d).stdout)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertEqual(self.run_hook(root, "계속", **d).stdout, "")

    def test_english(self):
        with tempfile.TemporaryDirectory() as root:
            d, env = self.session(root), {"BATON_LANG": "en"}
            base = "# Handoff\n\n## Goal and done criteria\n- fix login\n\n## Risks and next actions\n- run tests\n"
            self.write(root, "HANDOFF.md", base)
            self.run_hook(root, "continue from the handoff", env, **d)
            self.write(root, "HANDOFF.md", base.replace("- run tests\n", "- ship it\n"))
            out = self.run_hook(root, "look at the log screen", env, **d).stdout
            self.assertIn("have since changed outside", out)
            self.assertEqual(out.split("\n\n", 1)[1], "## Risks and next actions\n- - run tests\n+ - ship it\n")

    def test_no_repeat_when_only_other_sections_change_again(self):
        # 리뷰 12-14 MEDIUM: 알린 뒤 다른 절만 또 바뀌면 같은 알림이 매번 다시 들어갔다(파일 전체 해시로 기억해서)
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertIn("목표·다음 행동이", self.run_hook(root, "로그 화면 봐 줘", **d).stdout)
            self.write(root, "HANDOFF.md", self.NEW_GOAL.replace("- 사실 둘\n", "- 사실 셋\n"))
            self.assertEqual(self.run_hook(root, "계속", **d).stdout, "")
            # 목표가 또 바뀌면 이미 알린 판과 견준다 — 첫 변경을 다시 넣지 않는다
            self.write(root, "HANDOFF.md", self.NEW_GOAL.replace("- 결제 고치기\n", "- 환불 고치기\n"))
            out = self.run_hook(root, "계속", **d).stdout
            self.assertEqual(out.split("\n\n", 1)[1], "## 목표와 완료 조건\n- - 결제 고치기\n+ - 환불 고치기\n")

    def test_read_with_other_letter_case_counts_as_touched(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.append(d, {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "toolu_r3", "name": "Read", "input": {"file_path": os.path.join(root, "handoff.md")}}]}})
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            self.assertEqual(self.run_hook(root, "로그 화면 봐 줘", **d).stdout, "")

    def test_off_outside_claude_code_and_quiet_log_without_injection(self):
        # 리뷰 12-14 MEDIUM: Codex 기록은 도구 호출 모양이 달라 AI가 직접 고친 것을 "밖에서 바뀜"으로 읽었다 — Claude Code에서만 켠다
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.NEW_GOAL)
            hook = HookOutputBudgetTest.load(self)
            with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": os.path.join(root, ".cache")}):
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
                self.assertEqual(hook.goal_shift(root, d, False, 9000), ("", "off", None))
                os.environ["CLAUDE_PROJECT_DIR"] = root
                self.assertIn("목표·다음 행동이", hook.goal_shift(root, d, False, 9000)[0])
                # 전문을 넣은 적 없는 대화에는 까닭도 남기지 않는다(리뷰 LOW, 로그 잡음)
                self.assertEqual(hook.goal_shift(root, self.session(root, "s9"), True, 9000), ("", None, None))

    def test_rewrite_sends_sections_whole_when_shorter_than_changed_lines(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            self.write(root, "HANDOFF.md", self.BASE.replace("- 로그인 고치기\n", "- 결제\n").replace("- 테스트 돌리기\n", "- 출시\n"))
            out = self.run_hook(root, "로그 화면 봐 줘", **d).stdout
            self.assertIn("통째로", out)
            self.assertEqual(out.split("\n\n", 1)[1], "## 목표와 완료 조건\n- 결제\n\n## 남은 리스크와 다음 행동\n- 출시\n")

    def test_big_change_says_open_the_file(self):
        with tempfile.TemporaryDirectory() as root:
            d = self.start(root)
            many = "".join(f"- 새 목표 {i}번은 이렇게 길게 적은 줄이다\n" for i in range(200))
            self.write(root, "HANDOFF.md", self.BASE.replace("- 로그인 고치기\n", many))
            out = self.run_hook(root, "로그 화면 봐 줘", **d).stdout
            self.assertIn("두 절을 연다", out)
            self.assertNotIn("새 목표 3번", out)


if __name__ == "__main__":
    unittest.main()
