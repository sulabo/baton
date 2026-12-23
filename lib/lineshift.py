#!/usr/bin/env python3
"""개념 노트의 `경로:줄` 참조를 git diff로 옮긴다 (2026-12-05). 표준 라이브러리 + git.

  lineshift.py <노트 폴더> [--write] [--checked <번호,번호…|all>]
  lineshift.py <노트 폴더> --check [--base <커밋>]   옮길 참조·사람 몫·건너뜀이 하나라도 있으면 1로 끝난다(CI용, 아무것도 안 쓴다).
      --base(PR의 기준 커밋)를 주면 도장이 이 가지에만 있는 커밋인 노트도 실패로 센다 — 스쿼시 머지 뒤 그 커밋은 사라진다

노트마다 **그 노트를 마지막으로 고친 커밋**부터 HEAD까지의 `git diff -U0` 조각을 읽어, 본문의 `경로:줄`이 가리키던 줄이
지금 몇 번째 줄인지 계산한다. 가리킨 줄이 고쳐졌거나 지워졌으면 옮기지 않고 "내용이 바뀐 참조"로 알린다.
줄 번호의 기준이 확인 도장(`checked_commit`)이 아닌 까닭: 도장은 "여기까지 봤다"이고 노트는 그 뒤 커밋에 실린다. 도장을
안 옮기고 참조만 고친 커밋도 있다(#89 직전 노트가 그랬다 — 도장 기준으로 밀면 `docs/GUIDE.md:448`이 445가 되고, 실제는 449였다).

**이 도구는 스스로 도장을 옮기지 않는다.** 줄 번호를 옮기는 것은 기계 일이고, "확인했다"는 사람(이나 다시 읽은 에이전트)의 말이다.
  참조 옮김  밀린 참조를 새 줄 번호로 고친다. 도장은 그대로라 fresh.sh의 판정(재확인·문서 확인)도 그대로다.
  사람 몫    내용이 바뀐 참조가 있다 — 밀린 참조는 옮기고, 바뀐 참조는 옛 번호 뒤에 ` (줄 확인 필요)`를 붙여 남긴다. 도장은 그대로.
             표시가 남은 노트는 `notes.py check`가 막는다(틀린 번호가 조용히 굳지 않게). 맞는 줄로 고치고 표시를 지운다.
             표시가 붙은 참조는 다음 실행에서도 옮기지 않는다.
  다시 봄    `--checked 3,6`으로 "이 개념은 내가 다시 봤다"고 넘긴 것 — 위와 같이 옮기고 표시하되 도장(커밋·날짜)도 HEAD로 옮긴다.
  그대로     옮길 참조가 없다.
  건너뜀     노트나 노트가 가리키는 파일에 커밋 안 된 수정이 있다(기준을 모른다 · 두 번 밀지 않게).
도장이 없거나(`확인=미상`) 이력 밖이어도 줄은 옮긴다 — 기준은 노트의 마지막 커밋이다. 도장 이후 바뀐 곳 안내만 뺀다.
얕은 clone이면 노트의 마지막 커밋이 잘린 이력의 끝이라 옮길 것이 없어 보인다 — 0건이 아니라 못 센 것이므로 멈춘다.
줄마다 도장 이후 코드(`files:`)·문서(`docs:`)가 바뀌었는지도 적는다 — 다시 볼 때 어디를 볼지 알려 주는 것이지 판정이 아니다.
새 결정의 '관련' 가리킴은 여기서 보지 않는다(fresh.sh가 본다) — `--checked` 전에 fresh.sh 표를 본다.

--write가 없으면 계획만 보여 준다. 쓰면 볼트 옆 CONCEPTS.md도 노트에서 다시 만든다(notes.rebuild — 손 수정이 있으면 안 쓰고 알린다).
노트와 지도를 **커밋한다**(다음 실행의 기준이 된다).
**가지에서는 마지막 커밋으로 돌린다.** 옮긴 것을 커밋한 뒤 같은 가지에서 가리키는 파일을 또 고쳤으면 머지 전에 한 번 더 돌린다 —
스쿼시 머지 뒤에는 그 사이 기준이 사라져, 나중 수정만큼 밀린 번호가 그대로 굳는다(PR #91 재리뷰가 재현).
이 저장소는 CI가 PR마다 `--check --base <PR 기준>`으로, main에 들어간 뒤 `--check`로 막는다(.github/workflows/ci.yml,
전체 이력 checkout).
`--checked`는 main에서 막 딴 가지(자기 커밋이 없는 상태)에서 돌린다 — 가지의 커밋은 스쿼시 머지 뒤 사라져 도장이 "기준 소실"이 된다.

왜 자동으로 도장을 안 옮기나: #89에서 줄 참조는 모두 한 줄 밀림이었지만, 참조가 가리키지 않던 곳의 새 동작(1.3.0) 네 곳을
노트에 더해야 했다. 문서도 같다 — 노트는 줄 번호 없이도 문서를 말한다("README는 이 가드를 적지 않는다"). 2026-11-21에 README를
통째로 다시 쓴 뒤 12개가 모두 '신선'으로 나온 일을 되풀이하지 않는다(PR #91 리뷰가 첫 판에서 이 구멍을 재현했다).

ponytail: 노트를 고친 커밋이 그 노트의 줄 참조를 모두 맞게 두었다고 본다. 한 줄만 고치고 낡은 참조를 남긴 커밋이면 그 참조는
틀린 채로 밀린다 — 가리킨 줄의 글을 노트에 함께 적어 두면 내용으로 대조할 수 있다(노트 형식이 바뀐다).
"예전에는 `a.py:10`이었다" 같은 옛 줄 번호도 함께 민다(이 저장소 노트에는 없다).
ponytail: 범위·목록(`a.py:3-6`, `a.py:3..6`, `a.py:12,30`)은 옮기지 않고 내용이 바뀐 참조처럼 사람 몫으로 남긴다(이 저장소 노트에는 없다).
한글·공백 경로는 백틱 안의 `경로:줄` 꼴만 읽는다 — `문서/가.md:3:5`(줄:칸)와 백틱 밖의 문서/가.md:3은 옮기지도 세지도 않는다.
띄어 쓴 것(`a.py:12, 30`, `a.py:5 - 7`)은 범위로 보지 않는다 — 글("a.py:5, 2026-12-05에 봄")과 가를 수 없어서 첫 수만 민다.
ponytail: `_색인.md`는 기준 커밋을 정하지 않아 옮기지 않고 참조 수만 알린다.
ponytail: 이름이 바뀐 파일은 "사라짐"으로 보고 사람 몫에 남긴다(`--no-renames`). 따라가려면 `git diff -M`의 rename 줄을 읽는다.
"""
import datetime, os, posixpath, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notes

