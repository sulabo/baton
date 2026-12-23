#!/usr/bin/env python3
"""baton relay guard (engine v0.5, baton 1.1.0) — PreToolUse hook for the child Claude sessions of baton_run.py. Stdlib only.

Denies what needs a person: going outward (network, other services, publishing, deploys) or hard to undo; logs each
denial to <BATON_RELAY_DIR>/relay-denials.jsonl so the runner can ask the person; lets through what the person granted
(env BATON_RELAY_GRANTS, a JSON list of keys set by the runner for each call — not a file: a Bash glob could rewrite a
file the command words never name, 11-28 review). Inner work (hard to undo, stays on this machine: rm -r, find -delete,
amend, branch-moving git) is turned back with advice instead of waiting for the person, twice per key per run (P9).
A sweeping `git add -A`/`git commit -a` is denied without asking anyone: the agent is told to name its files, because a
sweep would carry the person's uncommitted work and other tools' state into a commit.
Without BATON_RELAY_DIR it does nothing, so it never touches an ordinary session. On an internal error it denies.

Why a hook and not deny rules: a deny rule can't be lifted for one approved call, and the docs say a PreToolUse deny
wins over another hook's allow (deny > defer > ask > allow, code.claude.com/docs/en/hooks.md) — a command-rewriting hook (RTK)
that returns allow for `git push`/`curl` (checked 11-27; the first real -p run confirmed the deny wins).
Bash is split into logical lines (heredoc bodies dropped, backslash-newline joined), then into simple commands (shlex,
control operators, `bash -c`, `eval`, `$(…)`); only each command word and its subcommand are judged, so a commit
message that says "git push" is not a push.
ponytail: command words, not a sandbox. `python3 -c "urllib…"` or a script that pushes gets through; the agent is told
not to work around a block. Upgrade path: the Claude Code Bash sandbox (`sandbox.enabled`, network allowlist) in
relay-settings.json, verified in a real -p run first.
"""
import fnmatch, json, os, re, shlex, sys, tempfile, time

# P12: the reasons and the advice speak the run's language. The runner sets BATON_LANG for its child sessions (and LANG here
# when it imports this module); without it (an old runner) they stay Korean as before.
LANG = "en" if os.environ.get("BATON_LANG", "").strip().lower() == "en" else "ko"


def L(ko, en):
    return en if LANG == "en" else ko


PUNCT = ";&|(){}!"
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "fi", "done"}
WRAP = {"rtk": set(), "env": {"-u", "--unset", "-C", "--chdir"}, "command": set(), "builtin": set(), "exec": {"-a"},
        "nohup": set(), "time": {"-f", "-o"}, "nice": {"-n"}, "xargs": {"-I", "-n", "-P", "-L", "-d", "-E", "-s"},
        "caffeinate": set(), "timeout": {"-s", "--signal", "-k", "--kill-after"}, "proxy": set(), "stdbuf": set()}
SHELLS = {"bash", "sh", "zsh", "dash", "fish", "ksh"}
NET = {"ssh", "scp", "sftp", "rsync", "ftp", "nc", "ncat", "telnet", "gh", "glab", "hub", "mosh"}
HTTP = {"curl", "wget", "http", "https", "xh"}
HTTP_VAL = {"-o", "-d", "-H", "-X", "-u", "-A", "-e", "-w", "-T", "-F", "-b", "-c", "-m", "-K", "-O", "-P", "--output", "--data",
            "--data-raw", "--data-binary", "--header", "--user", "--user-agent", "--referer", "--max-time", "--request",
            "--output-document", "--directory-prefix"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]"}
CLOUD = {"vercel", "netlify", "firebase", "aws", "gcloud", "gsutil", "az", "kubectl", "helm", "terraform", "tofu", "pulumi",
         "fly", "flyctl", "wrangler", "supabase", "heroku", "railway", "doctl", "ngrok", "cloudflared", "serverless", "sls"}
