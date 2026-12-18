#!/usr/bin/env python3
"""릴레이 스킬(skills/relay/SKILL.md)과 일꾼 에이전트(agents/relay-worker.md)가 서로, 그리고 저장소와 어긋나지 않는가.
글만 있는 기능이라 동작은 시험하지 못한다 — 대신 스킬이 기대는 보고 칸·멈춤 규칙과 두 글이 가리키는 플러그인 경로를 본다."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class RelayWorkerTest(unittest.TestCase):
    def setUp(self):
        self.skill, self.agent = read("skills/relay/SKILL.md"), read("agents/relay-worker.md")

    def test_agent_name_matches_what_the_skill_starts(self):
        front = self.agent.split("\n---\n", 1)[0]
        self.assertRegex(front, r"(?m)^name: relay-worker$")
        self.assertIn('subagent_type: "baton:relay-worker"', self.skill)
        self.assertIn('"./skills/relay/"', read(".claude-plugin/plugin.json"))

    def test_plugin_paths_exist(self):
        # 이름이 바뀌면 일꾼이 인계서 규칙·검사기를 못 찾는다 — 두 글에 든 ${CLAUDE_PLUGIN_ROOT}/… 경로가 다 있어야 한다
        paths = set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\w)", self.skill + self.agent))
        self.assertTrue({"skills/baton/SKILL.md", "lib/handoff_check.py", "agents/relay-worker.md"} <= paths, paths)
        for p in paths:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p)), p)
        # 일꾼이 따르라는 인계서 스킬의 절 이름이 그대로 있다
        handoff = read("skills/baton/SKILL.md")
        for title in ("### 2. Write and commit the handoff", "## When the Stop hook asks"):
            self.assertIn(title, handoff)
        self.assertIn('"Write and commit the handoff"', self.agent)
        self.assertIn('"When the Stop hook asks"', self.agent)

    def test_report_fields_the_skill_checks_are_in_the_worker_contract(self):
        block = self.agent.split("## Return", 1)[1]
        for field in ("status: done | partial | blocked", "changed:", "check: `<exact command>` -> exit <n>", "handoff:",
                      "left:", "next:"):
            self.assertIn(field, block)
        self.assertIn("at most 15 lines", block)
        for used in ("`changed:`", "`check:`", "`left:`", "`blocked`"):
            self.assertIn(used, self.skill)

    def test_lighter_legs_only_in_a_relay_under_a_heavy_coordinator(self):
        # 12-19 소유자: 모델 나누기는 릴레이에서만, 사용자가 쓰는 모델보다 가벼울 때만 뜻이 있다.
        # 정해진 일만 가볍게, 판단 일·가벼운 조정자·사용자가 한 모델을 원하면 model을 빼서 조정자 모델을 물려받는다
        skill = " ".join(self.skill.split())
        self.assertIn('`model: "sonnet"`', skill)
        self.assertIn("only when this conversation runs on Opus or Fable", skill)
        self.assertIn("A judgment chunk never gets a lighter model", skill)
        self.assertIn("leave `model` out", skill)
        self.assertIn("Never change the model of this conversation", skill)
        # 검사가 실패한 가벼운 다리는 조정자 모델로 다시 — 같은 실패 두 번 멈춤 규칙은 그대로
        self.assertIn("send the same chunk again without `model`", skill)
        # 통과했는데 틀린 것을 막는 줄: 실제 데이터를 읽는 정해진 일은 완료 조건에 실제 데이터 대조를 넣는다
        self.assertIn("against real data", skill)
        # 보고에 다리 모델과 첫판 통과 여부 — 쓰는 동안 모델별 실패율이 쌓인다
        report = " ".join(self.skill.split("## 5. Report", 1)[1].split())
        self.assertIn("the leg's model", report)
        self.assertIn("first try or retried", report)

    def test_stop_rules_and_main_thread_checks(self):
        skill = " ".join(self.skill.split())
        self.assertIn("this conversation coordinates and does no chunk work itself", skill)
        self.assertIn("in the foreground, one at a time", skill)
        self.assertIn("the same check fails twice in a row for the same reason", skill)
        self.assertIn("**8 legs** have run", skill)
        self.assertIn("A worker's `done` is a claim.", skill)
        self.assertIn("Never suggest `/compact`.", skill)
        agent = " ".join(self.agent.split())
        self.assertIn("Do not commit, push, publish, delete files outside the chunk", agent)
        self.assertIn("follow the latter (no commit, no promotion review)", agent)
        self.assertIn("never through Bash", agent)


if __name__ == "__main__":
    unittest.main()
