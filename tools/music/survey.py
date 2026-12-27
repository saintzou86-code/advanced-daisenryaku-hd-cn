"""survey.py FOLDER: form and parts of a tune out of notes.json"""
import json, sys, numpy as np
from pathlib import Path
D=Path(sys.argv[1]); N=json.load(open(D/'notes.json')); S=float((D/'start.txt').read_text().split()[0])/59.922743; NM="C C# D D# E F F# G G# A A# B".split(); nm=lambda m:f"{NM[round(m)%12]}{round(m)//12-1}"
N={k:[n for n in v if n['t']>S] for k,v in N.items()}; T=min(n['t'] for k in N if k[0]=='F' for n in N[k]); print('first note',round(T,3),'last',round(max(n['t'] for v in N.values() for n in v),1))
for k in ('F1','F2','F4','F5','F6','F3'):
    v=N[k]; p=[(round(n['m']),n['p']) for n in v]; t=np.array([n['t'] for n in v]); best=[]
    for L in range(4,len(p)*3//4):
        # the longest run at the end that equals itself L notes before
        q=0
        while q<len(p)-L and p[len(p)-1-q]==p[len(p)-1-q-L]: q+=1
        if q>=min(L,20) and q>len(p)*.25: best.append((q,-L))
    if best: q,L=max(best,key=lambda b:(b[0]>=-b[1]*.5,b[1])); L=-L; i=len(p)-L-q; print(k,len(p),'period notes',L,'s',np.round(np.median(t[i+L:]-t[i:-L]),4),'+-',np.round(np.std(t[i+L:]-t[i:-L]),4),'loop begins at',round(t[i]-T,2))
    else: print(k,len(p),'no loop found')
for k in N:
    v=N[k]; 
    if not v: continue
    c={}
    for n in v: c.setdefault((n['p'],n['pan']),[]).append(n)
    for (p,pan),w in sorted(c.items()): print(k,'patch',p,pan,len(w),'range',nm(min(n['m'] for n in w)),nm(max(n['m'] for n in w)),'tl',min(n['tl'] for n in w),max(n['tl'] for n in w),'dur',np.percentile([n['end']-n['t'] for n in w],[10,50,90]).round(2),'when',[round(w[0]['t']-T,1),round(w[-1]['t']-T,1)])
if len(sys.argv)>2:
    a,b=map(float,sys.argv[2:4])
    for k in N:
        v=[n for n in N[k] if a<=n['t']-T<b]
        if v: print(k,' '.join(f"{n['t']-T:.2f}:{nm(n['m']) if k[0]=='F' else ''}/{n['end']-n['t']:.2f}/{n['tl']}/p{n['p']}" for n in v))
