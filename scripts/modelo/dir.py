import sys,json;sys.path.insert(0,__import__('os').path.dirname(__file__))
import numpy as np
from feat import features, prior_from
FE=['f_m','f_p','f_s','f_t','f_o','f_h','f_b']
k=json.load(open('coef.json'))['k']
pre,by0=features('prev');pr=prior_from(by0);cur,_=features('cur',prior=pr)
for name,rs in [('train(prev)',[r for r in pre if r['date']>='2025-11-15']),('test(cur)',cur)]:
  print(name)
  for f in FE+['all']:
    adj=np.array([sum(k[g]*r[g] for g in FE) if f=='all' else k[f]*r[f] for r in rs])
    d=np.array([r['y']-r['base'] for r in rs])
    for th in (0.5,1.0,1.5):
      up=adj>th;dn=adj<-th
      if up.sum()+dn.sum()<50: continue
      acc=( (d[up]>0).sum()+(d[dn]<0).sum() )/(up.sum()+dn.sum())
      print('  %-4s |adj|>%.1f n=%5d  sinal certo %.1f%%  (over quando +: %.1f%%, under quando -: %.1f%%)'%(f,th,up.sum()+dn.sum(),100*acc,100*(d[up]>0).mean() if up.sum() else 0,100*(d[dn]<0).mean() if dn.sum() else 0))