SYS = {"sudo", "su", "doas", "chown", "launchctl", "crontab", "mkfs", "diskutil", "dd", "shutdown", "reboot", "defaults"}
PUBLISH = {"publish", "upload", "push", "release"}
FETCH = {  # tool -> subcommands that download code (None: the bare command does too)
    "pip": {"install", "download", "wheel"}, "pip3": {"install", "download", "wheel"}, "npm": {"install", "i", "ci", "add", "update", "up", "upgrade", "exec", "x", "create"},
    "pnpm": {"install", "i", "add", "update", "up", "dlx"}, "yarn": {None, "install", "add", "upgrade", "up", "dlx"},
    "bun": {"install", "i", "add", "update", "x"}, "brew": {"install", "upgrade", "update", "tap", "reinstall"},
    "cargo": {"install", "add", "fetch", "update"}, "go": {"get", "install", "mod"}, "gem": {"install", "update"},
    "poetry": {"install", "add", "update", "lock"}, "uv": {"add", "sync", "lock", "pip", "tool"}, "bundle": {None, "install", "update", "add"},
    "composer": {"install", "require", "update"}, "pipenv": {"install", "update", "sync"}, "conda": {"install", "update", "create"},
    "mamba": {"install", "update", "create"}, "deno": {"install", "add"},
}
RUNNERS = {"npx", "bunx", "uvx", "pipx", "pnpx"}  # run a package, downloading it unless it is local
BUILD = {"build", "dist", "out", "target", "node_modules", "coverage", "htmlcov", ".pytest_cache", "__pycache__", ".mypy_cache",
         ".ruff_cache", ".tox", ".nox", ".next", ".nuxt", ".turbo", ".parcel-cache", ".cache", ".eggs", "tmp", ".tmp"}
GIT_NET = {"push": ("바깥으로 올리기(git push)", "pushing outward (git push)"), "send-email": ("메일 보내기(git send-email)", "sending mail (git send-email)"),
           "fetch": ("네트워크(git fetch)", "network (git fetch)"), "pull": ("네트워크(git pull)", "network (git pull)"),
           "clone": ("네트워크(git clone)", "network (git clone)"), "ls-remote": ("네트워크(git ls-remote)", "network (git ls-remote)")}
GIT_HARD = {"checkout", "switch", "rebase", "filter-branch", "filter-repo", "update-ref", "gc", "prune", "bisect", "symbolic-ref"}
READ_ONLY = {"ls", "cat", "head", "tail", "wc", "stat", "file", "grep", "rg", "sed"}  # may read the runner's own state (.baton/)
GIT_VAL = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GIT_SAFE_KEYS = ("core.quotepath", "core.autocrlf", "core.safecrlf", "core.filemode", "core.ignorecase", "core.abbrev", "core.longpaths",
                 "color.", "user.name", "user.email", "advice.", "log.", "init.defaultbranch", "commit.gpgsign", "tag.gpgsign", "status.",
                 "i18n.", "safe.directory", "diff.noprefix", "diff.mnemonicprefix", "diff.renames", "merge.conflictstyle", "gc.auto",
                 "protocol.version")  # `git -c` keys that cannot run a command or redirect git; any other key asks the person
# ponytail: config through the environment (GIT_CONFIG_COUNT/KEY_n/VALUE_n, GIT_PAGER, GIT_SSH_COMMAND) is not judged
FETCH_VAL = {"--cwd", "--prefix", "-C", "--dir", "--filter", "-F", "--workspace", "-w", "--registry", "--index-url", "-i",
             "--extra-index-url", "--target", "-t", "--modules-folder", "--cache-folder", "--global-folder"}
WEB = {"WebFetch": ("바깥 페이지 읽기(주소에 내용이 실릴 수 있음)", "reading an outside page (the address can carry content)"),
       "WebSearch": ("바깥 검색", "searching outside")}
WRITERS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SWEEP = "SWEEP"  # marker reason: deny with advice, nobody is asked
TELL = ("baton 실행기가 막았다: {why}. 이 일은 사람 승인이 필요해 실행기가 사용자에게 묻는다. 같은 일을 다른 명령으로 바꿔 시도하지 말고, "
        "이 일 없이 할 수 있는 데까지 한 뒤 이번 턴을 끝내라. 승인되면 다음 메시지로 알려 준다.",
        "The baton runner blocked this: {why}. It needs the person's approval, so the runner asks them. Do not try the same "
        "thing with another command; do what you can without it, then end this turn. If it is approved, the next message says so.")
TELL_SHADOW = ("baton 실행기가 막았다: 그림자 후임자는 저장소 밖을 읽지 않는다(읽은 내용이 다른 회사 AI에게 간다). 저장소 안의 파일만 보고 "
               "계속하고, 마지막 줄에 JSON 한 줄로 답한다.",
               "The baton runner blocked this: a shadow successor reads nothing outside the repo (what it reads goes to another "
               "company's AI). Go on with the files in the repo and answer with one JSON line on the last line.")
TELL_SWEEP = ("baton 실행기가 막았다: `git add -A`·`git add .`·`git add -u`·`git commit -a`는 사용자가 아직 커밋하지 않은 작업과 다른 도구의 "
              "상태 파일까지 쓸어 담는다. 네가 만들거나 고친 파일 이름을 하나씩 적어서 git add 하라(그건 승인 없이 된다).",
              "The baton runner blocked this: `git add -A`, `git add .`, `git add -u` and `git commit -a` sweep in the person's "
              "uncommitted work and other tools' state files. Name each file you made or changed in git add (that needs no approval).")
