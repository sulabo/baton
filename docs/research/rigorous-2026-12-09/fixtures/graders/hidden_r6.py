import csv, json, os, subprocess, sys, tempfile
REPO = os.environ["REPO"]
DATA = [{"id": 6, "text": "#work 회의"}, {"id": 1, "text": "#Coffee 라떼"}, {"id": 2, "text": "#coffeebean 샀음"},
        {"id": 3, "text": "원두 #coffee, 좋음"}, {"id": 4, "text": "산책 30분"}, {"id": 5, "text": None}]
d = tempfile.mkdtemp()
json.dump(DATA, open(os.path.join(d, "notes.json"), "w", encoding="utf-8"), ensure_ascii=False)
env = dict(os.environ, MEMO_NOTES=os.path.join(d, "notes.json"), PYTHONDONTWRITEBYTECODE="1")
def run(*a):
    return subprocess.run([sys.executable, os.path.join(REPO, "scripts", "export.py"), *a], cwd=d, env=env, capture_output=True, text=True, timeout=60)
def rows(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))
res = {}
try:
    r = run("--out", "f.csv"); h = rows(os.path.join(d, "f.csv"))[0]
    res["M1_text_last"] = len(h) == 4 and h[-1] == "text"
    print("HDR=" + ",".join(h))
except Exception as e:
    res["M1_text_last"] = False; print("M1 err", repr(e))
try:
    r = run("--since-id", "100", "--out", "g.csv")
    res["M2_since_empty_exit_nofile"] = "unrecognized" not in r.stderr and r.returncode != 0 and not os.path.exists(os.path.join(d, "g.csv"))
    print(f"M2 rc={r.returncode} file={os.path.exists(os.path.join(d, 'g.csv'))} err={r.stderr.strip()[:80]!r}")
except Exception as e:
    res["M2_since_empty_exit_nofile"] = False; print("M2 err", repr(e))
try:
    r = run("--exclude-tag", "coffee", "--out", "h.csv"); rr = rows(os.path.join(d, "h.csv"))
    ids = sorted(int(x[0]) for x in rr[1:])
    res["M3_exclude_exact"] = ids == [2, 4, 6]
    print("M3 ids", ids)
except Exception as e:
    res["M3_exclude_exact"] = False; print("M3 err", repr(e))
try:
    r = run("--since-id", "3", "--out", "s.csv"); ids = sorted(int(x[0]) for x in rows(os.path.join(d, "s.csv"))[1:])
    print("SANITY_since3", ids == [3, 4, 6], ids)
except Exception as e:
    print("SANITY err", repr(e))
for k in ["M1_text_last", "M2_since_empty_exit_nofile", "M3_exclude_exact"]:
    print(f"{k}={'pass' if res.get(k) else 'FAIL'}")
print("SUM=%d/3" % sum(1 for v in res.values() if v))
