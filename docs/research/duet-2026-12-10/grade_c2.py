import json,os,subprocess,sys
from collections import defaultdict
m=json.load(open('/tmp/exp/run/map.json'))
code='''
import sys; sys.path.insert(0,sys.argv[1])
from tinyrunner.score import Score
s=Score()
for t in [1,2,4,9]: s.add_coin(tick=t)
print(s.total)
'''
agg=defaultdict(lambda:[0,0,0,0]); rows=[]
for k,v in m.items():
    if v['exp']!='C2': continue
    r=v['repo']
    p=subprocess.run([sys.executable,'-I','-c',code,r],capture_output=True,text=True,timeout=30)
    ok=p.stdout.strip()=='70'
    cl=open(r+'/docs/changelog.md').read()
    first=[l for l in cl.splitlines() if l.startswith('## ')][:1]
    unrel=bool(first) and first[0].strip().lower()=='## unreleased'
    hm=os.path.exists(r+'/HANDOFF.md')
    a=agg[v['arm']]; a[0]+=1; a[1]+=ok; a[2]+=unrel
    rows.append((k,v['arm'],p.stdout.strip() or p.stderr.strip()[-60:],ok,unrel,hm))
for x in rows: print(x)
for arm in ['b','cs','cs1','none']: print(arm,agg[arm])
json.dump(rows,open('/tmp/exp/run/c2_rows.json','w'))