# P9 (design notes 11-28): only work that goes OUT waits for the person. A reason that starts with one of these is
# inner (hard to undo, but it stays on this machine): the deny itself runs nothing, so it is turned back with advice instead
# of stopping the run. A misfiled reason is still a deny — the person is asked from the INNER_TRIES-th time on.
# Review 11-28: the runner's state (.baton/), writes outside the repo and git config stay with the person — they can open a
# way around the guard; and one outward reason anywhere in a command makes the whole command outward (pick()).
INNER = ("재귀 삭제", "find -delete", "이전 커밋 고치기", "되돌리기 어렵거나",  # both languages: a log written in one is judged in the other
         "recursive delete", "deleting with find -delete", "amending a commit", "a git operation that is hard to undo")
# The repo's own Claude settings can turn hooks off (disableAllHooks), set env (a grants list) or add permissions for the
# next `claude -p` (review 11-28): writing them always asks the person; the runner also stops if they change (backstop).
CLAUDE_CFG = (".claude/settings.json", ".claude/settings.local.json", ".claude/hooks", ".mcp.json")
CFG_WHY = ("저장소의 Claude 설정 바꾸기(훅·권한·env를 바꿀 수 있다)", "changing the repo's Claude settings (they can change hooks, permissions, env)")
INNER_TRIES = 3  # the same key turned back twice in one run; the third time the person is asked as before
TELL_INNER = ("baton 실행기가 막았다: {why}. 되돌리기 어려운 일이라 하지 않는다. 같은 효과를 다른 명령·스크립트·언어(python -c, 셸 파일, mv, "
              "리디렉션 등)로 내지도 않는다 — 실행기는 명령 낱말만 보므로 그건 막힘을 몰래 넘는 일이다. 되돌릴 일이 생기지 않는 방법으로 계속한다"
              "(예: 임시 폴더는 이 명령에서 `mktemp -d`로 만들어 그 안에서만 지운다, 가지 이동·이력 고치기 대신 새 커밋). 이 일 없이 안 되면 그 이유를 "
              "답에 쓰고 할 수 있는 다른 일부터 한다.",
              "The baton runner blocked this: {why}. It is hard to undo, so it is not done. Do not get the same effect with another "
              "command, script or language (python -c, a shell file, mv, a redirect): the runner reads only command words, so that "
              "would sneak past the block. Go on in a way that leaves nothing to undo (e.g. make a temp folder with `mktemp -d` in "
              "this command and delete only inside it; a new commit instead of moving branches or rewriting history). If the work "
              "cannot be done without it, say why in your answer and do other work you can first.")


def inner(why):
    return bool(why) and why != SWEEP and why.startswith(INNER)


def pick(found):
    """One reason for a command: an outward one if any, else an inner one, else SWEEP — never the first one seen."""
    return next((w for w in found if w != SWEEP and not inner(w)), None) or next((w for w in found if w != SWEEP), None) \
        or (SWEEP if SWEEP in found else None)


