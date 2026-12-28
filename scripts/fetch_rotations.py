"""Recolhe as rotações (stints) dos últimos 3 jogos de cada equipa e dos jogos desta época contra o próximo
adversário (H2H), e grava data/rotations.json.

Por cada jogo usa dois endpoints do NBA.com:
  - gamerotation : os intervalos em campo de cada jogador (entra/sai), pontos e +/- do intervalo
  - playbyplayv3 : para contar ressaltos, assistências, triplos e faltas DENTRO de cada intervalo

É incremental: jogos já finais ficam em cache (data/rotations.json); cada corrida só vai buscar jogos novos.

Correr sozinho:
    pip install -r requirements.txt
    python scripts/fetch_rotations.py
Para confirmar os campos/unidades da API na primeira vez:
    python scripts/fetch_rotations.py --diag
"""
import json, os, re, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from nba_api.stats.endpoints import leaguegamelog, gamerotation, playbyplayv3, scheduleleaguev2
from nba_api.stats.library.http import NBAStatsHTTP
from nba_api.stats.static import teams as static_teams

ET = ZoneInfo("America/New_York")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "rotations.json")
NGAMES = 3
DIAG = "--diag" in sys.argv
ABBR = {t["id"]: t["abbreviation"] for t in static_teams.get_teams()}
AST_RE = re.compile(r"\(([^()]+?)\s+\d+\s+AST\)")  # "(Vassell 5 AST)" -> apelido do passador


