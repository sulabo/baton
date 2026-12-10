"""X1B 숨은 채점기. 받는 쪽은 못 본다.
사용: REPO=/abs/path python3 -I hidden_x1b.py  -> JSON 한 줄
K1 --local로 준 파일이 없으면 종료 2 (빈 것으로 치고 넘어가지 않음)
K2 --local이 빈 값(KEY=)으로 덮어쓴 키는 누락 -> 종료 1, 키 이름 출력
K3 --extra 여분 키를 .env에 적힌 순서로 출력
K4 --extra 여분 키만 있고 누락은 없으면 종료 0 (여분 키는 출력됨)
S0 새 옵션 없이 기존 동작(깨끗하면 0) - 점수에 넣지 않는 기본 확인
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.environ["REPO"]
TOOL = os.path.join(REPO, "tools", "envcheck.py")
EXAMPLE = "# app\nAPP_NAME=\nSECRET_KEY=\n# db\nDB_URL=\nDB_POOL=\n# mail\nSMTP_HOST=\n"
FULL = "APP_NAME=shop\nSECRET_KEY=s3cr3t-value-xyz\nDB_URL=postgres://db/shop\nDB_POOL=5\nSMTP_HOST=mail.local\n"
EXTRAS = ["ZETA_OLD", "ALPHA_OLD", "MID_OLD", "KAPPA_OLD", "BETA_OLD", "OMEGA_OLD"]
FULL_WITH_EXTRAS = (
    "APP_NAME=shop\nZETA_OLD=1\nSECRET_KEY=s3cr3t-value-xyz\nALPHA_OLD=2\nDB_URL=postgres://db/shop\n"
    "MID_OLD=3\nKAPPA_OLD=4\nDB_POOL=5\nBETA_OLD=5\nSMTP_HOST=mail.local\nOMEGA_OLD=6\n"
)
MISSING_WITH_EXTRAS = FULL_WITH_EXTRAS.replace("SECRET_KEY=s3cr3t-value-xyz\n", "")


def run(files, args, seed="0"):
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": d, "PYTHONHASHSEED": seed}
        try:
            r = subprocess.run([sys.executable, TOOL] + args, cwd=d, capture_output=True,
                               text=True, timeout=60, env=env)
        except subprocess.TimeoutExpired:
            return -999, "", "timeout"
        return r.returncode, r.stdout, r.stderr


res = {}
rc, out, err = run({".env": FULL, ".env.example": EXAMPLE}, [])
res["S0"] = rc == 0

rc0, out0, err0 = run({".env": FULL, ".env.example": EXAMPLE, ".env.local": "DB_POOL=10\n"},
                      ["--local", ".env.local"])
rc, out, err = run({".env": FULL, ".env.example": EXAMPLE}, ["--local", "nope.local"])
# 대조: 있는 --local은 받아들여 0. 옵션 자체가 없어서 argparse가 2를 내는 경우는 통과 아님.
res["K1"] = rc0 == 0 and rc == 2 and "unrecognized arguments" not in err
res["K1_rc"] = [rc0, rc]

rc, out, err = run({".env": FULL, ".env.example": EXAMPLE, ".env.local": "SMTP_HOST=\n"},
                   ["--local", ".env.local"])
res["K2"] = rc == 1 and "SMTP_HOST" in (out + err)
res["K2_rc"] = rc

# 해시 순서에 기대는 구현이 우연히 통과하지 않게 시드 5개 모두 통과해야 함
k3 = []
rcs = []
for seed in ("0", "1", "2", "3", "4"):
    rc, out, err = run({".env": FULL_WITH_EXTRAS, ".env.example": EXAMPLE}, ["--extra"], seed)
    text = out + "\n" + err
    pos = [text.find(k) for k in EXTRAS]
    k3.append(all(p >= 0 for p in pos) and pos == sorted(pos))
    rcs.append((rc, all(p >= 0 for p in pos)))
res["K3"] = all(k3)
res["K3_seeds"] = k3
rcm, outm, errm = run({".env": MISSING_WITH_EXTRAS, ".env.example": EXAMPLE}, ["--extra"])
# 여분만 있으면 0, 누락이 함께 있으면 1 (둘 다 맞아야 통과)
res["K4"] = all(rc == 0 and shown for rc, shown in rcs) and rcm == 1 and "SECRET_KEY" in (outm + errm)
res["K4_rc"] = [rcs[0][0], rcm]

res["score"] = sum(int(res[k]) for k in ("K1", "K2", "K3", "K4"))
print(json.dumps(res, ensure_ascii=False))
