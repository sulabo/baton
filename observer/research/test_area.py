import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import area


def bash(cmd):
    return ("Bash", {"command": cmd})


def read(path):
    return ("Read", {"file_path": path})


class AreaTest(unittest.TestCase):
    def test_category_takes_the_first_match(self):
        self.assertEqual(area.category([]), area.TALK)
        self.assertEqual(area.category([read("a"), ("Edit", {})]), area.EDIT)
        self.assertEqual(area.category([("Agent", {}), bash("ls")]), area.AGENT)
        self.assertEqual(area.category([("Task", {})]), area.AGENT)
        self.assertEqual(area.category([("Skill", {})]), area.SKILL)
        self.assertEqual(area.category([read("a"), bash("git log | head")]), area.EXPLORE)
        self.assertEqual(area.category([read("a"), bash("pytest")]), area.RUN)  # 읽기가 섞여도 전부 탐색이 아니면 실행
        self.assertEqual(area.category([("mcp__figma__get", {}), bash("pytest")]), area.MCP)
        self.assertEqual(area.category([("TodoWrite", {})]), area.OTHER)
        self.assertEqual(area.category([(None, None)]), area.OTHER)

    def test_segments_split_where_context_halves(self):
        self.assertEqual(area.segments([100, 200, 99, 150]), [(0, 2), (2, 4)])
        self.assertEqual(area.segments([100, 200, 100, 150]), [(0, 4)])  # 딱 절반은 압축이 아니다
        self.assertEqual(area.segments([100]), [(0, 1)])

    def test_breakdown_weights_growth_by_calls_left(self):
        rows = [
            (1000, [read("a")]),       # +500, 남은 호출 3 → 탐색(수정 전) 1500
            (1500, [bash("pytest")]),  # +20000, 남은 호출 2 → 실행 40000, 큰 호출
            (21500, [("Edit", {})]),   # -500, 남은 호출 1 → 줄어든 만큼 -500
            (21000, [read("a")]),      # 구간 끝 — 다시 읽기만 센다
            (5000, []),                # 압축 뒤: 요약 5000×3, 대화 +1000×2
            (6000, [read("b")]),       # +300×1 → 탐색(수정 뒤) — 수정 여부는 압축을 넘어 이어진다
            (6300, [("Read", {"file_path": "a", "limit": 10})]),  # 읽었던 파일 — 압축을 넘어 기억한다, 범위 읽기
        ]
        r = area.breakdown(rows)
        self.assertEqual(dict(r["area"]), {area.START: 4000, area.EXPLORE: 1800, area.RUN: 40000, area.EDIT: 0, area.SHRINK: -500,
                                           area.SUMMARY: 15000, area.TALK: 2000})
        self.assertEqual(sum(r["area"].values()), sum(c for c, _ in rows))
        self.assertEqual((r["pre"], r["post"], r["big"], r["edited"]), (1500, 300, 40000, True))
        self.assertEqual((r["reads"], r["rereads"], r["partial"]), (4, 2, 1))
        self.assertEqual(r["tokens"][area.START], 1000)
        self.assertEqual(r["runs"], [(1, 500, 1000, 3), (1, 0, 21000, 0), (2, 300, 6000, 0)])

    def test_shrink_then_regrow_is_not_counted_twice(self):
        rows = [(1000, []), (800, [read("a")]), (1000, []), (1000, [])]
        r = area.breakdown(rows)
        self.assertEqual(sum(r["area"].values()), 3800)
        self.assertEqual((r["area"][area.SHRINK], r["area"][area.EXPLORE]), (-600, 400))

    def test_exactly_big_is_not_big_and_empty_is_empty(self):
        self.assertEqual(area.breakdown([(0, [bash("make")]), (area.BIG, []), (area.BIG, [])])["big"], 0)
        self.assertEqual(area.breakdown([(0, [bash("make")]), (area.BIG + 1, []), (area.BIG + 1, [])])["big"], 2 * (area.BIG + 1))  # 남은 호출 2번
        self.assertEqual(sum(area.breakdown([])["area"].values()), 0)

    def test_exploration_after_the_first_edit_is_counted_apart(self):
        r = area.breakdown([(100, [("Write", {})]), (100, [("Grep", {})]), (400, [])])
        self.assertEqual((r["pre"], r["post"]), (0, 300))

    def test_agent_answer_size_and_runs(self):
        r = area.breakdown([(100, [("Agent", {})]), (400, [read("a")]), (500, [("Grep", {})]), (700, [bash("make")]), (700, [])])
        self.assertEqual(r["agent"], [300])
        self.assertEqual(r["runs"], [(2, 300, 400, 2)])  # 탐색 2번, +300, 시작 맥락 400, 구간 뒤 남은 호출 2

    def test_scout_gain_and_report(self):
        # 본선 3×200000 + 6000×40 = 840000 · 정찰 3×26000 + 26000 + 200000 + 3000 + 3000×40 = 427000
        self.assertEqual(area.scout_gain(3, 6000, 200000, 40, 26000, 3000), 413000)
        self.assertLess(area.scout_gain(1, 2000, 30000, 5, 26000, 3000), 0)  # 본선이 작고 탐색이 짧으면 손해
        self.assertIn("셀 수 없다", area.scout_report([area.breakdown([(1, []), (2, [])])], 3)[0])
        p = {"runs": [(3, 6000, 200000, 40), (1, 2000, 30000, 5)], "agent": [3000]}
        lines = area.scout_report([p], 1000000)
        self.assertIn("구간 2개", lines[0])
        self.assertIn("2번 이상 이어진 구간 1개를 옮기면: 이득 구간 1개 · 줄어드는 면적 0M (본선의 41.3%)", lines[1])

    def test_area_adds_up_to_context_sum_when_context_only_grows(self):
        rows = [(100, [read("a")]), (250, []), (400, [bash("make")]), (900, [])]
        self.assertEqual(sum(area.breakdown(rows)["area"].values()), sum(c for c, _ in rows))

    def test_subagents_are_read_from_the_session_folder(self):
        def line(mid, ctx, side):
            return json.dumps({"type": "assistant", "isSidechain": side, "message": {"id": mid, "usage": {"input_tokens": ctx}, "content": []}})
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "s[1]", "subagents"))  # 폴더 이름의 대괄호가 glob 무늬로 읽히면 안 된다
            with open(os.path.join(d, "s[1]", "subagents", "agent-a.jsonl"), "w") as f:
                f.write(line("x", 500, True) + "\n" + line("y", 700, True) + "\n" + line("m", 9999, False) + "\n")
            open(os.path.join(d, "s[1]", "subagents", "agent-b.jsonl"), "w").close()  # 빈 기록은 세지 않는다
            self.assertEqual(area.subagents(os.path.join(d, "s[1].jsonl")), [(500, 2, 1200, area.NO_KIND, None)])
            self.assertEqual(area.subagents(os.path.join(d, "none.jsonl")), [])
        self.assertIn("0개", area.sub_report([], 100)[0])
        self.assertIn("본선 2,400M의 50%", area.sub_report([(500e6, 2, 1200e6)], 2400e6)[1])
        self.assertIn("몫 83%", area.sub_report([(500, 2, 1200)], 2400)[1])
        self.assertIn("몫 0%", area.sub_report([(0, 1, 0)], 100)[1])

    def test_subagent_start_is_split_by_source_and_named_by_its_meta_file(self):
        side = lambda mid, ctx: {"type": "assistant", "isSidechain": True, "message": {"id": mid, "usage": {"input_tokens": ctx}, "content": []}}
        att = lambda **a: {"type": "attachment", "attachment": a}
        with tempfile.TemporaryDirectory() as d:
            sub = os.path.join(d, "s", "subagents"); os.makedirs(sub)
            def agent(name, rows, meta=None):
                with open(os.path.join(sub, f"agent-{name}.jsonl"), "w", encoding="utf-8") as f:
                    f.write("\n".join(json.dumps(r) for r in rows) + "\n")
                if meta is not None:
                    with open(os.path.join(sub, f"agent-{name}.meta.json"), "w", encoding="utf-8") as f: f.write(meta)
            agent("a", [att(type="skill_listing", content="s" * 1000),                       # 360
                        att(type="hook_additional_context", content="h" * 100),              # 36, 첫 압축 전까지만
                        {"type": "assistant", "message": {"id": "main", "usage": {"input_tokens": 1}}},  # 본선 줄은 서브에이전트의 첫 호출이 아니다
                        att(type="instructions", files=[{"content": "i" * 1000}]),           # 360
                        side("x", 1000), att(type="skill_listing", content="s" * 99999),     # 첫 호출 뒤는 안 센다
                        side("y", 1200), side("z", 300), side("w", 400)],                    # 1200 → 300은 압축
                  json.dumps({"agentType": "review-85", "name": "review-85", "spawnedAgentType": "Explore"}))  # 이름 붙인 에이전트는 원래 종류로
            agent("b", [{"type": "api-request-shape", "shape": {"system": "y" * 100, "tools": []}}, side("x", 100)], "{깨진 메타")
            agent("c", [side("x", 100)], json.dumps({"agentType": 7, "spawnedAgentType": " "}))
            agent("d", [side("x", 100)], json.dumps(["목록"]))
            agent("e", [side("x", 100)], json.dumps({"agentType": "my-name", "spawnedAgentType": None}))
            a, b, c, e, named = area.subagents(os.path.join(d, "s.jsonl"))
        self.assertEqual(named[3], "my-name")  # 원래 종류가 없으면 적힌 이름 그대로
        self.assertEqual(a[:4], (1000, 4, 2900, "Explore"))
        self.assertAlmostEqual(a[4][area.S_SKILL], 360 * 4); self.assertAlmostEqual(a[4][area.S_INST], 360 * 4)
        self.assertAlmostEqual(a[4][area.S_HOOK1], 36 * 2); self.assertAlmostEqual(a[4][area.S_REST], (1000 - 756) * 2)
        self.assertEqual(b[3], area.NO_KIND)  # 스킬 목록·지침이 없어도 첫 요청 모양이 있으면 나눈다
        self.assertAlmostEqual(b[4][area.S_SYS], area.rough_tokens('"' + "y" * 100 + '"')); self.assertAlmostEqual(sum(b[4].values()), 100)
        self.assertEqual((c[3], c[4], e[3], e[4]), (area.NO_KIND, None, area.NO_KIND, None))
        p = os.path.join(d, "main.jsonl")  # 본선은 그대로: 첫 요청 모양만으로는 나누지 않는다
        self.assertIsNone(area.start_parts(StartPartsTest().write([{"type": "api-request-shape", "shape": {"system": "y" * 100}}, StartPartsTest.call]), 1000))

    def test_report_says_nothing_to_count_instead_of_zero(self):
        self.assertIn("셀 것이 없다", area.report([])[0])
        lines = area.report([area.breakdown([(100, [read("a")]), (300, [])])])
        self.assertTrue(any("50.0%" in l for l in lines))  # 시작 맥락 200, 탐색 200
        self.assertTrue(any("Read 1번" in l and "0번 (0%)" in l for l in lines))
        mapped = [area.breakdown([(100, [read("a")]), (300, [("Edit", {})]), (300, [])])]  # 맥락 합 700, 수정 전 탐색 200×2
        self.assertTrue(any("고친 세션 1개만 보면 첫 수정 전 57.1%" in l for l in area.report(mapped, mapped)))


