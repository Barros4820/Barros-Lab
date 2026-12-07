import sys, json, math
sys.path.insert(0,__import__('os').path.dirname(__file__))
import numpy as np
from feat import features, prior_from

FE = ['f_m', 'f_p', 'f_s', 'f_t', 'f_o', 'f_h', 'f_b']
pre, by0 = features('prev')  # last season, no prior
pr = prior_from(by0)
cur, _ = features('cur', prior=pr)
tr = [r for r in pre if r['date'] >= '2025-11-15']
te = cur
print('train', len(tr), 'test', len(te))

def mat(rs): return np.array([[r[f] for f in FE] for r in rs]), np.array([r['y'] - r['base'] for r in rs])
X, y = mat(tr)
# ridge
lam = 50.0
k = np.linalg.solve(X.T @ X + lam * np.eye(len(FE)), X.T @ y)
print('coef', dict(zip(FE, np.round(k, 3))))
for name, rs in [('train', tr), ('test', te)]:
    Xs, ys = mat(rs)
    yb = np.array([r['base'] for r in rs]); yy = np.array([r['y'] for r in rs])
    proj = yb + Xs @ k
    print(name, 'MAE base %.3f  model %.3f  | bias base %.2f model %.2f' % (np.mean(abs(yy - yb)), np.mean(abs(yy - proj)), np.mean(yy - yb), np.mean(yy - proj)))
    # each feature alone
    for i, f in enumerate(FE):
        kk = np.zeros(len(FE)); kk[i] = k[i]
        print('   only', f, '%.4f' % np.mean(abs(yy - (yb + Xs @ kk))))
# sigma model: residual sd vs projection
Xs, ys = mat(tr); yb = np.array([r['base'] for r in tr]); yy = np.array([r['y'] for r in tr]); proj = yb + Xs @ k
res = yy - proj
A = np.vstack([np.ones_like(proj), np.sqrt(np.maximum(proj, 1))]).T
s = np.linalg.lstsq(A, np.abs(res) * math.sqrt(math.pi / 2), rcond=None)[0]
print('sigma = %.3f + %.3f*sqrt(proj)' % tuple(s))
json.dump({'k': dict(zip(FE, map(float, k))), 's': list(map(float, s))}, open('coef.json', 'w'))
