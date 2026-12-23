#!/usr/bin/env python3
"""개념 지도 후보(설계안 8절): 세션 기록 → 턴 → 별칭·새 개념 후보 → 결정론 검증 → 사람 승격 → 조립기가 그 별칭으로 고른다."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import time
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import candidates, compiler, notes, setup_scan, rules

MAP = """# 개념

## 1. 세이브 — 저장과 불러오기

- **메타**: 상태=구현 · 확인=2026-09-01(`0000000`) · 파일=`src/save/save.ts` · 이웃=없음
본문

## 2. 레벨 — 맵 구성

- **메타**: 상태=구현 · 확인=2026-09-01(`0000000`) · 파일=`src/level/map.ts` · 이웃=개념 1(전제) · 별칭=스테이지
"""
FILES = ["src/save/save.ts", "src/level/map.ts", "src/fx/particle.ts", "src/fx/glow.ts", "src/fx/old.ts"]
DAYS = ["2026-09-01", "2026-09-03", "2026-09-05"]


def turn(day, text, *files):
    return {"day": day, "text": text, "files": set(files)}


def user(text, ts, **kw):
    return {"type": "user", "timestamp": ts, "message": {"content": text}, **kw}


def edit(path, ts, name="Edit"):
    return {"type": "assistant", "timestamp": ts,
            "message": {"content": [{"type": "tool_use", "name": name, "input": {"file_path": path}}]}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(os.path.join(self.tmp.name, "repo"))
        for f in FILES:
            os.makedirs(os.path.dirname(os.path.join(self.repo, f)), exist_ok=True)
            open(os.path.join(self.repo, f), "w").close()
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(MAP)
        self.home = os.path.join(self.tmp.name, "home")
        p = mock.patch.dict(os.environ, {"HOME": self.home, "XDG_CACHE_HOME": os.path.join(self.tmp.name, "cache"),
                                         "BATON_LANG": "ko"})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        os.environ.pop("XDG_CONFIG_HOME", None)  # 실제 설정의 개인 자료 목록을 읽지 않게

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, sid, records, cwd=None, entry="cli", folder=None, subagent=None):
        folder = folder or re.sub(r"[^A-Za-z0-9]", "-", cwd or self.repo)
        d = os.path.join(self.home, ".claude", "projects", folder)
        os.makedirs(d, exist_ok=True)
        head = {"type": "system", "timestamp": "2026-09-01T00:00:00Z", "cwd": cwd or self.repo, "entrypoint": entry}
        with open(os.path.join(d, sid + ".jsonl"), "w", encoding="utf-8") as fh:
            for r in [head] + records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        if subagent:
            os.makedirs(os.path.join(d, sid, "subagents"), exist_ok=True)
            with open(os.path.join(d, sid, "subagents", "agent-1.jsonl"), "w", encoding="utf-8") as fh:
                for r in subagent:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return os.path.join(d, sid + ".jsonl")

    def run_main(self, argv):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return candidates.main(argv)

    def p(self, rel):
        return os.path.join(self.repo, rel)


class When(unittest.TestCase):
    def test_offsets_without_colon_and_z_parse_on_every_python(self):
        # Python 3.9의 fromisoformat은 '+0900'·'Z'를 못 읽는다(CI 3.9 잡) — 같은 순간으로 읽어야 한다
        a = candidates.when("2026-09-01T09:00:00+0900")
        self.assertEqual(a, candidates.when("2026-09-01T00:00:00Z"))
        self.assertEqual(a, candidates.when("2026-09-01T09:00:00+09:00"))
        self.assertEqual(candidates.when("2026-09-01T00:00:00.123-0130"), candidates.when("2026-09-01T01:30:00.123Z"))
        self.assertIsNotNone(candidates.when("2026-09-01T00:00:00"))   # 타임존 없음 → UTC
        self.assertIsNone(candidates.when("어제"))
        self.assertIsNone(candidates.when(None))


class PhrasesMoved(unittest.TestCase):
    def test_setup_scan_uses_same_definition(self):
        self.assertIs(setup_scan.phrases, rules.phrases)
        self.assertEqual(rules.phrases("체크포인트 기록 고쳐줘 1 a"),
                         {"체크포인트", "기록", "고쳐줘", "체크포인트 기록", "기록 고쳐줘"})


class Sessions(Base):
    def test_scope_entry_and_duplicate_filters(self):
        mine = self.session("s1", [])
        self.session("s2", [], cwd=os.path.join(self.repo, "src"))                      # 하위 폴더에서 연 세션 — 포함
        self.session("s3", [], cwd=self.repo + "-fix")                                   # 같은 접두사 다른 폴더, 저장소 언급 없음 — 제외
        self.session("s4", [], entry="sdk-cli")                                          # claude -p — 제외
        self.session("s5", [edit(self.p("src/save/save.ts"), "2026-09-02T00:00:00Z")], cwd="/elsewhere")  # 밖에서 열고 이 저장소를 고침 — 포함
        self.session("s6", [edit("/elsewhere/x.ts", "2026-09-02T00:00:00Z")], cwd="/elsewhere")          # 무관 — 세지도 않음
        self.session("s1", [user("긴 사본", "2026-09-02T00:00:00Z")], folder=re.sub(r"[^A-Za-z0-9]", "-", self.repo) + "-old")
        paths, by = candidates.session_files(self.repo)
        self.assertEqual(sorted(os.path.basename(p) for p in paths), ["s1.jsonl", "s2.jsonl", "s5.jsonl"])
        self.assertNotIn(mine, paths)  # 사본 중 더 긴 것을 쓴다
        self.assertEqual(by, {"opened_here": 2, "opened_elsewhere": 1, "non_cli": 1, "duplicate": 1})

    def test_mentions_across_chunk_boundary(self):
        f = os.path.join(self.tmp.name, "x.jsonl")
        needle = (self.repo + "/").encode()
        with mock.patch.object(candidates, "CHUNK", 7):
            for pad in range(0, 15):
                with open(f, "wb") as fh:
                    fh.write(b"a" * pad + needle + b"z")
                self.assertTrue(candidates.mentions(f, needle), pad)
            with open(f, "wb") as fh:
                fh.write(b"a" * 5 + needle[:-1] + b"z")
            self.assertFalse(candidates.mentions(f, needle))

    def test_no_home_means_no_sessions(self):
        with mock.patch.dict(os.environ, {"HOME": ""}):
            self.assertEqual(candidates.session_files(self.repo)[0], [])

    def test_read_turns(self):
        path = self.session("s1", [
            edit(self.p("src/level/map.ts"), "2026-09-01T03:00:00Z"),            # 첫 프롬프트 전 — 어느 턴에도 없음
            user("체크포인트 기록 고쳐줘", "2026-09-01T03:01:00Z"),
            edit(self.p("src/save/save.ts"), "2026-09-01T03:02:00Z"),
            edit(self.p("src/level/map.ts"), "2026-09-01T03:02:30Z", name="Read"),  # 읽기는 안 센다
            edit(self.p("HANDOFF.md"), "2026-09-01T03:02:40Z"),                   # 허브
            edit("/etc/hosts", "2026-09-01T03:02:50Z"),                           # 저장소 밖
            user("<command-name>/clear</command-name>", "2026-09-01T03:03:00Z"),
            edit(self.p("src/fx/glow.ts"), "2026-09-01T03:03:30Z"),
            user("[{\"tool_result\"}]", "2026-09-01T03:03:40Z", isMeta=True),
            {"type": "user", "timestamp": "2026-09-01T03:03:41Z",
             "message": {"content": [{"type": "tool_result", "content": "결과"}, {"type": "text", "text": "도구 결과"}]}},
            user("This session is being continued from a previous conversation", "2026-09-01T03:03:42Z"),
            user("곁가지 프롬프트", "2026-09-01T03:03:43Z", isSidechain=True),
            user("반짝이 효과", "2026-09-01T03:04:00Z"),
        ], subagent=[edit(self.p("src/fx/particle.ts"), "2026-09-01T03:05:00Z", name="Write")])
        turns = candidates.read_turns(self.repo, path)
        self.assertEqual([(t["text"], t["files"]) for t in turns],
                         [("체크포인트 기록 고쳐줘", {"src/save/save.ts"}),
                          (None, {"src/fx/glow.ts"}),
                          ("반짝이 효과", {"src/fx/particle.ts"})])
        self.assertTrue(all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", t["day"]) for t in turns))

    def test_edits_in_worktrees_and_shell_count(self):
        # 실사용(12-18): 코드는 거의 작업 사본(git worktree)과 셸 명령으로 고쳤다 — 그것을 못 봐 고친 턴이 596턴 중 2턴이었다
        wt = os.path.join(self.tmp.name, "repo-wt", "fix")
        other = os.path.join(self.tmp.name, "other-wt")
        def bash(cmd, ts, cwd=None):
            r = {"type": "assistant", "timestamp": ts,
                 "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}
            return dict(r, cwd=cwd) if cwd else r
        path = self.session("s1", [
            user("세이브 고쳐줘", "2026-09-01T03:00:00Z"),
            bash("cd %s && git worktree add -q -b fix %s origin/main" % (self.repo, wt), "2026-09-01T03:00:10Z"),
            bash("git -C /elsewhere worktree add %s" % other, "2026-09-01T03:00:20Z"),          # 다른 저장소의 작업 사본
            edit(os.path.join(wt, "src/save/save.ts"), "2026-09-01T03:01:00Z"),
            edit(os.path.join(other, "src/fx/old.ts"), "2026-09-01T03:01:10Z"),
            edit(self.p(".claude/worktrees/agent-1/src/level/map.ts"), "2026-09-01T03:01:20Z"),  # 에이전트 작업 사본
            user("반짝이 효과", "2026-09-02T03:00:00Z"),
            bash("cd %s && sed -i '' 's/a/b/' src/fx/glow.ts" % wt, "2026-09-02T03:01:00Z"),
            bash("python3 - <<'X'\np='src/fx/particle.ts'; open(p,'w').write('')\nX", "2026-09-02T03:02:00Z", cwd=self.repo),
            bash("echo hi > %s/src/fx/old.ts && x=$((1 > 2)) && echo , > /dev/null" % wt, "2026-09-02T03:03:00Z"),
            bash("cat > src/nope.ts <<'X'\nX", "2026-09-02T03:04:00Z", cwd=self.repo),       # 저장소에 없던 파일 — 잡음으로 본다
        ])
        roots = candidates.worktree_roots(self.repo, [path])
        self.assertEqual(roots, [wt])
        turns = candidates.read_turns(self.repo, path, roots)
        self.assertEqual([(t["text"], t["files"]) for t in turns],
                         [("세이브 고쳐줘", {"src/save/save.ts", "src/level/map.ts"}),
                          ("반짝이 효과", {"src/fx/glow.ts", "src/fx/particle.ts", "src/fx/old.ts"})])

    def test_shell_writes(self):
        w = candidates.shell_writes
        self.assertEqual(w("sed -i '' -e 's/a/b/' a.py b.py", "/r"), ["/r/a.py", "/r/b.py"])
        self.assertEqual(w("cd sub && perl -pi -e 's/x/y/' c.py", "/r"), ["/r/sub/c.py"])
        self.assertEqual(w("echo x >> log.txt; tee -a t.md < in", "/r"), ["/r/log.txt", "/r/t.md"])
        self.assertEqual(w("cmd 2>&1 > /dev/null; a=$(b) > \"$S/x\"", "/r"), [])       # /dev/·변수 경로는 버린다
        self.assertEqual(w("python3 - <<'E'\nopen('~/x/y.md','w')\nq = 'z.py'\nopen(q, \"a\")\nE", "/r"),
                         [os.path.expanduser("~/x/y.md"), "/r/z.py"])
        self.assertEqual(w("grep -n x a.py | head > /dev/null", "/r"), [])

    def test_day_is_local_date_and_naive_time_is_utc(self):
        path = self.session("s1", [user("밤 작업", "2026-09-01T23:30:00Z"), user("타임존 없음", "2026-09-02T23:30:00")])
        with mock.patch.dict(os.environ, {"TZ": "Asia/Seoul"}):
            time.tzset()
            try:
                turns = candidates.read_turns(self.repo, path)
            finally:
                os.environ.pop("TZ", None)
        time.tzset()
        self.assertEqual([t["day"] for t in turns], ["2026-09-02", "2026-09-03"])

    def test_resumed_copy_counts_once(self):
        recs = [dict(user("체크포인트 고쳐줘", f"{d}T03:00:00Z"), uuid=f"u{i}") for i, d in enumerate(DAYS)]
        self.session("s1", recs)
        self.session("s2", recs[:2])  # --resume 사본
        with mock.patch.object(candidates.compiler, "git", return_value=None):
            d = candidates.scan(self.repo)
        self.assertEqual(d["counts"]["prompt_turns"], 3)
        self.assertEqual(d["sessions_by"]["turn_copied"], 2)


class Build(Base):
    def test_alias_candidate_needs_three_days_and_unmatched_prompt(self):
        turns = [turn(d, "체크포인트 기록 고쳐줘", "src/save/save.ts") for d in DAYS]
        turns += [turn(DAYS[0], "세이브 체크포인트 손봐", "src/save/save.ts")]     # 제목으로 이미 맞음 — 관찰 아님
        turns += [turn(d, "웨이브 순서", "src/level/map.ts") for d in DAYS[:2]]  # 이틀뿐
        d = candidates.build(self.repo, turns)
        got = {(a["concept"], a["phrase"]): a for a in d["aliases"]}
        self.assertIn(("1", "체크포인트"), got)
        self.assertEqual((got[("1", "체크포인트")]["days"], got[("1", "체크포인트")]["hits"],
                          got[("1", "체크포인트")]["misfires"]), (3, 3, 0))
        self.assertFalse(any(a["concept"] == "2" for a in d["aliases"]))
        self.assertGreater(d["rejected"]["days"], 0)
        self.assertLessEqual(len([a for a in d["aliases"] if a["concept"] == "1"]), candidates.MAX_ALIASES_PER_CONCEPT)

    def test_misfire_duplicate_and_trigger_are_rejected(self):
        turns = [turn(d, "슬롯 정리 이어서 고쳐줘 스테이지", "src/save/save.ts") for d in DAYS]
        turns += [turn(d, "슬롯 얘기만", "src/fx/old.ts") for d in DAYS] + [turn(DAYS[0], "슬롯 질문")]
        d = candidates.build(self.repo, turns)
        phrases = {a["phrase"] for a in d["aliases"]}
        self.assertNotIn("슬롯", phrases)          # 다른 프롬프트 4번 > 적중 3번
        self.assertNotIn("스테이지", phrases)      # 개념 2의 별칭과 중복
        self.assertFalse(any("이어서" in p for p in phrases))  # 인계 트리거 말
        self.assertIn("고쳐줘", phrases)
        self.assertGreater(d["rejected"]["misfire"], 0)
        self.assertGreater(d["rejected"]["duplicate"], 0)

    def test_new_concept_groups_phrases_by_file_set(self):
        turns = [turn(d, "반짝이 효과 넣어", "src/fx/particle.ts", "src/fx/glow.ts", "src/level/map.ts") for d in DAYS]
        turns += [turn(DAYS[0], "반짝이 한 번", "src/fx/old.ts")]                  # 한 턴만 — 후보 파일 아님
        turns += [turn(d, "웨이브 순서", "src/fx/particle.ts") for d in DAYS[:1]]
        d = candidates.build(self.repo, turns)
        self.assertEqual(len(d["concepts"]), 1)
        c = d["concepts"][0]
        self.assertEqual(c["files"], ["src/fx/glow.ts", "src/fx/particle.ts"])
        self.assertEqual(c["related"], ["2"])
        # 날 같으면 오발화 적은 순, 상한 3개 — '반짝이'는 '반짝이 한 번' 턴(후보 파일 안 고침)에 걸려 오발화 1이라 밀린다
        self.assertEqual([n["phrase"] for n in c["names"]], ["넣어", "반짝이 효과", "효과"])
        self.assertLessEqual(len(c["names"]), candidates.MAX_NAMES)
        self.assertEqual((c["days"], c["hits"]), (3, 3))

    def test_new_concept_is_deterministic_across_hash_seeds(self):
        code = ("import sys, json; sys.path.insert(0, %r); import candidates\n"
                "T = lambda d, x, *f: {'day': d, 'text': x, 'files': set(f)}\n"
                "ts = [T(d, '반짝이 효과', 'src/fx/particle.ts', 'src/fx/glow.ts', 'src/save/save.ts') for d in %r]\n"
                "ts += [T(d, '효과 넣어', 'src/fx/particle.ts', 'src/fx/glow.ts', 'src/level/map.ts') for d in %r]\n"
                "print(json.dumps(candidates.build(%r, ts)['concepts'], ensure_ascii=False))") % (HERE, DAYS, DAYS, self.repo)
        outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                               env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in range(6)}
        self.assertEqual(len(outs), 1, outs)
        self.assertEqual(json.loads(outs.pop())[0]["related"], ["1", "2"])  # 합쳐진 구절들의 턴 전부로

    def test_two_word_phrase_only_from_adjacent_words(self):
        self.assertNotIn("checkpoint slot", rules.phrases("checkpoint.slot 봐줘"))
        self.assertNotIn("slot 체크포인트", rules.phrases("slot, 체크포인트\n기록"))
        self.assertIn("체크포인트 기록", rules.phrases("체크포인트 기록"))
        turns = [turn(d, "checkpoint.slot 봐줘", "src/save/save.ts") for d in DAYS]
        d = candidates.build(self.repo, turns)
        self.assertTrue(d["aliases"])
        for a in d["aliases"]:                     # 후보는 전부 그 프롬프트에 부분 문자열로 있다 → 승격하면 조립기가 고른다
            self.assertIn(a["phrase"], "checkpoint.slot 봐줘")

    def test_untracked_file_is_not_unbound(self):
        turns = [turn(d, "반짝이 효과", "src/fx/particle.ts", "src/fx/glow.ts") for d in DAYS]
        with mock.patch.object(candidates.compiler, "git", return_value="src/fx/particle.ts\0"):
            d = candidates.build(self.repo, turns)
        self.assertEqual([c["files"] for c in d["concepts"]], [["src/fx/particle.ts"]])  # glow.ts는 추적 안 됨

    def test_new_concept_needs_unmatched_prompt_and_existing_unbound_file(self):
        turns = [turn(d, "세이브 반짝이", "src/fx/particle.ts", "src/fx/glow.ts") for d in DAYS]   # 제목으로 맞음
        turns += [turn(d, "유령 파일", "src/gone.ts", "src/gone2.ts") for d in DAYS]              # 지금 없는 파일
        self.assertEqual(candidates.build(self.repo, turns)["concepts"], [])

    def test_dismissed_is_not_emitted(self):
        turns = [turn(d, "체크포인트", "src/save/save.ts") for d in DAYS]
        cid = candidates.cand_id("alias|1|체크포인트")
        d = candidates.build(self.repo, turns, {cid})
        self.assertEqual(d["aliases"], [])
        self.assertEqual(d["rejected"]["dismissed"], 1)

    def test_zero_reasons_are_told_apart(self):
        base = {"aliases": [], "concepts": [], "rejected": {}, "map": "CONCEPTS.md"}
        z = lambda **c: candidates.render({**base, "counts": {"sessions": 1, "turns": 1, "prompt_turns": 1, "edit_turns": 1,
                                                               "concept_turns": 1, "unbound_turns": 0, "concepts": 2,
                                                               "alias_observed": 0, "concept_observed": 0, **c}})
        self.assertIn("재료 부족", z(prompt_turns=0))
        self.assertIn("관찰 0", z())
        self.assertIn("검증에서 모두 빠졌다", z(alias_observed=3))
        d = candidates.build(self.repo, [turn(x, "슬롯 이어서 해줘", "src/save/save.ts") for x in DAYS])
        self.assertEqual(d["rejected"].get("trigger"), 3)   # '이어서'·'슬롯 이어서'·'이어서 해줘'는 관찰 전에 빠지지만 수는 남는다
        self.assertNotIn("이어서", {a["phrase"] for a in d["aliases"]})

    def test_no_map(self):
        os.remove(os.path.join(self.repo, "CONCEPTS.md"))
        d = candidates.build(self.repo, [turn(x, "반짝이", "src/fx/glow.ts", "src/fx/particle.ts") for x in DAYS])
        self.assertEqual(d["counts"]["concepts"], 0)
        self.assertEqual(d["aliases"], [])
        self.assertIn("지도", candidates.render({**d, "counts": {"sessions": 0, **d["counts"]}}))


class Promote(Base):
    def read_map(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), encoding="utf-8") as fh:
            return fh.read()

    def test_adds_field_or_appends_and_keeps_other_lines(self):
        candidates.promote_alias(self.repo, "1", "체크포인트")
        candidates.promote_alias(self.repo, "2", "웨이브")
        after = self.read_map()
        self.assertIn("· 이웃=없음 · 별칭=체크포인트\n", after)
        self.assertIn("· 별칭=스테이지, 웨이브\n", after)
        self.assertEqual([l for l in after.splitlines() if "메타" not in l], [l for l in MAP.splitlines() if "메타" not in l])
        g = compiler.graph(self.repo)
        self.assertEqual(g["nodes"]["1"]["aliases"], ["체크포인트"])
        self.assertEqual(g["nodes"]["2"]["aliases"], ["스테이지", "웨이브"])

    def test_a_linked_map_stays_a_link(self):  # 12-23: 링크가 일반 파일로 바뀌고 원본은 그대로였다
        link, real = os.path.join(self.repo, "CONCEPTS.md"), os.path.join(self.repo, "real.md")
        os.rename(link, real); os.symlink("real.md", link)
        candidates.promote_alias(self.repo, "2", "웨이브")
        self.assertTrue(os.path.islink(link))
        with open(real, encoding="utf-8") as fh:
            self.assertIn("· 별칭=스테이지, 웨이브\n", fh.read())

    def test_keeps_human_written_value_and_crlf(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(MAP.replace("별칭=스테이지", "별칭=스테이지(옛 이름), `맵`").replace("\n", "\r\n"))
        candidates.promote_alias(self.repo, "2", "웨이브")
        candidates.promote_alias(self.repo, "1", "체크포인트")
        with open(os.path.join(self.repo, "CONCEPTS.md"), encoding="utf-8", newline="") as fh:
            after = fh.read()
        self.assertIn("· 별칭=스테이지(옛 이름), `맵`, 웨이브\r\n", after)
        self.assertIn("· 이웃=없음 · 별칭=체크포인트\r\n", after)
        self.assertEqual(after.count("\r\n"), MAP.count("\n"))

    def test_replaces_empty_value_and_ignores_lookalike_key(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(MAP.replace("· 이웃=없음\n", "· 옛별칭=세이브 · 이웃=없음 · 별칭=없음\n"))
        line = candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertTrue(line.endswith("· 옛별칭=세이브 · 이웃=없음 · 별칭=체크포인트"), line)
        self.assertEqual(compiler.graph(self.repo)["nodes"]["1"]["aliases"], ["체크포인트"])

    def test_fenced_example_section_is_not_the_concept(self):
        # 펜스 안의 '## 2.'와 메타 줄은 예시다 — 같은 번호 절로 세지도, 그 메타 줄에 쓰지도 않는다(concepts.walk와 같은 규칙)
        example = "\n```\n## 2. 예시\n- **메타**: 상태=구현 · 파일=없음 · 이웃=없음\n```\n"
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(MAP.replace("본문\n", "본문\n" + example))
        candidates.promote_alias(self.repo, "2", "웨이브")
        after = self.read_map()
        self.assertIn(example, after)
        self.assertIn("· 별칭=스테이지, 웨이브\n", after)

    def test_unclosed_fence_names_the_lost_part(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(MAP.replace("본문\n", "```\n"))
        with self.assertRaises(ValueError) as e:
            candidates.promote_alias(self.repo, "2", "웨이브")
        self.assertIn("열린 채", str(e.exception))
        # 고칠 절이 펜스 앞에 있어도 거절한다 — 파서가 못 읽는 지도에는 쓰지 않는다
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(MAP + "\n```\n## 3. 예시\n")
        with self.assertRaises(ValueError) as e:
            candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertIn("열린 채", str(e.exception))
        self.assertNotIn("체크포인트", self.read_map())

    def test_meta_line_must_be_the_one_readers_use(self):
        # 읽는 쪽(compiler.graph·concepts.py meta)은 절 본문의 첫 메타 줄을 쓴다 — 펜스 안 줄도 센다.
        # 그 줄이 펜스 안이거나 메타 줄이 둘이면 쓰는 쪽과 읽는 쪽이 다른 줄을 볼 수 있어 거절한다
        fenced = MAP.replace("## 2. 레벨 — 맵 구성\n\n", "## 2. 레벨 — 맵 구성\n\n```\n- **메타**: 상태=구현 · 파일=없음\n```\n")
        twice = MAP + "- **메타**: 상태=미결 · 파일=없음 · 이웃=없음\n"
        for text in (fenced, twice):
            with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
                fh.write(text)
            with self.assertRaises(ValueError) as e:
                candidates.promote_alias(self.repo, "2", "웨이브")
            self.assertIn("메타 줄이", str(e.exception))
            self.assertEqual(self.read_map(), text)
        # 펜스 안 메타 줄이 다른 개념 절에 있으면 상관없다
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(fenced)
        candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertEqual(compiler.graph(self.repo)["nodes"]["1"]["aliases"], ["체크포인트"])

    def test_loose_meta_line_spacing(self):
        # 손으로 쓴 메타 줄('**메타**:상태=…', '·별칭=')도 읽는 쪽과 같이 읽고 같은 자리에 쓴다
        loose = MAP.replace("- **메타**: 상태=구현 · 확인=2026-09-01(`0000000`) · 파일=`src/level/map.ts` · 이웃=개념 1(전제) · 별칭=스테이지",
                            "- **메타**:상태=구현 · 파일=`src/level/map.ts` · 이웃=개념 1(전제) ·  별칭=스테이지")
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(loose)
        self.assertEqual(compiler.graph(self.repo)["nodes"]["2"]["aliases"], ["스테이지"])
        candidates.promote_alias(self.repo, "2", "웨이브")
        self.assertIn("·  별칭=스테이지, 웨이브\n", self.read_map())
        self.assertEqual(compiler.graph(self.repo)["nodes"]["2"]["aliases"], ["스테이지", "웨이브"])

    def test_concept_ref_user_name_and_home_name_are_refused(self):
        for bad in ("개념 3 저장", "개념3"):
            with self.assertRaises(ValueError) as e:
                candidates.promote_alias(self.repo, "1", bad)
            self.assertIn("가짜 간선", str(e.exception))
        with mock.patch.object(candidates.getpass, "getuser", return_value="hongkildong"), \
                mock.patch.dict(os.environ, {"HOME": os.path.join(self.tmp.name, "kimcheolsu")}):
            for bad in ("hongkildong 세이브", "kimcheolsu 세이브"):
                with self.assertRaises(ValueError) as e:
                    candidates.promote_alias(self.repo, "1", bad)
                self.assertNotIn(bad.split()[0], str(e.exception))
        self.assertEqual(self.read_map(), MAP)

    def test_write_is_atomic_and_keeps_mode(self):
        path = os.path.join(self.repo, "CONCEPTS.md")
        os.chmod(path, 0o640)
        candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)
        self.assertEqual([f for f in os.listdir(self.repo) if f.endswith(".tmp")], [])
        real = candidates.os.replace
        with mock.patch.object(candidates.os, "replace", side_effect=OSError("디스크")):
            with self.assertRaises(OSError):
                candidates.promote_alias(self.repo, "2", "웨이브")
        self.assertEqual(real, candidates.os.replace)
        self.assertNotIn("웨이브", self.read_map())                       # 실패하면 원래 지도 그대로
        self.assertEqual([f for f in os.listdir(self.repo) if f.endswith(".tmp")], [])  # 임시 파일도 안 남는다

    def test_duplicate_section_number_is_refused(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), "a", encoding="utf-8") as fh:
            fh.write("\n## 2. 레벨 사본\n\n- **메타**: 상태=구현 · 파일=없음 · 이웃=없음\n")
        with self.assertRaises(ValueError):
            candidates.promote_alias(self.repo, "2", "웨이브")

    def test_rejects_bad_input(self):
        for bad in ("a", "x, y", "x (y)", "`x`", "x · y", "없음", "x\ty", "x\ry"):
            with self.assertRaises(ValueError):
                candidates.promote_alias(self.repo, "1", bad)
        with self.assertRaises(ValueError):
            candidates.promote_alias(self.repo, "9", "체크포인트")
        with self.assertRaises(ValueError):
            candidates.promote_alias(self.repo, "2", "스테이지")
        self.assertEqual(self.read_map(), MAP)
        self.assertEqual(self.run_main(["promote-alias", "1", self.repo]), 2)               # 구절을 빼먹음
        self.assertEqual(self.run_main(["promote-alias", "1", "체크", "포인트", self.repo]), 2)  # 따옴표 없이 쪼개짐
        self.assertEqual(self.read_map(), MAP)

    def test_private_terms_and_home_path_are_refused_without_echo(self):
        cfg = os.path.join(self.tmp.name, "config")
        os.makedirs(os.path.join(cfg, "baton"))
        with open(os.path.join(cfg, "baton", "config.json"), "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "global": {"private_terms": ["홍길동"]}}, fh, ensure_ascii=False)
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cfg}):
            for bad in ("홍길동 세이브", "/home/someone 세이브", "token=abcd1234efgh"):
                with self.assertRaises(ValueError) as e:
                    candidates.promote_alias(self.repo, "1", bad)
                self.assertNotIn(bad.split()[0], str(e.exception))  # 걸린 값을 다시 출력하지 않는다
            candidates.promote_alias(self.repo, "1", "체크포인트")  # 걸리지 않는 구절은 그대로 쓴다
            candidates.promote_alias(self.repo, "1", "Session Handoff 형식")  # 인계서 구조 검사(필수 절 등)는 별칭에 안 건다
        self.assertIn("· 별칭=체크포인트, Session Handoff 형식\n", self.read_map())


class PromoteNotes(Base):
    """CONCEPTS.md 옆에 concepts/(노트 볼트, _색인.md)가 있으면 노트가 정본이다 — 별칭은 노트 머리 항목에 넣고 지도는 다시 만든다."""
    def setUp(self):
        super().setUp()
        text = MAP.replace("# 개념\n", "# 개념\n\n| # | 개념 | 상태 | 심각도 | 한 줄 |\n|---|---|---|---|---|\n"
                                         "| 1 | 세이브 | 구현 | — | 세이브 |\n| 2 | 레벨 | 구현 | — | 레벨 |\n", 1)
        ns = notes.to_notes(text, verify=False)
        self.vault = self.p("concepts")
        for rel, body in ns.items():
            dest = os.path.join(self.vault, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8", newline="") as fh:
                fh.write(body)
        self.built = notes.to_concepts_md(ns)
        with open(self.p("CONCEPTS.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(self.built)
        self.save_note = os.path.join(self.vault, "src", "save", "세이브 — 저장과 불러오기.md")

    def read(self, path):
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()

    def test_alias_goes_into_note_and_map_is_rebuilt(self):
        line = candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertIn('aliases: ["체크포인트"]\n', self.read(self.save_note))
        candidates.promote_alias(self.repo, "2", "웨이브")
        level = os.path.join(self.vault, "src", "level", "레벨 — 맵 구성.md")
        self.assertIn('aliases: ["스테이지", "웨이브"]\n', self.read(level))
        self.assertTrue(line.endswith("· 별칭=체크포인트"), line)
        after = self.read(self.p("CONCEPTS.md"))
        self.assertEqual(after, notes.to_concepts_md(notes.read_dir(self.vault)))   # 생성본 = 노트
        self.assertEqual(compiler.graph(self.repo)["nodes"]["2"]["aliases"], ["스테이지", "웨이브"])
        self.assertEqual([l for l in after.splitlines() if "메타" not in l],
                         [l for l in self.built.splitlines() if "메타" not in l])
        self.assertEqual([f for _, _, fs in os.walk(self.repo) for f in fs if f.endswith(".tmp")], [])

    def test_obsidian_block_list_is_replaced_in_place(self):
        text = self.read(self.save_note).replace("aliases: []", "aliases:\n  - 저장")
        with open(self.save_note, "w", encoding="utf-8") as fh:
            fh.write(text)
        with open(self.p("CONCEPTS.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write(notes.to_concepts_md(notes.read_dir(self.vault)))
        candidates.promote_alias(self.repo, "1", "체크포인트")
        note = self.read(self.save_note)
        self.assertIn('aliases: ["저장", "체크포인트"]\nstatus:', note)
        self.assertNotIn("  - 저장", note)

    def test_refusals_change_nothing(self):
        before = (self.read(self.save_note), self.read(self.p("CONCEPTS.md")))
        for num, phrase in (("2", "스테이지"),          # 이미 있는 별칭
                            ("1", "레벨 — 맵 구성"),     # 다른 노트 제목과 겹친다(노트 검사)
                            ("9", "체크포인트"),          # 그 번호의 노트가 없다
                            ("1", "개념 3 저장"),         # 가짜 간선
                            ("1", "/home/someone 세이브")):  # 홈 경로
            with self.assertRaises(ValueError, msg=phrase):
                candidates.promote_alias(self.repo, num, phrase)
        self.assertEqual((self.read(self.save_note), self.read(self.p("CONCEPTS.md"))), before)

    def test_hand_edited_map_is_refused(self):
        with open(self.p("CONCEPTS.md"), "a", encoding="utf-8") as fh:
            fh.write("손으로 고친 줄\n")
        with self.assertRaises(ValueError) as e:
            candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertIn("notes.py rebuild", str(e.exception))
        self.assertNotIn("체크포인트", self.read(self.save_note))

    def test_map_write_failure_restores_note(self):
        real = candidates.write_whole
        calls = []

        def flaky(path, text):
            calls.append(path)
            if path.endswith("CONCEPTS.md"):
                raise OSError("디스크")
            real(path, text)

        before = self.read(self.save_note)
        with mock.patch.object(candidates, "write_whole", side_effect=flaky):
            with self.assertRaises(OSError):
                candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertEqual(self.read(self.save_note), before)
        self.assertEqual(self.read(self.p("CONCEPTS.md")), self.built)
        self.assertEqual(len(calls), 3)

    def test_without_index_note_the_map_is_edited_directly(self):
        os.remove(os.path.join(self.vault, notes.INDEX))
        candidates.promote_alias(self.repo, "1", "체크포인트")
        self.assertIn("· 별칭=체크포인트\n", self.read(self.p("CONCEPTS.md")))
        self.assertNotIn("체크포인트", self.read(self.save_note))


EN_MAP = """# Concepts

