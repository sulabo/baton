#!/usr/bin/env python3
"""개념 노트의 `경로:줄` 참조를 git diff로 옮긴다 (2026-12-05). 표준 라이브러리 + git.

  lineshift.py <노트 폴더> [--to <커밋>] [--write] [--checked <번호,번호…|all>]

노트마다 **그 노트를 마지막으로 고친 커밋**부터 --to(기본 HEAD)까지의 `git diff -U0` 조각을 읽어, 본문의 `경로:줄`이
가리키던 줄이 지금 몇 번째 줄인지 계산한다. 가리킨 줄이 고쳐졌거나 지워졌으면 옮기지 않고 "내용이 바뀐 참조"로 알린다.
줄 번호의 기준이 확인 도장(`checked_commit`)이 아닌 까닭: 도장은 "여기까지 봤다"이고 노트는 그 뒤 커밋에 실린다. 도장을
안 옮기고 참조만 고친 커밋도 있다(#89 직전 노트가 그랬다 — 도장 기준으로 밀면 `docs/GUIDE.md:448`이 445가 되고, 실제는 449였다).
코드·문서가 바뀌었는지는 fresh.sh와 같게 도장부터 센다. 커밋 안 된 수정이 있는 노트는 건너뛴다(두 번 밀지 않게) —
--write 뒤에는 커밋해야 다음 실행이 맞다.

  줄만 밀림  코드(`files:`)는 그대로고 문서에서 가리킨 줄도 그대로 — 참조를 옮기고 도장 커밋만 옮긴다(날짜는 사람이 본 날이라 그대로).
  재확인     코드가 바뀌었거나 가리킨 줄의 내용이 바뀌었다 — 손대지 않는다. 사람이나 에이전트가 본 뒤 `--checked`로 넘긴다.
  그대로     도장 이후 `files:`·`docs:`가 안 바뀌었다.

--write가 없으면 계획만 보여 준다. `--checked 3,6`은 "이 개념은 내가 다시 봤다"는 뜻이다 — 재확인이어도 줄만 밀린 참조를
옮기고 도장(커밋·날짜)을 옮긴다. 내용이 바뀐 참조는 그대로 남기고 목록으로 알리니 **그 뒤에** 손으로 고친다
(먼저 고치면 새 줄 번호를 옛 도장 기준으로 읽어 한 번 더 민다).

왜 코드가 바뀌면 자동으로 안 넘기나: 2026-12-05 도장 옮기기(#89)에서 줄 참조는 24곳 모두 한 줄 밀림이었지만, 같은 때
참조가 가리키지 않던 곳의 새 동작(1.3.0) 네 곳을 노트에 더해야 했다 — 가리킨 줄이 그대로라는 것만으로는 "확인했다"가 안 된다.

가지에서 돌릴 때는 `--to origin/main`처럼 합쳐진 뒤에도 남는 커밋을 준다(가지의 커밋은 스쿼시 머지 뒤 사라져 "기준 소실"이 된다).
쓴 뒤에는 `notes.py build`로 CONCEPTS.md를 다시 만든다.

ponytail: 노트를 고친 커밋이 그 노트의 줄 참조를 모두 맞게 두었다고 본다. 한 줄만 고치고 낡은 참조를 남긴 커밋이면 그 참조는
틀린 채로 밀린다 — 가리킨 줄의 글을 노트에 함께 적어 두면 내용으로 대조할 수 있다(노트 형식이 바뀐다).
"예전에는 `a.py:10`이었다" 같은 옛 줄 번호도 함께 민다(이 저장소 노트에는 없다).
ponytail: `_색인.md`는 도장이 없어 옮기지 않고 참조 수만 알린다. 옮기려면 색인에도 도장을 둔다.
ponytail: 이름이 바뀐 파일은 "사라짐"으로 보고 재확인에 남긴다(`--no-renames`). 따라가려면 `git diff -M`의 rename 줄을 읽는다.
"""
import datetime, os, posixpath, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notes

REF = re.compile(r"(?<![A-Za-z0-9_./-])([A-Za-z0-9_./-]+):([0-9]+)(?![0-9A-Za-z_])")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git(root, *args):
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def move(hunks, line):
    """옛 줄 번호 → 새 줄 번호. 그 줄이 고쳐졌거나 지워졌으면 None. hunks = [(옛 시작, 옛 줄 수, 새 줄 수)]."""
    delta = 0
    for a, b, d in hunks:
        if b == 0:              # 끼워 넣기: 옛 a번 줄 뒤에 d줄
            if a < line:
                delta += d
        elif a + b - 1 < line:
            delta += d - b
        elif a <= line:
            return None
    return line + delta