# 백틱 안은 통째로 경로다(한글·공백·`app/[id]/page.tsx`). 닫는 백틱까지 읽는다 — 표시는 그 뒤에 붙인다(범위 참조는 백틱 안 첫 수 뒤)
REF = re.compile(r"((?<=`)[^`\n:]+(?=:[0-9][0-9.,~–-]*(?:`|" + re.escape(notes.MARK_LINE) + r"))|(?<![A-Za-z0-9_./-])[A-Za-z0-9_./-]+):([0-9]+)(?![0-9A-Za-z_])`?")
BARE = re.compile(r"(?<![A-Za-z0-9_./-])[A-Za-z0-9_./-]+$")
RANGED = re.compile(r"(?:\.\.|[-~–,])[0-9]")   # 붙여 쓴 것만 — `a.py:5 - 3단계`, 줄 넘긴 `- 1번`은 범위가 아니다
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git(root, *args):
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def path_in(text, exists):
    """REF가 읽은 경로 글에서 있는 파일 → (앞에 붙은 글, 경로). 통째로는 없으면 끝 토막을 본다(`python3 a.py:3`). 둘 다 없으면 None."""
    bare = BARE.search(text)
    return next(((text[:i], text[i:]) for i in (0, bare.start() if bare else 0) if exists(text[i:])), None)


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
                code, out = git(self.root, "diff", "-U0", "--no-renames", "--no-ext-diff", "--no-color", "--text", "--no-textconv", self.base, self.to, "--", ":(literal)" + path)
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
        line = int(m.group(2))
        found = path_in(m.group(1), lambda p: repo.file(p)[0] is not None)
        if not found:           # 도장 때 저장소에 없던 글 — 참조가 아니다(`12:30` 같은 것)
            return m.group(0)
        lead, path = found
        n, hs = repo.file(path)
        rest = body[m.end():]
        if rest.startswith(notes.MARK_LINE):   # 지난 실행이 표시해 둔 참조 — 사람이 고칠 때까지 그대로
            broken.append((path, line))
            return m.group(0)
        tick = "`" if m.group(0).endswith("`") else ""
        ranged = not tick and RANGED.match(rest)   # 범위·목록은 첫 수만 밀면 틀린다
        new = None if ranged or hs is None or not 1 <= line <= n else move(hs, line)
        if new is None:
            broken.append((path, line))
            return m.group(0) + notes.MARK_LINE
        if new != line:
            moved.append((path, line, new))
            return "%s%s:%d%s" % (lead, path, new, tick)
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