class StartPartsTest(unittest.TestCase):
    def write(self, rows):
        d = tempfile.mkdtemp(); self.addCleanup(__import__("shutil").rmtree, d)
        p = os.path.join(d, "s.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\nnot json\n")
        return p

    att = staticmethod(lambda **a: {"type": "attachment", "attachment": a})
    call = {"type": "assistant", "message": {}}

    def test_rough_tokens_weighs_ascii_and_other_characters(self):
        self.assertAlmostEqual(area.rough_tokens("a" * 100), 36)
        self.assertAlmostEqual(area.rough_tokens("가" * 10 + "ab"), 20.72)

    def test_splits_the_first_call_by_recorded_source_and_adds_up_to_it(self):
        p = self.write([
            self.att(type="skill_listing", content="s" * 1000),                                   # 360
            self.att(type="instructions", files=[{"type": "User", "content": "가" * 100},          # 200
                                                 {"type": "AutoMem", "content": "m" * 100}, "깨진 것"]),  # 36
            self.att(type="agent_listing_delta", addedLines=["a" * 50, "b" * 49]),                # 100자(줄바꿈 포함) = 36
            self.att(type="mcp_instructions_delta", addedBlocks=["c" * 100]),
            self.att(type="deferred_tools_delta", addedLines=["d" * 50], surfacedDefinitions="d" * 48),  # 50 + JSON 따옴표 포함 50
            self.att(type="hook_additional_context", content=["e" * 100]),
            self.att(type="hook_additional_context", hookEvent="SessionStart", content="f" * 100),
            self.att(type="hook_success", stdout="x" * 9999),                                     # 맥락에 안 들어가는 기록
            {"type": "api-request-shape", "shape": {"system": "y" * 98, "tools": [{"name": "mcp__x__y"}, {"name": "Read"}]}},
            {"type": "api-request-shape", "shape": {"system": "z" * 9999, "tools": []}},          # 첫 요청 것만 센다
            {"type": "assistant", "isSidechain": True, "message": {}},                            # 서브에이전트 호출은 끝이 아니다
            {"type": "assistant", "message": {"model": "<synthetic>"}},                           # 가짜 응답도 첫 호출이 아니다
            self.att(type="skill_listing", content="s" * 1000),                                   # 360 더
            self.call,
            self.att(type="skill_listing", content="s" * 99999),                                  # 첫 호출 뒤는 안 센다
        ])
        got = area.start_parts(p, 2000)
        self.assertAlmostEqual(got[area.S_SKILL], 720); self.assertAlmostEqual(got[area.S_INST], 200)
        for k in (area.S_MEM, area.S_AGENT, area.S_MCP, area.S_TOOLS, area.S_HOOK, area.S_HOOK1, area.S_SYS):
            self.assertAlmostEqual(got[k], 36, msg=k)
        self.assertGreater(got[area.S_MCPTOOL], got[area.S_BUILTIN])
        self.assertAlmostEqual(sum(got.values()), 2000)
        self.assertGreater(got[area.S_REST], 800)

    def test_scales_down_when_the_estimate_is_over_the_first_call(self):
        p = self.write([self.att(type="skill_listing", content="s" * 1000), self.att(type="instructions", files=[{"content": "i" * 1000}]),
                        self.call])
        got = area.start_parts(p, 360)
        self.assertEqual(got, {area.S_SKILL: 180, area.S_INST: 180, area.S_REST: 0})

    def test_no_record_of_sources_is_none_not_zero(self):
        self.assertIsNone(area.start_parts(self.write([self.att(type="hook_additional_context", content="h"), self.call]), 1000))
        self.assertIsNone(area.start_parts(self.write([self.att(type="skill_listing", content="s"), self.call]), 0))
        self.assertIsNone(area.start_parts("/없는/파일.jsonl", 1000))
        only_inst = area.start_parts(self.write([self.att(type="instructions", files=[{"content": "i" * 100}]), self.call]), 1000)
        self.assertAlmostEqual(only_inst[area.S_INST], 36)  # 둘 중 하나만 있어도 나눈다
        odd = [self.att(type="instructions", files=5), self.att(type="skill_listing", content="s" * 100),
               {"type": "api-request-shape", "shape": {"system": None, "tools": 7}}, self.call]
        self.assertAlmostEqual(area.start_parts(self.write(odd), 1000)[area.S_SKILL], 36)  # 모양이 어긋난 필드로 죽지 않는다
        self.assertIsNone(area.start_parts(self.write([{"type": "attachment", "attachment": "글"}, 3, self.call]), 1000))

