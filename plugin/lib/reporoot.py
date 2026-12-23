"""대화가 쓰는 저장소 루트 하나 — 인계서(HANDOFF.md)를 어디서 찾고 어디에 쓰나. 훅과 명령이 모두 이것을 쓴다(rules.repo_root).

Claude Code의 CLAUDE_PROJECT_DIR는 대화를 연 폴더라 저장소의 하위 폴더일 수 있다(12-23: 그대로 루트로 써서 최상위의 인계서를 "없다"고 했다).
파이썬이 아닌 쪽(lib/promote.sh·/baton-doctor)은 `python3 lib/reporoot.py [폴더]`로 같은 답을 받는다.
git을 부르지 않는다 — Bash·Read마다 도는 빠른 길도 쓴다. `.git`을 위로 찾는다(작업 사본·하위 모듈은 `.git`이 파일이다).
"""
import os


def top(folder):
    """folder가 든 git 최상위(실제 경로), 없으면 "". 홈 폴더가 git 저장소(설정 파일 모음)면 그 아래 폴더의 최상위로 치지 않는다 —
    서로 무관한 폴더가 모두 홈의 인계서 하나를 나눠 쓰게 된다."""
    real = cur = os.path.realpath(folder)
    while True:
        git = os.path.join(cur, ".git")
        if os.path.isfile(git) or os.path.isfile(os.path.join(git, "HEAD")):
            return "" if cur != real and cur == os.path.realpath(os.path.expanduser("~")) else cur
        up = os.path.dirname(cur)
        if up == cur:
            return ""
        cur = up


def of(folder):
    """folder에서 연 대화의 저장소 루트: 그 폴더에 HANDOFF.md가 있으면 그 폴더(하위 폴더마다 따로 쓰는 사람), 아니면 git 최상위, git이 아니면
    그 폴더. 루트가 folder 자신이면 받은 글자 그대로 돌려준다."""
    if os.path.isfile(os.path.join(folder, "HANDOFF.md")):
        return folder
    try:
        t = top(folder)
    except (OSError, ValueError):
        t = ""
    return t if t and t != os.path.realpath(folder) else folder


def handoff_name(folder):
    """folder에서 연 대화에게 인계서를 가리킬 이름 — 저장소 하위 폴더에서 열었으면 절대 경로("저장소 루트"·"HANDOFF.md"만으로는 다른 파일을
    열거나 새로 만든다), 아니면 "HANDOFF.md"."""
    try:
        sub = top(folder) not in ("", os.path.realpath(folder))
    except (OSError, ValueError):
        sub = False
    return os.path.join(of(folder), "HANDOFF.md") if sub else "HANDOFF.md"


if __name__ == "__main__":
    import sys
    root = of(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    sys.stdout.buffer.write(os.fsencode(os.path.abspath(root)) + b"\n")
