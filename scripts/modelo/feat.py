"""Features for the points projection model, computed point-in-time (only games before the target date)."""
import json, collections, bisect, math

L = json.load(open(''+__import__('os').path.join(__import__('os').path.dirname(__file__),'..','..','data','')+'league.json'))
POS = L['pos']


def build(season):
    P = [dict(zip(L['cols_p'], r)) for r in L[season]['p']]
    T = [dict(zip(L['cols_t'], r)) for r in L[season]['t']]
    return P, T


def features(season, prior=None, min_games=5):
    """Yield one feature dict per player-game (players with expected minutes >= 15)."""
    P, T = build(season)
    P.sort(key=lambda r: r['date']); T.sort(key=lambda r: r['date'])
    by_pl = collections.defaultdict(list)      # pid -> games so far
    by_gid_team = collections.defaultdict(list)  # (gid,team) -> rows
    for r in P:
        by_gid_team[(r['gid'], r['team'])].append(r)
    tposs = {(t['gid'], t['team']): t['poss'] for t in T}
    tdates = collections.defaultdict(list)
    for t in T:
        tdates[t['team']].append(t['date'])
    # running aggregates
    allowed = collections.defaultdict(lambda: [0.0, 0])   # (def team,pos) -> [pts, games]
    lg_pos = collections.defaultdict(lambda: [0.0, 0])
    team_poss = collections.defaultdict(lambda: [0.0, 0])
    vs_res = collections.defaultdict(list)                 # (def team,pos) -> [(ppg_bucket, residual)]
    prior = prior or {}
    dates = sorted({r['date'] for r in P})
    gids_by_date = collections.defaultdict(set)
    for r in P:
        gids_by_date[r['date']].add((r['gid'], r['team'], r['opp'], r['home']))
    out = []
    for d in dates:
        lgp = {p: (v[0] / v[1] if v[1] else None) for p, v in lg_pos.items()}
        lg_pace = sum(v[0] for v in team_poss.values()) / max(1, sum(v[1] for v in team_poss.values()))
        today = []
        for gid, team, opp, home in gids_by_date[d]:
            rows = by_gid_team[(gid, team)]
            played = {r['pid'] for r in rows}
            # team rotation before today
            rot = {}
            for pid, hist in by_pl.items():
                if hist and hist[-1]['team'] == team:
                    last = hist[-10:]
                    mpg = sum(x['min'] for x in last) / len(last)
                    if mpg >= 20 and len(hist) >= 3:
                        rot[pid] = sum(x['pts'] for x in last) / len(last)
            missing = sum(v for pid, v in rot.items() if pid not in played)
            team_ppg = sum(rot.values()) or 1
            orot = {}
            for pid, hist in by_pl.items():
                if hist and hist[-1]['team'] == opp:
                    last = hist[-10:]
                    mpg = sum(x['min'] for x in last) / len(last)
                    if mpg >= 20 and len(hist) >= 3:
                        orot[pid] = mpg
            oplayed = {r['pid'] for r in by_gid_team[(gid, opp)]}
            b2b = 0
            td = tdates[team]
            i = bisect.bisect_left(td, d)
            if i > 0:
                from datetime import date
                y, m, dd = map(int, td[i - 1].split('-')); y2, m2, d2 = map(int, d.split('-'))
                b2b = 1 if (date(y2, m2, d2) - date(y, m, dd)).days == 1 else 0
            tp, op = team_poss.get(team), team_poss.get(opp)
            pace = ((tp[0] / tp[1] if tp and tp[1] else lg_pace) + (op[0] / op[1] if op and op[1] else lg_pace)) / 2
            for r in rows:
                pid = r['pid']; hist = by_pl[pid]; pos = POS.get(str(pid), 'F')
                pr = prior.get(pid)
                if len(hist) < min_games and not pr:
                    continue
                last = hist[-10:]
                m10 = sum(x['min'] for x in last) / len(last) if last else pr['mpg']
                if m10 < 15:
                    continue
                def ppm(gs):
                    mm = sum(x['min'] for x in gs); return sum(x['pts'] for x in gs) / mm if mm else None
                p10, pse = ppm(last), ppm(hist)
                ppr = pr['ppm'] if pr else None
                ws = [(p10, 0.45 if p10 is not None else 0), (pse, 0.35 if pse is not None else 0), (ppr, 0.2 if ppr is not None else 0)]
                if len(hist) < 10 and ppr is not None:
                    ws = [(p10, 0.25 * len(hist) / 10), (pse, 0.25 * len(hist) / 10), (ppr, 1 - 0.5 * len(hist) / 10)]
                tw = sum(w for v, w in ws if v is not None)
                base_ppm = sum(v * w for v, w in ws if v is not None) / tw
                base = base_ppm * m10
                al = allowed.get((opp, pos)); lpa = lgp.get(pos)
                rpos = 1.0
                if al and al[1] and lpa:
                    raw = (al[0] / al[1]) / lpa
                    rpos = 1 + (raw - 1) * al[1] / (al[1] + 8)
                ppg = sum(x['pts'] for x in last) / len(last) if last else pr['ppg']
                sims = [res for (b, res) in vs_res.get((opp, pos), []) if abs(b - ppg) <= max(4, 0.3 * ppg)]
                sim = (sum(sims) / len(sims)) * len(sims) / (len(sims) + 10) if sims else 0.0
                omiss = sum(v for p2, v in orot.items() if p2 not in oplayed and POS.get(str(p2), 'F') == pos)
                sd = None
                if len(hist) >= 5:
                    xs = [x['pts'] for x in hist[-20:]]; mu = sum(xs) / len(xs)
                    sd = (sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5
                today.append(dict(date=d, pid=pid, team=team, opp=opp, home=home, pos=pos, y=r['pts'], min=r['min'],
                                  base=base, m10=m10, ppg=ppg, f_m=base * (rpos - 1), f_p=base * (pace / lg_pace - 1) if lg_pace else 0,
                                  f_s=base * sim, f_t=missing * ppg / team_ppg,
                                  f_o=base * omiss / 100, f_h=1 if home else -1, f_b=b2b, sd=sd, nsim=len(sims)))
        out += today
        # update aggregates with today's games
        for gid, team, opp, home in gids_by_date[d]:
            rows = by_gid_team[(gid, team)]
            bypos = collections.defaultdict(float)
            for r in rows:
                pos = POS.get(str(r['pid']), 'F'); bypos[pos] += r['pts']
                hist = by_pl[r['pid']]
                if len(hist) >= 5 and r['min'] >= 10:
                    mm = sum(x['min'] for x in hist); pp = sum(x['pts'] for x in hist) / mm if mm else 0
                    if pp:
                        ppg_i = sum(x['pts'] for x in hist[-10:]) / len(hist[-10:])
                        vs_res[(opp, pos)].append((ppg_i, r['pts'] / (pp * r['min']) - 1))
            for pos in 'GFC':
                a = allowed[(opp, pos)]; a[0] += bypos[pos]; a[1] += 1
                g = lg_pos[pos]; g[0] += bypos[pos]; g[1] += 1
            tp = team_poss[team]; tp[0] += tposs.get((gid, team), 0); tp[1] += 1
            for r in rows:
                by_pl[r['pid']].append(r)
    return out, by_pl


def prior_from(by_pl):
    pr = {}
    for pid, hist in by_pl.items():
        mm = sum(x['min'] for x in hist)
        if len(hist) >= 10 and mm:
            pr[pid] = {'ppm': sum(x['pts'] for x in hist) / mm, 'mpg': mm / len(hist), 'ppg': sum(x['pts'] for x in hist) / len(hist)}
    return pr