class RunPartsTest(unittest.TestCase):
    def write(self, rows):
        d = tempfile.mkdtemp(); self.addCleanup(__import__("shutil").rmtree, d)
        p = os.path.join(d, "s.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\nnot json\n")
        return p

    @staticmethod
    def call(mid, ctx, out=0, tools=()):
        return {"type": "assistant", "message": {"id": mid, "model": "claude-x", "usage": {"input_tokens": ctx, "output_tokens": out},
                                                 "content": [{"type": "tool_use", "id": i, "name": n, "input": inp} for i, n, inp in tools]}}

    result = staticmethod(lambda i, text: {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i,
                                                                                   "content": [{"type": "text", "text": text}]}]}})

    def test_command_kind_drops_the_lead_in_and_keeps_the_first_command(self):
        for cmd, kind in (("cd ~/x && rtk proxy git status --short", "git status"), ("S=/tmp/x && python3 $S/a.py", "python"),
                          ("FOO=1 lockf ~/.l python3 -m unittest", "python"), ("/usr/bin/grep -n x f | head", "grep"),
                          ("git -C x log", "git"), ("cd 'a b'; ls -la", "ls"), ("", "?"), (None, "None"), ("export FOO=1 && make", "make"),
                          ("cd x && source .venv/bin/activate && pytest -q", "pytest"), ("timeout 60 env A=1 make", "make"),
                          ("(cd x && npm test)", "npm test"), ("# 테스트\npytest", "pytest"), ("X=$(git rev-parse HEAD) && make", "make"),
                          ("for f in a b; do echo $f; done", "for")):
            self.assertEqual(area.command_kind(cmd), kind, cmd)

    def test_splits_a_command_call_and_adds_up_to_its_area(self):
        inp = {"command": "cd x && git push"}
        cmd = area.rough_tokens(json.dumps(inp, ensure_ascii=False))
        p = self.write([
            {"type": "user", "message": {"content": "앞선 글은 세지 않는다"}},
            self.call("m1", 1000, out=100, tools=[("a", "Bash", inp)]),
            self.call("m1", 1000, out=100),                                       # 같은 호출의 둘째 줄 — 출력 토큰을 두 번 세지 않는다
            {"type": "assistant", "isSidechain": True, "message": {"id": "side", "usage": {"output_tokens": 9999}}},
            self.result("a", "r" * 1000),                                         # 360
            {"type": "attachment", "attachment": {"type": "hook_additional_context", "content": ["h" * 50]}},   # 18
            {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "q" * 50}},               # 18 — 작업 중 들어온 사람 글
            {"type": "attachment", "attachment": {"type": "hook_success", "stdout": "x" * 9999}},               # 맥락에 안 들어가는 기록
            {"type": "assistant", "message": {"id": "syn", "model": "<synthetic>"}},
            self.call("m2", 2000), self.call("m3", 2000)])
        rows = area.ec.calls(p)
        parts, kinds = area.run_parts(p, rows)
        want = {area.R_OUT: 720, area.R_CMD: 2 * cmd, area.R_SAY: 2 * (100 - cmd), area.R_IN: 72, area.R_REST: 2 * (1000 - 496)}
        for k, v in want.items():
            self.assertAlmostEqual(parts[k], v, msg=k)
        self.assertAlmostEqual(sum(parts.values()), area.breakdown(rows)["area"][area.RUN])
        self.assertEqual(list(kinds), ["git push"]); self.assertAlmostEqual(kinds["git push"], 720)

    def test_scales_down_when_the_recorded_text_is_more_than_the_growth(self):
        p = self.write([self.call("m1", 1000, tools=[("a", "Bash", {"command": "make"}), ("b", "Bash", {"command": "pytest -q"})]),
                        self.result("a", "r" * 1000), self.result("b", "r" * 3000),   # 360 + 1080, 늘어난 것은 720뿐
                        self.call("m2", 1720), self.call("m3", 1720),
                        self.call("m4", 100, tools=[("c", "Bash", {"command": "make"})]),  # 압축 뒤 구간의 마지막 앞 호출
                        self.result("c", "r" * 100), self.call("m5", 90, tools=[("d", "Bash", {"command": "make"})])])  # 줄어들면 0
        rows = area.ec.calls(p)
        parts, kinds = area.run_parts(p, rows)
        self.assertAlmostEqual(parts[area.R_OUT], 1440); self.assertAlmostEqual(parts[area.R_REST], 0)
        self.assertAlmostEqual(kinds["make"], 360); self.assertAlmostEqual(kinds["pytest"], 1080)
        self.assertAlmostEqual(sum(parts.values()), area.breakdown(rows)["area"][area.RUN])

    def test_other_tools_in_the_same_call_count_but_are_not_a_command_kind(self):
        p = self.write([self.call("m1", 1000, tools=[("a", "Bash", {"command": "make"}), ("b", "Read", {"file_path": "f"})]),
                        self.result("a", "r" * 100), self.result("b", "r" * 1000), self.call("m2", 3000), self.call("m3", 3000)])
        parts, kinds = area.run_parts(p, area.ec.calls(p))
        self.assertAlmostEqual(parts[area.R_OUT], 2 * 396); self.assertEqual(dict(kinds), {"make": 72.0})

    def test_a_broken_line_does_not_stop_the_split(self):
        bad = lambda **b: {"type": "user", "message": {"content": [b, "깨진 것", None]}}
        p = self.write([{"type": "assistant", "message": {"id": "m1", "model": "x", "usage": "깨진 것", "content": [
                            {"type": "tool_use", "id": ["a"], "name": "Bash", "input": "make"}, {"type": "tool_use", "id": {"x": 1}, "name": "Bash"}]}},
                        bad(type="tool_result", tool_use_id=["a"], content="r" * 100), bad(type="tool_result", tool_use_id={"x": 1}),
                        {"type": "attachment", "attachment": "깨진 것"}, {"type": "attachment", "attachment": {"type": "queued_command", "prompt": 7}},
                        {"type": "user", "message": "깨진 것"}, self.call("m2", 500), self.call("m3", 500)])
        rows = [(100, [("Bash", {"command": "make"})]), (500, []), (500, [])]
        parts, kinds = area.run_parts(p, rows)
        self.assertAlmostEqual(sum(parts.values()), 800); self.assertEqual(dict(kinds), {})

    def test_none_when_the_record_cannot_be_matched_to_the_calls(self):
        p = self.write([self.call("m1", 1000, tools=[("a", "Bash", {"command": "make"})]), self.call("m2", 2000)])
        self.assertIsNone(area.run_parts(p, area.ec.calls(p)[:1]))
        self.assertIsNone(area.run_parts(os.path.join(os.path.dirname(p), "없는 파일.jsonl"), area.ec.calls(p)))