def stamp(fm_lines, commit, date):
    """머리 항목의 도장(날짜·커밋)을 바꾼다. 지워진 항목은 닫는 `---` 앞에 넣는다."""
    new = {"checked": "checked: %s" % date, "checked_commit": 'checked_commit: "%s"' % commit}
    out = [new.get(l.split(":")[0], l) for l in fm_lines]
    out[-1:-1] = [l for l in new.values() if l not in out]
    return out


def plan(root, folder, all_notes, checked=(), today=None, base_rev=None):
    """노트 dict → (보고 줄들, 고쳐 쓸 {경로: 새 글}, 수 dict). folder = 저장소 루트에서 본 노트 폴더,
    checked = 다시 봤다고 넘긴 개념 번호들 또는 'all', base_rev = PR의 기준 커밋(도장이 가지에만 있는지 본다)."""
    code, head = git(root, "rev-parse", "--short=7", "--verify", "HEAD^{commit}")
    if code != 0:
        raise ValueError("HEAD 커밋이 없다")
    if git(root, "rev-parse", "--is-shallow-repository")[1].strip() == "true":
        raise ValueError("얕은 clone이라 노트의 마지막 커밋을 믿을 수 없다(git fetch --unshallow로 전체 이력을 받는다)")
    head = head.strip()
    today = today or datetime.date.today().isoformat()
    report, writes = [], {}
    count = {"참조 옮김": 0, "사람 몫": 0, "다시 봄": 0, "그대로": 0, "건너뜀": 0}
    if base_rev:
        count["가지 도장"] = 0
    ref = lambda p, l: "`%s:%d`" % (p, l)

    def skip(name, why):
        count["건너뜀"] += 1
        report.append("%s: 건너뜀 — %s" % (name, why))

    for n in sorted(notes.concept_notes(all_notes), key=lambda n: (n["no"] is None, n["no"] or 0, n["path"])):
        name = "개념 %s %s" % (n["no"] if n["no"] is not None else "?", n["title"])
        base = n["fm"].get("checked_commit")
        if not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{7,40}", base) \
                or git(root, "merge-base", "--is-ancestor", base, head)[0] != 0:
            base = None   # 도장이 없거나 이력 밖 — 줄은 노트의 마지막 커밋 기준이라 그대로 옮기고, 도장 이후 안내만 뺀다
        elif base_rev and git(root, "merge-base", "--is-ancestor", base, base_rev)[0] != 0:
            count["가지 도장"] += 1
            report.append("%s: 가지 도장 — 도장 %s가 이 가지에만 있는 커밋이라 스쿼시 머지 뒤 사라진다. 도장 수정을 이 PR에서 빼고, "
                          "머지 뒤 main에서 막 딴 가지에서 --checked를 돌린다" % (name, base))
        where = ":(literal)" + posixpath.join(folder, n["path"])   # 폴더 이름에 `[id]` 같은 글롭 글자가 있어도 이 노트만
        last = git(root, "log", "-1", "--format=%h", head, "--", where)[1].strip()
        if not last or git(root, "diff", "--quiet", head, "--", where)[0] != 0:
            skip(name, "노트가 %s에 없거나 커밋 안 된 수정이 있다(줄 번호의 기준을 모른다)" % head)
            continue
        fm_lines, body = split_fm(all_notes[n["path"]])
        repo = Repo(root, last, head)
        new_body, moved, broken = shift(body, repo)
        # 가리키는 파일에 커밋 안 된 수정이 있으면 HEAD 기준 줄 번호가 작업 폴더와 어긋난 채 커밋된다
        dirty = [p for p in sorted(repo._f) if repo._f[p][0] is not None
                 and git(root, "diff", "--quiet", head, "--", ":(literal)" + p)[0] != 0]
        if dirty:
            skip(name, "가리키는 파일에 커밋 안 된 수정이 있다: %s" % ", ".join(dirty))
            continue
        seen = fm_lines and (checked == "all" or n["no"] in checked)   # 머리 항목이 없는 노트에는 도장을 찍을 자리가 없다
        since = []
        for label, key in (("코드", "files"), ("문서", "docs")):
            got = changed(root, base, head, notes.as_list(n["fm"].get(key, []))) if base else []
            if got:
                since.append("%s 바뀜(%s)" % (label, ", ".join(got)))
        if not base:
            info = " · 도장이 없거나 이력 밖이라 도장 이후 안내는 뺐다"
        else:
            info = " · 도장 %s 이후 %s" % (base, " · ".join(since)) if since else ""
        shifts = "옮길 참조 %d개%s" % (len(moved), (": " + " ".join("%s→%d" % (ref(p, a), b) for p, a, b in moved)) if moved else "")
        hand = " ".join(ref(p, l) for p, l in broken)
        if seen:
            count["다시 봄"] += 1
            tail = " · 손으로 고칠 참조('%s' 표시): %s" % (notes.MARK_LINE.strip(), hand) if broken else ""
            report.append("%s: 다시 봄 — %s · 도장 %s → %s%s" % (name, shifts, base or "없음", head, tail))
            writes[n["path"]] = "\n".join(stamp(fm_lines, head, today) + [new_body])
        elif broken:
            count["사람 몫"] += 1
            report.append("%s: 사람 몫 — 내용이 바뀐 참조 %d개('%s' 표시): %s · %s%s"
                          % (name, len(broken), notes.MARK_LINE.strip(), hand, shifts, info))
            if new_body != body:
                writes[n["path"]] = "\n".join(fm_lines + [new_body])
        elif moved:
            count["참조 옮김"] += 1
            report.append("%s: 참조 옮김 — %s%s" % (name, shifts, info))
            writes[n["path"]] = "\n".join(fm_lines + [new_body])
        else:
            count["그대로"] += 1
            report.append("%s: 그대로%s" % (name, info))
    index = all_notes.get(notes.INDEX)
    if index is not None:
        k = sum(1 for m in REF.finditer(index) if path_in(m.group(1), lambda p: git(root, "cat-file", "-e", "%s:%s" % (head, p))[0] == 0))
        if k:
            report.append("%s: 줄 참조 %d개는 기준 커밋이 없어 옮기지 않는다 — 직접 본다" % (notes.INDEX, k))
    return report, writes, count


