#!/usr/bin/env python3
"""/cost-check: 가짜 세션 기록(임시 HOME)으로 셈 대상(창 경계·짧은 세션·압축)·끊긴 세션·달러가 split_sim과 같은지,
청구 단가(5분·1시간 쓰기 비율·출력)와 이론상 최대, 더 비싸지면 '더 든다'로 말하는지, 0건을 못 셈으로 말하는지, 두 언어 출력."""
import json
import os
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
