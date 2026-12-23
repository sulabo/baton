#!/usr/bin/env bash
# Codex가 플러그인을 받는 가지(codex-plugin)를 릴리스 태그의 파일로 갱신한다. 릴리스 워크플로가 부른다.
#   tools/codex-branch.sh vX.Y.Z [원격]   기본 원격: origin
# 까닭(#154): Codex는 시작할 때 마켓플레이스 저장소에 새 커밋이 있으면 플러그인을 다시 깔고, 폴더 내용이 승인한 때와 다르면 훅 승인을 푼다.
#   저장소 루트를 통째로 주면 문서 커밋에도 풀린다. .agents/plugins/marketplace.json은 이 가지의 plugin/만 가리킨다.
# 같은 태그로 다시 돌리면 아무것도 올리지 않는다. 가지 위에 커밋을 더하기만 하고 강제로 밀지 않는다. 작업 트리는 건드리지 않는다.
# 이름이 codex가 아닌 까닭: git은 codex와 codex/무엇을 함께 두지 못하는데, Codex 앱이 작업 가지에 codex/를 붙인다.
set -euo pipefail
BRANCH=codex-plugin DIR=plugin   # .agents/plugins/marketplace.json의 ref·path와 같아야 한다(tools/test_codex_branch.py가 본다)
# Codex에서 도는 것: 훅·스킬과 그것이 부르는 lib·agents. observer의 다섯 파일은 lib/setup_scan.py·cost_check.py가 불러온다(빠진 것이 없는지는 테스트가 본다).
# .claude-plugin/plugin.json은 hooks/handoff-inject.py가 버전을 읽는 자리다.
PARTS=(.codex-plugin .claude-plugin/plugin.json LICENSE agents hooks lib skills
  observer/baton_init.py observer/research/{area,explore_cost,split_sim,usage_week}.py)
SKIP=(':(exclude,glob)**/test_*' ':(exclude,glob)**/*.test.ts')

TAG="${1:?쓰는 법: tools/codex-branch.sh vX.Y.Z [원격]}" REMOTE="${2:-origin}"
[[ $TAG == v* ]] || { echo "릴리스 태그가 아니다: $TAG" >&2; exit 2; }
[[ $TAG == *-* ]] && { echo "시험판 $TAG: $BRANCH 가지를 옮기지 않는다"; exit 0; }
cd "$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
version_of() { git show "$1" | python3 -c 'import json, sys; print(json.load(sys.stdin)["version"])'; }

commit=$(git rev-parse --verify "refs/tags/$TAG^{commit}")
version=$(version_of "$commit:.codex-plugin/plugin.json")
[ "v$version" = "$TAG" ] || { echo "태그 $TAG 와 .codex-plugin/plugin.json의 버전 $version 이 다르다" >&2; exit 1; }

T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
GIT_INDEX_FILE="$T/all" git read-tree "$commit"
GIT_INDEX_FILE="$T/all" git ls-files --error-unmatch -- "${PARTS[@]}" > /dev/null   # 옮기거나 지운 이름이 있으면 여기서 멈춘다
GIT_INDEX_FILE="$T/all" git -c core.quotePath=false ls-files -s -- "${PARTS[@]}" "${SKIP[@]}" \
  | sed $'s,\t,\t'"$DIR/," | GIT_INDEX_FILE="$T/plugin" git update-index --index-info
tree=$(GIT_INDEX_FILE="$T/plugin" git write-tree)

parent=()
tip=$(git ls-remote --heads "$REMOTE" "refs/heads/$BRANCH" | cut -f1)   # 가지가 없으면 빈 글, 원격에 못 닿으면 여기서 멈춘다
if [ -n "$tip" ]; then
  git fetch -q --no-tags "$REMOTE" "refs/heads/$BRANCH"
  tip=$(git rev-parse FETCH_HEAD)
  [ "$(git rev-parse "$tip^{tree}")" = "$tree" ] && { echo "$BRANCH 가지는 이미 $TAG 이다($tip)"; exit 0; }
  old=$(version_of "$tip:$DIR/.codex-plugin/plugin.json")
  if [ "$(printf '%s\n' "$old" "$version" | sort -V | tail -n 1)" != "$version" ]; then   # 옛 릴리스 작업을 다시 돌렸을 때
    echo "$BRANCH 가지가 이미 더 새 판 $old 이라 $TAG 로 되돌리지 않는다"; exit 0
  fi
  parent=(-p "$tip")
fi
new=$(git commit-tree "$tree" ${parent[@]+"${parent[@]}"} -m "codex: $TAG" -m "Built from $commit by tools/codex-branch.sh. Do not edit by hand.")
git push -q "$REMOTE" "$new:refs/heads/$BRANCH"
echo "$BRANCH 가지를 $TAG 로 옮겼다($new)"
