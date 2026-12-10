import json,sys,re
sys.path.insert(0,'/tmp/exp')
import chain
ch=json.load(open(chain.CH))
def norm(s): return re.sub(r'[\s"\'“”‘’`]','',s).rstrip('.')
res={}
for c in ch:
    if c['exp']!='C1': continue
    t=norm(open(c['carrier']).read())
    hit={}
    for k in range(1,5):
        for n,d in enumerate(chain.D[k]):
            hit[f'D{(k-1)*3+n+1}']=norm(d).rstrip('.') in t
    res[f"{c['arm']}{c['rep']}"]=hit
arms={}
for key,h in res.items():
    a=key[:-1]; arms.setdefault(a,[]).append(h)
for a,L in arms.items():
    tot=sum(sum(h.values()) for h in L)
    byhop=[sum(h[f'D{(k-1)*3+n+1}'] for h in L for n in range(3)) for k in range(1,5)]
    print(a,tot,'/',12*len(L),'byhop(/15)',byhop)
json.dump(res,open('/tmp/exp/run/c1_verbatim.json','w'),indent=1)