## 1. save — saving and loading

- **Meta**: status=agrees · checked=2026-09-01(`0000000`) · files=`src/save/save.ts` · neighbors=none
body

## 2. level — map layout

- **Meta**: status=agrees · checked=2026-09-01(`0000000`) · files=`src/level/map.ts` · neighbors=Concept 1(premise) · aliases=stage
"""


class EnglishTest(Base):
    """영어 지도에는 aliases=로 쓰고, BATON_LANG=en이면 출력·거절 문장이 영어다."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(EN_MAP)
        p = mock.patch.dict(os.environ, {"BATON_LANG": "en"})
        p.start(); self.addCleanup(p.stop)

    def read_map(self):
        with open(os.path.join(self.repo, "CONCEPTS.md"), encoding="utf-8") as fh:
            return fh.read()

    def main_out(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = candidates.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_promote_writes_aliases_key_in_an_english_map(self):
        rc, out, _ = self.main_out(["promote-alias", "1", "checkpoint", self.repo])
        self.assertEqual(rc, 0)
        self.assertEqual(out, "Changed metadata line:\n- **Meta**: status=agrees · checked=2026-09-01(`0000000`) · "
                              "files=`src/save/save.ts` · neighbors=none · aliases=checkpoint\n")
        candidates.promote_alias(self.repo, "2", "wave")
        self.assertIn("· aliases=stage, wave\n", self.read_map())
        g = compiler.graph(self.repo)
        self.assertEqual((g["nodes"]["1"]["aliases"], g["nodes"]["2"]["aliases"]), (["checkpoint"], ["stage", "wave"]))
        with open(os.path.join(self.repo, "CONCEPTS.md"), "w", encoding="utf-8") as fh:
            fh.write(EN_MAP.replace("aliases=stage", "aliases=none"))
        candidates.promote_alias(self.repo, "2", "wave")
        self.assertIn("· aliases=wave\n", self.read_map())
        with self.assertRaises(ValueError):
            candidates.promote_alias(self.repo, "1", "None")  # 'none'은 '별칭 없음'이라는 뜻이라 별칭이 될 수 없다

    def test_refusals_are_in_english(self):
        cases = [("1", "x, y", "An alias needs at least two characters and no comma"),
                 ("1", "concept 3 save", "would be counted by the map parser as a reference between concepts"),
                 ("9", "checkpoint", "Concept 9 in CONCEPTS.md has no metadata line"),
                 ("2", "Stage", "Concept 2 already has the alias 'Stage'")]
        for num, phrase, want in cases:
            with self.subTest(phrase=phrase):
                with self.assertRaises(ValueError) as e:
                    candidates.promote_alias(self.repo, num, phrase)
                self.assertIn(want, str(e.exception))
        with open(os.path.join(self.repo, "CONCEPTS.md"), "a", encoding="utf-8") as fh:
            fh.write("```\nopen\n")
        rc, _, err = self.main_out(["promote-alias", "1", "checkpoint", self.repo])
        self.assertEqual(rc, 1)
        self.assertEqual(err, "candidates: The parser can't read CONCEPTS.md to the end (a code fence opened at line 11 is never "
                              "closed — 0 concepts after it could not be read) — fix that first\n")
        rc, _, err = self.main_out(["dismiss", "deadbeef", self.repo])
        self.assertEqual(err, "candidates: No candidate deadbeef in the cache — run scan first\n")

    def test_usage_and_scan_render(self):
        rc, out, _ = self.main_out([])
        self.assertEqual(rc, 2)
        self.assertIn("candidates.py promote-alias <number> \"<phrase>\" <repo root>", out)
        rc, out, _ = self.main_out(["scan", self.repo])
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("Concept map candidates (CONCEPTS.md, HEAD ?)\nInput: sessions 0 ({}) · turns 0"), out)
        self.assertIn("\nNo candidates (not enough input — could not count)\n", out)
        self.assertIn("(CONCEPTS.md is unchanged — only what a person picks is promoted)", out)

    def test_render_rows_in_english(self):
        d = {"map": "CONCEPTS.md", "head": "abc", "rejected": {}, "counts": {"sessions": 1, "turns": 3, "prompt_turns": 3,
             "edit_turns": 3, "concept_turns": 1, "unbound_turns": 1, "concepts": 2, "alias_observed": 1, "concept_observed": 1},
             "aliases": [{"id": "a1", "concept": "1", "title": "save", "phrase": "checkpoint", "days": 3, "hits": 3, "misfires": 0}],
             "concepts": [{"id": "c1", "names": [{"phrase": "glow"}], "files": ["src/fx/particle.ts"], "related": [], "days": 3,
                           "hits": 3, "misfires": 1}], "cache": "/c.json"}
        out = candidates.render(d)
        self.assertIn("Observed: aliases (concept, phrase) 1 · new-concept phrases 1 → dropped by the checks none\n", out)
        self.assertIn("\nAlias candidates (id · concept · phrase · distinct days · hits · misfires)\n"
                      "  a1  concept 1 save  'checkpoint'  3 days · 3 · 0\n", out)
        self.assertIn("  c1  'glow'\n      files src/fx/particle.ts · related none · 3 days · 3 · 1\n", out)
        self.assertEqual(candidates.render(d, "ko").splitlines()[0], "개념 지도 후보 (CONCEPTS.md, HEAD abc)")


