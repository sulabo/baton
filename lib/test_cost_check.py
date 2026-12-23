#!/usr/bin/env python3
"""/cost-check: 가짜 세션 기록(임시 HOME)으로 셈 대상(창 경계·짧은 세션·압축)·끊긴 세션·달러가 split_sim과 같은지,
청구 단가(5분·1시간 쓰기 비율·출력)와 이론상 최대, 더 비싸지면 '더 든다'로 말하는지, 0건을 못 셈으로 말하는지, 두 언어 출력."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cost_check  # noqa: E402
import split_sim  # noqa: E402  (cost_check가 경로를 넣어 둔다)
import area  # noqa: E402

TODAY = date(2026, 11, 29)
LONG = [30_000 + 10_000 * i for i in range(100)]  # 30K → 1.02M, 25만을 넘고도 한참 간다
SHORT_PAST = [30_000 + 10_000 * i for i in range(25)]  # 25만을 막 넘고 끝난다 — 끊는 쪽이 비싸다


class CostCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name
        env = {k: v for k, v in os.environ.items() if not k.startswith("BATON_")}
        env.update(HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, "xdg"))
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start(); self.addCleanup(p.stop)
        self.n = 0

    def session(self, ctxs, on=TODAY - timedelta(days=1), output=0, w5=0, w1=0):
        """on(로컬 날짜) 정오에 시작한 세션 — 시간대가 달라도 날짜가 바뀌지 않게."""
        self.n += 1
        path = os.path.join(self.home, ".claude", "projects", "-Users-x-repo", f"s{self.n}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        start = datetime(on.year, on.month, on.day, 12).astimezone().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        rows = [{"type": "user", "timestamp": start, "cwd": "/Users/x/repo", "entrypoint": "cli",
                 "message": {"content": "이 버그 고쳐줘"}}]
        rows += [{"type": "assistant", "message": {"id": f"m{self.n}-{i}", "model": "claude-x", "content": [],
                                                    "usage": {"input_tokens": 10, "cache_read_input_tokens": c - 10,
                                                              "output_tokens": output, "cache_creation": {
                                                                  "ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1}}}}
                 for i, c in enumerate(ctxs)]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        return ctxs

    def test_counts_long_sessions_and_matches_split_sim(self):
        self.session(LONG)
        r = cost_check.check(today=TODAY)
        self.assertEqual((r["seen"], r["counted"], r["crossed"]), (1, 1, 1))
        self.assertIsNone(r["share_1h"])  # 구분이 없으면 1시간으로 친다
        h1, m5 = {"read": 0.20, "write": 8.00}, {"read": 0.20, "write": 5.00}
        self.assertAlmostEqual(r["spent"][0], split_sim.dollars(LONG, h1))
        self.assertAlmostEqual(r["after"][1], split_sim.split_dollars(LONG, 250_000, m5)[0])
        self.assertTrue(all(a < s for s, a in zip(r["spent"], r["after"])))
        text = cost_check.report(r, 30, 250_000, 20, ko=True)
        self.assertIn("줄어든다", text); self.assertIn("25만을 넘은 세션 1개", text)
        self.assertIn("이론상 최대", text); self.assertIn("이 컴퓨터 밖으로 나가지 않는다", text)
        en = cost_check.report(r, 30, 250_000, 20, ko=False)
        self.assertIn("(1 session went past 250K)", en); self.assertIn("In theory, at most", en)

    def test_billed_prices_follow_the_logged_write_split_and_add_output(self):
        self.session(LONG, output=1_000, w5=100, w1=300)
        r = cost_check.check(today=TODAY)
        self.assertAlmostEqual(r["share_1h"], 0.75)
        billed = {"read": 0.20, "write": 0.75 * 8.00 + 0.25 * 5.00}
        out = len(LONG) * 1_000 * 20.00 / 1e6
        self.assertAlmostEqual(r["spent"][0], split_sim.dollars(LONG, billed) + out)
        self.assertAlmostEqual(r["after"][0], split_sim.split_dollars(LONG, 250_000, billed)[0] + out)
        self.assertAlmostEqual(r["spent"][1], split_sim.dollars(LONG, {"read": 0.20, "write": 5.00}))  # 최대 쪽은 출력을 뺀다
        saved = [1 - a / s for s, a in zip(r["spent"], r["after"])]
        self.assertLess(saved[0], saved[1])
        self.assertIn("75%가 1시간", cost_check.report(r, 30, 250_000, 20, ko=True))

    def test_output_counts_once_per_call_and_only_before_compaction(self):
        self.session([30_000] * 25 + [10_000] * 10, output=50)
        r = cost_check.check(today=TODAY)
        self.assertAlmostEqual(r["spent"][0], split_sim.dollars([30_000] * 25, {"read": 0.20, "write": 8.00}) + 25 * 50 * 20 / 1e6)

    def test_next_step_line_only_after_a_result(self):
        self.session(LONG)
        r = cost_check.check(today=TODAY)
        clone = cost_check.report(r, 30, 250_000, 20, ko=False, is_installed=False)
        self.assertTrue(clone.splitlines()[-1].startswith("To use this rule, install baton"))
        self.assertIn("issues/52", clone.splitlines()[-1]); self.assertNotIn("$", clone.splitlines()[-1])
        plugin = cost_check.report(r, 30, 250_000, 20, ko=True, is_installed=True)
        self.assertTrue(plugin.splitlines()[-1].startswith("팀 버전을 쓰고 싶으면"))
        self.assertNotIn("/plugin install", plugin)
        self.assertTrue(cost_check.installed(os.path.join("/home/x/.claude/plugins/cache/baton/baton/1.1.1", "lib")))
        self.assertFalse(cost_check.installed(os.path.join("/home/x/src/baton", "lib")))
        empty = cost_check.report(cost_check.check(min_calls=10_000, today=TODAY), 30, 250_000, 10_000, ko=False)
        self.assertNotIn("issues/52", empty)  # 셀 게 없을 때는 붙이지 않는다

    def test_reads_claude_config_dir_and_names_that_folder(self):
        self.session(LONG)
        cfg = os.path.join(self.home, "cfg")
        os.rename(os.path.join(self.home, ".claude"), cfg)
        self.assertIn("check ~/.claude/projects and", cost_check.report(cost_check.check(today=TODAY), 30, 250_000, 20, ko=False))
        with mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=cfg):
            r = cost_check.check(today=TODAY)
            self.assertEqual(r["counted"], 1)
            self.assertIn("session logs in ~/cfg/projects and", cost_check.report(r, 30, 250_000, 20, ko=False))
            self.assertIn("~/cfg/projects의 세션 기록", cost_check.where_report(cost_check.where(today=TODAY), 30, ko=True))
            self.assertTrue(cost_check.installed(os.path.join(cfg, "plugins", "cache", "baton", "baton", "1.12.0", "lib")))
            self.assertFalse(cost_check.installed(os.path.join(self.home, "src", "baton", "lib")))

    def test_one_session_is_singular_in_english(self):
        self.session(LONG)
        out = cost_check.report(cost_check.check(today=TODAY), 30, 250_000, 20, ko=False)
        self.assertIn("Counted 1 of 1 session (", out)
        self.assertIn("1 of 1 Claude Code session in the last 30 days", out)
        self.assertIn(f"Looked at 1 session, {len(LONG)} calls.",
                      cost_check.where_report(cost_check.where(today=TODAY), 30, ko=False))

    def test_share_line_has_counts_and_ratio_but_no_money(self):
        self.session(LONG); self.session(SHORT_PAST[:20])
        r = cost_check.check(today=TODAY)
        ko = cost_check.report(r, 30, 250_000, 20, ko=True)
        line = next(l for l in ko.splitlines() if l.startswith("공유용 한 줄"))
        self.assertIn("세션 2개 중 1개가 맥락 25만 토큰을 넘었다", line)
        self.assertIn("계산상", line); self.assertIn("측정 아님", line); self.assertIn("github.com/sulabo/baton", line)
        self.assertNotIn("$", line)
        en = cost_check.report(r, 30, 250_000, 20, ko=False)
        line = next(l for l in en.splitlines() if l.startswith("To share:"))
        self.assertIn("1 of 2 Claude Code sessions in the last 30 days went past 250K", line)
        self.assertIn("on paper", line); self.assertNotIn("$", line)

    def test_no_share_line_when_nothing_crossed(self):
        self.session([30_000] * 25)
        r = cost_check.check(today=TODAY)
        self.assertNotIn("공유용 한 줄", cost_check.report(r, 30, 250_000, 20, ko=True))
        self.assertNotIn("To share:", cost_check.report(r, 30, 250_000, 20, ko=False))

    def test_window_is_the_last_n_days_including_today(self):
        for back in (0, 29, 30):  # 30일 창 = 오늘과 앞 29일
            self.session(LONG, on=TODAY - timedelta(days=back))
        self.assertEqual(cost_check.check(today=TODAY)["counted"], 2)
        self.assertEqual(cost_check.check(days=31, today=TODAY)["counted"], 3)

    def test_min_calls_counts_calls_before_the_first_compaction(self):
        self.session([30_000] * 19)
        self.session([30_000] * 20)
        self.session([30_000] * 10 + [10_000] * 30)  # 11번째 호출에서 압축 — 앞 10개만 남아 빠진다
        r = cost_check.check(today=TODAY)
        self.assertEqual((r["seen"], r["counted"]), (3, 1))

    def test_dearer_on_paper_is_said_as_more_not_less(self):
        self.session(SHORT_PAST)
        r = cost_check.check(today=TODAY)
        self.assertEqual(r["crossed"], 1)
        self.assertTrue(all(a > s for s, a in zip(r["spent"], r["after"])))
        ko, en = cost_check.report(r, 30, 250_000, 20, ko=True), cost_check.report(r, 30, 250_000, 20, ko=False)
        self.assertIn("더 든다", ko); self.assertNotIn("줄어든다(", ko)
        self.assertIn("more on paper", en); self.assertNotIn("less on paper", en)
        self.assertEqual(cost_check.change(-0.1, ko=False), "10% more on paper")
        self.assertEqual(cost_check.change(0.2, ko=True), "계산상 20% 줄어든다")

    def test_malformed_logs_are_skipped_not_fatal(self):
        """손상된 줄·형식이 다른 값·읽을 수 없는 파일이 하나 있어도 나머지 세션은 그대로 센다."""
        self.session(LONG)
        clean = cost_check.check(today=TODAY)
        self.session(LONG)  # 같은 세션에 이상한 줄을 섞는다
        path = os.path.join(self.home, ".claude", "projects", "-Users-x-repo", f"s{self.n}.jsonl")
        bad = ["[1, 2]", "null", "42", '"x"',
               {"type": "attachment", "attachment": "text"},
               {"type": "user", "message": "oops", "timestamp": 1732900000},
               {"type": "assistant", "message": "oops"},
               {"type": "assistant", "message": {"id": "a", "usage": [1, 2]}},
               {"type": "assistant", "message": {"id": "b", "content": "text", "usage": {"input_tokens": "100"}}},
               {"type": "assistant", "message": {"id": "c", "usage": {"input_tokens": 5, "cache_creation": "x"}}}]
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(b if isinstance(b, str) else json.dumps(b) for b in bad) + "\n")
        folder = os.path.dirname(path)
        os.makedirs(os.path.join(folder, "dir.jsonl"))
        os.symlink(os.path.join(self.home, "missing.jsonl"), os.path.join(folder, "gone.jsonl"))
        with open(os.path.join(folder, "s0.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "cwd": 7, "entrypoint": ["cli"], "message": {"content": "hi"}}) + "\n")
        r = cost_check.check(today=TODAY)
        self.assertEqual(r["counted"], 2)
        self.assertAlmostEqual(r["spent"][0], 2 * clean["spent"][0], delta=0.01)
        _, skipped = cost_check.usage_week.collect("*")
        self.assertEqual(skipped["unreadable"], 2)

    def test_no_session_past_threshold_says_zero_percent(self):
        self.session([30_000 + 1_000 * i for i in range(30)])
        r = cost_check.check(today=TODAY)
        self.assertEqual((r["counted"], r["crossed"]), (1, 0))
        self.assertEqual(r["spent"], r["after"])
        self.assertIn("0%", cost_check.report(r, 30, 250_000, 20, ko=True))
        self.assertIn("0% on paper", cost_check.report(r, 30, 250_000, 20, ko=False))

    def test_zero_counted_is_reported_as_could_not_count(self):
        r = cost_check.check(today=TODAY)
        self.assertIn("No sessions found in this window", cost_check.report(r, 30, 250_000, 20, ko=False))
        self.session([30_000] * 5)
        r = cost_check.check(today=TODAY)
        self.assertEqual(r["counted"], 0)
        self.assertIn("못 셌다", cost_check.report(r, 30, 250_000, 20, ko=True))
        en = cost_check.report(r, 30, 250_000, 20, ko=False)
        self.assertIn("could not be counted", en); self.assertIn("never leave this computer", en)
        self.assertNotIn("$", en)

    def tool_session(self, calls, subagent=None, on=TODAY - timedelta(days=1), before=(), between=None):
        """calls: [(맥락, [(도구, 입력), …]), …]. subagent: 그 세션이 부른 서브에이전트의 호출 맥락 목록.
        between: {호출 번호: 그 호출 바로 뒤에 올 기록 줄들}. 도구 호출의 id는 "t<세션>-<호출>-<도구 순번>"."""
        self.n += 1
        base = os.path.join(self.home, ".claude", "projects", "-Users-x-repo", f"t{self.n}")
        os.makedirs(os.path.dirname(base), exist_ok=True)
        start = datetime(on.year, on.month, on.day, 12).astimezone().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        line = lambda mid, c, tools, side=False: {
            "type": "assistant", "isSidechain": side, "message": {
                "id": mid, "model": "claude-x", "usage": {"input_tokens": c},
                "content": [{"type": "tool_use", "id": f"{mid}-{k}", "name": n, "input": i} for k, (n, i) in enumerate(tools)]}}
        rows = [{"type": "user", "timestamp": start, "cwd": "/Users/x/repo", "entrypoint": "cli", "message": {"content": "고쳐줘"}}]
        rows += list(before)
        for i, (c, tools) in enumerate(calls):
            rows += [line(f"t{self.n}-{i}", c, tools)] + list((between or {}).get(i, ()))
        with open(base + ".jsonl", "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        for name, sub in (subagent.items() if isinstance(subagent, dict) else [("a", subagent)] if subagent else []):
            kind, ctxs, pre = sub if isinstance(sub, tuple) else (None, sub, [])  # (종류, 호출 맥락들, 첫 호출 전 기록 줄들) 또는 맥락 목록만
            os.makedirs(os.path.join(base, "subagents"), exist_ok=True)
            with open(os.path.join(base, "subagents", f"agent-{name}.jsonl"), "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(r) for r in list(pre) + [line(f"{name}{i}", c, [], True) for i, c in enumerate(ctxs)]) + "\n")
            if kind:
                with open(os.path.join(base, "subagents", f"agent-{name}.meta.json"), "w", encoding="utf-8") as f:
                    json.dump({"agentType": kind}, f)

    def test_where_ranks_what_filled_the_context_and_counts_subagents(self):
        read = lambda p, **kw: ("Read", dict(file_path=p, **kw))
        self.tool_session([
            (1000, [("Bash", {"command": "pytest"})]),  # +3000 × 남은 3 = 9000
            (4000, [read("a.py")]),                     # +1000 × 2 = 2000
            (5000, [read("a.py", offset=10)]),          # +500 × 1 = 500, 읽었던 파일·범위 읽기
            (5500, []),
        ], subagent=[2000, 3000, 2750])                 # 맥락 합 15500 → 7750은 본선의 50%
        w = cost_check.where(today=TODAY)
        self.assertEqual((w["seen"], w["counted"], w["calls"]), (1, 1, 4))
        self.assertEqual([k for k, _ in w["top"]], [area.RUN, area.START, area.EXPLORE])
        self.assertAlmostEqual(w["top"][0][1], 9000 / 15500)
        self.assertEqual(w["subs"], (1, 0.5, 2000, 3))
        self.assertEqual(w["sub_start"], (0, [], [(area.NO_KIND, 1, 2000, 1.0)], 1))  # 출처 기록이 없으면 0이 아니라 못 나눈 것
        self.assertEqual((w["reads"], w["rereads"], w["partial"]), (2, 1, 1))
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("한도가 어디서 쌓이나", "1. 실행(명령을 쓰고 출력을 받는 호출) 58%", "2. 고정 시작 맥락", "3. 탐색(읽기·검색) 16%",
                  "1개가 주 대화의 50%만큼", "2,000토큰을 안고 시작해 3번", "출처별 기록이 있는 서브에이전트가 없어 나누지 못했다",
                  "종류 1개 중", "- 종류 기록 없음 1개 · 시작 2,000토큰(중앙값) · 100.0%", "Read 2번 중 1번(50%)", "그중 1번은 범위를 정한 읽기",
                  "어림이다", "이 컴퓨터 밖으로 나가지 않는다"):
            self.assertIn(s, ko)
        en = cost_check.where_report(w, 30, ko=False)
        for s in ("where your limit goes", "1. running commands (writing them and reading the output) 58%", "3. exploring (reading and searching) 16%",
                  "1 of them used another 50%", "no subagent kept a record of its sources", "of 1 kind,",
                  "- kind not recorded: 1 subagent, starts with 2,000 tokens (median), 100.0%", "1 of 2 Read calls (50%)", "An estimate", "never leave this computer"):
            self.assertIn(s, en)
        for text in (ko, en):  # 비용 보고의 줄은 섞이지 않는다
            self.assertNotIn("$", text); self.assertNotIn("공유용", text); self.assertNotIn("To share", text)
            self.assertNotIn(area.SHRINK, text)

    def test_where_splits_what_subagents_carry_from_the_start(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        shape = {"type": "api-request-shape", "shape": {"system": "y" * 998, "tools": []}}  # 따옴표까지 1000자 = 360토큰
        self.tool_session([(1000, []), (3000, [])], subagent={
            "a": ("Explore", [1000, 1000], [att(type="skill_listing", content="s" * 1000), shape]),  # 스킬 360 · 시스템 360 · 그 밖 280, ×2
            "b": ("Explore", [3000], []),                                                              # 출처 기록 없음 — 종류에만 센다
            "c": ("my-agent", [500, 500, 500, 500], [])})
        self.tool_session([(1000, []), (3000, [])])  # 서브에이전트를 안 부른 세션은 서브에이전트 줄에 안 섞인다
        w = cost_check.where(today=TODAY)
        ns, rows, kinds, nk = w["sub_start"]
        self.assertEqual((ns, nk), (1, 2))
        self.assertEqual([k for k, _ in rows], [area.S_SKILL, area.S_SYS, area.S_REST])
        for (_, v), want in zip(rows, (0.36, 0.36, 0.28)): self.assertAlmostEqual(v, want)  # 몫의 분모는 나눈 서브에이전트(a)의 맥락 합 2000
        self.assertEqual([(k, n, b) for k, n, b, _ in kinds], [("Explore", 2, 2000), ("my-agent", 1, 500)])
        self.assertAlmostEqual(kinds[0][3], 5000 / 7000)  # 종류별 몫의 분모는 서브에이전트 전체 맥락 합
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("서브에이전트가 안고 시작하는 것: 3개 중 출처 기록이 있는 1개의 시작 맥락", "- 스킬 목록 36.0%", "Claude Code가 넣는 것", "- 시스템 지침 36.0%",
                  "- 그 밖(첫 요청 등 기록에서 못 가른 것) 28.0%", "종류 2개 중", "- Explore 2개 · 시작 2,000토큰(중앙값) · 71.4%",
                  "- my-agent 1개 · 시작 500토큰(중앙값) · 28.6%", "메타 파일에 적힌 이름", "원래 종류로 묶고"):
            self.assertIn(s, ko)
        en = cost_check.where_report(w, 30, ko=False)
        for s in ("What subagents carry from the start: the starting context of the 1 of 3 that kept a record of its sources, split", "- skill list 36.0%", "- system prompt 36.0%",
                  "of 2 kinds,", "- Explore: 2 subagents, starts with 2,000 tokens (median), 71.4%", "- my-agent: 1 subagent, starts with 500 tokens",
                  "the metadata file next to its log"):
            self.assertIn(s, en)

    def test_where_lists_only_the_largest_subagent_kinds(self):
        self.tool_session([(1000, []), (3000, [])], subagent={f"k{i}": (f"kind{i}", [100 * (i + 1)], []) for i in range(cost_check.SUB_TOP + 2)})
        ns, rows, kinds, nk = cost_check.where(today=TODAY)["sub_start"]
        self.assertEqual((ns, rows, nk, len(kinds)), (0, [], cost_check.SUB_TOP + 2, cost_check.SUB_TOP))
        self.assertEqual(kinds[0][0], f"kind{cost_check.SUB_TOP + 1}")  # 많이 쓴 순

    def test_where_without_subagents_has_no_subagent_split(self):
        self.tool_session([(1000, []), (3000, [])])
        w = cost_check.where(today=TODAY)
        self.assertIsNone(w["sub_start"])
        self.assertNotIn("안고 시작하는 것", cost_check.where_report(w, 30, ko=True))
        self.assertNotIn("What subagents carry", cost_check.where_report(w, 30, ko=False))

    def weight_session(self, main_model="claude-opus-5", legs=(), on=TODAY - timedelta(days=1)):
        """주 대화 호출 몇 번 + 릴레이 다리(모델 목록). 기록 줄은 모두 시각이 있다 — 다리는 주 대화 호출 사이에 낀다."""
        self.n += 1
        base = os.path.join(self.home, ".claude", "projects", "-Users-x-repo", f"w{self.n}")
        os.makedirs(os.path.dirname(base), exist_ok=True)
        day = datetime(on.year, on.month, on.day, 12).astimezone().astimezone(timezone.utc)
        ts = lambda sec: (day + timedelta(seconds=sec)).isoformat().replace("+00:00", "Z")
        call = lambda mid, sec, side, model, u, content=(): {"type": "assistant", "isSidechain": side, "timestamp": ts(sec), "message": {
            "id": mid, "model": model, "usage": u, "content": list(content)}}
        write_tool = {"type": "tool_use", "id": "x", "name": "Write", "input": {"file_path": "a.py", "content": "x" * 280}}  # 100토큰 어림
        rows = [{"type": "user", "timestamp": ts(0), "cwd": "/Users/x/repo", "entrypoint": "cli", "message": {"content": "해줘"}},
                call("m1", 1, False, main_model, {"input_tokens": 1000, "output_tokens": 50}),
                call("m2", 2, False, main_model, {"input_tokens": 10, "cache_read_input_tokens": 1000, "output_tokens": 300}, [write_tool]),
                call("m3", 50, False, main_model, {"input_tokens": 10, "cache_read_input_tokens": 1200, "output_tokens": 20}),
                call("m4", 51, False, main_model, {"input_tokens": 10, "cache_read_input_tokens": 1300, "output_tokens": 20})]
        with open(base + ".jsonl", "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        for i, model in enumerate(legs):
            os.makedirs(os.path.join(base, "subagents"), exist_ok=True)
            u = lambda c, o: {"input_tokens": 10, "cache_read_input_tokens": c, "output_tokens": o}
            sub = [call(f"L{i}a", 10 + 5 * i, True, model, u(2000, 100)), call(f"L{i}b", 11 + 5 * i, True, model, u(2100, 100))]
            with open(os.path.join(base, "subagents", f"agent-{i}.jsonl"), "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(r) for r in sub) + "\n")
            with open(os.path.join(base, "subagents", f"agent-{i}.meta.json"), "w", encoding="utf-8") as f:
                json.dump({"agentType": "baton:relay-worker"}, f)

    def test_where_shows_limit_weight_and_relay_legs(self):
        self.weight_session(legs=["claude-opus-5", "claude-opus-5"])
        w = cost_check.where(today=TODAY)
        self.assertEqual(w["legs"]["n"], 2); self.assertEqual(w["legs"]["models"], {"opus": 2})
        self.assertGreater(w["weights"]["tokens"]["cr"], 0); self.assertAlmostEqual(w["weights"]["out_parts"]["file"], 100, delta=2)
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("한도 무게(어림): 캐시 읽기", "캐시 쓰기", "화면에 안 보이는 몫(생각 등) 약", "파일에 쓴 글 1토큰에 한도 약",
                  "릴레이 다리 2개(opus 2)", "계산상", "배 무거웠다", "5:3:1"):
            self.assertIn(s, ko)
        self.assertRegex(ko, r"약 \d+토큰어치")
        self.assertRegex(ko, r"계산상 \d+\.\d배")
        self.assertLess(ko.index("릴레이 다리"), ko.index("가정"))

    def test_where_without_relay_legs_has_no_leg_block(self):
        self.weight_session()
        w = cost_check.where(today=TODAY)
        self.assertIsNone(w["legs"]); self.assertIsNotNone(w["weights"])
        self.assertIn("한도 무게(어림)", cost_check.where_report(w, 30, ko=True))
        self.assertNotIn("릴레이 다리", cost_check.where_report(w, 30, ko=True))
        self.assertNotIn("Relay legs", cost_check.where_report(w, 30, ko=False))

    def test_where_sonnet_legs_gain_from_price_ratio_against_an_opus_main_thread(self):
        self.weight_session(legs=["claude-opus-5"]); a = cost_check.where(today=TODAY)["legs"]
        self.n = 0; shutil.rmtree(os.path.join(self.home, ".claude"))
        self.weight_session(legs=["claude-sonnet-5"]); b = cost_check.where(today=TODAY)["legs"]
        self.assertEqual(b["models"], {"sonnet": 1})
        self.assertAlmostEqual((b["main_w"] / b["leg_w"]) / (a["main_w"] / a["leg_w"]), 5 / 3)

    def test_where_limit_weight_in_english(self):
        self.weight_session(legs=["claude-sonnet-5"])
        en = cost_check.where_report(cost_check.where(today=TODAY), 30, ko=False)
        for s in ("Limit weight (estimate): cache reads", "cache writes", "output", "you never see on screen", "each token written into a file costs about",
                  "Relay legs: 1 (sonnet 1)", "x as much on paper", "5:3:1"):
            self.assertIn(s, en)

    def test_where_splits_what_the_command_calls_added(self):
        result = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{self.n + 1}-0-0", "content": "r" * 1000}]}}
        self.tool_session([(1000, [("Bash", {"command": "cd x && rtk git push"})]), (2000, []), (2000, [])], between={0: [result]})
        w = cost_check.where(today=TODAY)
        n, rows, kinds, nk = w["run"]
        self.assertEqual((n, nk), (1, 1))
        self.assertEqual([k for k, _ in rows], [area.R_OUT, area.R_REST])  # 0인 내역은 빼고, 못 가른 것은 맨 끝
        self.assertAlmostEqual(rows[0][1], 0.144)  # 출력 360토큰 × 남은 호출 2 ÷ 맥락 합 5000
        self.assertAlmostEqual(sum(v for _, v in rows), 0.4)  # 늘어난 1000 × 2 ÷ 5000 — 순위의 실행 몫과 같다
        self.assertAlmostEqual(dict(w["top"])[area.RUN], 0.4)
        self.assertEqual(kinds[0][0], "git push"); self.assertAlmostEqual(kinds[0][1], 0.144)
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("실행 호출 안을 보면", "세션 1개에서", "- 명령 출력 14.4%", "- 못 가른 것 25.6%", "종류 1개 중", "git push 14.4%", "줄어든 뒤의 크기", "다른 도구가 섞였으면"):
            self.assertIn(s, ko)
        en = cost_check.where_report(w, 30, ko=False)
        for s in ("Inside the command calls", "in 1 session, split", "- command output 14.4%", "- not separated 25.6%", "of 1 kind,", "git push 14.4%",
                  "the size after trimming", "mixed in other tools"):
            self.assertIn(s, en)

    def test_where_without_command_calls_leaves_that_block_out(self):
        self.tool_session([(1000, []), (3000, [])])
        w = cost_check.where(today=TODAY)
        self.assertIsNone(w["run"])
        self.assertNotIn("실행 호출 안을 보면", cost_check.where_report(w, 30, ko=True))
        self.assertNotIn("Inside the command calls", cost_check.where_report(w, 30, ko=False))

    def test_where_splits_the_starting_context_by_source(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        self.tool_session([(1000, []), (3000, [])], before=[
            att(type="skill_listing", content="s" * 1000),                              # 360토큰 × 호출 2 ÷ 맥락 합 4000 = 18%
            att(type="instructions", files=[{"type": "Project", "content": "가" * 100}]),  # 200 × 2 ÷ 4000 = 10%
            {"type": "api-request-shape", "shape": {"system": "y" * 98, "tools": ["t" * 98]}}])  # 36 × 2 ÷ 4000 = 1.8%씩
        self.tool_session([(500, []), (500, [])])  # 출처 기록이 없는 세션은 분모에서도 빠진다
        w = cost_check.where(today=TODAY)
        n, med, rows = w["start"]
        self.assertEqual((n, med), (1, 1000))
        self.assertEqual([k for k, _ in rows], [area.S_SKILL, area.S_INST, area.S_SYS, area.S_BUILTIN, area.S_REST])  # 큰 순서, 못 가른 것은 맨 끝
        ko = cost_check.where_report(w, 30, ko=True)
        self.assertLess(ko.index("- 그 밖"), ko.index("Claude Code가 넣는 것")); self.assertLess(ko.index("Claude Code가 넣는 것"), ko.index("- 시스템 지침"))
        self.assertLess(ko.index("Claude Code가 넣는 것"), ko.index("- 기본 도구 정의 1.8%"))
        self.assertAlmostEqual(rows[0][1], 0.18); self.assertAlmostEqual(rows[1][1], 0.10)
        self.assertAlmostEqual(sum(v for _, v in rows), 0.5)  # 시작 맥락 1000 × 2 ÷ 4000
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("세션 1개는 첫 호출이 1,000토큰으로 시작", "- 스킬 목록 18.0%", "- 지침 파일(CLAUDE.md 등) 10.0%", "- 시스템 지침 1.8%",
                  "- 그 밖(첫 요청 등 기록에서 못 가른 것) 18.4%", "글자 수로 어림한 토큰"):
            self.assertIn(s, ko)
        en = cost_check.where_report(w, 30, ko=False)
        for s in ("in 1 session the first call already holds 1,000 tokens", "Put in by Claude Code", "- skill list 18.0%", "- instruction files (CLAUDE.md and the like) 10.0%",
                  "- system prompt 1.8%", "- the rest (the first request", "by character count"):
            self.assertIn(s, en)

    def idle_session(self, on=TODAY - timedelta(days=1), skills=(), hook_times=0, inst=0, tools=()):
        att = lambda **a: {"type": "attachment", "attachment": a}
        hook = att(type="hook_additional_context", hookName="PreToolUse:Bash", hookEvent="PreToolUse", content=["Use   parallel\nexecution " + "x" * 60])
        self.tool_session([(1000, list(tools)), (3000, [])], on=on, before=[
            att(type="skill_listing", content="s" * 100, names=list(skills)),
            att(type="agent_listing_delta", addedTypes=["Explore", "omc:critic", "omc:planner"], builtInTypes=["Explore"]),
            att(type="deferred_tools_delta", addedNames=["mcp__claude_ai_Figma__whoami", "mcp__easel__chart", "Bash"]),
            *([att(type="instructions", files=[{"type": "User", "content": "가" * inst}])] if inst else []),
            att(type="invoked_skills", skills=[{"name": "kept:loaded", "content": "…"}]),
            {"type": "user", "message": {"content": "<command-name>/kept:typed</command-name>"}}], between={0: [hook] * hook_times})

    def test_where_lists_what_is_carried_but_never_called_and_repeated_hook_text(self):
        skills = [f"omc:s{i}" for i in range(9)] + ["kept:tool", "kept:loaded", "kept:typed", "lonely"]  # 안 부른 것 10개 = 제안 문턱
        self.idle_session(skills=skills, hook_times=20, inst=100,  # 지침 200토큰 × 호출 2 ÷ 4000 = 10%
                          tools=[("Skill", {"skill": "kept:tool"}), ("Agent", {"subagent_type": "omc:critic"}), ("mcp__claude_ai_Figma__whoami", {})])
        w = cost_check.where(today=TODAY)
        self.assertEqual(w["idle"]["skill"], (13, 10, [("omc", 9, 9), ("", 1, 1)]))  # Skill 도구·불러 둔 기록·사람이 친 명령은 부른 것이다
        self.assertEqual(w["idle"]["agent"], (2, ["omc:planner"]))  # 기본 제공(Explore)은 목록에서 뺀다
        self.assertEqual(w["idle"]["mcp"], (2, ["easel"]))
        self.assertEqual([(a, b, n) for a, b, n, _ in w["hooks"]], [("PreToolUse:Bash", "Use parallel execution " + "x" * 17, 20)])  # 첫머리 40자, 공백은 한 칸으로
        ko = cost_check.where_report(w, 30, ko=True)
        for s in ("실리는데 안 부른 것: 가장 최근 세션 1개의 목록", "- 스킬: 목록 13개 중 10개 — 묶음별(안 부른 수/실린 수) omc 9/9 · 묶음 없음 1/1", "- 에이전트 종류(기본 제공 제외): 목록 2종 중 1종 — omc:planner",
                  "- MCP 서버: 2개 중 1개 — easel", "훅이 반복해 넣은 글", '- PreToolUse:Bash "Use parallel execution x" 20번', "해 볼 것(계산이 아니라 제안)",
                  "플러그인을 끄거나", "훅은 끄거나", "자동 검사(린트·테스트·훅)로", "프롬프트 감사와 하네스 감사", "- 부른 횟수: 이 기간에 시작한", "- 훅 글은 기록에"):
            self.assertIn(s, ko)
        self.assertLess(ko.index("해 볼 것"), ko.index("\n가정"))
        en = cost_check.where_report(w, 30, ko=False)
        for s in ("Listed but never called: on the list in the 1 most recent session,", "- Skills: 10 of 13 listed; by plugin (not called/listed): omc 9/9, no plugin 1/1", "- Agent kinds (built-in ones left out): 1 of 2 listed: omc:planner",
                  "- MCP servers: 1 of 2: easel", "20 times, about", "Things to try (suggestions, not a calculation)", "turn their plugin off", "a lint rule, a test or a hook",
                  "a prompt audit and a harness audit", "- Calls: only sessions started in this window"):
            self.assertIn(s, en)

    def test_where_puts_size_beside_real_calls_by_plugin(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        names = ["big:a", "big:b", "small:main", "small:c", "mine", "srv:s"]
        listing = "- big:a: " + "x" * 300 + "\n둘째 줄\n- big:b: y\n- small:main (small:old): z\n- small:c: z\n- mine: z\n- srv:s: z"
        typed = {"type": "user", "timestamp": "2026-11-28T05:00:00Z", "message": {"content": "<command-name>/small:old</command-name>"}}
        copied = {"type": "assistant", "message": {"id": "m", "model": "claude-x", "usage": {"input_tokens": 5}, "content": [
            {"type": "tool_use", "id": "same", "name": "Skill", "input": {"skill": "c"}}]}}  # 앞의 "small:"을 떼고 부름
        before = [att(type="skill_listing", content=listing, names=names),
                  att(type="agent_listing_delta", addedTypes=["big:ag"], addedLines=["- big:ag: " + "k" * 90], builtInTypes=[]),
                  att(type="mcp_instructions_delta", addedNames=["plugin:big:t"], addedBlocks=["i" * 100]),
                  att(type="deferred_tools_delta", addedNames=["mcp__plugin_big_t__do", "mcp__srv__do"], addedLines=["mcp__plugin_big_t__do", "mcp__srv__do"]),
                  typed]
        side = {**copied, "isSidechain": True}
        self.tool_session([(1000, []), (3000, [])], before=before, between={0: [copied, copied, att(
            type="deferred_tools_delta", addedNames=[], addedLines=[], surfacedDefinitions=[{"name": "mcp__plugin_big_t__do", "definition": "d" * 9000}])]},  # 도중에 불러온 정의는 시작 맥락이 아니다
                          subagent={"f": ("fork", [500], [side, typed]),  # fork는 본선 줄을 복사해 들고 있다
                                    "g": ("x", [500], [{**side, "message": {**copied["message"], "content": [
                                        {"type": "tool_use", "id": "own", "name": "mcp__srv__do", "input": {}}]}}])})
        self.tool_session([(1000, []), (3000, [])], before=before[-1:], between={0: [copied]})  # 이어 받은 세션도 앞 줄을 복사한다
        r = area.rough_tokens
        rows = cost_check.where(today=TODAY)["idle"]["bundles"]
        self.assertEqual([(g, n, dict(c)) for g, _, n, c in rows], [
            ("big", 0, {"skill": 2, "agent": 1, "mcp": 1}), ("", 0, {"skill": 1}),  # 안 부른 것 먼저, 큰 순
            ("small", 2, {"skill": 2}), ("srv", 1, {"skill": 1, "mcp": 1})])  # 별칭으로 친 명령 1 + Skill 도구 1, 서브에이전트의 MCP 호출 1
        self.assertAlmostEqual(rows[0][1], r("- big:a: " + "x" * 300 + "\n둘째 줄\n") + r("- big:b: y\n") + r("- big:ag: " + "k" * 90) + r("i" * 100) + r("mcp__plugin_big_t__do"))
        w = cost_check.where(today=TODAY)
        self.assertRegex(cost_check.where_report(w, 30, ko=True), r"- big: 약 \d+토큰 · 0번 \(스킬 2 · 에이전트 1 · MCP 1\)")
        self.assertRegex(cost_check.where_report(w, 30, ko=False), r"- big: about \d+ tokens, 0 calls \(2 skills, 1 agent, 1 MCP server\)")

    def test_where_counts_workflow_agents_and_does_not_guess_a_size_it_cannot_split(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        self.tool_session([(1000, []), (3000, [])], before=[att(type="skill_listing", content="- p:a: x\n- 설명 안의 목록\n- p:b: y", names=["p:a", "p:b"]),
                                                            att(type="agent_listing_delta", addedTypes=["wf:ag"], addedLines=["- wf:ag: x"], builtInTypes=[])])
        d = os.path.join(self.home, ".claude", "projects", "-Users-x-repo", f"t{self.n}", "subagents", "workflows", "wf_1")
        os.makedirs(d)
        for name, text in (("agent-a.jsonl", "{}\n"), ("agent-a.meta.json", '{"agentType": "wf:ag"}')):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f: f.write(text)
        w = cost_check.where(today=TODAY)
        self.assertEqual([(g, t is None, n) for g, t, n, _ in w["idle"]["bundles"]], [("p", True, 0), ("wf", False, 1)])
        self.assertIn("- p: 크기 못 나눔 · 0번", cost_check.where_report(w, 30, ko=True))
        self.assertIn("- p: size could not be split, 0 calls", cost_check.where_report(w, 30, ko=False))

    def test_where_suggests_nothing_below_the_thresholds_and_reads_the_recent_lists_only(self):
        self.idle_session(on=TODAY - timedelta(days=9), skills=[f"gone:s{i}" for i in range(30)])  # 그 뒤에 끈 스킬 — 다시 꺼내지 않는다
        for d in range(cost_check.IDLE_RECENT):  # 안 부른 스킬 9개(문턱 바로 아래), 훅 글 합쳐 10번(문턱 아래), 지침 없음
            self.idle_session(on=TODAY - timedelta(days=d + 1), skills=[f"a:s{i}" for i in range(10)] + ["kept:typed"], hook_times=2)
        self.tool_session([(1000, [("Skill", {"skill": "a:s9"})])])  # 호출이 하나뿐인 세션에서 부른 것도 부른 것이다
        w = cost_check.where(today=TODAY)
        self.assertEqual(w["idle"]["skill"], (11, 9, [("a", 9, 10)])); self.assertEqual([n for _, _, n, _ in w["hooks"]], [10])
        self.assertEqual((w["idle"]["sessions"], w["hook_max"]), (5, 10))
        for text in (cost_check.where_report(w, 30, ko=True), cost_check.where_report(w, 30, ko=False)):
            self.assertNotIn("gone:", text); self.assertNotIn("해 볼 것", text); self.assertNotIn("Things to try", text)

    def test_where_without_a_list_on_record_leaves_the_idle_block_out(self):
        once = {"type": "attachment", "attachment": {"type": "hook_additional_context", "hookName": "Stop", "content": "한 번만"}}
        self.tool_session([(1000, [("Skill", {"skill": "x"})]), (3000, [])], between={0: [once]})  # 목록 기록이 없으면 "0개 안 불렀다"가 아니라 말하지 않는다
        w = cost_check.where(today=TODAY)
        self.assertIsNone(w["idle"]); self.assertEqual(w["hooks"], [])  # 한 번 들어온 글은 반복이 아니다
        ko, en = cost_check.where_report(w, 30, ko=True), cost_check.where_report(w, 30, ko=False)
        self.assertIn("실리는데 안 부른 것: 목록 기록이 있는 세션이 없어 세지 못했다(없다는 뜻이 아니다)", ko)
        self.assertIn("Listed but never called: no session kept a record of its lists", en)
        for text in (ko, en):
            self.assertNotIn("한 번도 부르지", text); self.assertNotIn("not called once", text); self.assertNotIn("- 안 부른 것:", text)
            self.assertNotIn("훅이 반복해", text); self.assertNotIn("again and again", text)

    def test_where_hides_paths_and_private_text_in_the_hook_text_it_shows(self):
        hook = lambda text: {"type": "attachment", "attachment": {"type": "hook_additional_context", "hookName": "PostToolUse:Read", "content": text}}
        home = os.path.expanduser("~")
        small = [hook("s%d" % i) for i in range(3) for _ in range(20)]  # 토큰이 작아 상위 3개에 못 드는 글 — 20번이면 그래도 제안은 나온다
        self.tool_session([(1000, []), (3000, [])], between={0: [hook(f"[Project README: {home}/secret-proj/README.md] " + "x" * 400)] * 2
                                                             + [hook("token=abc12345defg " + "y" * 300)] * 2 + [hook("큰 글 " + "z" * 200)] * 2 + small})
        w = cost_check.where(today=TODAY)
        self.assertEqual((len(w["hooks"]), w["hook_max"]), (3, 20))
        for text in (cost_check.where_report(w, 30, ko=True), cost_check.where_report(w, 30, ko=False)):
            self.assertIn('PostToolUse:Read "[Project README: …" 2', text)  # 경로는 가린다
            self.assertNotIn("secret-proj", text); self.assertNotIn(home, text)
            self.assertNotIn("abc12345", text); self.assertRegex(text, r"- PostToolUse:Read 2(번| times)")  # 비밀값이 든 글은 첫머리를 보이지 않는다
        self.assertIn("훅은 끄거나", cost_check.where_report(w, 30, ko=True))

    def test_where_start_sources_count_calls_after_a_compaction_but_hook_text_only_before(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        before = [att(type="instructions", files=[{"type": "User", "content": "i" * 1000}]),  # 360토큰, 스킬 목록 기록은 없다
                  att(type="hook_additional_context", content="h" * 500),                    # 180토큰, 첫 요청에 붙은 훅 글
                  att(type="hook_additional_context", hookEvent="SessionStart", content="s" * 100)]  # 36토큰, 압축 뒤 다시 붙는다
        self.tool_session([(1000, []), (2000, []), (900, []), (1100, [])], before=before)     # 세 번째 호출에서 압축, 맥락 합 5000
        self.tool_session([(3000, []), (3000, [])], before=before)                            # 맥락 합 6000
        self.tool_session([(8000, []), (8000, [])], before=before)                            # 맥락 합 16000
        n, med, rows = cost_check.where(today=TODAY)["start"]
        self.assertEqual((n, med), (3, 3000))  # 1000·3000·8000의 중앙값(평균은 4000)
        got = dict(rows)
        self.assertAlmostEqual(got[area.S_INST], 360 * (4 + 2 + 2) / 27000)   # 압축 뒤 호출까지
        self.assertAlmostEqual(got[area.S_HOOK], 36 * (4 + 2 + 2) / 27000)
        self.assertAlmostEqual(got[area.S_HOOK1], 180 * (2 + 2 + 2) / 27000)  # 첫 압축 전 호출만
        self.assertIn("in 3 sessions", cost_check.where_report(cost_check.where(today=TODAY), 30, ko=False))

    def test_where_without_a_record_of_sources_says_it_could_not_split(self):
        self.tool_session([(1000, []), (3000, [])])
        w = cost_check.where(today=TODAY)
        self.assertIsNone(w["start"])
        self.assertIn("나누지 못했다(없다는 뜻이 아니다)", cost_check.where_report(w, 30, ko=True))
        self.assertIn("could not be split", cost_check.where_report(w, 30, ko=False))

    def test_where_without_subagents_or_sessions_says_so_not_zero(self):
        w = cost_check.where(today=TODAY)
        self.assertEqual((w["seen"], w["counted"], w["top"], w["subs"]), (0, 0, [], None))
        self.assertIn("못 셌다는 뜻", cost_check.where_report(w, 30, ko=True))
        self.assertIn("could not be", cost_check.where_report(w, 30, ko=False))
        self.tool_session([(1000, [])])  # 호출 하나짜리는 세지 않는다
        self.tool_session([(1000, [("Bash", {"command": "make"})]), (900, []), (2000, [])], on=TODAY - timedelta(days=40))  # 창 밖
        w = cost_check.where(today=TODAY)
        self.assertEqual((w["seen"], w["counted"]), (1, 0))
        self.assertIn("찾은 세션 1개", cost_check.where_report(w, 30, ko=True))
        self.tool_session([(1000, [("Bash", {"command": "make"})]), (900, []), (2000, [])])  # 줄었다 늘어남 — 줄어든 몫은 순위에 없다
        w = cost_check.where(today=TODAY)
        self.assertEqual(w["counted"], 1); self.assertIsNone(w["subs"]); self.assertEqual(w["reads"], 0)
        self.assertTrue(all(k != area.SHRINK and v > 0 for k, v in w["top"]))
        self.assertEqual(w["top"][0], (area.START, 3000 / 3900))  # 분모는 맥락 합 — 줄어든 몫을 뺀 뒤의 합이지 양수 면적의 합이 아니다
        text = cost_check.where_report(w, 30, ko=True)
        self.assertIn("서브에이전트: 이 기간 기록이 없다", text); self.assertNotIn("읽었던 파일 또 읽기", text)

    def test_where_shows_three_at_most_and_every_category_has_an_english_name(self):
        self.tool_session([(1000, [("Bash", {"command": "make"})]), (5000, [("Read", {"file_path": "a"})]), (8000, [("Edit", {})]),
                           (10000, [("mcp__x__y", {})]), (11000, [])])  # 양수 범주 5개
        w = cost_check.where(today=TODAY)
        self.assertEqual([k for k, _ in w["top"]], [area.RUN, area.EXPLORE, area.START])
        self.assertNotIn("4.", cost_check.where_report(w, 30, ko=False))
        every = {v for k, v in vars(area).items() if k.isupper() and isinstance(v, str)} - {area.SHRINK}
        self.assertEqual(len(every), 28)  # 범주 10 + 시작 맥락 출처 12 + 실행 호출 내역 5 + 서브에이전트 종류 기록 없음 1
        self.assertLessEqual(every, set(cost_check.where_labels(False)))

    def test_where_with_sessions_but_no_token_counts_says_could_not_count(self):
        self.tool_session([(0, []), (0, [])])
        w = cost_check.where(today=TODAY)
        self.assertEqual((w["counted"], w["top"]), (1, []))
        text = cost_check.where_report(w, 30, ko=True)
        self.assertIn("세션 1개를 봤지만", text); self.assertNotIn("셀 세션이 0개", text)
        self.assertIn("no token counts", cost_check.where_report(w, 30, ko=False))

    def test_cli_where_prints_only_the_where_report(self):
        self.tool_session([(1000, [("Bash", {"command": "make"})]), (3000, [])], on=date.today())
        env = dict(os.environ, BATON_LANG="en")
        r = subprocess.run([sys.executable, os.path.join(HERE, "cost_check.py"), "--where", "--days", "2"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("where your limit goes", r.stdout); self.assertNotIn("At API prices", r.stdout)
        ok = subprocess.run([sys.executable, os.path.join(HERE, "cost_check.py"), "--where", "--tokens", "5"], capture_output=True, text=True, env=env)
        self.assertEqual(ok.returncode, 0, ok.stderr)  # --tokens는 이 출력에 쓰이지 않으니 값도 따지지 않는다
        bad = subprocess.run([sys.executable, os.path.join(HERE, "cost_check.py"), "--where", "--days", "0"], capture_output=True, text=True, env=env)
        self.assertEqual(bad.returncode, 2)

    def test_cli_follows_baton_lang_and_rejects_bad_values(self):
        self.session(LONG, on=date.today() - timedelta(days=1))  # CLI는 실제 오늘 기준
        script = os.path.join(HERE, "cost_check.py")
        for lang, word in (("en", "Assumptions"), ("ko", "가정")):
            out = subprocess.run([sys.executable, script], capture_output=True, text=True, env={**os.environ, "BATON_LANG": lang})
            self.assertEqual(out.returncode, 0, out.stderr); self.assertIn(word, out.stdout)
        bad = subprocess.run([sys.executable, script, "--tokens", "5"], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