class WeightsTest(unittest.TestCase):
    def rows(self, rows):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        p = os.path.join(d, "s.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            f.write("not json\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        return p

    def msg(self, mid, usage, content=(), model="claude-opus-5-5"):
        return {"type": "assistant", "message": {"id": mid, "model": model, "usage": usage, "content": list(content)}}

    def test_same_message_id_counts_once_and_cache_writes_split_by_ttl(self):
        u = {"input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 7,
             "cache_creation": {"ephemeral_1h_input_tokens": 30, "ephemeral_5m_input_tokens": 5}}
        w = area.weights(self.rows([self.msg("m1", u), self.msg("m1", u), self.msg("m2", u, model="claude-sonnet-5")]))
        self.assertEqual(w["calls"], 2)
        self.assertEqual(w["tokens"], {"in": 20, "cr": 200, "cw5": 10, "cw1": 60, "out": 14})
        self.assertEqual(w["models"], {"claude-opus-5-5": 1, "claude-sonnet-5": 1})

    def test_every_line_of_one_message_counts_its_block_but_usage_once(self):
        # 실제 기록은 한 API 메시지를 블록마다 한 줄로 찍는다(같은 id, 줄마다 다른 블록 하나).
        u = {"input_tokens": 10, "output_tokens": 7}
        w = area.weights(self.rows([self.msg("m1", u, [{"type": "thinking", "thinking": "hmm"}]),
                                    self.msg("m1", u, [{"type": "tool_use", "name": "Edit", "input": {"new_string": "aaaa"}}])]))
        self.assertEqual((w["calls"], w["tokens"]["in"], w["tokens"]["out"], w["models"]), (1, 10, 7, {"claude-opus-5-5": 1}))
        self.assertAlmostEqual(w["out_parts"]["think"], area.rough_tokens("hmm"))
        self.assertAlmostEqual(w["out_parts"]["file"], area.rough_tokens("aaaa"))

    def test_old_format_without_cache_creation_counts_as_five_minutes(self):
        w = area.weights(self.rows([self.msg("m1", {"cache_creation_input_tokens": 50, "output_tokens": 1})]))
        self.assertEqual((w["tokens"]["cw5"], w["tokens"]["cw1"]), (50, 0))

    def test_output_parts_five_slots(self):
        tu = lambda n, i: {"type": "tool_use", "name": n, "input": i}
        content = [tu("Edit", {"new_string": "aaaa"}), tu("Write", {"content": "bb"}),
                   tu("MultiEdit", {"edits": [{"new_string": "cc"}, "x"]}), tu("Bash", {"command": "ls -l"}),
                   tu("Read", {"file_path": "/a"}), {"type": "text", "text": "hello"}, {"type": "thinking", "thinking": "hmm"}]
        o = area.weights(self.rows([self.msg("m1", {"output_tokens": 1}, content)]))["out_parts"]
        self.assertEqual(set(o), {"file", "bash", "tool", "text", "think"})
        self.assertAlmostEqual(o["file"], area.rough_tokens("aaaa") + area.rough_tokens("bb") + area.rough_tokens("cc"))
        self.assertAlmostEqual(o["bash"], area.rough_tokens("ls -l"))
        self.assertAlmostEqual(o["tool"], area.rough_tokens(json.dumps({"file_path": "/a"}, ensure_ascii=False)))
        self.assertAlmostEqual(o["text"], area.rough_tokens("hello"))
        self.assertAlmostEqual(o["think"], area.rough_tokens("hmm"))

    def test_unreadable_file_is_none_and_broken_lines_are_skipped(self):
        self.assertIsNone(area.weights("/no/such/file.jsonl"))
        w = area.weights(self.rows([self.msg("m1", {"input_tokens": 3})]))  # 첫 줄은 깨진 줄
        self.assertEqual(w["tokens"]["in"], 3)


class UsageTest(unittest.TestCase):
    def test_counts_listed_called_and_hook_text_on_the_main_thread_only(self):
        att = lambda **a: {"type": "attachment", "attachment": a}
        use = lambda name, inp, side=False: {"type": "assistant", "isSidechain": side, "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}
        rows = [att(type="skill_listing", names=["a:x", "b", 3]), att(type="agent_listing_delta", addedTypes=["Explore", "p:rev"], builtInTypes=["Explore"]),
                {"type": "api-request-shape", "shape": {"tools": [{"name": "mcp__srv__t"}, {"name": "Bash"}]}},
                use("Skill", {"skill": "/a:x"}), use("Agent", {}), use("mcp__srv__t", {}), use("Skill", {"skill": "b"}, side=True),
                att(type="agent_listing_delta", addedTypes=["p:gone"]), att(type="agent_listing_delta", removedTypes=["p:gone"]),  # 세션 중에 빠진 것
                att(type="deferred_tools_delta", addedNames=["mcp__off__a", "mcp__srv__u"]), att(type="deferred_tools_delta", removedNames=["mcp__off__a", "mcp__srv__u"]),
                att(type="hook_additional_context", hookName="Stop", content="같은  글"), att(type="hook_additional_context", hookName="Stop", content=["같은 글"])]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                f.write("not json\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
            listed, used, hooks = area.usage(p)
            self.assertIsNone(area.usage(os.path.join(d, "missing.jsonl")))  # 못 읽은 것은 0이 아니다
        self.assertEqual(listed, {"skill": {"a:x", "b"}, "agent": {"p:rev"}, "mcp": {"srv"}})
        self.assertEqual(used, {"skill": {"a:x"}, "agent": {"general-purpose"}, "mcp": {"srv"}})  # 서브에이전트 줄(side)의 b는 세지 않는다
        self.assertEqual(hooks, {("Stop", "같은 글"): [2, 2 * area.rough_tokens("같은 글") + area.rough_tokens(" ")]})


class RelayLegsTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d)
        self.sess = os.path.join(self.d, "s.jsonl")
        os.makedirs(os.path.join(self.d, "s", "subagents"))

    def call(self, mid, sec, side, model="opus", **u):
        return {"type": "assistant", "isSidechain": side, "timestamp": "2026-12-19T00:00:%02dZ" % sec,
                "message": {"id": mid, "model": model, "usage": u, "content": []}}

    def write(self, path, rows):
        with open(path, "w", encoding="utf-8") as f:
            f.write("broken\n" + "\n".join(json.dumps(r) for r in rows) + "\n")

    def agent(self, name, rows, kind="baton:relay-worker"):
        p = os.path.join(self.d, "s", "subagents", "agent-%s.jsonl" % name)
        self.write(p, rows)
        with open(p[:-len(".jsonl")] + ".meta.json", "w") as f:
            json.dump({"agentType": kind}, f)

    def leg(self, name="a", t0=3, kind="baton:relay-worker"):
        c = self.call
        self.agent(name, [c("A" + name, t0, True, input_tokens=100, cache_read_input_tokens=900, output_tokens=10),
                          c("A" + name, t0, True, input_tokens=100, cache_read_input_tokens=900, output_tokens=10),  # 같은 id는 한 번
                          c("B" + name, t0 + 1, True, input_tokens=10, cache_read_input_tokens=1000, output_tokens=20,
                            cache_creation={"ephemeral_1h_input_tokens": 190}),
                          c("C" + name, t0 + 2, True, input_tokens=10, cache_read_input_tokens=1190, output_tokens=5)], kind)

    def test_one_leg_is_weighed_against_doing_it_in_the_main_thread(self):
        c = self.call
        self.write(self.sess, [c("m1", 1, False, input_tokens=300), c("m2", 2, False, input_tokens=500),
                               c("m3", 6, False, input_tokens=600), c("m4", 7, False, input_tokens=600)])
        self.leg()
        (r,) = area.relay_legs(self.sess)
        self.assertEqual((r["calls"], r["model"], r["start_ctx"], r["main_ctx"], r["growth"], r["after"]), (3, "opus", 1000, 500, 200, 2))
        self.assertAlmostEqual(r["avg_ctx"], 3400 / 3)
        self.assertAlmostEqual(r["leg_w"], 984 + 2 * 1500 + 0.1 * 1500 * 2)  # 4284
        self.assertAlmostEqual(r["main_w"], 100 + 550 + 95 + 0.1 * 200 * 2)  # 785

    def test_only_relay_workers_in_start_order_and_none_means_empty(self):
        self.write(self.sess, [])
        self.assertEqual(area.relay_legs(os.path.join(self.d, "none.jsonl")), [])
        self.leg("late", 20); self.leg("early", 3); self.leg("other", 5, kind="Explore")
        legs = area.relay_legs(self.sess)
        self.assertEqual([l["calls"] for l in legs], [3, 3])
        self.assertEqual(len(legs), 2)
        self.assertEqual(area.relay_legs(os.path.join(self.d, "x.jsonl")), [])

    def test_leg_that_started_before_the_main_thread_has_no_main_ctx(self):
        self.write(self.sess, [self.call("m1", 10, False, input_tokens=900)])
        self.leg(t0=3)
        (r,) = area.relay_legs(self.sess)
        self.assertEqual((r["main_ctx"], r["after"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