class EndToEnd(Base):
    def test_observe_validate_promote_then_compiler_picks(self):
        for i, day in enumerate(DAYS):
            self.session(f"s{i}", [
                user("체크포인트 기록 고쳐줘", f"{day}T03:00:00Z"),
                edit(self.p("src/save/save.ts"), f"{day}T03:01:00Z"),
                user("반짝이 효과 넣어", f"{day}T04:00:00Z"),
                edit(self.p("src/fx/particle.ts"), f"{day}T04:01:00Z"),
                edit(self.p("src/fx/glow.ts"), f"{day}T04:02:00Z"),
            ])
        before = sorted(os.listdir(self.repo))
        d = candidates.scan(self.repo)
        self.assertEqual(sorted(os.listdir(self.repo)), before)                  # 저장소 안에는 아무것도 안 쓴다
        self.assertTrue(d["cache"].startswith(os.path.join(self.tmp.name, "cache", "baton", "candidates")))
        with open(d["cache"], encoding="utf-8") as fh:
            raw = fh.read()
        for prompt in ("체크포인트 기록 고쳐줘", "반짝이 효과 넣어"):
            self.assertNotIn(prompt, raw)                                         # 프롬프트 원문은 안 남긴다
        self.assertEqual(os.stat(os.path.dirname(d["cache"])).st_mode & 0o777, 0o700)
        self.assertEqual(self.run_main(["scan", self.repo, "--json"]), 0)
        self.assertEqual(d["counts"]["sessions"], 3)
        self.assertIn(("1", "체크포인트"), {(a["concept"], a["phrase"]) for a in d["aliases"]})
        self.assertEqual(d["concepts"][0]["files"], ["src/fx/glow.ts", "src/fx/particle.ts"])
        self.assertIn("체크포인트", candidates.render(d))

        g = compiler.graph(self.repo)
        self.assertNotIn("1", [n for n, _, k in compiler.concept_matches(g, "체크포인트 손봐", []) if k == "prompt"])
        self.assertEqual(self.run_main(["promote-alias", "1", "체크포인트", self.repo]), 0)
        hits = compiler.concept_matches(compiler.graph(self.repo), "체크포인트 손봐", [])
        self.assertEqual(hits[0][:1] + hits[0][2:], ("1", "prompt"))
        self.assertIn("별칭 '체크포인트'", hits[0][1])

        d = candidates.scan(self.repo)                                            # 승격된 것은 다시 안 나온다
        self.assertNotIn("체크포인트", {a["phrase"] for a in d["aliases"]})
        cid = d["concepts"][0]["id"]
        self.assertEqual(self.run_main(["dismiss", cid, self.repo]), 0)
        d = candidates.scan(self.repo)
        self.assertEqual(d["concepts"], [])
        self.assertEqual([x["id"] for x in d["dismissed"]], [cid])               # 다시 만들어도 버린 목록은 이어받는다
        self.assertEqual(self.run_main(["dismiss", "deadbeef", self.repo]), 1)


if __name__ == "__main__":
    unittest.main()