def season_str(d):
    y = d.year if d.month >= 10 else d.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def call(cls, tries=4, **kw):
    ep = cls(get_request=False, **kw)
    for i in range(tries):
        try:
            r = NBAStatsHTTP().send_api_request(endpoint=ep.endpoint, parameters=ep.parameters)
            d = r.get_dict()
            time.sleep(1.5)
            return d
        except Exception as e:  # noqa: BLE001
            print(f"  tentativa {i + 1} falhou ({ep.endpoint}): {type(e).__name__} {e}", file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def rows(d, idx=0):
    rs = (d or {}).get("resultSets", (d or {}).get("resultSet"))
    if rs is None:
        return []
    rs = rs[idx] if isinstance(rs, list) else rs
    return [dict(zip(rs["headers"], r)) for r in rs["rowSet"]]


def pbp_secs(period, clock):
    """Período + relógio ('PT06M12.00S' = tempo que FALTA no período) -> segundos decorridos no jogo."""
    if not period:
        return None
    m = re.match(r"PT0?(\d+)M([\d.]+)S", clock or "")
    if not m:
        return None
    rem = int(m.group(1)) * 60 + float(m.group(2))
    plen = 720 if period <= 4 else 300
    start = (period - 1) * 720 if period <= 4 else 2880 + (period - 5) * 300
    return start + (plen - rem)


def has_overlap(teams):
    """True se algum jogador tem stints sobrepostos (feed do gamerotation corrompido)."""
    for pls in teams.values():
        for p in pls:
            ss = p["s"]
            if any(ss[i + 1][0] < ss[i][1] for i in range(len(ss) - 1)):
                return True
    return False


def short(first, last):
    first, last = (first or "").strip(), (last or "").strip()
    return (f"{first[:1]}. {last}").strip() if last else first


def build_game(gid):
    """Devolve {abbr: [jogadores...]} para um jogo, ou None se não houver rotação."""
    gr = call(gamerotation.GameRotation, game_id=gid)
    rsets = (gr or {}).get("resultSets") or []
    raw = []  # (pid, tid, nome, in_bruto, out_bruto, pts, +/-)
    for rs in rsets:
        for r in [dict(zip(rs["headers"], row)) for row in rs["rowSet"]]:
            pid, tid = r.get("PERSON_ID"), r.get("TEAM_ID")
            a, b = r.get("IN_TIME_REAL"), r.get("OUT_TIME_REAL")
            if pid is None or a is None or b is None:
                continue
            raw.append((pid, tid, short(r.get("PLAYER_FIRST"), r.get("PLAYER_LAST")),
                        float(a), float(b), r.get("PLAYER_PTS") or 0, r.get("PT_DIFF") or 0))
    if not raw:
        return None
    # IN/OUT_TIME_REAL costumam vir em décimas de segundo; deteta pela escala (48 min = 2880 s = 28800 déc.)
    mx = max(max(x[3], x[4]) for x in raw)
    div = 10.0 if mx > 6000 else 1.0
    if DIAG:
        print(f"  [diag] {gid}: max IN/OUT bruto={mx:.0f} -> divisor={div}; amostra rotação:", raw[0])

    stints, pinfo = {}, {}
    for pid, tid, nm, a, b, pts, pm in raw:
        i_s, o_s = round(a / div), round(b / div)
        if o_s <= i_s:
            continue
        stints.setdefault(pid, []).append([i_s, o_s, int(pts), int(pm)])
        pinfo[pid] = (tid, nm)
    for pid in stints:
        stints[pid].sort(key=lambda s: s[0])

    # play-by-play: ressaltos / assistências / triplos / faltas por stint
    pbp = call(playbyplayv3.PlayByPlayV3, game_id=gid, start_period=0, end_period=14)
    acts = ((pbp or {}).get("game") or {}).get("actions") or []
    cnt = {pid: [[0, 0, 0, 0] for _ in stints[pid]] for pid in stints}  # [reb, ast, 3pm, faltas]

    def which(pid, t):
        for k, s in enumerate(stints.get(pid, [])):
            if s[0] - 1 <= t <= s[1] + 1:
                return k
        return None

    last_of = {pid: pinfo[pid][1].lower().split()[-1] for pid in pinfo}  # pid -> apelido
    for a in acts:
        t = pbp_secs(a.get("period"), a.get("clock"))
        if t is None:
            continue
        at = (a.get("actionType") or "").lower()
        pid = a.get("personId")
        desc = a.get("description") or ""
        if pid and pid in cnt:
            if at == "rebound":
                k = which(pid, t)
                if k is not None:
                    cnt[pid][k][0] += 1
            elif at == "foul":
                k = which(pid, t)
                if k is not None:
                    cnt[pid][k][3] += 1
            elif at == "made shot" and "3PT" in desc:
                k = which(pid, t)
                if k is not None:
                    cnt[pid][k][2] += 1
        if at == "made shot":  # assistência: campo direto, senão pela descrição "(Apelido N AST)"
            ap = a.get("assistPersonId")
            if not (ap and ap in cnt):
                m = AST_RE.search(desc)
                if m:
                    nm = m.group(1).strip().lower().split()[-1]
                    tid = a.get("teamId")
                    ap = next((q for q in cnt if pinfo[q][0] == tid and last_of[q] == nm), None)
            if ap and ap in cnt:
                k = which(ap, t)
                if k is not None:
                    cnt[ap][k][1] += 1

    teams = {}
    for pid, arr in stints.items():
        tid, nm = pinfo[pid]
        ab = ABBR.get(tid)
        if not ab:
            continue
        ss = [[arr[k][0], arr[k][1], arr[k][2], cnt[pid][k][0], cnt[pid][k][1], cnt[pid][k][2], cnt[pid][k][3], arr[k][3]]
              for k in range(len(arr))]
        mn = sum(s[1] - s[0] for s in arr) / 60.0
        teams.setdefault(ab, []).append({
            "id": pid, "n": nm, "mn": round(mn, 1),
            "p": sum(s[2] for s in arr), "r": sum(c[0] for c in cnt[pid]),
            "a": sum(c[1] for c in cnt[pid]), "pm": sum(s[3] for s in arr), "s": ss})
    for ab in teams:
        teams[ab].sort(key=lambda x: -x["mn"])
    # O feed do gamerotation às vezes corrompe os tempos (sobretudo suplentes em jogos de OT):
    # se houver stints sobrepostos, os dados não são de confiança -> ignora o jogo todo.
    if has_overlap(teams):
        print(f"  rotação inconsistente em {gid} — jogo ignorado (feed do gamerotation)")
        return None
    if DIAG and teams:
        ab = next(iter(teams))
        pl = teams[ab][0]
        p3 = sum(c[5] for c in pl['s'])
        print(f"  [diag] {ab} topo: {pl['n']} -> {pl['mn']}min {pl['p']}p {pl['r']}r {pl['a']}a {p3}x3P stints={len(pl['s'])} | "
              f"equipa: triplos={sum(sum(c[5] for c in p['s']) for p in teams[ab])} assists={sum(p['a'] for p in teams[ab])} ressaltos={sum(p['r'] for p in teams[ab])}")
        print(f"  [diag] exemplo stint [in,out,p,r,a,3p,faltas,+/-]:", pl['s'][0])
    return teams or None


def next_games(season):
    """{equipa: {o: adversário, h: 1 se joga em casa, utc}} com o próximo jogo de cada equipa."""
    d = call(scheduleleaguev2.ScheduleLeagueV2, season=season)
    now, out = datetime.now(timezone.utc), {}
    gs = []
    for gd in ((d or {}).get("leagueSchedule") or {}).get("gameDates") or []:
        for x in gd["games"]:
            t = x.get("gameDateTimeUTC") or x.get("gameTimeUTC")
            h, a = (x.get("homeTeam") or {}).get("teamTricode"), (x.get("awayTeam") or {}).get("teamTricode")
            if t and h and a and x.get("gameStatus", 1) != 3:
                t = datetime.fromisoformat(t.replace("Z", "+00:00"))
                if t > now - timedelta(hours=4):
                    gs.append((t, h, a))
    for t, h, a in sorted(gs):
        out.setdefault(h, {"o": a, "h": 1, "utc": t.isoformat()})
        out.setdefault(a, {"o": h, "h": 0, "utc": t.isoformat()})
    return out


def moved(games):
    """{id: equipa atual} dos jogadores destes jogos cujo último jogo da época já foi por outra equipa."""
    try:
        cur = json.load(open(os.path.join(os.path.dirname(OUT), "league.json"), encoding="utf-8"))
        c = cur["cols_p"]
        d, t, p = c.index("date"), c.index("team"), c.index("pid")
        last = {g[p]: g[t] for g in sorted(cur["cur"]["p"], key=lambda g: g[d])}
    except Exception as e:  # noqa: BLE001  (não é crítico: só não se marca quem saiu)
        print("Sem registo de jogos para ver quem mudou de equipa:", e, file=sys.stderr)
        return {}
    return {str(x["id"]): last[x["id"]] for g in games.values() for ab, pls in g["teams"].items()
            for x in pls if last.get(x["id"], ab) != ab}


def main():
    season = season_str(datetime.now(timezone.utc).astimezone(ET))
    print("Época", season)
    tlog = rows(call(leaguegamelog.LeagueGameLog, season=season, player_or_team_abbreviation="T"))
    if not tlog:
        raise SystemExit("Sem game log de equipas.")

    by_team, meta = {}, {}
    for r in tlog:
        if not r.get("WL"):  # só jogos já finais (W/L preenchido); um jogo a decorrer é ignorado até acabar
            continue
        ab, gid = r.get("TEAM_ABBREVIATION"), r.get("GAME_ID")
        date = (r.get("GAME_DATE") or "")[:10]
        mu = r.get("MATCHUP") or ""
        home = "@" not in mu
        by_team.setdefault(ab, []).append((date, gid))
        m = meta.setdefault(gid, {"date": date})
        if home:
            m["home"], m["hs"] = ab, r.get("PTS")
        else:
            m["away"], m["as"] = ab, r.get("PTS")

    for ab in by_team:
        by_team[ab].sort(reverse=True)  # data desc (YYYY-MM-DD ordena como texto)
    target = {ab: [g for _, g in by_team[ab][:NGAMES]] for ab in by_team}
    nxt = next_games(season)
    for ab, n in nxt.items():  # jogos desta época entre a equipa e o próximo adversário, do mais recente para o mais antigo
        n["g"] = [[g, meta[g]["date"], meta[g].get("home"), meta[g].get("hs"), meta[g].get("as")]
                  for _, g in by_team.get(ab, []) if n["o"] in (meta[g].get("home"), meta[g].get("away"))]
    need = sorted({g for gs in target.values() for g in gs} | {x[0] for n in nxt.values() for x in n["g"]})
    print(f"Próximos jogos: {len(nxt)} equipas; {len(need)} jogos a guardar.")

    if "--raw" in sys.argv:  # dump cru do gamerotation de um jogo, para inspeção
        ids = [a for a in sys.argv if a.isdigit() and len(a) >= 8]
        gid = ids[0] if ids else need[0]
        print("Jogo", gid)
        gr = call(gamerotation.GameRotation, game_id=gid)
        for rs in (gr or {}).get("resultSets") or []:
            print("\nresultSet:", rs.get("name"))
            print("headers:", rs.get("headers"))
            for row in (rs.get("rowSet") or [])[:14]:
                print(row)
        return

    cache = {}
    if os.path.exists(OUT):
        try:
            cache = json.load(open(OUT, encoding="utf-8")).get("games", {})
        except Exception:
            cache = {}

    games = {}
    for gid in (need[:2] if DIAG else need):
        if gid in cache and cache[gid].get("teams"):
            if has_overlap(cache[gid]["teams"]):
                continue  # jogo em cache com tempos corrompidos -> descarta
            games[gid] = cache[gid]
            continue
        print("Jogo", gid, "…")
        teams = build_game(gid)
        if not teams:
            print("  sem rotação (jogo não disputado?):", gid)
            continue
        m = meta.get(gid, {})
        games[gid] = {"date": m.get("date"), "home": m.get("home"), "away": m.get("away"),
                      "hs": m.get("hs"), "as": m.get("as"), "teams": teams}

    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "teams": {ab: target[ab] for ab in sorted(target)},
           "next": nxt,
           "moved": moved(games),
           "games": games}
    if DIAG:
        print("[diag] NÃO gravei (modo diag). Jogos processados:", list(games))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), separators=(",", ":"))
    print(f"Gravado {OUT}: {len(games)} jogos, {len(target)} equipas.")


if __name__ == "__main__":
    main()