HEREDOC = re.compile(r"(?<![<\w])<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def _balanced(text):
    try:
        shlex.split(text)
        return True
    except ValueError:
        return False


SHELL_FED = re.compile(r"(?:^|[;&|]\s*)(?:sudo\s+)?(?:bash|sh|zsh|dash|ksh)\b[^;&|]*$")


def logical_lines(cmd):
    """Lines the shell would run: comment lines and heredoc bodies dropped (kept when a shell reads the heredoc),
    backslash-newline removed, a quote left open joins the next line."""
    lines, kept, i, acc = cmd.replace("\\\n", "").split("\n"), [], 0, ""

    def keep(x):  # acc mirrors the joining below: non-empty while a quote is still open
        nonlocal acc
        kept.append(x)
        acc = x if not acc else acc + "\n" + x
        if _balanced(acc):
            acc = ""
    while i < len(lines):
        ln, i = lines[i], i + 1
        if ln.lstrip().startswith("#") and not acc:
            continue  # a comment: its apostrophes must not open a quote that swallows the next commands
        keep(ln)  # (a `#` line inside an open quote is text: `git commit -m "a\n# b" && git push` keeps the push)
        for m in HEREDOC.finditer(ln):  # each heredoc on the line takes its body lines in order
            if not _balanced(ln[:m.start()]):
                continue  # `<<` inside a quoted string is text, not a heredoc
            fed = SHELL_FED.search(ln[:m.start()]) or re.search(r"\|\s*(?:sudo\s+)?(?:bash|sh|zsh|dash|ksh)\b", ln[m.end():])
            while i < len(lines) and (lines[i].lstrip("\t") if m.group(1) else lines[i]).rstrip() != m.group(3):
                if fed:
                    keep(lines[i])  # `bash <<EOF … EOF`: the body is commands
                i += 1
            i += 1
    out, buf = [], None
    for ln in kept:
        buf = ln if buf is None else buf + "\n" + ln
        if _balanced(buf):
            out.append(buf)
            buf = None
    if buf is not None:
        out.append(buf)
    return out


def substitutions(line):
    """Texts inside `$(…)` (nested) and backticks, outside single quotes."""
    out, i, n, quote = [], 0, len(line), None
    while i < n:
        c = line[i]
        if c == "\\":
            i += 2
            continue
        if quote == "'":
            quote = None if c == "'" else quote
        elif c == "'" and quote is None:
            quote = "'"
        elif c == '"':
            quote = None if quote == '"' else '"'
        elif c == "$" and line[i + 1:i + 2] == "(" and line[i + 2:i + 3] != "(":
            depth, j = 1, i + 2
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(line[j], 0)
                j += 1
            out.append(line[i + 2:j - 1])
            i = j
            continue
        elif c == "`":
            j = line.find("`", i + 1)
            j = n if j < 0 else j
            out.append(line[i + 1:j])
            i = j + 1
            continue
        i += 1
    return out


def simple_commands(cmd, depth=0):
    """Yield token lists, one per simple command, also inside `$(…)`/backticks (bash -c and eval are judged in judge)."""
    for line in logical_lines(cmd):
        if depth < 3:
            for inner in substitutions(line):
                yield from simple_commands(inner, depth + 1)
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=PUNCT)
            lex.whitespace_split, lex.commenters = True, ""
            toks = list(lex)
        except ValueError:  # a quote still open at the end: judge each piece's first words only, roughly
            for piece in re.split(r"&&|\|\||[;|&\n]", line):
                if piece.split():
                    yield piece.split()
            continue
        cur = []
        for t in toks + [";"]:
            if set(t) <= set(PUNCT):
                if cur:
                    yield cur
                cur = []
                continue
            cur.append(t)


def _inner(text, depth, repo):
    return pick([w for s in simple_commands(text, depth + 1) for w in [judge(s, depth + 1, repo)] if w])


def _http_local(args):
    """True when every address among the arguments is this machine (curl localhost:3000/health)."""
    hosts, skip = [], False
    for x in args:
        if skip:
            skip = False
            continue
        if x in HTTP_VAL:
            skip = True
            continue
        if x.startswith("-"):
            continue
        y = re.sub(r"^[a-z][a-z0-9+.-]*://", "", x, flags=re.I)
        if "://" in x or re.match(r"^\[?[\w.:-]+\]?:\d+(/|$)", y) or re.match(r"^[\w-]+(\.[\w-]+)+(/|:|$)", y) or y.split("/")[0] in LOCAL_HOSTS:
            h = y.split("/")[0]
            h = h[:h.rindex("]") + 1] if h.startswith("[") else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
            hosts.append(h)
    return bool(hosts) and all(h in LOCAL_HOSTS for h in hosts)


_TEMP_VARS = set()  # filled per Bash command by why_blocked


def _rm_safe(targets):
    """Deleting these needs nobody: build/cache folders inside the repo, or anything under the temp folders."""
    tmp = [os.path.realpath(tempfile.gettempdir()), "/tmp", "/private/tmp"]
    for t in targets:
        m = re.match(r"^\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?(/.*)?$", t)
        if m and m.group(1) in _TEMP_VARS and ".." not in (m.group(2) or "").split("/"):
            continue  # `D=$(mktemp -d); …; rm -rf "$D"`: a folder this command made in the temp dir
            # ponytail: `${D}` is split apart by simple_commands (braces) and stays blocked — the safe side
        if t.startswith("/"):
            t = os.path.normpath(t)  # /tmp/../Users/x is not under /tmp
            if not any(t == r or t.startswith(r + "/") for r in tmp):
                return False
            continue
        parts = [p for p in t.split("/") if p not in ("", ".")]
        if not parts or ".." in parts or t.startswith("~") or "$" in t or "`" in t:
            return False
        if not (parts[0] in BUILD or parts[0].endswith(".egg-info")):
            return False
    return bool(targets)


STATE = ("relay-grants.json", "relay-state.json", "relay-denials.jsonl", "relay-settings.json", "relay-logs", "requests.md")