class Repo:
    """기준 커밋 하나에 대한 git 조회(파일마다 한 번씩만 부른다)."""
    def __init__(self, root, base, to):
        self.root, self.base, self.to, self._f = root, base, to, {}

    def file(self, path):
        """(기준 커밋의 줄 수 | None=그때 없던 경로, 조각 목록 | None=지금 없는 파일)"""
        if path not in self._f:
            code, old = git(self.root, "show", "%s:%s" % (self.base, path))
            if code != 0 or git(self.root, "cat-file", "-t", "%s:%s" % (self.base, path))[1].strip() != "blob":
                self._f[path] = (None, None)    # 없던 경로이거나 폴더
            elif git(self.root, "cat-file", "-e", "%s:%s" % (self.to, path))[0] != 0:
                self._f[path] = (len(old.splitlines()), None)
            else:
                code, out = git(self.root, "diff", "-U0", "--no-renames", "--no-ext-diff", "--no-color", self.base, self.to, "--", path)
                if code != 0:
                    raise ValueError("git diff를 못 읽었다: %s" % path)
                hs = [(int(m.group(1)), int(m.group(2) or 1), int(m.group(4) or 1))
                      for m in map(HUNK.match, out.splitlines()) if m]
                self._f[path] = (len(old.splitlines()), hs)
        return self._f[path]


def changed(root, base, to, paths):
    """base 이후 바뀐 경로(글롭은 git pathspec으로 넘긴다)."""
    if not paths:
        return []
    code, out = git(root, "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", base, to, "--", *paths)
    if code != 0:
        raise ValueError("git diff를 못 읽었다: %s" % ", ".join(paths))
    return out.splitlines()


def shift(body, repo):
    """본문 → (옮긴 본문, 옮긴 참조 [(경로, 옛, 새)], 내용이 바뀐 참조 [(경로, 줄)])"""
    moved, broken = [], []

    def one(m):
        path, line = m.group(1), int(m.group(2))
        n, hs = repo.file(path)
        if n is None:           # 도장 때 저장소에 없던 글 — 참조가 아니다(`12:30` 같은 것)
            return m.group(0)
        new = None if hs is None or not 1 <= line <= n else move(hs, line)
        if new is None:
            broken.append((path, line))
        elif new != line:
            moved.append((path, line, new))
            return "%s:%d" % (path, new)
        return m.group(0)

    return REF.sub(one, body), moved, broken


def split_fm(text):
    """(머리 항목 줄들, 나머지 글). 머리 항목이 없으면 ([], 글)."""
    lines = text.split("\n")
    if lines and lines[0] == "---":
        end = next((k for k in range(1, len(lines)) if lines[k] == "---"), None)
        if end is not None:
            return lines[:end + 1], "\n".join(lines[end + 1:])
    return [], text


def stamp(fm_lines, commit, date=None):
    out = []
    for l in fm_lines:
        if l.startswith("checked_commit:"):
            l = 'checked_commit: "%s"' % commit
        elif date and l.startswith("checked:"):
            l = "checked: %s" % date
        out.append(l)
    return out


