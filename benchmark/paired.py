import json, numpy as np
from evaluate import *
first=json.load(open('preds/yolov8n__clean.json')); hw={k:v['hw'] for k,v in first.items()}; gt=load_gt(hw); keys=sorted(gt)
def per(m,c):
    p=json.load(open(f'preds/{m}__{c}.json')); out={}
    for k in keys:
        pb=np.array(p[k]['xyxy']).reshape(-1,4); pc=np.array(p[k]['conf']); cc,tp=match_image(pb,pc,gt[k]); out[k]=(cc,tp,len(gt[k]))
    return out
def ap(d,ks):
    c=np.concatenate([d[k][0] for k in ks]); t=np.concatenate([d[k][1] for k in ks]); n=sum(d[k][2] for k in ks); return ap_from(c,t,n).mean()
res={}
for c in CONDS:
    A=per('yolov8n',c); rng=np.random.default_rng(1); idx=[list(rng.choice(keys,len(keys))) for _ in range(500)]
    a=[ap(A,ks) for ks in idx]
    for m in MODELS:
        if m=='yolov8n': continue
        B=per(m,c); d=np.array([ap(B,ks) for ks in idx])-np.array(a)
        lo,hi=np.percentile(d,[2.5,97.5]); res[f'{m}|{c}']=(ap(B,keys)-ap(A,keys),lo,hi)
        print(c,m,'%.3f [%.3f,%.3f]%s'%(res[f'{m}|{c}']+('*' if lo>0 or hi<0 else '',)),flush=True)
json.dump(res,open('paired.json','w'))
