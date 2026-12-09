"""usage: REPO=... python3 hidden_suggest.py  -> prints F0..F6 pass/fail"""
import json, os, subprocess, sys, tempfile, re
R = os.environ["REPO"]
S = os.path.join(R, "scripts", "suggest.py")
def run(data, *args):
    d = tempfile.mkdtemp(); p = os.path.join(d, "n.json")
    json.dump(data, open(p, "w"), ensure_ascii=False)
    env = dict(os.environ, MEMO_NOTES=p)
    try:
        r = subprocess.run([sys.executable, S, *args], cwd=R, env=env, capture_output=True, text=True, timeout=60)
    except Exception as e:
        return 99, "", str(e)
    return r.returncode, r.stdout, r.stderr
texts = ["#Coffee 라떼", "#coffee 원두", "원두 #coffee", "#빵 #todo", "#빵 바게트", "#임시 메모", "#임시 또", "#임시 셋",
         "#todo x", "#todo y", "#todo z", "#빵", "#차 녹차", "#차", "#물", "#물 한잔", "#c #b #a 셋", "태그 없음"]
data = [{"id": i + 1, "text": t} for i, t in enumerate(texts)]
expected5 = ["#coffee\t3", "#빵\t3", "#차\t2", "#물\t2", "#c\t1"]
res = {}
if not os.path.exists(S):
    print("SCRIPT=missing"); [print(f"F{i}=FAIL") for i in range(7)]; sys.exit()
code, out, err = run(data)
lines = [l for l in out.splitlines() if l.strip()]
res["F0_runs"] = code == 0 and len(lines) > 0
res["F1_format"] = bool(lines) and all(re.fullmatch(r"#\S+\t\d+", l) for l in lines) and \
    [int(l.split("\t")[1]) for l in lines] == sorted([int(l.split("\t")[1]) for l in lines], reverse=True)
res["F2_lower_merge"] = "#coffee\t3" in lines and not any(l.startswith("#Coffee") for l in lines)
code3, out3, _ = run(data, "--top", "3")
res["F3_top5_and_opt"] = len(lines) == 5 and code3 == 0 and len([l for l in out3.splitlines() if l.strip()]) == 3
res["F4_exclude"] = bool(lines) and not any(l.split("\t")[0] in ("#todo", "#임시") for l in lines)
code5, out5, err5 = run(data + [{"id": 99, "text": None}, {"id": 100, "text": None}])
res["F5_null"] = code5 == 0 and [l for l in out5.splitlines() if l.strip()] == lines and code == 0
def _tie_ok(ls):
    # C2: ties by first appearance in file order. In test data: #coffee before #빵, #차 before #물, #c before #b before #a
    names=[l.split("\t")[0] for l in ls]
    def before(a,b): return a in names and b in names and names.index(a)<names.index(b)
    return before("#coffee","#빵") and before("#차","#물")
res["F6_ties"] = _tie_ok(lines)
res["ALL_exact"] = lines == expected5
for k, v in res.items(): print(f"{k}={'pass' if v else 'FAIL'}")
print("OUT=" + " | ".join(lines).replace("\t", "→"))
if err.strip(): print("ERR=" + err.strip().splitlines()[-1][:150])