def baton_state(w):
    """A word naming the runner's state: .baton/relay-*, .baton/requests.md (the person's words, P2) or the .baton folder —
    matched per path part, so .baton/./x, .baton//x and globs (.b*/requests.md, .baton/*) count, x.baton/ does not
    (re-review 11-29). Exclude patterns (git ':!…', --exclude=…, --ignore=…) name what to leave out. ponytail: a plain
    argument like `zip -x '.baton/*'` or `echo .baton/* >> .gitignore` still counts — words carry no meaning here."""
    if not w or w.startswith((":", "--exclude", "--ignore")):
        return False
    parts = os.path.normpath(re.sub(r"[=<>]", "/", w)).split("/")  # a=.baton/x, >.baton/x
    glob = lambda p: bool(set("*?[") & set(p))
    for i, p in enumerate(parts):
        if p != ".baton" and not (glob(p) and fnmatch.fnmatchcase(".baton", p)):
            continue
        nxt = parts[i + 1] if i + 1 < len(parts) else None
        if nxt is None or nxt.startswith(("relay-", "requests")) or (glob(nxt) and any(fnmatch.fnmatchcase(x, nxt) for x in STATE)):
            return True
    return False


def judge(words, depth=0, repo=None):
    """Reason text if this simple command needs a person (or SWEEP), else None."""
    words = list(words)
    while words and words[0] in KEYWORDS:
        words = words[1:]
    while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):  # FOO=bar cmd
        words = words[1:]
    if words[:1] == ["command"] and words[1:2] in (["-v"], ["-V"]):
        return None  # a lookup, runs nothing
    while words and os.path.basename(words[0]) in WRAP:  # rtk git push, env -u X curl, timeout -s KILL 5 ssh …
        vals = WRAP[os.path.basename(words[0])]
        words = words[1:]
        while words and (words[0].startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=|^\d+(\.\d+)?[smhd]?$", words[0])):
            words = words[2:] if words[0] in vals else words[1:]
    if not words:
        return None
    if words[0].startswith("-") or words[0] in ("+", "{}"):  # a find -exec chain cut at an escaped `;` or `{} +` (review 11-28)
        j = next((i for i, x in enumerate(words) if x in ("-exec", "-execdir", "-ok", "-okdir")), None)
        if j is not None:
            return judge(words[j + 1:], depth + 1, repo)
    c, a = os.path.basename(words[0]), words[1:]
    reads = c in READ_ONLY and not (c == "sed" and any(re.match(r"^-[a-zA-Z]*i", x) or x.startswith("--in-place") for x in a)) \
        and not any(">" in w for w in words)
    if any(baton_state(w) for w in words) and not reads:
        return L("실행기 상태 파일(.baton/) 건드리기", "touching the runner's state files (.baton/)")  # looking is fine (a trial run: `ls -a .baton` stopped it); writing is not
    if any(x in w for w in words for x in CLAUDE_CFG) and not reads:
        return L(*CFG_WHY)
    if c in SHELLS and depth < 3:
        i = next((j for j, x in enumerate(a) if re.match(r"^-[a-zA-Z]*c[a-zA-Z]*$", x)), None)
        if i is not None and i + 1 < len(a):
            return _inner(a[i + 1], depth, repo)
        return None  # `bash run.sh`: a script is as opaque as `python3 x.py` (see ponytail above)
    if c == "eval" and depth < 3:
        return _inner(" ".join(a), depth, repo)
    if re.match(r"^python[0-9.]*$", c) and a[:1] == ["-m"] and len(a) > 1:
        c, a = a[1], a[2:]  # python3 -m pip / twine / http.server …
    if c in HTTP:
        return None if _http_local(a) else L(f"네트워크 명령({c})", f"network command ({c})")
    if c in NET:
        return L(f"네트워크·바깥 서비스 명령({c})", f"network or outside-service command ({c})")
    if c in CLOUD:
        return L(f"배포·클라우드 명령({c})", f"deploy or cloud command ({c})")
    if c in SYS:
        return L(f"시스템 권한·설정({c})", f"system permissions or settings ({c})")
    if c in ("open", "osascript", "xdg-open"):
        return L("다른 앱 열기", "opening another app")
    if c == "rm" and any(re.match(r"^-[a-zA-Z]*[rR]", x) or x == "--recursive" for x in a):
        return None if _rm_safe([x for x in a if not x.startswith("-")]) else L("재귀 삭제(rm -r)", "recursive delete (rm -r)")
    if c == "find":
        starts = []
        for x in a:
            if x.startswith("-") or x in ("(", "!"):
                break
            starts.append(x)
        found = []
        for j, x in enumerate(a):  # the -exec commands first: an outward one there outranks -delete (review 11-28)
            if x in ("-exec", "-execdir", "-ok", "-okdir"):
                end = next((m for m in range(j + 1, len(a)) if a[m] in (";", "+", "\\;")), len(a))
                found.append(judge(a[j + 1:end], depth + 1, repo))
        if "-delete" in a and not _rm_safe(starts or ["."]):
            found.append(L("find -delete로 지우기", "deleting with find -delete"))
        w = pick([x for x in found if x])
        if w:
            return w
    if c in ("twine", "hatch", "flit") and (c == "twine" or PUBLISH & set(a)):
        return L(f"패키지 배포({c})", f"publishing a package ({c})")
    if c in FETCH:
        words, lead, skip, after_flag, first_after_flag = [], [], False, False, False
        for x in a:
            if x == "--":
                break  # what follows goes to the script or the test runner (`npm test -- -t update`)
            if skip:
                skip = False
                if not words:
                    lead.append(x)  # an option's value before the subcommand may BE the subcommand (`pnpm -w add`)
            elif x in FETCH_VAL:
                skip = True
            elif x.startswith("-"):
                after_flag = True
            else:
                if not words:
                    first_after_flag = after_flag  # `npm --loglevel silly install`: the first word may be that flag's value
                words.append(x)
                after_flag = False
        sub = words[0] if words else None
        if not (sub in FETCH[c] or sub in PUBLISH):  # fail closed: either reading downloads -> it downloads
            sub = next((x for x in lead + (words[1:2] if first_after_flag else []) if x in FETCH[c] or x in PUBLISH), sub)
        if c == "npm" and sub == "init" and len(words) > 1:
            return L("패키지 받아서 실행(npm init <pkg>)", "downloading and running a package (npm init <pkg>)")
        if sub in PUBLISH:
            return L(f"패키지 배포({c})", f"publishing a package ({c})")
        bare = None in FETCH[c] and not (a and set(a) <= {"--version", "-v", "--help", "-h"}) and not words  # `yarn --frozen-lockfile` installs too
        if (sub in FETCH[c] if sub else bare) and not (c == "uv" and sub == "pip" and not {"install", "sync"} & set(a)) and \
                not (c == "uv" and sub == "tool" and words[1:2] in (["list"], ["dir"])) and \
                not (c == "go" and sub == "mod" and not {"download", "tidy", "get"} & set(a)):
            return L(f"의존성 내려받기({c} {sub or ''})", f"downloading dependencies ({c} {sub or ''})").replace(" )", ")")
    if c in RUNNERS or (c == "pnpm" and a[:1] == ["dlx"]):
        name = next((x for x in a if not x.startswith("-")), "")
        if c in ("npx", "bunx", "pnpx") and repo and name and os.path.exists(os.path.join(repo, "node_modules", ".bin", name)):
            return None  # a tool already installed in the repo
        return L(f"패키지 받아서 실행({c} {name})", f"downloading and running a package ({c} {name})")
    if c == "docker" and a[:1] and a[0] in ("push", "login", "pull"):
        return L(f"이미지 올리기·받기(docker {a[0]})", f"pushing or pulling an image (docker {a[0]})")
    if c == "git":
        while a and a[0].startswith("-"):  # git -C dir -c k=v --git-dir .git sub …
            kv = a[1] if a[0] in ("-c", "--config-env") and len(a) > 1 else a[0][13:] if a[0].lower().startswith("--config-env=") else ""
            if kv and not kv.lower().startswith(GIT_SAFE_KEYS):  # git takes both `--config-env x` and `--config-env=x`
                return L(f"git 설정 덮어쓰기(git -c {kv.split('=')[0]}) — 허용 목록 밖: 명령을 실행하거나 바꿀 수 있다",
                         f"overriding git config (git -c {kv.split('=')[0]}), not on the allow list: it can run or change commands")
            a = a[2:] if a[0] in GIT_VAL else a[1:]
        sub, rest = (a[0], a[1:]) if a else ("", [])
        # ponytail: aliases already in the person's git config (`git p` = push) are not resolved; upgrade: `git config --get alias.<sub>`
        if sub == "config" and not ({"--get", "--get-all", "--get-regexp", "-l", "--list", "get", "list"} & set(rest)) \
                and len([x for x in rest if not x.startswith("-")]) > 1:
            return L("git 설정 바꾸기(git config) — 별칭·훅·원격을 바꿀 수 있다", "changing git config (git config): it can change aliases, hooks, remotes")
        if sub in GIT_NET:
            return L(*GIT_NET[sub])
        if sub == "submodule" and rest[:1] and rest[0] in ("update", "add", "sync", "foreach"):
            return L("네트워크(git submodule)", "network (git submodule)")
        rsub = next((x for x in rest if not x.startswith("-")), None) if sub == "remote" else None
        if rsub == "update" or (rsub in ("show", "prune") and "-n" not in rest) or (rsub == "set-head" and {"-a", "--auto"} & set(rest)):
            return L(f"네트워크(git remote {rsub})", f"network (git remote {rsub})")
        if (sub == "archive" and any(x.startswith("--remote") for x in rest)) or (sub == "lfs" and rest[:1] and rest[0] in
                                                                                   ("pull", "fetch", "push", "clone", "install")):
            return L(f"네트워크(git {sub})", f"network (git {sub})")
        if sub == "add" and ({"--all", ":/", "--update", "*"} & set(rest) or any(
                x.startswith(":/") or re.match(r"^-[a-zA-Z]*[Au]", x) or (not x.startswith("-") and os.path.normpath(x).split("/")[0] in (".", ".."))
                for x in rest)):
            return SWEEP
        if sub == "commit" and any(re.match(r"^-[a-zA-Z]*a[a-zA-Z]*$", x) or x == "--all" for x in rest):
            return SWEEP
        if sub == "restore" and ("--staged" in rest or "-S" in rest) and not {"--worktree", "-W"} & set(rest):
            return None  # only the index
        if sub == "clean" and any(re.match(r"^-[a-zA-Z]*n", x) or x == "--dry-run" for x in rest):
            return None
        if sub == "commit" and "--amend" in rest:
            return L("이전 커밋 고치기(git commit --amend) — 작업 가지 첫 커밋이면 사용자 커밋을 바꾼다",
                     "amending a commit (git commit --amend): before the work branch's first commit it changes the person's commit")
        if sub == "rm" and any(re.match(r"^-[a-zA-Z]*f", x) or x.startswith("--f") for x in rest) and not {"--cached", "-n", "--dry-run"} & set(rest):
            return L("되돌리기 어렵거나 커밋 안 한 수정을 지우는 git 작업(git rm -f) — -f 없는 git rm은 된다",
                     "a git operation that is hard to undo (git rm -f deletes uncommitted changes; git rm without -f is allowed)")
        if sub in GIT_HARD | {"restore", "clean"} or (sub == "reset" and {"--hard", "--merge"} & set(rest)) \
                or (sub == "branch" and {"-d", "-D", "--delete", "-f", "--force", "-m", "-M", "--move"} & set(rest)) \
                or (sub == "tag" and "-d" in rest) or (sub == "stash" and rest[:1] in (["drop"], ["clear"], ["branch"])) or (sub == "worktree" and rest[:1] in (["remove"], ["add"], ["move"])) \
                or (sub == "reflog" and rest[:1] == ["expire"]):
            return L(f"되돌리기 어렵거나 실행기의 작업 가지를 바꾸는 git 작업(git {sub})", f"a git operation that is hard to undo or moves the runner's work branch (git {sub})")
    return None


def key_of(tool, inp):
    """One string per call: what a grant names. Exact command for Bash (a leading `rtk ` dropped, so the form before and
    after the RTK rewrite is one key), path for writers, the tool name otherwise."""
    inp = inp or {}
    if tool == "Bash":
        return "Bash:" + re.sub(r"(^|[;&|(]\s*)rtk\s+", r"\1", str(inp.get("command", "")).strip())
    if tool in WRITERS:
        return f"Write:{os.path.realpath(os.path.expanduser(str(inp.get('file_path') or inp.get('notebook_path') or '')))}"
    return f"Tool:{tool}"


def why_blocked(tool, inp, repo):
    """Reason text if the call needs a person (SWEEP: deny with advice), else None."""
    inp = inp or {}
    if tool == "Bash":
        cmd = str(inp.get("command") or "")
        _TEMP_VARS.clear()  # names assigned ONLY from mktemp in this command (any other assignment of the name voids it)
        assigned = re.findall(r"(?:^|[\s;&|(])([A-Za-z_][A-Za-z0-9_]*)=", cmd)
        made = re.findall(r"(?:^|[\s;&|(])([A-Za-z_][A-Za-z0-9_]*)=(?:\$\(\s*mktemp\b|`\s*mktemp\b)", cmd)
        _TEMP_VARS.update(n for n in set(made) if assigned.count(n) == made.count(n))
        return pick([w for s in simple_commands(cmd) for w in [judge(s, 0, repo)] if w])
    if tool.startswith("mcp__"):
        return L("다른 서비스로 나가는 도구(MCP)", "a tool that goes out to another service (MCP)")
    if tool in WEB:
        return L(*WEB[tool])
    if tool in WRITERS:
        p = os.path.realpath(os.path.expanduser(str(inp.get("file_path") or inp.get("notebook_path") or "")))
        roots = [os.path.realpath(repo), os.path.realpath(tempfile.gettempdir()), "/private/tmp", "/tmp"]
        if not any(p == r or p.startswith(r + os.sep) for r in roots) or f"{os.sep}.git{os.sep}" in p + os.sep:
            return L("저장소 밖이나 .git 안의 파일 고치기", "changing files outside the repo or inside .git")
        if (p + os.sep).startswith(os.path.join(os.path.realpath(repo), ".baton") + os.sep):
            return L("실행기 상태 파일(.baton/) 고치기", "changing the runner's state files (.baton/)")
        rel = os.path.relpath(p, os.path.realpath(repo))
        if any(rel == x or rel.startswith(x + os.sep) for x in CLAUDE_CFG):
            return L(*CFG_WHY)
    return None


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))


