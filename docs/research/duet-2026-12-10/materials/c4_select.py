import json, sys
sys.path.insert(0,"/tmp/exp"); import os
from hookrun import inject
D=os.path.join(os.environ.get("BATON_REPO", "."), "docs/research/experiment-status-2026-12-08")
repo="/tmp/exp/states/s0"
seen=set(); res={"positive":{"ko":[],"en":[]},"negative":{"ko":[],"en":[]}}
for f in ["corpus_D1.json","corpus_D2.json","corpus_D3.json"]:
    d=json.load(open(f"{D}/{f}",encoding="utf-8"))
    for pol in ("positive","negative"):
        for lang,items in d[pol].items():
            os.environ["XLANG"]=lang
            for p in items:
                if p in seen: continue
                seen.add(p)
                c=inject(repo,p)
                kind="full" if "전문이다" in c or "full HANDOFF.md" in c else ("pointer" if c else "none")
                if kind=="pointer": res[pol][lang].append(p)
sel={}
for pol in res:
    for lang in res[pol]:
        L=sorted(res[pol][lang],key=lambda s:(len(s),s))
        print(pol,lang,len(L)); sel[f"{pol}_{lang}"]=L[:10]
json.dump(sel,open("materials/c4_utterances.json","w"),ensure_ascii=False,indent=1)
for k,v in sel.items(): print(k,v)
