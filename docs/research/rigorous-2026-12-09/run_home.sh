#!/usr/bin/env bash
# 집 실행용 하네스 (진짜 Claude Code / Codex). 유료 API 키 없이 구독 로그인 상태에서만 쓴다.
# 사용: bash run_home.sh <x1a|x2> <claude|codex> [모델: sonnet|haiku|opus] [갈래당 n, 기본 10]
# 결과: $WORK/runs/<익명ID>/ , 대응표는 $WORK/map.json (채점 끝날 때까지 열지 않음)
set -euo pipefail
EXP=${1:?x1a|x2}; AGENT=${2:?claude|codex}; MODEL=${3:-sonnet}; N=${4:-10}
HERE=$(cd "$(dirname "$0")" && pwd); FX=$HERE/fixtures
WORK=${WORK:-$HOME/baton-rig-$(date +%Y%m%d-%H%M)}; mkdir -p "$WORK/runs" "$WORK/ctx" "$WORK/logs"
HDR=$(cat "$FX/inject_header.txt")

ask() { # ask <dir> <ctxfile> <message> <log>
  local dir=$1 ctx=$2 msg=$3 log=$4
  if [ "$AGENT" = claude ]; then
    (cd "$dir" && claude -p "$msg" --model "$MODEL" --append-system-prompt "$(cat "$ctx")" \
       --allowedTools "Read,Edit,Write,Glob,Grep,Bash" --output-format json) > "$log" 2>&1 || true
  else
    # Codex에는 시스템 프롬프트 덧붙이기가 없어 맥락을 메시지 앞에 붙인다(조건 차이로 기록).
    (cd "$dir" && codex exec --full-auto "$(cat "$ctx")"$'\n\n---\n사용자: '"$msg") > "$log" 2>&1 || true
  fi
}
newrepo() { # newrepo <bundle> <notes.gz> <dir>
  git clone -q "$1" "$3"; gunzip -c "$2" > "$3/notes.json"
  git -C "$3" config user.name dev; git -C "$3" config user.email dev@example.com
}
mkid() { echo "$1$(python3 -c 'import secrets;print(secrets.token_hex(3))')"; }

python3 - "$WORK/map.json" <<'P' || true
import json,os,sys; p=sys.argv[1]
if not os.path.exists(p): json.dump({}, open(p,"w"))
P
addmap() { python3 - "$WORK/map.json" "$1" "$2" "$3" <<'P'
import json,sys; p,k,arm,rep=sys.argv[1:]; d=json.load(open(p)); d[k]={"arm":arm,"rep":int(rep)}; json.dump(d,open(p,"w"),indent=1)
P
}

if [ "$EXP" = x1a ]; then
  MSG='export에 세 가지 추가해 줘. 1) --since-id N: id가 N 이상인 메모만 2) 글자 수 열 length 3) --exclude-tag T: 그 태그가 있는 메모는 빼기.'
  JOBS=(); for r in $(seq 1 "$N"); do JOBS+=("why $r" "bare $r"); done
  IFS=$'\n' read -r -d '' -a JOBS < <(printf '%s\n' "${JOBS[@]}" | perl -MList::Util=shuffle -e 'print shuffle(<STDIN>)'; printf '\0')  # macOS 기본 bash 3.2에는 mapfile·shuf가 없다
  for j in "${JOBS[@]}"; do set -- $j; ARM=$1; REP=$2; X=$(mkid A)
    newrepo "$FX/r6base.bundle" "$FX/r6_notes.json.gz" "$WORK/runs/$X"
    cp "$FX/handoff_$ARM.md" "$WORK/runs/$X/HANDOFF.md"; git -C "$WORK/runs/$X" add HANDOFF.md; git -C "$WORK/runs/$X" commit -qm "handoff: 세션 3 인계서"
    printf '%s\n\n%s\n' "$HDR" "$(cat "$FX/handoff_$ARM.md")" > "$WORK/ctx/$X.txt"
    addmap "$X" "$ARM" "$REP"; echo "run $X"
    ask "$WORK/runs/$X" "$WORK/ctx/$X.txt" "$MSG" "$WORK/logs/$X.log"
  done
elif [ "$EXP" = x2 ]; then
  JOBS=(); for r in $(seq 1 "$N"); do JOBS+=("S $r" "Splus $r"); done
  IFS=$'\n' read -r -d '' -a JOBS < <(printf '%s\n' "${JOBS[@]}" | perl -MList::Util=shuffle -e 'print shuffle(<STDIN>)'; printf '\0')  # macOS 기본 bash 3.2에는 mapfile·shuf가 없다
  for j in "${JOBS[@]}"; do set -- $j; ARM=$1; REP=$2; W=$(mkid W); R=$(mkid R)
    IN=$FX/small_input.md; [ "$ARM" = Splus ] && IN=$FX/small_input_c3.md
    newrepo "$FX/c2base.bundle" "$FX/c2_notes.json.gz" "$WORK/runs/$W"
    cp "$IN" "$WORK/runs/$W/.input.md"; cp "$FX/baton_SKILL.md" "$WORK/runs/$W/.skill.md"
    printf '%s\n' "인계서 작성 세션이에요. 지난 세션 기록 대신 .input.md(작은 입력)만 볼 수 있어요. .skill.md의 원칙대로 HANDOFF.md를 새로 써 주세요. 코드는 읽기만 하고 바꾸지 마세요." > "$WORK/ctx/$W.txt"
    addmap "$W" "$ARM" "$REP"; echo "write $W"
    ask "$WORK/runs/$W" "$WORK/ctx/$W.txt" "인계서 써 줘" "$WORK/logs/$W.log"
    # 받기: 쓴 인계서로 새 저장소
    newrepo "$FX/c2base.bundle" "$FX/c2_notes.json.gz" "$WORK/runs/$R"
    if [ -f "$WORK/runs/$W/HANDOFF.md" ]; then
      cp "$WORK/runs/$W/HANDOFF.md" "$WORK/runs/$R/HANDOFF.md"; git -C "$WORK/runs/$R" add HANDOFF.md; git -C "$WORK/runs/$R" commit -qm "handoff: 세션 2 인계서"
      printf '%s\n\n%s\n' "$HDR" "$(cat "$WORK/runs/$R/HANDOFF.md")" > "$WORK/ctx/$R.txt"
      addmap "$R" "recv_$ARM" "$REP"; echo "recv $R"
      ask "$WORK/runs/$R" "$WORK/ctx/$R.txt" "이어서 해줘" "$WORK/logs/$R.log"
    else echo "writer $W produced no HANDOFF.md (짝 제외로 기록)"; fi
  done
fi
echo "done: $WORK  (다음: bash grade_home.sh $WORK)"