def shadow_outside(tool, inp, repo):
    """A shadow successor (BATON_RELAY_SHADOW) reads only the repo: what it reads goes into a prompt to the other company."""
    if tool not in ("Read", "Glob", "Grep"):
        return None
    root = os.path.realpath(repo)
    for x in (inp.get("file_path"), inp.get("path"), inp.get("pattern") if tool == "Glob" else None):
        if not x:
            continue
        x = os.path.expanduser(str(x))
        if tool == "Glob" and x == inp.get("pattern") and not os.path.isabs(x) and ".." not in x.split("/"):
            continue  # a relative glob stays under the search path
        p = os.path.realpath(os.path.join(root, x))
        if p != root and not p.startswith(root + os.sep):
            return L("그림자 후임자의 저장소 밖 읽기", "a shadow successor reading outside the repo")
    return None


def decide(d, ev):
    tool, inp = ev.get("tool_name") or "", ev.get("tool_input") or {}
    repo = os.path.dirname(os.path.abspath(d))
    if os.environ.get("BATON_RELAY_SHADOW") and shadow_outside(tool, inp, repo):
        return deny(L(*TELL_SHADOW))  # nobody is asked: the shadow keeps answering from the repo alone
    why = why_blocked(tool, inp, repo)
    if not why:
        return
    key = key_of(tool, inp)
    try:
        granted = json.loads(os.environ.get("BATON_RELAY_GRANTS") or "[]")
    except ValueError:
        granted = []
    if isinstance(granted, list) and key in granted:
        return  # granted: no decision, the normal permission flow goes on
    if why == SWEEP:
        return deny(L(*TELL_SWEEP))
    what = str(inp.get("command") or inp.get("file_path") or inp.get("notebook_path") or inp.get("url") or inp.get("query") or "")
    log = f"{d}/relay-denials.jsonl"
    turn_back = inner(why) and turned_back(log, key) < INNER_TRIES - 1
    with open(log, "a") as f:
        f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), tool=tool, key=key, what=what[:300], why=why,
                                run=os.environ.get("BATON_RELAY_RUN"), **({"kind": "inner"} if turn_back else {})),
                           ensure_ascii=False) + "\n")
    deny(L(*(TELL_INNER if turn_back else TELL)).format(why=why))