def plan(root, folder, all_notes, to, checked=(), today=None):
    """노트 dict → (보고 줄들, 고쳐 쓸 {경로: 새 글}, 수 dict). folder = 저장소 루트에서 본 노트 폴더,
    checked = 다시 봤다고 넘긴 개념 번호들 또는 'all'."""
    code, head = git(root, "rev-parse", "--short=7", "--verify", to + "^{commit}")
    if code != 0:
        raise ValueError("커밋을 못 찾았다: %s" % to)
    head = head.strip()
    today = today or datetime.date.today().isoformat()
    report, writes = [], {}
    count = {"줄만 밀림": 0, "재확인": 0, "다시 봄": 0, "그대로": 0, "건너뜀": 0}
    ref = lambda p, l: "`%s:%d`" % (p, l)
    for n in sorted(notes.concept_notes(all_notes), key=lambda n: (n["no"] is None, n["no"] or 0, n["path"])):
        name = "개념 %s %s" % (n["no"] if n["no"] is not None else "?", n["title"])
        base = n["fm"].get("checked_commit")
        if not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{7,40}", base) \
                or git(root, "merge-base", "--is-ancestor", base, head)[0] != 0:
            count["건너뜀"] += 1
            report.append("%s: 건너뜀 — 도장 커밋이 없거나 %s의 이력 밖이다" % (name, head))
            continue
        where = posixpath.join(folder, n["path"])
        last = git(root, "log", "-1", "--format=%h", head, "--", where)[1].strip()
        if not last or git(root, "diff", "--quiet", head, "--", where)[0] != 0:
            count["건너뜀"] += 1
            report.append("%s: 건너뜀 — 노트가 %s에 없거나 커밋 안 된 수정이 있다(줄 번호의 기준을 모른다)" % (name, head))
            continue
        code_moved = changed(root, base, head, notes.as_list(n["fm"].get("files", [])))
        docs_moved = changed(root, base, head, notes.as_list(n["fm"].get("docs", [])))
        fm_lines, body = split_fm(all_notes[n["path"]])
        new_body, moved, broken = shift(body, Repo(root, last, head))
        if not (code_moved or docs_moved or moved or broken):
            count["그대로"] += 1
            report.append("%s: 그대로" % name)
            continue
        why = []
        if code_moved:
            why.append("코드 바뀜(%s)" % ", ".join(code_moved))
        if broken:
            why.append("내용이 바뀐 참조 %d개: %s" % (len(broken), " ".join(ref(p, l) for p, l in broken)))
        shifts = "옮길 참조 %d개%s" % (len(moved), (": " + " ".join("%s→%d" % (ref(p, a), b) for p, a, b in moved)) if moved else "")
        seen = checked == "all" or n["no"] in checked
        if why and not seen:
            count["재확인"] += 1
            report.append("%s: 재확인 — %s · %s" % (name, " · ".join(why), shifts))
            continue
        kind = "다시 봄" if seen else "줄만 밀림"
        count[kind] += 1
        tail = " · 손으로 고칠 참조(옛 줄 번호 그대로 남김): %s" % " ".join(ref(p, l) for p, l in broken) if broken else ""
        report.append("%s: %s — %s · 도장 %s → %s%s" % (name, kind, shifts, base, head, tail))
        if head != base or new_body != body:
            writes[n["path"]] = "\n".join(stamp(fm_lines, head, today if seen else None)) + "\n" + new_body
    index = all_notes.get(notes.INDEX)
    if index is not None:
        k = sum(1 for m in REF.finditer(index) if git(root, "cat-file", "-e", "%s:%s" % (head, m.group(1)))[0] == 0)
        if k:
            report.append("%s: 줄 참조 %d개는 도장이 없어 옮기지 않는다 — 직접 본다" % (notes.INDEX, k))
    return report, writes, count


def main(argv):
    args, to, write, checked = [], "HEAD", False, set()
    it = iter(argv)
    for a in it:
        if a == "--write":
            write = True
        elif a in ("--to", "--checked"):
            v = next(it, None)
            if v is None:
                sys.exit(__doc__)
            if a == "--to":
                to = v
            elif v == "all":
                checked = "all"
            elif re.fullmatch(r"[0-9]+(,[0-9]+)*", v):
                checked = {int(x) for x in v.split(",")}
            else:
                sys.exit("lineshift.py: --checked는 번호 목록(3,6)이나 all이다: %r" % v)
        else:
            args.append(a)
    if len(args) != 1 or not os.path.isdir(args[0]):
        sys.exit(__doc__)
    folder = os.path.abspath(args[0])
    code, root = git(folder, "rev-parse", "--show-toplevel")
    if code != 0:
        sys.exit("lineshift.py: git 저장소가 아니다 — 0건이 아니라 못 셌다: %s" % folder)
    try:
        root = os.path.realpath(root.strip())
        rel = os.path.relpath(os.path.realpath(folder), root).replace(os.sep, "/")
        report, writes, count = plan(root, rel, notes.read_dir(folder), to, checked)
    except ValueError as e:
        sys.exit("lineshift.py: %s — 0건이 아니라 못 셌다" % e)
    print("\n".join(report))
    print("\n요약: " + " · ".join("%s %d" % kv for kv in count.items()))
    if not writes:
        print("고쳐 쓸 노트가 없다.")
    elif not write:
        print("노트 %d개를 고쳐 쓸 수 있다 — 쓰지 않았다(쓰려면 --write)." % len(writes))
    else:
        for p, t in writes.items():
            if not os.path.isfile(os.path.join(folder, p)):  # read_dir는 이름을 NFC로 준다 — 디스크 이름이 NFD인 리눅스에서 새 파일을 만들지 않게
                sys.exit("lineshift.py: 노트 파일을 못 찾아 멈췄다(이름 정규화 차이일 수 있다): %s" % p)
            with open(os.path.join(folder, p), "w", encoding="utf-8", newline="") as fh:
                fh.write(t)
        print("노트 %d개를 고쳐 썼다. 이어서: python3 lib/notes.py build %s > CONCEPTS.md.new && mv CONCEPTS.md.new CONCEPTS.md"
              % (len(writes), posixpath.basename(folder.replace(os.sep, "/"))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
