import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handoff_rewrites as hr
import stale_verify as sv


def human(text, meta=False):
    return {"type": "user", "isMeta": meta, "message": {"content": text}}


def tool(name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def alert(text):
    return {"type": "attachment", "attachment": {"hookEvent": "PostToolUse", "blockingError": text}}


def write(rows):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n{broken\n")
    f.close()
    return f.name


class StaleVerifyTest(unittest.TestCase):
    def test_edit_after_last_test_with_a_claim_is_stale(self):
        p = write([human("고쳐 줘"), tool("Bash", command="python3 -m unittest"), tool("Edit", file_path="/r/a.py"),
                   say("모두 통과했어요."),
                   human("하나 더"), tool("Edit", file_path="/r/a.py"), tool("Bash", command="pytest -q"), say("통과")])
        try:
            got = [sv.judge(t)[:3] for t in sv.turns(p)]
        finally:
            os.unlink(p)
        self.assertEqual(got, [(True, True, True), (True, False, False)])

    def test_doc_edits_and_untested_turns_do_not_count(self):
        p = write([human("문서"), tool("Bash", command="npm test"), tool("Edit", file_path="/r/README.md"), say("완료"),
                   human("수정만"), tool("Edit", file_path="/r/a.py"), say("완료")])
        try:
            got = [sv.judge(t)[:3] for t in sv.turns(p)]
        finally:
            os.unlink(p)
        self.assertEqual(got, [(True, False, False), (False, False, False)])


class HandoffRewritesTest(unittest.TestCase):
    def test_counts_writes_size_alerts_and_stop_turns(self):
        p = write([human("인계서 써 줘"), tool("Write", file_path="/r/HANDOFF.md"),
                   alert("[baton] 방금 쓴 HANDOFF.md에 문제:\n- 8,900자 — 상한 8,700자를 넘는다. 200자 더 줄인다"),
                   tool("Edit", file_path="/r/HANDOFF.md"), tool("Edit", file_path="/r/a.py"),
                   human("다른 질문"), say("답"),
                   human("Stop hook feedback:\n[baton] 인계서를 쓴다", meta=True),
                   tool("Bash", command="python3 - <<'EOF'\nopen('HANDOFF.md','w')\nEOF"),
                   tool("Bash", command="cat HANDOFF.md")])
        try:
            got = hr.turns(p)
        finally:
            os.unlink(p)
        self.assertEqual(got, [{"stop": False, "writes": 2, "size": 1}, {"stop": True, "writes": 1, "size": 0}])

    def test_meta_lines_other_than_stop_feedback_do_not_open_a_turn(self):
        p = write([human("써 줘"), tool("Edit", file_path="/r/HANDOFF.md"), human("skill text", meta=True),
                   tool("Edit", file_path="/r/HANDOFF.md")])
        try:
            self.assertEqual(hr.turns(p), [{"stop": False, "writes": 2, "size": 0}])
        finally:
            os.unlink(p)


if __name__ == "__main__":
    unittest.main()