def main(argv):
    args, write, checked, gate, base_rev = [], False, set(), False, None
    it = iter(argv)
    for a in it:
        if a == "--write":
            write = True
        elif a == "--check":
            gate = True
        elif a == "--base":
            base_rev = next(it, None)
            if not base_rev:
                sys.exit(__doc__)
        elif a == "--checked":
            v = next(it, None)
            if v is None:
                sys.exit(__doc__)
            if v == "all":
                checked = "all"
            elif re.fullmatch(r"[0-9]+(,[0-9]+)*", v):
                checked = {int(x) for x in v.split(",")}
            else:
                sys.exit("lineshift.py: --checked는 번호 목록(3,6)이나 all이다: %r" % v)
        else:
            args.append(a)
    if len(args) != 1 or not os.path.isdir(args[0]) or (gate and (write or checked)) or (base_rev and not gate):
        sys.exit(__doc__)
    folder = os.path.abspath(args[0])
    code, root = git(folder, "rev-parse", "--show-toplevel")
    if code != 0:
        sys.exit("lineshift.py: git 저장소가 아니다 — 0건이 아니라 못 셌다: %s" % folder)
    if base_rev and git(root.strip(), "rev-parse", "--verify", "--quiet", base_rev + "^{commit}")[0] != 0:
        sys.exit("lineshift.py: --base 커밋을 못 찾았다(전체 이력으로 checkout했나?): %s" % base_rev)
    try:
        root = os.path.realpath(root.strip())
        rel = os.path.relpath(os.path.realpath(folder), root).replace(os.sep, "/")
        report, writes, count = plan(root, rel, notes.read_dir(folder), checked, base_rev=base_rev)
    except ValueError as e:
        sys.exit("lineshift.py: %s — 0건이 아니라 못 셌다" % e)
    print("\n".join(report))
    print("\n요약: " + " · ".join("%s %d" % kv for kv in count.items()))
    if gate:
        fixes = []
        if writes:
            fixes.append("옮길 참조가 남았다 → python3 lib/lineshift.py %s --write 뒤 노트와 CONCEPTS.md를 커밋한다" % args[0].rstrip("/"))
        if count["사람 몫"]:
            fixes.append("내용이 바뀐 참조가 있다 → '%s' 표시(--write가 붙인다)를 맞는 줄로 고치고 지운다" % notes.MARK_LINE.strip())
        if count["건너뜀"]:
            fixes.append("커밋 안 된 수정이 있어 못 셌다 → 커밋한 뒤 다시 돌린다")
        if count.get("가지 도장"):
            fixes.append("도장이 이 가지에만 있다 → 위 '가지 도장' 줄대로 한다")
        if fixes:
            print("남은 것이 있다:\n" + "\n".join("- " + f for f in fixes))
            return 1
        print("옮길 참조가 없다.")
        return 0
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
        name = posixpath.basename(folder.replace(os.sep, "/"))
        dropped = []
        try:
            built, _, dropped = notes.rebuild(folder)
        except ValueError as e:
            built = "노트에서 못 만들었다: %s" % e
        cmd = "python3 lib/notes.py rebuild %s" % name
        print("노트 %d개를 고쳐 썼다 · %s" % (len(writes), {
            "written": "CONCEPTS.md도 노트에서 다시 만들었다. 노트와 지도를 커밋한다.",
            "same": "CONCEPTS.md는 그대로다. 노트를 커밋한다.",
            "none": "옆에 CONCEPTS.md가 없어 노트만 고쳤다. 노트를 커밋한다.",
            "edited": "CONCEPTS.md에 노트에 없는 커밋 안 된 수정이 있어 다시 만들지 않았다 — 그 수정을 노트로 옮긴 뒤: " + cmd,
            "untracked": "CONCEPTS.md가 git에 커밋돼 있지 않아(되돌릴 판이 없어) 다시 만들지 않았다 — 다시 만들려면: " + cmd,
            "link": "CONCEPTS.md가 링크라 다시 만들지 않았다 — 다시 만들려면: " + cmd,
        }.get(built, built)))
        if dropped:
            print("커밋된 CONCEPTS.md에 노트로는 안 나오는 줄 %d개가 있었고 다시 만들며 빠졌다(첫 줄: %s) — 남길 것이면 "
                  "git show HEAD:CONCEPTS.md에서 노트로 옮긴다." % (len(dropped), dropped[0][:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
