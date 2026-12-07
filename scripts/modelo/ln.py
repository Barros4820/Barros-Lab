import sys,json,re,unicodedata;sys.path.insert(0,__import__('os').path.dirname(__file__))
import numpy as np
from feat import features, prior_from, L
k=json.load(open('coef.json'))['k'];FE=list(k)
pre,by0=features('prev');pr=prior_from(by0);cur,_=features('cur',prior=pr)
H=json.load(open(''+__import__('os').path.join(__import__('os').path.dirname(__file__),'..','..','data','')+'history.json'))
nk=lambda s:re.sub(r'[^a-z]','',re.sub(r'\b(jr|sr|ii|iii|iv)\b','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()))
N=L['names'];rows=[]
for r in cur:
  h=H.get(nk(N.get(str(r['pid']),'')),{}).get('pts',{}).get(r['date'])
  if h: rows.append((r,h[1]))
print('jogos com linha de fecho:',len(rows))
yy=np.array([r['y'] for r,_ in rows]);ln=np.array([l for _,l in rows]);b=np.array([r['base'] for r,_ in rows]);pj=b+np.array([sum(k[f]*r[f] for f in FE) for r,_ in rows])
print('MAE linha %.2f base %.2f modelo %.2f'%(np.mean(abs(yy-ln)),np.mean(abs(yy-b)),np.mean(abs(yy-pj))))
for nm,x in [('base',b),('modelo',pj)]:
  for th in (0,1,2):
    up=x-ln>th;dn=x-ln<-th;n=up.sum()+dn.sum()
    if n: print(nm,'diff>%d n=%d acerto %.0f%%'%(th,n,100*((yy[up]>ln[up]).sum()+(yy[dn]<ln[dn]).sum())/n))
