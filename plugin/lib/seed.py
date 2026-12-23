#!/usr/bin/env python3
"""/seed — 로컬 git 기록에서 인계서(HANDOFF.md) 초안을 만든다. 처음 쓰는 사람이 빈 화면에서 시작하지 않게.

  seed.py [저장소 경로] [--print] [--force]

읽는 것: 현재 브랜치, 마지막 커밋, 커밋 수, 추적 파일 수, 커밋하지 않은 변경, 최근 커밋에서 바뀐 파일.
git 저장소가 아니면 그 폴더의 파일 이름과 고친 시각만 본다. 파일 내용은 읽지 않고, 네트워크 요청도 하지 않는다.
초안은 lib/handoff_check.py의 필수 8절과 [V](직접 확인함)·[?](추정) 표시를 지킨다. git에서 읽은 값은 [V], 짐작한 줄은 [?]다.
비밀값·홈 절대경로·개인 자료 목록 단어가 든 줄은 초안에서 뺀다 — 뺀 값은 출력하지 않고 개수만 알린다.

쓰기: HANDOFF.md가 없을 때만 만든다. 이미 있으면 그대로 두고 알린다. --force를 주면 덮어쓰고, --print는 아무것도 쓰지 않고 보여 준다.
종료 코드: 0 초안을 썼거나 보여 줬거나 이미 있어 그대로 둠, 1 초안이 검사를 통과하지 못해 쓰지 않음, 2 파일을 쓰지 못함.
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import date

sys.dont_write_bytecode = True  # 읽고 한 번 쓰는 명령 — 플러그인 폴더에 __pycache__를 남기지 않는다
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, handoff_check, i18n, reporoot  # noqa: E402

GIT_TIMEOUT = 10
RECENT_COMMITS = 5   # 최근에 바뀐 파일을 볼 커밋 수
MAX_UNCOMMITTED = 5  # '관련 파일·심볼'에 적는 커밋하지 않은 파일 수
MAX_RECENT = 4       # 그 뒤에 적는 최근 커밋 파일 수
MAX_WALK = 2000      # git 저장소가 아닐 때 훑는 파일 수 상한
SKIP_DIRS = {"node_modules", "venv", "__pycache__"}  # 설치·생성된 파일 — 작업한 파일을 목록에서 밀어낸다
SUBJECT = 90         # 커밋 제목을 자르는 길이


def git(root, *args):
    """git 출력(문자열). 실패·시한 초과·git 없음이면 None — 0건과 못 읽음을 구분하려고.
    로컬 읽기 명령만 쓴다. LC_ALL=C로 메시지를 고정하고, 쓰기 잠금(--no-optional-locks)을 잡지 않는다."""
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", root, *args], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT,
                           env=dict(os.environ, LC_ALL="C", LANGUAGE="", GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def root_of(path):
    """(인계서를 둘 저장소 루트, git 저장소인가)."""
    p = os.path.abspath(path)
    if os.path.isfile(p):
        p = os.path.dirname(p)
    root = reporoot.of(p)  # 주입 훅이 찾는 자리와 같게 — 하위 폴더의 인계서, 홈이 git 저장소인 경우도
    return root, bool(reporoot.top(p)) and git(root, "rev-parse", "--show-toplevel") is not None


def short(text, n=SUBJECT):
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n - 1] + "…"


def _status(root):
    """[(상태 두 글자, 저장소 기준 경로)] — 이름이 바뀐 파일은 새 경로만. 못 읽으면 None."""
    raw = git(root, "status", "--porcelain", "-z")
    if raw is None:
        return None
    items, out, i = raw.split("\0"), [], 0
    while i < len(items):
        it = items[i]
        i += 1
        if len(it) < 4:
            continue
        code, path = it[:2], it[3:]
        if code[0] in "RC":  # 이름 바뀐 파일은 원래 경로가 다음 항목에 온다
            i += 1
        out.append((code, path))
    return out


def _recent(root):
    """최근 커밋 RECENT_COMMITS개에서 바뀐 파일, 최근 것부터. 못 읽으면 빈 목록."""
    raw = git(root, "-c", "core.quotepath=false", "log", "-n", str(RECENT_COMMITS), "--name-only", "--format=")
    if raw is None:
        return []
    out = []
    for ln in raw.splitlines():
        p = ln.strip()
        if p and p not in out:
            out.append(p)
    return out


def _looked(d):
    """최근에 바뀐 파일을 실제로 본 커밋 수 — 커밋이 RECENT_COMMITS개보다 적은 새 저장소에서 5개라고 말하지 않는다."""
    return min(RECENT_COMMITS, d.get("commits") or RECENT_COMMITS)


def _commits_en(d):
    return "commit" if _looked(d) == 1 else f"{_looked(d)} commits"


def _walk(root):
    """git 저장소가 아닐 때: (본 파일 수, 고친 순 파일 경로). .으로 시작하는 폴더와 SKIP_DIRS는 뺀다.
    MAX_WALK개까지만 보고, 더 있으면 파일 수를 MAX_WALK+1로 돌려준다."""
    found, seen = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        for name in filenames:
            seen += 1
            if seen > MAX_WALK:
                break
            p = os.path.join(dirpath, name)
            try:
                found.append((os.stat(p).st_mtime, os.path.relpath(p, root)))
            except OSError:
                continue
        if seen > MAX_WALK:
            break
    found.sort(reverse=True)
    return seen, [p for _, p in found[:MAX_RECENT]]


def collect(path="."):
    """초안에 쓸 사실. git 저장소면 브랜치·커밋, 아니면 폴더의 파일. 못 읽은 값은 None으로 둔다(0으로 말하지 않는다)."""
    root, is_git = root_of(path)
    d = {"root": root, "git": is_git, "name": os.path.basename(root.rstrip(os.sep)) or root,
         "branch": None, "head": None, "subject": None, "head_date": None, "commits": None, "tracked": None,
         "status": None, "recent": [], "walk": None, "git_missing": False, "home_git": False}
    if not is_git:
        d["walk"] = _walk(root)
        d["home_git"] = git(root, "rev-parse", "--show-toplevel") is not None  # 홈 폴더의 저장소 아래 — 그 기록은 이 폴더의 것이 아니다(lib/reporoot.py)
        d["git_missing"] = shutil.which("git") is None  # git이 없어서인지, 저장소가 아니라서인지 구분한다
        return d
    b = git(root, "branch", "--show-current")  # 커밋이 없는 저장소에서도 이름이 나온다
    d["branch"] = "HEAD" if b == "" else b  # 빈 글이면 분리된 HEAD, None이면 못 읽음
    log = git(root, "log", "-1", "--format=%h\x1f%s\x1f%cs")
    if log and log.count("\x1f") == 2:
        d["head"], d["subject"], d["head_date"] = log.split("\x1f")
    n = git(root, "rev-list", "--count", "HEAD")
    d["commits"] = int(n) if n and n.isdigit() else None
    ls = git(root, "ls-files")
    d["tracked"] = len(ls.splitlines()) if ls is not None else None
    d["status"] = _status(root)
    d["recent"] = _recent(root)
    return d


def render(d, lang=None, today=None, terms=None):
    """초안 글과 정보 {"dropped": 뺀 줄 수}. d는 collect()의 결과."""
    lang = lang or i18n.lang(d["root"])
    t = config.tr(lang=lang)
    terms = config.terms("private_terms", d["root"]) if terms is None else terms
    today = today or date.today()
    dropped = []

    def keep(line):
        """비밀값·홈 절대경로·개인 자료 단어가 든 줄은 넣지 않는다. 뺀 값은 돌려주지 않고 개수만 센다."""
        if handoff_check.leaks(line, terms, lang):
            dropped.append(line)
            return False
        return True

    def block(title, items, empty):
        body = [x for x in items if keep(x)]
        return "\n".join([title] + (body or [empty]))

    status = d.get("status") or []
    untracked = [p for c, p in status if c == "??"]
    changed = [p for c, p in status if c != "??"]
    n = len(status)
    subj = short(d.get("subject") or "")
    branch = d.get("branch")
    parts = [t(f"# Session Handoff (작성: {today})", f"# Session Handoff (written: {today})")]
    if d["git"] and branch and branch not in ("HEAD", "main", "master"):
        goal = t(f"[?] `{branch}` 브랜치에서 하던 일을 마무리한다(브랜치 이름에서 추정)",
                 f"[?] Finish the work on `{branch}` (inferred from the branch name)")
    elif subj:
        goal = t("[?] 마지막 커밋 다음에 이어서 할 일을 정한다(커밋 기록에서 추정)",
                 "[?] Decide the next piece of work after the last commit (inferred from the commit log)")
    else:
        goal = t("[?] 첫 작업을 정한다 — 아직 git 기록이 없다",
                 "[?] Decide the first piece of work; there is no git history yet")
    done = t("[?] '다음 행동'을 끝내고 '검증 증거'에 결과를 적는다",
             "[?] The next action is done and Verification evidence says what came of it")
    parts.append(block(t("## 목표와 완료 조건", "## Goal and done criteria"),
                       [f"- {t('목표', 'Goal')}: {goal}", f"- {t('완료 조건', 'Done when')}: {done}"],
                       t("- 없음", "- None")))

    facts = []
    if d["git"]:
        where = (branch if branch and branch != "HEAD" else
                 t("없음(분리된 HEAD)", "none (detached HEAD)") if branch else t("읽지 못함", "could not read"))
        shown = f"`{where}`" if branch and branch != "HEAD" else where
        facts.append(t(f"- [V] 저장소 {d['name']} · 브랜치 {shown} (git branch --show-current, {today})",
                       f"- [V] repo {d['name']}, branch {shown} (git branch --show-current, {today})"))
        if d["head"]:
            facts.append(t(f"- [V] 마지막 커밋 {d['head']} {subj} ({d['head_date']}) (git log -1)",
                           f"- [V] last commit {d['head']} {subj} ({d['head_date']}) (git log -1)"))
        else:
            facts.append(t("- [V] 아직 커밋이 없다 (git log)", "- [V] no commits yet (git log)"))
        if d["commits"] is not None and d["tracked"] is not None:
            facts.append(t(f"- [V] 커밋 {d['commits']:,}개 · 추적 파일 {d['tracked']:,}개 "
                           f"(git rev-list --count HEAD, git ls-files)",
                           f"- [V] {d['commits']:,} commit{'' if d['commits'] == 1 else 's'}, {d['tracked']:,} tracked file{'' if d['tracked'] == 1 else 's'} "
                           f"(git rev-list --count HEAD, git ls-files)"))
        if d["status"] is None:
            facts.append(t("- [?] 커밋하지 않은 변경: git status를 읽지 못했다",
                           "- [?] uncommitted changes: git status could not be read"))
        elif status:
            detail = t(" · ", ", ").join(
                [x for x in (t(f"바뀐 파일 {len(changed)}",
                                 f"{len(changed)} changed file{'' if len(changed) == 1 else 's'}") if changed else "",
                              t(f"새 파일 {len(untracked)}",
                                 f"{len(untracked)} new file{'' if len(untracked) == 1 else 's'}") if untracked else "") if x])
            facts.append(t(f"- [V] 커밋하지 않은 변경 {n}개({detail}) (git status --short)",
                           f"- [V] {n} uncommitted change{'' if n == 1 else 's'}"
                           + (f" ({detail})" if detail else "") + " (git status --short)"))
        else:
            facts.append(t("- [V] 커밋하지 않은 변경 없음 (git status --short)",
                           "- [V] no uncommitted changes (git status --short)"))
        if subj:
            facts.append(t(f"- [?] 지금 하던 일: 마지막 커밋 \"{subj}\" 다음 — 커밋 기록만 보고 추정했다",
                           f"- [?] Current work: what comes after \"{subj}\" — inferred from the commit log only"))
    else:
        count, recent = d.get("walk") or (0, [])
        many = t(f"{MAX_WALK:,}개 넘음", f"more than {MAX_WALK:,}") if count > MAX_WALK else t(f"{count:,}개", f"{count:,}")
        facts.append(t("- [?] git을 찾지 못해 저장소인지 확인하지 못했다 (PATH에 git 없음)",
                       "- [?] git was not found, so whether this is a repo could not be checked (no git on PATH)")
                     if d.get("git_missing") else
                     t("- [V] 이 폴더만의 git 저장소는 없다 — 홈 폴더의 저장소 아래라 그 기록은 넣지 않았다 (git rev-parse --show-toplevel)",
                       "- [V] no git repo of its own: it is under the home folder's repo, whose history is left out (git rev-parse --show-toplevel)")
                     if d.get("home_git") else
                     t("- [V] git 저장소가 아니다 (git rev-parse --show-toplevel)",
                       "- [V] not a git repo (git rev-parse --show-toplevel)"))
        skipped = ", ".join(sorted(SKIP_DIRS))
        facts.append(t(f"- [V] 폴더 {d['name']} · 파일 {many} (하위 폴더 포함, .으로 시작하는 폴더와 {skipped} 제외)",
                       f"- [V] folder {d['name']}, files: {many} (subfolders included; dot folders and {skipped} left out)"))
        if recent:
            facts.append(t(f"- [?] 최근에 고친 파일: 고친 시각 순 — 작업이 어떤 파일에 닿았는지는 모른다",
                           "- [?] Recently modified files, newest first; which of them the work touched is not known"))
    parts.append(block(t("## 확인된 사실과 결정", "## Verified facts and decisions"), facts, t("- 없음", "- None")))

    files = []
    for p in [x for c, x in status][:MAX_UNCOMMITTED]:
        why = t("새 파일(커밋 안 함)", "new file, not committed") if p in untracked else t("커밋하지 않은 변경", "uncommitted change")
        files.append(t(f"- `{p}`: {why} (git status)", f"- `{p}`: {why} (git status)"))
    seen = {x for c, x in status}
    for p in (d.get("recent") or []):
        if len(files) >= MAX_UNCOMMITTED + MAX_RECENT:
            break
        if p in seen:
            continue
        seen.add(p)
        files.append(t(f"- `{p}`: 최근 커밋 {_looked(d)}개에서 바뀜 (git log --name-only)",
                       f"- `{p}`: changed in the last {_commits_en(d)} (git log --name-only)"))
    if not files:
        for p in (d.get("walk") or (0, []))[1]:
            files.append(t(f"- `{p}`: 최근에 고침 (고친 시각 순)", f"- `{p}`: modified recently (newest first)"))
    parts.append(block(t("## 관련 파일·심볼", "## Files and symbols"), files, t("- 없음", "- None")))

    # git diff에는 새 파일이 나오지 않고(빈 출력), 스테이징한 변경은 HEAD를 붙여야 나온다
    diff = "`git diff HEAD`" if d.get("head") else "`git diff --cached`"
    view_ko = ((f"{diff}, " if changed else "") + ("새 파일은 직접 연다" if untracked else "")).rstrip(", ")
    view_en = ((f"with {diff}" + (", and open the new files" if untracked else "")) if changed else "by opening the new files")
    if status:
        changes = [t(f"- [?] 커밋하지 않은 변경 {n}개 — 파일 이름만 확인했고 동작 변화는 아직 모른다. "
                     f"다음 세션이 확인한다({view_ko})",
                     f"- [?] {n} uncommitted change{'' if n == 1 else 's'}: only the file names are known, not what "
                     f"changed. The next session checks {view_en}")]
    elif not d["git"]:
        changes = [t("- [?] 알 수 없다 — git 기록이 없어 무엇을 바꿨는지 남지 않는다",
                     "- [?] Not known: without git there is no record of what changed")]
    else:
        changes = [t("- 없음", "- None")]
    parts.append(block(t("## 이미 한 변경", "## Changes made"), changes, t("- 없음", "- None")))

    parts.append(block(t("## 실패한 접근법 (다시 시도 금지)", "## Failed approaches (do not retry)"),
                       [], t("- 없음", "- None")))

    parts.append(block(t("## 검증 증거", "## Verification evidence"),
                       [t("- 명령/확인: 아직 없다 — 이 초안은 git 기록만 보고 만들었다",
                          "- Command/check: none yet; this draft was made from the git record alone")
                        if d["git"] else
                        t("- 명령/확인: 아직 없다 — 이 초안은 폴더의 파일 이름만 보고 만들었다",
                          "- Command/check: none yet; this draft was made from the folder's file names alone"),
                        t("- 결과: 없음", "- Result: None")],
                       t("- 없음", "- None")))

    if not d["git"]:
        risks = [t("- 리스크/블로커: [?] 폴더만으로는 이 작업이 무엇이었는지 알 수 없다",
                   "- Risks/blockers: [?] the folder alone does not say what the work was"),
                 t("- 다음 행동: git 저장소에서 열거나 목표를 직접 적는다 → '완료 조건'을 한 줄로 채운다",
                   "- Next action: open this in a git repo, or write the goal yourself → then write Done when in one line")]
    else:
        risks = [t(f"- 리스크/블로커: [?] 커밋하지 않은 변경 {n}개의 내용은 아직 보지 않았다",
                   f"- Risks/blockers: [?] the content of the {n} uncommitted change{'' if n == 1 else 's'} has not been read yet")
                 if status else
                 t("- 리스크/블로커: [?] 마지막 커밋 뒤에 한 일은 git에 남지 않는다",
                   "- Risks/blockers: [?] work done since the last commit leaves no trace in git")]
        risks.append(t(f"- 다음 행동: 커밋하지 않은 변경 {n}개를 확인한다({view_ko}) → '이미 한 변경'에 동작 변화를 한 줄씩 적는다",
                       f"- Next action: read the {n} uncommitted change{'' if n == 1 else 's'} {view_en} → write each "
                       f"change in behavior under Changes made") if status else
                     t("- 다음 행동: 목표가 [?]로만 적혀 있다(추정) → 맞는지 확인해 [V]로 바꾸고 '완료 조건'을 한 줄로 채운다",
                       "- Next action: the goal is only [?] (a guess) → check it and change it to [V], "
                       "then write Done when in one line"))
    risks += [t("- 소유자 확인:", "- Owner decisions:"), t("  - 없음", "  - None")]
    parts.append(block(t("## 남은 리스크와 다음 행동", "## Risks and next actions"), risks, t("- 없음", "- None")))

    parts.append(block(t("## 승격 후보 (DECISIONS.md로 올릴 것)", "## Promotion candidates (to DECISIONS.md)"),
                       [], t("- 없음", "- None")))
    return "\n\n".join(parts) + "\n", {"dropped": len(dropped)}


def build(path=".", lang=None, today=None):
    """(초안 글, 초안에 쓴 사실). 인계서를 쓰기 전에 검사할 수 있게 글만 돌려준다."""
    d = collect(path)
    text, info = render(d, lang, today)
    info.update({k: d[k] for k in ("root", "git", "name", "branch", "head", "status", "recent")})
    return text, info


def summary(d, lang):
    """한 줄 근거 — 무엇을 보고 초안을 만들었는지."""
    t = config.tr(lang=lang)
    if not d["git"]:
        return (t("git을 찾지 못함", "git not found") if d.get("git_missing")
                else t("이 폴더만의 git 저장소가 없음", "no git repo of its own"))
    bits = []
    if d.get("head"):
        bits.append(t(f"마지막 커밋 {d['head']}", f"last commit {d['head']}"))
    if d.get("status") is not None:
        bits.append(t(f"커밋하지 않은 변경 {len(d['status'])}개",
                      f"{len(d['status'])} uncommitted change{'' if len(d['status']) == 1 else 's'}"))
    if d.get("recent"):
        bits.append(t(f"최근 커밋 {_looked(d)}개에서 바뀐 파일 {len(d['recent'])}개",
                      f"{len(d['recent'])} file{'' if len(d['recent']) == 1 else 's'} changed in the last {_commits_en(d)}"))
    return t(" · ", ", ").join(bits) or t("빈 저장소", "empty repo")


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("path", nargs="?", default=None, help="repo or folder (default: the current folder)")
    ap.add_argument("--print", dest="show", action="store_true", help="write nothing; print the draft")
    ap.add_argument("--force", action="store_true", help="overwrite an existing HANDOFF.md")
    a = ap.parse_args(argv)
    path = a.path or os.getcwd()

    d = collect(path)
    if not os.path.isdir(d["root"]):
        t0 = config.tr()
        print(t0(f"baton seed — 폴더를 찾지 못했다: {path}", f"baton seed — no such folder: {path}"))
        return 2
    lang = i18n.lang(d["root"])
    t = config.tr(lang=lang)
    terms = config.terms("private_terms", d["root"])
    text, info = render(d, lang, terms=terms)
    problems = handoff_check.check(text, strict=True, private_terms=terms, lang=lang)
    if problems:
        print(t("baton seed — 초안이 검사를 통과하지 못해 쓰지 않았다.", "baton seed — the draft did not pass the check, so nothing was written."))
        for x in problems:
            print(f"  {x}")
        return 1
    if a.show:
        sys.stdout.write(text)
        return 0

    target = os.path.join(d["root"], "HANDOFF.md")
    existed = os.path.exists(target)
    if existed and not a.force:
        where = (t(f"저장소 {d['name']}", f"repo {d['name']}") if d["git"]
                 else t(f"폴더 {d['name']}", f"folder {d['name']}"))
        print(t(f"baton seed — HANDOFF.md가 이미 있어 덮어쓰지 않았다({where}).",
                f"baton seed — HANDOFF.md already exists, so nothing was overwritten ({where})."))
        print(t("다음: 있던 인계서를 직접 고친다. git 기록으로 새로 쓰려면 --force, 초안만 보려면 --print를 붙인다.",
                "Next: edit the handoff you have. To write a fresh one from the git record add --force; to see the draft only add --print."))
        return 0
    try:
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as e:
        print(t(f"baton seed — HANDOFF.md를 쓰지 못했다: {e.strerror}", f"baton seed — could not write HANDOFF.md: {e.strerror}"))
        return 2

    head = t("baton seed — HANDOFF.md 초안을 만들었다", "baton seed — wrote a HANDOFF.md draft")
    if existed:
        head += t("(덮어썼다)", " (overwrote the old one)")
    print(t(f"{head}(저장소 {d['name']} · 브랜치 {'없음(분리된 HEAD)' if d['branch'] == 'HEAD' else d['branch'] or '없음'}).",
             f"{head} (repo {d['name']}, branch {'none, detached HEAD' if d['branch'] == 'HEAD' else d['branch'] or 'none'}).")
          if d["git"] else
          t(f"{head}(폴더 {d['name']} · 이 폴더만의 git 저장소 없음).", f"{head} (folder {d['name']}, no git repo of its own)."))
    if existed:
        print(t("  이전 판은 커밋했으면 `git checkout -- HANDOFF.md`로 되살린다",
                "  If the old one was committed, `git checkout -- HANDOFF.md` brings it back"))
    print(t(f"  근거: {summary(d, lang)}", f"  From: {summary(d, lang)}"))
    print(t("  검사: 문제 없음 (lib/handoff_check.py)", "  Check: no problems (lib/handoff_check.py)"))
    if info["dropped"]:
        print(t(f"  비밀값·홈 경로·개인 자료 단어가 든 줄 {info['dropped']}개는 초안에서 뺐다",
                f"  Left out {info['dropped']} line{'' if info['dropped'] == 1 else 's'} with a secret, a home path or a private word"))
    print(t("다음: HANDOFF.md의 [?] 표시를 직접 확인해 [V]로 바꾸고 빈 칸을 채운다. 다 채웠으면 인계서 스킬로 저장하고 커밋한다.",
            "Next: check each [?] in HANDOFF.md, change it to [V], and fill the empty fields. When it is full, save and "
            "commit it with the handoff skill."))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
