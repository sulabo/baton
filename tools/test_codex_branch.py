#!/usr/bin/env python3
"""codex-branch.sh: Codex가 받는 가지에는 도는 데 필요한 파일이 다 있고, 새 릴리스에서만 커밋이 하나 는다(#154).

원격은 임시 폴더의 bare 저장소다. 이 저장소의 원격은 건드리지 않는다."""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID = {f"GIT_{who}_{k}": v for who in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@t"))}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=dict(os.environ, **ID), check=True, stdout=subprocess.PIPE).stdout.decode("utf-8").strip()


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def write(text, *parts):
    with open(os.path.join(*parts), "w", encoding="utf-8") as f:
        f.write(text)


VERSION = json.loads(read(ROOT, ".codex-plugin", "plugin.json"))["version"]
TAG = "v" + VERSION
SOURCE = json.loads(read(ROOT, ".agents", "plugins", "marketplace.json"))["plugins"][0]["source"]
REF, DIR = SOURCE["ref"], SOURCE["path"]   # Codex가 실제로 보는 자리 — 스크립트의 이름이 바뀌면 아래 테스트가 모두 깨진다


class CodexBranchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """이 저장소의 추적 파일(작업 트리 판)로 만든 원격 — 태그 하나, Codex 가지는 없다."""
        cls.base = tempfile.mkdtemp()
        seed = os.path.join(cls.base, "seed")
        for rel in git(ROOT, "ls-files", "-z").split("\0"):
            if rel and not rel.startswith(("site/", "docs/")) and os.path.exists(os.path.join(ROOT, rel)):
                os.makedirs(os.path.dirname(os.path.join(seed, rel)), exist_ok=True)
                shutil.copy(os.path.join(ROOT, rel), os.path.join(seed, rel))
        shutil.copy(os.path.join(ROOT, "tools", "codex-branch.sh"), os.path.join(seed, "tools"))
        git(seed, "init", "-q")
        git(seed, "add", "-Af")
        git(seed, "commit", "-qm", "release")
        git(seed, "tag", TAG)
        git(cls.base, "clone", "-q", "--bare", seed, "origin.git")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.remote = os.path.join(self.tmp, "origin.git")
        shutil.copytree(os.path.join(self.base, "origin.git"), self.remote)
        self.repo = os.path.join(self.tmp, "clone")   # 릴리스 작업의 checkout처럼 태그 하나만 얕게 받는다
        git(self.tmp, "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", TAG, "file://" + self.remote, "clone")

    def run_(self, tag=TAG, *args):
        return subprocess.run(["bash", os.path.join(self.repo, "tools", "codex-branch.sh"), tag, *args], cwd=self.tmp,
                              env=dict(os.environ, **ID), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8")

    def ok(self, tag=TAG):
        r = self.run_(tag)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def tip(self):
        return git(self.remote, "for-each-ref", "--format=%(objectname)", "refs/heads/" + REF)

    def release(self, version, tag=None):
        path = os.path.join(self.repo, ".codex-plugin", "plugin.json")
        data = dict(json.loads(read(path)), version=version)
        write(json.dumps(data), path)
        git(self.repo, "commit", "-qam", version)
        git(self.repo, "tag", tag or "v" + version)

    def test_missing_branch_is_created_where_marketplace_json_points(self):
        self.assertEqual(self.tip(), "")
        self.ok()
        self.assertEqual(git(self.remote, "rev-list", "--count", REF), "1")
        self.assertEqual(git(self.remote, "ls-tree", "--name-only", REF), DIR)   # 가지에는 플러그인 폴더만
        got = json.loads(git(self.remote, "show", f"{REF}:{DIR}/.codex-plugin/plugin.json"))
        self.assertEqual(got["version"], VERSION)
        self.assertEqual(SOURCE["source"], "git-subdir")
        self.assertEqual(SOURCE["url"], got["repository"] + ".git")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")   # 작업 트리와 인덱스는 그대로

    def test_branches_named_codex_slash_something_can_live_beside_it(self):
        """Codex 앱은 작업 가지를 codex/…로 짓는다. git은 codex와 codex/…를 함께 두지 못한다."""
        git(self.remote, "update-ref", "refs/heads/codex/fix-x", TAG)
        self.ok()
        self.assertNotEqual(self.tip(), "")
        git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/codex/fix-y")

    def test_same_tag_again_adds_nothing_and_a_new_release_adds_one_commit(self):
        self.ok()
        first = self.tip()
        self.assertIn("이미", self.ok())
        self.assertEqual(self.tip(), first)
        self.release("99.10.0")
        self.ok("v99.10.0")
        self.assertEqual(git(self.remote, "rev-parse", REF + "^"), first)   # 강제로 밀지 않고 위에 더한다
        second = self.tip()
        self.release("99.9.0")   # 더 옛 판의 작업을 다시 돌려도 되돌리지 않는다(글자 순서로는 99.9가 뒤다)
        self.ok("v99.9.0")
        self.assertEqual(self.tip(), second)

    def test_prerelease_does_not_move_the_branch(self):
        self.release("99.0.0-beta.1")
        self.ok("v99.0.0-beta.1")
        self.assertEqual(self.tip(), "")

    def test_refuses_and_leaves_the_branch_alone(self):
        self.release("99.0.0", tag="v98.0.0")
        r = self.run_("v98.0.0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("99.0.0", r.stderr)
        self.assertNotEqual(self.run_("v97.0.0").returncode, 0)   # 없는 태그
        self.assertEqual(self.run_("main").returncode, 2)
        self.assertNotEqual(self.run_(TAG, os.path.join(self.tmp, "nowhere.git")).returncode, 0)   # 원격에 못 닿은 것은 "가지 없음"이 아니다
        git(self.repo, "rm", "-q", "LICENSE")
        self.release("99.1.0")
        self.assertNotEqual(self.run_("v99.1.0").returncode, 0)   # 실어야 할 파일이 사라졌다
        self.assertEqual(self.tip(), "")

    def test_everything_the_plugin_refers_to_is_in_the_tree(self):
        self.ok()
        git(self.tmp, "clone", "-q", "--branch", REF, "file://" + self.remote, "out")
        plugin = os.path.join(self.tmp, "out", DIR)
        files = [os.path.relpath(os.path.join(d, f), plugin) for d, _, fs in os.walk(plugin) for f in fs]
        self.assertEqual([f for f in files if os.path.basename(f).startswith("test_")], [])
        manifest = json.loads(read(plugin, ".codex-plugin", "plugin.json"))
        wanted = {(".codex-plugin/plugin.json", manifest[k]) for k in ("skills", "hooks")}
        modules = {os.path.basename(p)[:-3] for p in git(ROOT, "ls-files", "*.py").split("\n")}
        have = {os.path.basename(f)[:-3] for f in files if f.endswith(".py")}
        imports = set()
        for rel in files:
            if rel.endswith(".py"):
                for node in ast.walk(ast.parse(read(plugin, rel))):   # 함수 안에서 늦게 부르는 import까지
                    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                    imports |= {(rel, n) for n in names if n in modules}
            elif rel.endswith((".md", ".sh", ".json")):
                text = read(plugin, rel)
                wanted |= {(rel, p.rstrip(".")) for p in re.findall(r"\$\{?CLAUDE_PLUGIN_ROOT\}?/([\w./-]+)", text)}
                if rel.endswith(".md"):
                    wanted |= {(rel, os.path.join(os.path.dirname(rel), p)) for p in re.findall(r"\]\((?!https?:|#|<)([\w./-]+)", text)}
        wanted = {(r, p) for r, p in wanted if os.path.exists(os.path.join(ROOT, p))}   # `[글](말)` 같은 보기 글은 파일이 아니다
        self.assertGreater(len(imports), 20)
        self.assertGreater(len(wanted), 15)
        self.assertEqual(sorted((r, n) for r, n in imports if n not in have), [])
        self.assertEqual(sorted((r, p) for r, p in wanted if not os.path.exists(os.path.join(plugin, p))), [])
        # 부르는 순간 다른 파일을 읽는 것(spec_from_file_location)은 실제로 불러 본다
        libs = sorted(os.path.basename(f)[:-3] for f in files if f.startswith("lib/") and f.endswith(".py"))
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1])\nfor m in sys.argv[2:]: __import__(m)",
                            os.path.join(plugin, "lib"), *libs, "area"], cwd=self.tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))

    def test_release_moves_the_branch_before_publishing(self):
        """먼저 릴리스를 만들면 가지에서 실패했을 때 다시 돌려도 gh release create가 '이미 있음'으로 막혀 가지까지 못 간다."""
        text = read(ROOT, ".github", "workflows", "release.yml")
        order = [text.index(s) for s in ("check_versions.py --tag", "release notes not found", "tools/codex-branch.sh", "gh release create \"$TAG\"")]
        self.assertEqual(order, sorted(order))
        # 두 태그를 함께 밀면 차례로 돈다. 태그마다 묶음이 다르면 진 쪽의 가지 밀기가 거절되고, queue가 없으면 기다리던 것이 조용히 취소된다
        self.assertIn("\n  group: release\n  cancel-in-progress: false\n  queue: max\n", text)


if __name__ == "__main__":
    unittest.main()