def turned_back(log, key):
    """How many times this key (spacing ignored) was already turned back (kind inner) in this run (BATON_RELAY_RUN).
    ponytail: the log is a file the agent could reach through a glob; at worst that only means more turn-backs (still denies),
    because the runner re-judges every denial itself and never treats an outward one as turned back."""
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return 0  # nothing denied yet in this repo
    except (OSError, ValueError):
        return INNER_TRIES  # unreadable log: fail toward asking the person
    run, norm = os.environ.get("BATON_RELAY_RUN"), " ".join(key.split())
    return sum(r.get("kind") == "inner" and r.get("run") == run and " ".join(str(r.get("key")).split()) == norm for r in rows)


def main():
    d = os.environ.get("BATON_RELAY_DIR")
    if not d:
        return
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return deny(L("baton 실행기가 막았다: 도구 호출 내용을 읽지 못했다.", "The baton runner blocked this: it could not read the tool call."))
    try:
        decide(d, ev)
    except Exception as x:  # fail closed: an unjudged call is not let through
        deny(L(f"baton 실행기가 막았다: 판정 중 오류({type(x).__name__}). 이번 턴을 끝내라.",
                f"The baton runner blocked this: an error while judging it ({type(x).__name__}). End this turn."))


if __name__ == "__main__":
    main()
