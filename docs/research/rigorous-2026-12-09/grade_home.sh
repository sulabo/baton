#!/usr/bin/env bash
# 채점: 실행 디렉터리를 채점기로 돌려 scores.json을 만들고 stats.py로 검정한다.
set -euo pipefail
WORK=${1:?WORK dir}; HERE=$(cd "$(dirname "$0")" && pwd)
python3 -I - "$WORK" "$HERE" <<'P'
import json, os, re, subprocess, sys
work, here = sys.argv[1:]; m = json.load(open(os.path.join(work, "map.json")))
g = {"A": "hidden_r6.py", "R": "hidden_suggest_c2.py"}
x1a = {"why": [], "bare": []}; x2 = {"S": [], "Splus": []}; rows = []
for k, v in sorted(m.items()):
    if k[0] not in g: continue
    out = subprocess.run([sys.executable, "-I", os.path.join(here, "fixtures/graders", g[k[0]])],
                         env=dict(os.environ, REPO=os.path.join(work, "runs", k)), capture_output=True, text=True).stdout
    if k[0] == "A":
        s = int(re.search(r"SUM=(\d)/3", out).group(1)); x1a[v["arm"]].append(s)
    else:
        s = int("ALL_exact=pass" in out); x2[v["arm"].replace("recv_", "")].append(s)
    rows.append((k, v["arm"], s))
for r in rows: print(*r, sep="\t")
d = {"strata": {}, "binary": {}}
if x1a["why"]: d["strata"]["x1a"] = {"a": x1a["why"], "b": x1a["bare"]}
if x2["S"]: d["binary"]["x2_ALL"] = {"a": x2["Splus"], "b": x2["S"]}
json.dump(d, open(os.path.join(work, "scores.json"), "w"))
P
python3 -I "$HERE/stats.py" "$WORK/scores.json"
