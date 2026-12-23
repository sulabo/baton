# shellcheck shell=bash
# 공통 헬퍼. check.sh · fresh.sh · promote.sh 가 source 한다.
# 이 파일은 단독 실행하지 않는다.

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PARSE="$HERE/concepts.py"

# 대상 파일을 읽고 DIR·ROOT를 정한다. 인자가 없거나 파일이 없으면 사용법을 내고 끝낸다.
# 메시지 언어 L(ko/en)도 여기서 한 번 정하고 BATON_LANG으로 내보낸다 — 자식(concepts.py)이 같은 언어를 쓰게
open_concepts() {           # $1=파일 경로  $2=스크립트 이름  $3=추가 인자 설명(ko)  $4=추가 인자 설명(en)
  F="${1:-}"
  if [ -z "$F" ] || [ ! -f "$F" ]; then
    L=$(baton_lang)
    if [ -z "$F" ]; then
      if [ "$L" = ko ]; then
        echo "사용법: $2 <CONCEPTS.md 경로>${3:+ $3}" >&2
        echo "  예: $2 \"\$PWD/CONCEPTS.md\"" >&2
        echo "  CONCEPTS.md 위치를 모르면: find . -name CONCEPTS.md -not -path \"*/node_modules/*\"" >&2
      else
        echo "Usage: $2 <path to CONCEPTS.md>${4:+ $4}" >&2
        echo "  Example: $2 \"\$PWD/CONCEPTS.md\"" >&2
        echo "  To find CONCEPTS.md: find . -name CONCEPTS.md -not -path \"*/node_modules/*\"" >&2
      fi
    elif [ "$L" = ko ]; then echo "그 경로에 파일이 없다: $F" >&2
    else echo "No file at that path: $F" >&2; fi
    exit 2
  fi
  DIR=$(cd "$(dirname "$F")" && pwd)
  ROOT=$(git -C "$DIR" rev-parse --show-toplevel 2>/dev/null || echo "$DIR")
  L=$(baton_lang); export BATON_LANG="$L"
}

parse() { "$PARSE" "$F" "$1"; }

# 이 저장소가 그 경로를 추적하는가. 디렉터리도 통과시킨다.
tracked() { [ -n "$(git -C "$ROOT" ls-files "$1" 2>/dev/null | head -1)" ]; }

# 근거 경로 하나를 네 갈래로 진단한다. 통과하면 아무것도 출력하지 않는다.
#   경로 누락 / 약칭 / 미추적(중첩 저장소) / 끊어진 참조
diagnose_path() {
  local p="$1" hit rel disk
  local g=${p//\[/\\[}   # `[slug].tsx`의 대괄호는 글롭이 아니라 이름이다
  tracked "$p" && return 0

  hit=$(git -C "$ROOT" -c core.quotepath=false ls-files "*/$g" 2>/dev/null | head -1)
  if [ -n "$hit" ]; then
    if [ "$L" = ko ]; then echo "    경로 누락: \`$p\` → 루트 상대로는 \`$hit\`"
    else echo "    Incomplete path: \`$p\` → relative to the repo root it is \`$hit\`"; fi
    return 1
  fi
  if [ -e "$ROOT/$p" ] || [ -e "$DIR/$p" ]; then
    if [ "$L" = ko ]; then echo "    미추적(중첩 저장소): \`$p\` — 그 저장소에서 따로 git log를 돌려야 함"
    else echo "    Not tracked (nested repo): \`$p\` — run git log in that repo separately"; fi
    return 1
  fi

  disk=$(find "$ROOT" -name "*$(basename "$g")" \
           -not -path "*/node_modules/*" -not -path "*/.git/*" 2>/dev/null | head -1)
  if [ -z "$disk" ]; then
    if [ "$L" = ko ]; then echo "    끊어진 참조: \`$p\` — 같은 이름의 파일이 저장소에 없다"
    else echo "    Broken reference: \`$p\` — no file with that name in the repo"; fi
    return 1
  fi
  rel=${disk#"$ROOT"/}
  if tracked "$rel"; then
    if [ "$L" = ko ]; then echo "    약칭: \`$p\` → 실제 파일은 \`$rel\`"
    else echo "    Short name: \`$p\` → the actual file is \`$rel\`"; fi
  elif [ "$L" = ko ]; then
    echo "    미추적(중첩 저장소): \`$p\` → \`$rel\` — 그 저장소에서 따로 봐야 함"
  else
    echo "    Not tracked (nested repo): \`$p\` → \`$rel\` — check it in that repo separately"
  fi
  return 1
}

# 메시지 언어(ko/en). 순서는 lib/i18n.py 참조. python3가 없거나 실패하면 baton_lang_sh.
baton_lang() { python3 "$HERE/i18n.py" "${ROOT:-.}" 2>/dev/null || baton_lang_sh; }

# python3 없이 정하는 언어: BATON_LANG 환경변수(ko/en) > 로캘(LC_ALL·LC_MESSAGES·LANG 중 처음 비지 않은 것) > en.
# 설정 파일과 macOS 언어 목록은 못 읽는다. 한국어 규칙은 lib/i18n.py와 같다: ko 뒤가 끝이거나 _ . @ - (kok_IN은 아니다)
baton_lang_sh() {
  local v="${BATON_LANG:-}"
  case "${v//[[:space:]]/}" in   # 공백은 i18n.py처럼 무시한다(외부 명령 없이 — PATH가 비어도 돈다)
    [Kk][Oo]) echo ko; return ;;
    [Ee][Nn]) echo en; return ;;
  esac
  case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in
    [Kk][Oo]|[Kk][Oo][_.@-]*) echo ko ;;
    *) echo en ;;
  esac
}
