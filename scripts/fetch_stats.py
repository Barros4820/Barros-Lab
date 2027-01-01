"""Vai buscar ao NBA.com tudo o que a página precisa e grava em data/stats.json.

Corre uma vez por dia (GitHub Actions). Se o NBA.com bloquear o servidor do GitHub,
pode correr no seu computador:  pip install -r requirements.txt && python scripts/fetch_stats.py
"""
import json, os, sys, time, unicodedata, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
from nba_api.stats.endpoints import (leaguegamelog, leaguedashplayershotlocations,
    leaguedashteamshotlocations, leaguedashplayerptshot, leaguedashoppptshot, playerindex, scheduleleaguev2,
    synergyplaytypes, leaguedashteamstats, leaguedashptstats, playergamelogs, playbyplayv3, shotchartdetail)
from nba_api.stats.library.http import NBAStatsHTTP
from nba_api.stats.static import teams as static_teams

import tipos_dia

ET = ZoneInfo("America/New_York")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "stats.json")
PA_CACHE = os.path.join(os.path.dirname(__file__), "..", "data", "potast.json")
RC_CACHE = os.path.join(os.path.dirname(__file__), "..", "data", "rebch.json")  # rebound chances por dia
ZONES = ["Restricted Area", "In The Paint (Non-RA)", "Mid-Range", "Left Corner 3", "Right Corner 3", "Above the Break 3"]
SHOTS = ["Catch and Shoot", "Less Than 10 ft", "Pullups"]
PLAYTYPES = ["Spotup", "Transition", "Cut", "PRBallHandler", "PRRollman", "Isolation", "Postup", "Handoff", "OffScreen", "OffRebound", "Misc"]
TIMEOUT = 90




AST_RE = re.compile(r"\(([^()]+?) \d+ AST\)")


def _nm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    return re.sub(r"[^a-z]", "", s)


def assist_zone(a):
    """Zona do cesto assistido a partir das coordenadas do play-by-play: 0 RA, 1 garrafão, 2 meia-distância,
    3 canto (x<0), 4 canto (x>0), 5 triplo acima do arco."""
    x, y = a.get("xLegacy") or 0, a.get("yLegacy") or 0
    if "3PT" in (a.get("description") or ""):
        if y <= 92:
            return 3 if x < 0 else 4
        return 5
    if (x * x + y * y) ** 0.5 < 40:
        return 0
    if abs(x) < 80 and y < 143:
        return 1
    return 2


SUB_RE = re.compile(r"SUB:\s*(.+?)\s+FOR\s+(.+)$", re.I)


def _secs(clock):
    """'PT11M45.00S' -> segundos que faltam no período."""
    m = re.match(r"PT(\d+)M([\d.]+)S", clock or "")
    return int(m.group(1)) * 60 + float(m.group(2)) if m else None


DIAG = []


def stints_from_actions(acts, gid, roster, mins, idname=None):
    """Reconstrói quem estava em campo e devolve, por equipa, os períodos ('stints') com a mesma
    formação: [segundos, [5 ids], {id: [pts, reb, ast, fgm, fga, 3pm, 3pa, ftm, fta, tov]}, [fga, fta, tov da equipa]]."""
    idname = idname or {}

    def pid_of(t, name, pool=None):
        """Nome do play-by-play -> id. Com apelidos repetidos (dois Williams…) usa a inicial do nome
        e quem está (ou não) em campo nesse momento."""
        cand = roster.get((gid, t), {})
        name = (name or "").strip()
        ini = None
        mm = re.match(r"^([A-Za-z]{1,3})\.\s*(.+)$", name)
        if mm:
            ini, name = mm.group(1).lower(), mm.group(2)
        ids = set(cand.get(_nm(name)) or cand.get(_nm(name.split(" ")[-1])) or set())
        if len(ids) > 1:  # "Carter" vs "Carter Jr.": o sufixo distingue
            jr = lambda s: bool(re.search(r"\b(jr|sr|ii|iii|iv)\b", (s or "").lower()))
            ids = {i for i in ids if jr(idname.get(i, "")) == jr(name)} or ids
        if len(ids) > 1 and ini:
            ids = {i for i in ids if _nm(idname.get(i, ""))[:len(ini)] == ini} or ids
        if len(ids) > 1 and pool is not None:
            ids = (ids & set(pool)) or ids
        return next(iter(ids)) if len(ids) == 1 else None
    teams = sorted({a.get("teamTricode") for a in acts if a.get("teamTricode")})
    if len(teams) != 2:
        return None
    periods = sorted({a.get("period") for a in acts if a.get("period")})
    out = {t: [] for t in teams}
    prev_end = {t: [] for t in teams}

    allids = lambda t: {x for v in roster.get((gid, t), {}).values() for x in v}

    def subs(a, oncourt=None):
        """[(id_que_entra, id_que_sai)] de uma substituição."""
        t = a.get("teamTricode")
        st = (a.get("subType") or "").lower()
        if st in ("in", "out") and a.get("personId"):
            return [(a["personId"], None)] if st == "in" else [(None, a["personId"])]
        m = SUB_RE.search(a.get("description") or "")
        if m:
            on_ = set(oncourt or [])
            bench = (allids(t) - on_) if oncourt is not None else None
            i_, o_ = pid_of(t, m.group(1), bench), pid_of(t, m.group(2), on_ if oncourt is not None else None)
            pid = a.get("personId")
            if pid in allids(t):  # o id da ação é um dos dois: completa o que faltar
                if o_ is None and i_ != pid:
                    o_ = pid
                elif i_ is None and o_ != pid:
                    i_ = pid
            if (i_ is None or o_ is None) and DIAG is not None and len(DIAG) < 300:
                DIAG.append([gid, t, a.get("description"), a.get("personId"), sorted(on_) if oncourt is not None else None])
            return [(i_, o_)]
        if DIAG is not None and len(DIAG) < 300:
            DIAG.append([gid, t, a.get("description"), a.get("personId"), "sem SUB:"])
        return []
    for per in periods:
        pa = [a for a in acts if a.get("period") == per]
        plen = 720 if per <= 4 else 300
        first = {t: {} for t in teams}  # id -> 'in' se a 1.ª ação é entrar
        for a in pa:
            t = a.get("teamTricode")
            if t not in first:
                continue
            if (a.get("actionType") or "").lower() == "substitution":
                for i, o in subs(a):
                    if i and i not in first[t]:
                        first[t][i] = "in"
                    if o and o not in first[t]:
                        first[t][o] = "on"
            elif a.get("personId") and a["personId"] not in first[t] and a["personId"] in {x for s in roster.get((gid, t), {}).values() for x in s}:
                first[t][a["personId"]] = "on"
        on = {}
        for t in teams:
            s = [i for i, v in first[t].items() if v == "on"]
            if len(s) < 5:
                for i in prev_end[t] + sorted({x for v in roster.get((gid, t), {}).values() for x in v},
                                              key=lambda x: -mins.get((gid, x), 0)):
                    if len(s) >= 5:
                        break
                    if i not in s and first[t].get(i) != "in":
                        s.append(i)
            on[t] = s[:5] if len(s) > 5 else s
        cur = {t: {"secs": 0.0, "st": {}, "tm": [0, 0, 0]} for t in teams}
        last = plen

        def close(t):
            c = cur[t]
            if c["secs"] > 0 and len(on[t]) == 5:
                out[t].append([round(c["secs"], 1), list(on[t]), c["st"], c["tm"]])
            cur[t] = {"secs": 0.0, "st": {}, "tm": [0, 0, 0]}

        def add(t, pid, k, v=1):
            if t in cur and pid:
                cur[t]["st"].setdefault(pid, [0] * 10)[k] += v
        for a in pa:
            s = _secs(a.get("clock"))
            if s is not None and s <= last:
                for t in teams:
                    cur[t]["secs"] += last - s
                last = s
            t, pid = a.get("teamTricode"), a.get("personId")
            at = (a.get("actionType") or "").lower()
            desc = a.get("description") or ""
            if at == "substitution" and t in on:
                sw = subs(a, on[t])
                if sw:
                    close(t)
                    for i, o in sw:
                        if o in on[t]:
                            on[t].remove(o)
                        if i and i not in on[t]:
                            on[t].append(i)
                continue
            if t not in cur or not pid:
                continue
            if a.get("isFieldGoal"):
                three = "3PT" in desc
                made = a.get("shotResult") == "Made"
                add(t, pid, 4)
                cur[t]["tm"][0] += 1
                if three:
                    add(t, pid, 6)
                if made:
                    add(t, pid, 3)
                    add(t, pid, 0, 3 if three else 2)
                    if three:
                        add(t, pid, 5)
                    m = AST_RE.search(desc)
                    if m:
                        add(t, pid_of(t, m.group(1)), 2)
            elif at == "free throw":
                add(t, pid, 8)
                cur[t]["tm"][1] += 1
                if "MISS" not in desc.upper():
                    add(t, pid, 7)
                    add(t, pid, 0, 1)
            elif at == "rebound":
                add(t, pid, 1)
            elif at == "turnover":
                add(t, pid, 9)
                cur[t]["tm"][2] += 1
        for t in teams:
            cur[t]["secs"] += max(0, last)
            close(t)
            prev_end[t] = list(on[t])
    return out


def assists_by_zone(season, plog, team_games, max_new=450):
    """Lê o play-by-play de cada jogo (com cache em data/pbp_assists.json) e devolve
    {gid: [[equipa, assistente, zona], ...]} para todos os cestos assistidos."""
    path = os.path.join(os.path.dirname(OUT), "pbp_assists.json")
    try:
        cache = json.load(open(path))
        if cache.get("season") != season:
            cache = {"season": season, "games": {}}
    except (OSError, ValueError):
        cache = {"season": season, "games": {}}
    G = cache["games"]
    spath = os.path.join(os.path.dirname(OUT), "pbp_stints.json")
    try:
        scache = json.load(open(spath))
        if scache.get("season") != season:
            scache = {"season": season, "games": {}}
    except (OSError, ValueError):
        scache = {"season": season, "games": {}}
    SG = scache["games"]
    mins = {(r["GAME_ID"], r["PLAYER_ID"]): float(r["MIN"] or 0) for r in plog}
    idname = {r["PLAYER_ID"]: r["PLAYER_NAME"] for r in plog}

    def incomplete(x):  # algum lado com menos de 47 min reconstruídos -> voltar a ler
        return not x or any(sum(s[0] for s in v) < 47 * 60 for k, v in x.items() if not k.startswith("_"))
    roster = {}  # (gid, equipa) -> {apelido normalizado: [ids]}
    for r in plog:
        last = _nm(r["PLAYER_NAME"].split(" ", 1)[-1])
        roster.setdefault((r["GAME_ID"], r["TEAM_ABBREVIATION"]), {}).setdefault(last, set()).add(r["PLAYER_ID"])
        full = _nm(r["PLAYER_NAME"])
        roster[(r["GAME_ID"], r["TEAM_ABBREVIATION"])].setdefault(full, set()).add(r["PLAYER_ID"])
        words = [w for w in r["PLAYER_NAME"].split() if _nm(w)]  # também só a última palavra (Konan Niederhauser -> Niederhauser)
        if len(words) > 2:
            roster[(r["GAME_ID"], r["TEAM_ABBREVIATION"])].setdefault(_nm(words[-1]), set()).add(r["PLAYER_ID"])
    gids = sorted({g for tg in team_games.values() for g in tg})
    todo = [g for g in gids if g not in G or (incomplete(SG.get(g)) and not (SG.get(g) or {}).get("_v4"))][:max_new]
    if todo:
        print(f"Play-by-play (assistências e on/off): {len(todo)} jogos novos…")
    for n, gid in enumerate(todo):
        try:
            ep = playbyplayv3.PlayByPlayV3(game_id=gid, get_request=False)
            d = None
            for i in range(3):
                try:
                    d = NBAStatsHTTP().send_api_request(endpoint=ep.endpoint, parameters=ep.parameters).get_dict()
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(4 * (i + 1))
            time.sleep(1.2)
            acts = ((d or {}).get("game") or {}).get("actions") or []
            if not acts:
                continue
            out = []
            for a in acts:
                if a.get("shotResult") != "Made" or not a.get("isFieldGoal"):
                    continue
                m = AST_RE.search(a.get("description") or "")
                if not m:
                    continue
                t = a.get("teamTricode")
                cand = roster.get((gid, t), {})
                key = _nm(m.group(1))
                ids = cand.get(key) or cand.get(_nm(m.group(1).split(" ")[-1]))
                if not ids or len(ids) != 1:
                    continue
                out.append([t, next(iter(ids)), assist_zone(a), a.get("xLegacy") or 0])
            G[gid] = out
            try:
                stn = stints_from_actions(acts, gid, roster, mins, idname)
                if stn:
                    SG[gid] = {t: [[s[0], s[1], {str(k): v for k, v in s[2].items()}, s[3]] for s in v] for t, v in stn.items()}
                    SG[gid]["_v4"] = 1
            except Exception as e:  # noqa: BLE001
                print(f"  Aviso: on/off {gid}: {e}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"  Aviso: play-by-play {gid}: {e}", file=sys.stderr)
        if n % 25 == 24:
            json.dump(cache, open(path, "w"), separators=(",", ":"))
            json.dump(scache, open(spath, "w"), separators=(",", ":"))
    json.dump(cache, open(path, "w"), separators=(",", ":"))
    json.dump(scache, open(spath, "w"), separators=(",", ":"))
    try:  # diagnóstico: substituições que não foi possível ler (para corrigir nomes)
        json.dump({"n": len(DIAG), "items": DIAG}, open(os.path.join(os.path.dirname(OUT), "pbp_diag.json"), "w"), ensure_ascii=False, indent=0)
    except OSError:
        pass
    return G

def q1_logs(season):
    """Estatísticas do 1.º período de todos os jogos: (jogador, jogo) -> [pts, reb, ast, 3pm, min, fga, faltas]."""
    out = {}
    try:
        for r in rows(call(playergamelogs.PlayerGameLogs, season_nullable=season, period_nullable="1")):
            out[(r["PLAYER_ID"], r["GAME_ID"])] = [r["PTS"], r["REB"], r["AST"], r["FG3M"], round(float(r["MIN"] or 0), 1), r["FGA"], r["PF"]]
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print(f"  Aviso: 1.º período ({season}) indisponível: {e}", file=sys.stderr)
    return out

def season_str(d):
    y = d.year if d.month >= 10 else d.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def call(cls, tries=4, **kw):
    """Pede um endpoint do stats.nba.com e devolve o JSON tal como vem (sem o parser do nba_api)."""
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
    raise SystemExit(f"O NBA.com não respondeu ({ep.endpoint}).")


def rows(d, idx=0):
    rs = d.get("resultSets", d.get("resultSet"))
    if rs is None:
        raise ValueError("resposta inesperada: " + json.dumps(d)[:300])
    rs = rs[idx] if isinstance(rs, list) else rs
    return [dict(zip(rs["headers"], r)) for r in rs["rowSet"]]


def shot_loc_rows(d, key_cols):
    """Os endpoints de zonas têm cabeçalhos em dois níveis: separa por zona."""
    rs = d["resultSets"]
    rs = rs[0] if isinstance(rs, list) else rs
    zones = rs["headers"][0]["columnNames"]
    skip = rs["headers"][0]["columnsToSkip"]
    out = []
    for r in rs["rowSet"]:
        item = {k: r[i] for i, k in enumerate(key_cols)}
        item["z"] = {z: {"fgm": r[skip + 3 * j] or 0, "fga": r[skip + 3 * j + 1] or 0, "pct": r[skip + 3 * j + 2] or 0}
                     for j, z in enumerate(zones)}
        out.append(item)
    return out


def norm(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def _fq(r, k):
    """frequência em % (ou None se a API não trouxer o campo)."""
    return round(100 * r[k], 1) if r.get(k) is not None else None


def rank_asc(values):
    """#1 = valor mais baixo (concede menos), #30 = valor mais alto (concede mais)."""
    vals = {k: round(v, 6) for k, v in values.items() if v is not None}
    return {k: 1 + sum(1 for x in vals.values() if x < v) for k, v in vals.items()}  # empates partilham o ranking


HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
       "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com"}


def _upcoming(sched):
    now = datetime.now(timezone.utc)
    days = {}
    for gd in sched["leagueSchedule"]["gameDates"]:
        for x in gd["games"]:
            t = x.get("gameDateTimeUTC") or x.get("gameTimeUTC")
            if not t or not (x.get("homeTeam") or {}).get("teamTricode"):
                continue
            t = datetime.fromisoformat(t.replace("Z", "+00:00"))
            days.setdefault(t.astimezone(ET).date(), []).append(
                {"a": x["awayTeam"]["teamTricode"], "h": x["homeTeam"]["teamTricode"], "utc": t.isoformat(),
                 "status": x.get("gameStatus", 1), "_t": t})
    for d in sorted(days):
        gs = days[d]
        if any(g["status"] != 3 and g["_t"] > now - timedelta(hours=4) for g in gs):
            for g in gs:
                g.pop("_t")
            return sorted(gs, key=lambda g: g["utc"])
    return []


def todays_games(season):
    """Próxima jornada: os jogos do próximo dia (hora dos EUA) que ainda não acabaram."""
    try:
        return _upcoming(call(scheduleleaguev2.ScheduleLeagueV2, season=season))
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print("Calendário do stats.nba.com indisponível:", e, file=sys.stderr)
    try:
        return _upcoming(requests.get("https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json", headers=HDR, timeout=60).json())
    except Exception as e:  # noqa: BLE001
        print("Sem calendário:", e, file=sys.stderr)
        return []


def main():
    now = datetime.now(timezone.utc)
    season = season_str(now.astimezone(ET))
    print("Época", season)
    abbr_by_id = {t["id"]: t["abbreviation"] for t in static_teams.get_teams()}
    names = {t["abbreviation"]: t["nickname"] for t in static_teams.get_teams()}

    games_today = todays_games(season)
    playing = {g["a"] for g in games_today} | {g["h"] for g in games_today}

    print("Game logs de jogadores e equipas…")
    plog = rows(call(leaguegamelog.LeagueGameLog, season=season, player_or_team_abbreviation="P"))
    tlog = rows(call(leaguegamelog.LeagueGameLog, season=season, player_or_team_abbreviation="T"))
    q1 = q1_logs(season)

    print("Posições…")
    # Correção manual: quando a posição oficial da NBA (muitas vezes dupla, "F-C")
    # não bate certo com a posição real em que o jogador joga. Chave: nome em minúsculas.
    POS_FIX = {
        "victor wembanyama": "C",
        "bam adebayo": "C",
        "giannis antetokounmpo": "F",
        "sidy cissoko": "F",
        "evan mobley": "F",
        # titulares que jogam noutra posição (cincos oficiais da NBA, 28 dez 2026); Brandon Miller, Avdija, Dybantsa, Jaylen Brown e Danny Wolf ficam como na lista da NBA
        "adem bona": "C", "charles bassey": "C", "daniel gafford": "C", "domantas sabonis": "C", "isaiah jackson": "C",
        "jalen smith": "C", "jaren jackson jr.": "C", "john collins": "C", "karlo matković": "C", "moussa diabaté": "C",
        "onyeka okongwu": "C", "oso ighodaro": "C", "paul reed": "C",
        "ajay mitchell": "F", "alex caruso": "F", "ausar thompson": "F", "bilal coulibaly": "F", "devin vassell": "F",
        "dillon brooks": "F", "dyson daniels": "F", "grayson allen": "F", "jaime jaquez jr.": "F", "jaylon tyson": "F",
        "josh green": "F", "josh hart": "F", "kenrich williams": "F", "kevin huerter": "F", "luguentz dort": "F",
        "matisse thybulle": "F", "micah peavy": "F", "naz reid": "F", "pelle larsson": "F", "peyton watson": "F",
        "sam merrill": "F", "sion james": "F", "tyrese proctor": "F",
        "cooper flagg": "G", "herbert jones": "G", "luka dončić": "G",
    }
    pos = {}
    cur_team = {}  # equipa atual do plantel (reflete trocas assim que a NBA.com as regista)
    for r in rows(call(playerindex.PlayerIndex, season=season)):
        p = (r.get("POSITION") or "F").split("-")[0][:1] or "F"
        p = p if p in "GFC" else "F"
        nm = (r.get("PLAYER_NAME") or f"{r.get('PLAYER_FIRST_NAME', '')} {r.get('PLAYER_LAST_NAME', '')}").strip().lower()
        pos[r["PERSON_ID"]] = POS_FIX.get(nm, p)
        ta = r.get("TEAM_ABBREVIATION")
        if ta:
            cur_team[r["PERSON_ID"]] = ta

    # ---- jogos de cada equipa ----
    team_games = {}
    for r in tlog:
        a = r["TEAM_ABBREVIATION"]
        m = r["MATCHUP"]
        opp = m.split(" ")[-1]
        team_games.setdefault(a, {})[r["GAME_ID"]] = {
            "id": r["GAME_ID"], "date": r["GAME_DATE"][:10], "opp": opp, "home": " vs. " in m,
            "margin": int(r["PLUS_MINUS"] or 0), "min": r["MIN"] or 240, "fga": r["FGA"], "fta": r["FTA"], "tov": r["TOV"], "ftm": r["FTM"],
            "pts": r["PTS"], "ast": r["AST"], "fg3a": r["FG3A"], "oreb": r["OREB"],
            "fgm": r.get("FGM"), "dreb": r.get("DREB")}

    # ---- linhas de jogadores, usage aproximado e pontos concedidos por posição ----
    players = {}
    allowed = {}  # (equipa defensora, posição) -> [pontos por jogo]
    per_game_pos = {}
    pos_stats = {}
    vs_rows = {}  # equipa defensora -> jogos de adversários contra ela
    for r in plog:
        a, gid, pid = r["TEAM_ABBREVIATION"], r["GAME_ID"], r["PLAYER_ID"]
        tg = team_games.get(a, {}).get(gid)
        if not tg:
            continue
        mins = float(r["MIN"] or 0)
        if mins <= 0:
            continue
        tm = tg
        den = mins * ((tm["fga"] or 1) + 0.44 * (tm["fta"] or 0) + (tm["tov"] or 0))
        usg = 100 * (r["FGA"] + 0.44 * r["FTA"] + r["TOV"]) * (float(tm["min"]) / 5) / den if den else 0
        pl = players.setdefault(pid, {"id": pid, "name": r["PLAYER_NAME"], "team": cur_team.get(pid) or a, "last": "", "pos": pos.get(pid, "F"), "rows": {}})
        if cur_team.get(pid):  # plantel atual tem prioridade (jogadores trocados mudam logo de equipa)
            pl["team"] = cur_team[pid]
        elif tg["date"] >= pl["last"]:  # sem plantel: usa a equipa do jogo mais recente
            pl["team"], pl["last"] = a, tg["date"]
        players[pid]["rows"][gid] = {"min": round(mins), "pts": r["PTS"], "reb": r["REB"], "ast": r["AST"],
            "tpm": r["FG3M"], "tpa": r["FG3A"], "fgm": r["FGM"], "fga": r["FGA"], "ftm": r["FTM"], "fta": r["FTA"],
            "pf": r["PF"], "usg": round(usg, 1), "or": r["OREB"]}  # or = ressaltos ofensivos (defensivos = reb - or)
        if (pid, gid) in q1:
            players[pid]["rows"][gid]["q1"] = q1[(pid, gid)]
        vs_rows.setdefault(tg["opp"], []).append([tg["date"], a, pid, r["PLAYER_NAME"], pos.get(pid, "F"), round(mins),
                                                  r["PTS"], r["REB"], r["AST"], r["FG3M"]])
        key = (tg["opp"], gid, pos.get(pid, "F"))
        per_game_pos[key] = per_game_pos.get(key, 0) + r["PTS"]
        acc = pos_stats.setdefault(key, [0, 0, 0, 0, 0])
        for i, f in enumerate(("PTS", "REB", "AST", "FG3M", "FG3A")):
            acc[i] += r[f] or 0
    posv = {}  # equipa defensora -> posição -> médias concedidas por jogo
    reb_pos = {(d, gid, pp): v[1] for (d, gid, pp), v in pos_stats.items()}  # ressaltos sofridos por posição em cada jogo
    ast_pos = {(d, gid, pp): v[2] for (d, gid, pp), v in pos_stats.items()}  # assistências sofridas por posição em cada jogo
    tpa_pos = {(d, gid, pp): v[4] for (d, gid, pp), v in pos_stats.items()}  # triplos tentados sofridos por posição em cada jogo
    for (d, gid, pp), v in pos_stats.items():
        posv.setdefault(d, {}).setdefault(pp, []).append(v)
    posv = {d: {pp: dict(zip(("pts", "reb", "ast", "tpm"), (round(sum(x[i] for x in vs) / len(vs), 2) for i in range(4))))
                for pp, vs in ps.items()} for d, ps in posv.items()}
    for (d, gid, p), v in per_game_pos.items():
        allowed.setdefault((d, p), []).append(v)

    pos_rank = {}
    for p in "GFC":
        vals = {d: sum(v) / len(v) for (d, pp), v in allowed.items() if pp == p}
        for d, rk in rank_asc(vals).items():
            pos_rank.setdefault(d, {})[p] = rk

    print("Zonas de lançamento…")
    pz = shot_loc_rows(call(leaguedashplayershotlocations.LeagueDashPlayerShotLocations,
        season=season, distance_range="By Zone", per_mode_detailed="Totals"),
        ["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION", "AGE"])
    tz = shot_loc_rows(call(leaguedashteamshotlocations.LeagueDashTeamShotLocations,
        season=season, distance_range="By Zone", measure_type_simple="Opponent", per_mode_detailed="Totals"),
        ["TEAM_ID", "TEAM_NAME"])

    pzone = {}
    for r in pz:
        tot = sum(r["z"][z]["fga"] for z in ZONES) or 1
        pzone[r["PLAYER_ID"]] = [{"f": round(100 * r["z"][z]["fga"] / tot), "fg": round(100 * (r["z"][z]["pct"] or 0))} for z in ZONES]
    pzone_n = {}  # zonas do jogador nos últimos 5 / 10 jogos QUE ELE JOGOU
    # O NBA.com conta "últimos N" como os últimos N jogos da equipa; para quem faltou a jogos
    # pedimos janelas maiores e escolhemos a que tem exatamente N jogos do jogador.
    WIN = {5: (5, 6, 7, 8), 10: (10, 11, 12, 13)}
    byw = {}
    for w in sorted({w for ws in WIN.values() for w in ws}):
        try:
            byw[w] = {}
            for r in shot_loc_rows(call(leaguedashplayershotlocations.LeagueDashPlayerShotLocations, season=season,
                    distance_range="By Zone", per_mode_detailed="Totals", last_n_games=w),
                    ["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION", "AGE"]):
                tot = sum(r["z"][z]["fga"] for z in ZONES)
                if tot:
                    byw[w][r["PLAYER_ID"]] = [
                        {"f": round(100 * r["z"][z]["fga"] / tot), "fg": round(100 * (r["z"][z]["pct"] or 0))} for z in ZONES]
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: zonas do jogador (L{w}) indisponíveis: {e}", file=sys.stderr)
    tdates = {a: sorted(v.values(), key=lambda g: g["date"]) for a, v in team_games.items()}

    def played(pid, w):
        pl = players.get(pid)
        if not pl:
            return None
        return sum(1 for g in tdates.get(pl["team"], [])[-w:] if g["id"] in pl["rows"])
    for n, ws in WIN.items():
        for pid in byw.get(n, {}):
            pick = None
            for w in ws:
                if pid in byw.get(w, {}):
                    pick = w
                    c = played(pid, w)
                    if c is None or c >= n:
                        break
            if pick:
                c = played(pid, pick)
                if c is not None and c < n and pid in pzone:
                    # jogou menos de n jogos nas janelas pedidas (lesão, regresso): os últimos n jogos dele
                    # estão mais atrás, por isso a época toda é a melhor aproximação
                    pzone_n.setdefault(pid, {})[str(n)] = pzone[pid]
                else:
                    pzone_n.setdefault(pid, {})[str(n)] = byw[pick][pid]
    # ---- zonas do jogador como o PropsMadness: % dos PONTOS feitos em cada zona (cestos × 2 ou 3) ----
    # (calibrado com 14 prints: bate certo na época; L5/L10 = últimos jogos que ele jogou)
    try:
        sc = call(shotchartdetail.ShotChartDetail, team_id=0, player_id=0, context_measure_simple="FGA",
                  season_nullable=season, season_type_all_star="Regular Season")
        ZB = {z: i for i, z in enumerate(ZONES)}
        raw = [[r["PLAYER_ID"], r["GAME_ID"], r["LOC_X"], r["LOC_Y"], r["SHOT_MADE_FLAG"],
                ZB.get(r["SHOT_ZONE_BASIC"], 6), 1 if "3PT" in (r["SHOT_TYPE"] or "") else 0] for r in rows(sc)]
        with open(os.path.join(os.path.dirname(OUT), "shots_raw.json"), "w") as f:
            json.dump({"season": season, "cols": ["pid", "gid", "x", "y", "made", "zone_nba", "is3"], "shots": raw},
                      f, separators=(",", ":"))
        bysh = {}
        for s_ in raw:
            if s_[5] < 6:
                bysh.setdefault(s_[0], []).append(s_)

        def zstats(sh):
            pts, att, made = [0] * 6, [0] * 6, [0] * 6
            for s_ in sh:
                att[s_[5]] += 1
                if s_[4]:
                    made[s_[5]] += 1
                    pts[s_[5]] += 3 if s_[6] else 2
            tp, ta = sum(pts), sum(att)
            if not ta:
                return None
            return [{"f": round(100 * pts[i] / tp) if tp else 0, "fa": round(100 * att[i] / ta),
                     "fg": round(100 * made[i] / att[i]) if att[i] else 0} for i in range(6)]
        for pid, sh in bysh.items():
            g = sorted({s_[1] for s_ in sh})
            z0 = zstats(sh)
            if z0:
                pzone[pid] = z0
            for n in (5, 10):
                keep = set(g[-n:])
                zn = zstats([s_ for s_ in sh if s_[1] in keep])
                if zn:
                    pzone_n.setdefault(pid, {})[str(n)] = zn
        print(f"  zonas por pontos: {len(bysh)} jogadores, {len(raw)} lançamentos")
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print(f"  Aviso: shot chart indisponível (zonas ficam pela % de lançamentos): {e}", file=sys.stderr)
    tfreq, tfg, tfgm = {}, {}, {}
    for r in tz:
        a = abbr_by_id.get(r["TEAM_ID"])
        tot = sum(r["z"][z]["fga"] for z in ZONES) or 1
        gp = max(1, len(team_games.get(a, {})))
        tfgm[a] = [r["z"][z]["fgm"] / gp for z in ZONES]  # cestos sofridos por jogo em cada zona
        tfreq[a] = [100 * r["z"][z]["fga"] / tot for z in ZONES]
        tfg[a] = [100 * (r["z"][z]["fgm"] / r["z"][z]["fga"] if r["z"][z]["fga"] else 0) for z in ZONES]
    zone_rank = {a: [0] * 6 for a in tfreq}
    fg_rank = {a: [0] * 6 for a in tfg}
    for i in range(6):
        for a, rk in rank_asc({a: v[i] for a, v in tfg.items()}).items():
            fg_rank[a][i] = rk
    for i in range(6):
        for a, rk in rank_asc({a: v[i] for a, v in tfreq.items()}).items():
            zone_rank[a][i] = rk

    print("Tipos de lançamento…")
    pshot, tshot = {}, {}
    shx = {}  # tipos de lançamento concedidos: cestos por jogo, FG% e frequência (época e últimos n)
    for i, gr in enumerate(SHOTS):
        try:
            for r in rows(call(leaguedashplayerptshot.LeagueDashPlayerPtShot,
                    season=season, general_range_nullable=gr, per_mode_simple="Totals")):
                pshot.setdefault(r["PLAYER_ID"], [{"f": 0, "fg": 0} for _ in SHOTS])[i] = {
                    "f": round(100 * (r["FGA_FREQUENCY"] or 0)), "fg": round(100 * (r["FG_PCT"] or 0)),
                    "pts": 2 * (r.get("FGM") or 0) + (r.get("FG3M") or 0)}  # pontos feitos neste tipo (como o PropsMadness)
            for r in rows(call(leaguedashoppptshot.LeagueDashOppPtShot,
                    season=season, general_range_nullable=gr, per_mode_simple="Totals")):
                a = r.get("TEAM_ABBREVIATION") or abbr_by_id.get(r["TEAM_ID"])
                tshot.setdefault(a, [0] * len(SHOTS))[i] = 100 * (r["FGA_FREQUENCY"] or 0)
                gp = max(1, r.get("GP") or len(team_games.get(a, {})))  # jogos que a NBA já contou aqui: os últimos podem ainda faltar
                shx.setdefault("0", {}).setdefault(a, [None] * len(SHOTS))[i] = {
                    "m": round((r["FGM"] or 0) / gp, 2), "fg": round(100 * (r["FG_PCT"] or 0), 1), "f": round(100 * (r["FGA_FREQUENCY"] or 0), 1),
                    "p": round((2 * (r["FGM"] or 0) + (r.get("FG3M") or 0)) / gp, 3),
                    "f2": _fq(r, "FG2A_FREQUENCY"), "f3": _fq(r, "FG3A_FREQUENCY")}
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: tipo de lançamento '{gr}' indisponível: {e}", file=sys.stderr)
    print("Tipos de jogada (Synergy)…")
    ppts, tppp, pppx, tpppv = {}, {}, {}, {}
    tptx = {}  # tipos de jogada concedidos: pontos e posses por jogo (para comparar com o PropsMadness)
    for pt in PLAYTYPES:
        try:
            best = {}
            for r in rows(call(synergyplaytypes.SynergyPlayTypes, season=season, play_type_nullable=pt,
                               player_or_team_abbreviation="P", type_grouping_nullable="offensive", per_mode_simple="PerGame")):
                pid = r.get("PLAYER_ID")
                if pid is not None and (pid not in best or (r.get("GP") or 0) > (best[pid].get("GP") or 0)):
                    best[pid] = r
            for pid, r in best.items():
                ppts.setdefault(pid, {})[pt] = round(r.get("PTS") or 0, 1)
                pppx.setdefault(pid, {})[pt] = [round(r.get("PPP") or 0, 3), round(r.get("POSS") or 0, 1)]
            vals = {}
            for r in rows(call(synergyplaytypes.SynergyPlayTypes, season=season, play_type_nullable=pt,
                               player_or_team_abbreviation="T", type_grouping_nullable="defensive", per_mode_simple="PerGame")):
                a = r.get("TEAM_ABBREVIATION") or abbr_by_id.get(r.get("TEAM_ID"))
                if a:
                    vals[a] = r.get("PTS") or 0  # pontos sofridos por jogo nesta jogada (como o PropsMadness)
                    tpppv.setdefault(a, {})[pt] = round(r.get("PPP") or 0, 3)
                    tptx.setdefault(a, {})[pt] = {"pts": round(r.get("PTS") or 0, 2), "poss": round(r.get("POSS") or 0, 2),
                                                  "freq": round(100 * (r.get("POSS_PCT") or 0), 1)}
            for a, rk in rank_asc(vals).items():
                tppp.setdefault(a, {})[pt] = rk
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: tipo de jogada '{pt}' indisponível: {e}", file=sys.stderr)
    # Lances livres: média de LL do jogador e LL concedidos por jogo a cada defesa.
    ft_by_game = {}
    for a, gs in team_games.items():
        for gid, g in gs.items():
            ft_by_game.setdefault(gid, {})[a] = g["ftm"] or 0
    ft_allowed = {}
    for a, gs in team_games.items():
        v = [sum(x for t, x in ft_by_game[gid].items() if t != a) for gid in gs]
        if v:
            ft_allowed[a] = sum(v) / len(v)
    for a, rk in rank_asc(ft_allowed).items():
        tppp.setdefault(a, {})["FT"] = rk

    print("Rankings da defesa (época, L5, L10, L15)…")
    by_gid = {}
    for a, gs in team_games.items():
        for gid, g in gs.items():
            by_gid.setdefault(gid, {})[a] = g
    poss = lambda g: (g["fga"] or 0) - (g["oreb"] or 0) + (g["tov"] or 0) + 0.44 * (g["fta"] or 0)
    pos_pts = {}
    for (d, gid, pp), v in per_game_pos.items():
        pos_pts.setdefault((d, gid), {})[pp] = v
    opp_rank = {}
    dzone_n = {}  # FG% e frequência concedidos por zona nos últimos n jogos
    print("Tipos de lançamento por dia (com cache)…")

    def ask_day(d):
        day = f"{d[5:7]}/{d[8:10]}/{d[:4]}"
        return [{r.get("TEAM_ABBREVIATION") or abbr_by_id.get(r["TEAM_ID"]): r
                 for r in rows(call(leaguedashoppptshot.LeagueDashOppPtShot, season=season, general_range_nullable=gr,
                                    per_mode_simple="Totals", date_from_nullable=day, date_to_nullable=day))} for gr in SHOTS]
    tcache = tipos_dia.update(tipos_dia.load(), team_games, ask_day)
    tipos_dia.save(tcache)
    arx = {}  # valores brutos para os Archetypes (AST% concedido, DefRtg), por janela
    for n in (0, 5, 10, 15):
        vals = {k: {} for k in ("defrtg", "ast", "fg3a", "fta", "pace", "G", "F", "C", "paint", "rG", "rF", "rC", "miss", "orebp", "drebp", "rall", "orall", "drall", "aG", "aF", "aC", "tG", "tF", "tC", "astp")}
        for a, gs in team_games.items():
            gl = sorted(gs.values(), key=lambda g: g["date"])
            gl = gl[-n:] if n else gl
            opps = [o for g in gl for t, o in by_gid[g["id"]].items() if t != a]
            if not opps:
                continue
            k = len(opps)
            pa = sum(poss(o) + poss(g) for g, o in zip(gl, opps)) / 2 or 1
            vals["defrtg"][a] = 100 * sum(o["pts"] for o in opps) / pa
            vals["pace"][a] = pa / k
            for f in ("ast", "fg3a", "fta"):
                vals[f][a] = sum(o[f] or 0 for o in opps) / k
            # AST% concedido = cestos do adversário que foram assistidos (Σ assistências / Σ cestos)
            fgm_o = sum(o.get("fgm") or 0 for o in opps)
            ax = arx.setdefault(str(n), {}).setdefault(a, {})
            ax["drtg"] = round(vals["defrtg"][a], 2)
            ax["opts"] = round(sum(o["pts"] for o in opps) / k, 1)  # pontos sofridos por jogo
            ax["oast"] = round(vals["ast"][a], 1)  # assistências concedidas por jogo
            if fgm_o:
                vals["astp"][a] = sum(o["ast"] or 0 for o in opps) / fgm_o
                ax["astp"] = round(100 * vals["astp"][a], 2)
            for pp in "GFC":
                vals[pp][a] = sum(pos_pts.get((a, g["id"]), {}).get(pp, 0) for g in gl) / len(gl)
                vals["r" + pp][a] = sum(reb_pos.get((a, g["id"], pp), 0) for g in gl) / len(gl)
                vals["a" + pp][a] = sum(ast_pos.get((a, g["id"], pp), 0) for g in gl) / len(gl)
                vals["t" + pp][a] = sum(tpa_pos.get((a, g["id"], pp), 0) for g in gl) / len(gl)
            # ressaltos (#30 = melhor para o jogador que os enfrenta):
            # miss = lançamentos falhados pela própria equipa (ressaltos defensivos disponíveis);
            # orebp/drebp = OREB%/DREB% da equipa, negativos para que quem vai menos ao ressalto fique em #30
            if all(g.get("fgm") is not None and g.get("dreb") is not None for g in gl) and all(o.get("dreb") is not None for o in opps):
                vals["miss"][a] = sum((g["fga"] or 0) - (g["fgm"] or 0) for g in gl) / len(gl)
                orb, drb = sum(g["oreb"] or 0 for g in gl), sum(g["dreb"] or 0 for g in gl)
                o_orb, o_drb = sum(o["oreb"] or 0 for o in opps), sum(o["dreb"] or 0 for o in opps)
                if orb + o_drb:
                    vals["orebp"][a] = -orb / (orb + o_drb)
                if drb + o_orb:
                    vals["drebp"][a] = -drb / (drb + o_orb)
                # ressaltos concedidos por jogo: que os adversários apanham contra esta equipa (total, ofensivos, defensivos)
                vals["rall"][a] = (o_orb + o_drb) / len(gl)
                vals["orall"][a] = o_orb / len(gl)
                vals["drall"][a] = o_drb / len(gl)
                ax["rall"], ax["orall"], ax["drall"] = round(vals["rall"][a], 1), round(vals["orall"][a], 1), round(vals["drall"][a], 1)
        try:
            for r in rows(call(leaguedashteamstats.LeagueDashTeamStats, season=season, measure_type_detailed_defense="Misc",
                               last_n_games=n, per_mode_detailed="PerGame")):
                a = abbr_by_id.get(r.get("TEAM_ID"))
                if a and r.get("OPP_PTS_PAINT") is not None:
                    vals["paint"][a] = r["OPP_PTS_PAINT"]
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: pontos no garrafão (L{n}) indisponíveis: {e}", file=sys.stderr)
        if n:  # zonas (FG% concedido) e tipos de lançamento nos últimos n jogos
            try:
                tzn = shot_loc_rows(call(leaguedashteamshotlocations.LeagueDashTeamShotLocations, season=season,
                    distance_range="By Zone", measure_type_simple="Opponent", per_mode_detailed="Totals", last_n_games=n),
                    ["TEAM_ID", "TEAM_NAME"])
                for i, z in enumerate(ZONES):
                    vals[f"z{i}"] = {abbr_by_id.get(r["TEAM_ID"]): 100 * r["z"][z]["fgm"] / r["z"][z]["fga"]
                                     for r in tzn if r["z"][z]["fga"] and abbr_by_id.get(r["TEAM_ID"])}
                for r in tzn:
                    a = abbr_by_id.get(r["TEAM_ID"])
                    tot = sum(r["z"][z]["fga"] for z in ZONES) or 1
                    if a:
                        gp = max(1, min(n, len(team_games.get(a, {}))))
                        dzone_n.setdefault(a, {})[str(n)] = [{"fg": round(100 * r["z"][z]["fgm"] / r["z"][z]["fga"], 1) if r["z"][z]["fga"] else None,
                                                              "f": round(100 * r["z"][z]["fga"] / tot),
                                                              "m": round(r["z"][z]["fgm"] / gp, 2)} for z in ZONES]
            except (Exception, SystemExit) as e:  # noqa: BLE001
                print(f"  Aviso: zonas (L{n}) indisponíveis: {e}", file=sys.stderr)
            # tipos de lançamento: somados por nós, jogo a jogo; a NBA só serve para o que ainda falta (equipas sem jogos que cheguem e a divisão 2/3)
            own = tipos_dia.window(tcache, team_games, n)
            full = len(own) == len(team_games) and all("f2" in x for v in own.values() for x in v)
            for i, gr in enumerate(SHOTS):
                try:
                    vals[f"sh{i}"] = {}
                    for r in [] if full else rows(call(leaguedashoppptshot.LeagueDashOppPtShot, season=season, general_range_nullable=gr,
                                       per_mode_simple="Totals", last_n_games_nullable=n)):
                        a = r.get("TEAM_ABBREVIATION") or abbr_by_id.get(r["TEAM_ID"])
                        if a:
                            vals[f"sh{i}"][a] = 100 * (r["FGA_FREQUENCY"] or 0)
                            gp = max(1, r.get("GP") or min(n, len(team_games.get(a, {}))))  # jogos que a NBA já contou aqui: os últimos podem ainda faltar
                            shx.setdefault(str(n), {}).setdefault(a, [None] * len(SHOTS))[i] = {
                                "m": round((r["FGM"] or 0) / gp, 2), "fg": round(100 * (r["FG_PCT"] or 0), 1),
                                "f": round(100 * (r["FGA_FREQUENCY"] or 0), 1),
                                "p": round((2 * (r["FGM"] or 0) + (r.get("FG3M") or 0)) / gp, 3),
                                "f2": _fq(r, "FG2A_FREQUENCY"), "f3": _fq(r, "FG3A_FREQUENCY")}
                except (Exception, SystemExit) as e:  # noqa: BLE001
                    print(f"  Aviso: '{gr}' (L{n}) indisponível: {e}", file=sys.stderr)
                for a, v in own.items():
                    base = shx.setdefault(str(n), {}).setdefault(a, [None] * len(SHOTS))
                    base[i] = {"f2": None, "f3": None, **(base[i] or {}), **v[i]}
                    vals[f"sh{i}"][a] = v[i]["f"]
        for f, v in vals.items():
            for a, rk in rank_asc(v).items():
                opp_rank.setdefault(a, {}).setdefault(str(n), {})[f] = rk

    shot_rank = {a: [0] * len(SHOTS) for a in tshot}
    for i in range(len(SHOTS)):
        for a, rk in rank_asc({a: v[i] for a, v in tshot.items()}).items():
            shot_rank[a][i] = rk

    print("Assistências potenciais (por dia, com cache)…")
    try:
        with open(PA_CACHE) as f:
            pa_cache = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pa_cache = {}
    recent = (now.astimezone(ET) - timedelta(days=2)).date().isoformat()
    for d in sorted({g["date"] for gs in team_games.values() for g in gs.values()}):
        if d in pa_cache and d < recent:
            continue
        y, m, dd = d.split("-")
        try:
            got = {}
            for r in rows(call(leaguedashptstats.LeagueDashPtStats, season=season, pt_measure_type="Passing",
                               player_or_team="Player", per_mode_simple="Totals",
                               date_from_nullable=f"{m}/{dd}/{y}", date_to_nullable=f"{m}/{dd}/{y}")):
                v = r.get("POTENTIAL_AST", r.get("POT_AST"))
                if r.get("PLAYER_ID") is not None and v is not None:
                    got[str(r["PLAYER_ID"])] = [v, r.get("PASSES_MADE")]
            pa_cache[d] = got
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: assistências potenciais de {d} indisponíveis: {e}", file=sys.stderr)
    with open(PA_CACHE, "w") as f:
        json.dump(pa_cache, f, separators=(",", ":"))
    for pl in players.values():
        for gid, row in pl["rows"].items():
            tg = team_games.get(pl["team"], {}).get(gid)
            d = tg["date"] if tg else None
            if d is None:
                for gs in team_games.values():
                    if gid in gs:
                        d = gs[gid]["date"]
                        break
            v = pa_cache.get(d, {}).get(str(pl["id"]))
            if isinstance(v, list):
                row["pa"] = v[0]
                if v[1] is not None:
                    row["pm"] = v[1]
            elif v is not None:
                row["pa"] = v

    print("Rebound chances (por dia, com cache)…")
    try:
        with open(RC_CACHE) as f:
            rc_cache = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        rc_cache = {}
    for d in sorted({g["date"] for gs in team_games.values() for g in gs.values()}):
        if d in rc_cache and d < recent:
            continue
        y, m, dd = d.split("-")
        try:
            got = {}
            for r in rows(call(leaguedashptstats.LeagueDashPtStats, season=season, pt_measure_type="Rebounding",
                               player_or_team="Player", per_mode_simple="Totals",
                               date_from_nullable=f"{m}/{dd}/{y}", date_to_nullable=f"{m}/{dd}/{y}")):
                v = r.get("REB_CHANCES")
                if v is None and r.get("OREB_CHANCES") is not None:
                    v = (r.get("OREB_CHANCES") or 0) + (r.get("DREB_CHANCES") or 0)
                if r.get("PLAYER_ID") is not None and v is not None:
                    got[str(r["PLAYER_ID"])] = v
            rc_cache[d] = got
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: rebound chances de {d} indisponíveis: {e}", file=sys.stderr)
    with open(RC_CACHE, "w") as f:
        json.dump(rc_cache, f, separators=(",", ":"))
    gdate = {gid: g["date"] for gs in team_games.values() for gid, g in gs.items()}
    for pl in players.values():
        for gid, row in pl["rows"].items():
            v = rc_cache.get(gdate.get(gid), {}).get(str(pl["id"]))
            if v is not None:
                row["rc"] = round(v)

    # ---- época passada (só game logs) para os jogadores das equipas de hoje ----
    prev_rows = {}
    ptl, prev_plog = {}, []
    try:
        y0 = int(season[:4]) - 1
        prev_season = f"{y0}-{(y0 + 1) % 100:02d}"
        print("Época passada", prev_season, "…")
        ptl = {}
        for r in rows(call(leaguegamelog.LeagueGameLog, season=prev_season, player_or_team_abbreviation="T")):
            ptl[(r["TEAM_ABBREVIATION"], r["GAME_ID"])] = r
        prev_plog = rows(call(leaguegamelog.LeagueGameLog, season=prev_season, player_or_team_abbreviation="P"))
        pq1 = q1_logs(prev_season)
        for r in prev_plog:
            mins = float(r["MIN"] or 0)
            tg = ptl.get((r["TEAM_ABBREVIATION"], r["GAME_ID"]))
            if mins <= 0 or not tg:
                continue
            den = mins * ((tg["FGA"] or 1) + 0.44 * (tg["FTA"] or 0) + (tg["TOV"] or 0))
            usg = 100 * (r["FGA"] + 0.44 * r["FTA"] + r["TOV"]) * (float(tg["MIN"] or 240) / 5) / den if den else 0
            m = r["MATCHUP"]
            prev_rows.setdefault(r["PLAYER_ID"], []).append([r["GAME_DATE"][:10], m.split(" ")[-1], 1 if " vs. " in m else 0,
                int(tg["PLUS_MINUS"] or 0), round(mins), r["PTS"], r["REB"], r["AST"], r["FG3M"], r["FG3A"], r["FGM"], r["FGA"],
                r["FTM"], r["FTA"], r["PF"], round(usg, 1), r["TEAM_ABBREVIATION"], pq1.get((r["PLAYER_ID"], r["GAME_ID"])), r["OREB"]])
        for v in prev_rows.values():
            v.sort(key=lambda x: x[0])
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print(f"  Aviso: época passada indisponível: {e}", file=sys.stderr)

    # ---- zonas de assistência (play-by-play) ----
    paz, daz = {}, {}
    try:
        AG = assists_by_zone(season, plog, team_games)
        # calibrar o lado dos cantos: o código 3/4 é o lado esquerdo ou direito do NBA.com?
        tzoff = {abbr_by_id.get(r["TEAM_ID"]): r for r in tz}  # cestos que cada equipa sofre (NBA.com)
        flip = False
        try:
            # comparar com os cantos concedidos: cestos assistidos de canto que cada defesa sofre
            dc = {}
            for gid, recs in AG.items():
                for t, pid, z, x in recs:
                    tg = team_games.get(t, {}).get(gid)
                    if tg and z in (3, 4):
                        d = dc.setdefault(tg["opp"], [0, 0]); d[z - 3] += 1
            def corr(a, b):
                n = len(a); ma, mb = sum(a) / n, sum(b) / n
                sa = sum((x - ma) ** 2 for x in a) ** .5; sb = sum((y - mb) ** 2 for y in b) ** .5
                return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else 0
            ts = [t for t in dc if t in tzoff]
            if len(ts) > 10:
                off3 = [dc[t][0] for t in ts]
                LC = [tzoff[t]["z"]["Left Corner 3"]["fgm"] for t in ts]
                RC = [tzoff[t]["z"]["Right Corner 3"]["fgm"] for t in ts]
                flip = corr(off3, RC) > corr(off3, LC)
                print(f"  cantos: código 3 ~ esquerdo {corr(off3, LC):.2f} / direito {corr(off3, RC):.2f} -> {'trocar' if flip else 'manter'}")
        except Exception as e:  # noqa: BLE001
            print(f"  Aviso: calibração dos cantos: {e}", file=sys.stderr)
        zmap = {0: 0, 1: 1, 2: 2, 3: 4 if flip else 3, 4: 3 if flip else 4, 5: 5}
        tdat = {a: sorted(v.values(), key=lambda g: g["date"]) for a, v in team_games.items()}
        by_p, by_d = {}, {}
        for gid, recs in AG.items():
            for t, pid, z, x in recs:
                tg = team_games.get(t, {}).get(gid)
                if not tg:
                    continue
                by_p.setdefault(pid, {}).setdefault(gid, [0] * 6)[zmap[z]] += 1
                by_d.setdefault(tg["opp"], {}).setdefault(gid, [0] * 6)[zmap[z]] += 1
        for pid, gm in by_p.items():
            pl = players.get(pid)
            order = sorted(gm, key=lambda g: (team_games.get(pl["team"], {}).get(g) or {"date": g})["date"] if pl else g)
            out = {}
            for n in (0, 5, 10):
                sel = order[-n:] if n else order
                tot = [sum(gm[g][i] for g in sel) for i in range(6)]
                s = sum(tot)
                if s:
                    out[str(n)] = [round(100 * v / s) for v in tot]
            out["n"] = sum(sum(v) for v in gm.values())
            paz[pid] = out
        for n in (0, 5, 10):
            vals = {}
            for a, gl_ in tdat.items():
                sel = [g["id"] for g in (gl_[-n:] if n else gl_)]
                if not sel:
                    continue
                gm = by_d.get(a, {})
                vals[a] = [sum((gm.get(g) or [0] * 6)[i] for g in sel) / len(sel) for i in range(6)]
            for i in range(6):
                for a, rk in rank_asc({a: v[i] for a, v in vals.items()}).items():
                    daz.setdefault(a, {}).setdefault(str(n), [None] * 6)[i] = {"m": round(vals[a][i], 2), "r": rk}
    except Exception as e:  # noqa: BLE001
        print(f"  Aviso: zonas de assistência indisponíveis: {e}", file=sys.stderr)

    # ---- montar o ficheiro só com as equipas que jogam hoje ----
    teams_out = {}
    for a in sorted(playing):
        tg = sorted(team_games.get(a, {}).values(), key=lambda g: g["date"])
        roster = [p for p in players.values() if p["team"] == a]
        roster.sort(key=lambda p: -sum(r["min"] for r in p["rows"].values()) / max(1, len(tg)))
        roster = [p for p in roster if len(p["rows"]) >= 3][:13]
        gl = []
        for g in tg:
            out_ids = [p["id"] for p in roster if g["id"] not in p["rows"]]
            gl.append({"id": g["id"], "date": g["date"], "opp": g["opp"], "home": g["home"], "margin": g["margin"], "tp": g["pts"],
                       "out": out_ids, "rows": {str(p["id"]): p["rows"][g["id"]] for p in roster if g["id"] in p["rows"]}})
        teams_out[a] = {
            "name": names.get(a, a),
            "players": [{"id": p["id"], "name": p["name"], "key": norm(p["name"]), "pos": p["pos"],
                         "zone": pzone.get(p["id"], [{"f": 0, "fg": 0}] * 6),
                         "zl": pzone_n.get(p["id"], {}), "az": paz.get(p["id"], {}),
                         "shot": pshot.get(p["id"], [{"f": 0, "fg": 0}] * 3),
                         "pt": {**ppts.get(p["id"], {}),
                                "FT": round(sum(r["ftm"] for r in p["rows"].values()) / max(1, len(p["rows"])), 1)},
                         "ptx": pppx.get(p["id"], {}),
                         "prev": prev_rows.get(p["id"], [])}
                        for p in roster],
            "games": gl,
        }

    defense = {a: {"pos": pos_rank.get(a, {"G": 15, "F": 15, "C": 15}),
                   "zone": [{"r": zone_rank.get(a, [15] * 6)[i], "f": round(tfreq.get(a, [0] * 6)[i]),
                             "fg": round(tfg.get(a, [0] * 6)[i], 1), "fr": fg_rank.get(a, [15] * 6)[i],
                             "m": round(tfgm.get(a, [0] * 6)[i], 2)} for i in range(6)],
                   "shot": [{"r": shot_rank.get(a, [15] * 3)[i], "f": round(tshot.get(a, [0] * 3)[i])} for i in range(3)],
                   "pt": tppp.get(a, {}), "ptv": tpppv.get(a, {}), "opp": opp_rank.get(a, {}), "posv": posv.get(a, {}),
                   "zl": dzone_n.get(a, {}), "az": daz.get(a, {}),
                   "shx": {k: v[a] for k, v in shx.items() if a in v}, "ptx": tptx.get(a, {}),
                   "arx": {k: v[a] for k, v in arx.items() if a in v}}
               for a in set(tfreq) | set(tshot) | set(tppp)}

    # Jogadores semelhantes: o que os adversários fizeram contra cada equipa que joga hoje.
    vs_out = {a: sorted(vs_rows.get(a, []), key=lambda x: x[0], reverse=True) for a in playing}
    avg = {}
    for pid in {x[2] for v in vs_out.values() for x in v}:
        rs = list(players[pid]["rows"].values())
        avg[str(pid)] = {k: round(sum(x[k] for x in rs) / len(rs), 1) for k in ("min", "pts", "reb", "ast", "tpm", "usg")}

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # ---- liga inteira (para o modelo de projeção): jogos de todos os jogadores, esta época e a passada ----
    try:
        def lg_players(pl):
            out = []
            for r in pl:
                mins = float(r["MIN"] or 0)
                if mins <= 0:
                    continue
                m = r["MATCHUP"]
                out.append([r["GAME_ID"], r["GAME_DATE"][:10], r["TEAM_ABBREVIATION"], m.split(" ")[-1], 1 if " vs. " in m else 0,
                            r["PLAYER_ID"], round(mins, 1), r["PTS"], r["REB"], r["AST"], r["FG3M"], r["FGA"], r["FTA"]])
            return out

        def lg_teams(tl):
            out = []
            for r in tl:
                m = r["MATCHUP"]
                ps = (r["FGA"] or 0) - (r["OREB"] or 0) + (r["TOV"] or 0) + 0.44 * (r["FTA"] or 0)
                out.append([r["GAME_ID"], r["GAME_DATE"][:10], r["TEAM_ABBREVIATION"], m.split(" ")[-1], 1 if " vs. " in m else 0,
                            r["PTS"], round(ps, 1)])
            return out
        pnames = {r["PLAYER_ID"]: r["PLAYER_NAME"] for r in list(prev_plog) + list(plog)}
        league = {"cols_p": ["gid", "date", "team", "opp", "home", "pid", "min", "pts", "reb", "ast", "tpm", "fga", "fta"],
                  "cols_t": ["gid", "date", "team", "opp", "home", "pts", "poss"],
                  "pos": {str(k): v for k, v in pos.items()}, "names": {str(k): v for k, v in pnames.items()},
                  "cur": {"p": lg_players(plog), "t": lg_teams(tlog)},
                  "prev": {"p": lg_players(prev_plog), "t": lg_teams(ptl.values())}}
        with open(os.path.join(os.path.dirname(OUT), "league.json"), "w") as f:
            json.dump(league, f, separators=(",", ":"))
        # zonas de lançamento de todos os jogadores da liga (época, L5, L10), para comparar e para jogadores de outros dias
        zall = {str(pid): {"n": pnames.get(pid, ""), "t": (players.get(pid) or {}).get("team", ""),
                           "0": [z["f"] for z in zs], **{k: [z["f"] for z in v] for k, v in pzone_n.get(pid, {}).items()}}
                for pid, zs in pzone.items()}
        with open(os.path.join(os.path.dirname(OUT), "zones_all.json"), "w") as f:
            json.dump(zall, f, separators=(",", ":"))
        # on/off das equipas de hoje (formações em campo reconstruídas do play-by-play)
        try:
            SG = json.load(open(os.path.join(os.path.dirname(OUT), "pbp_stints.json"))).get("games", {})
            onoff = {}
            for a in sorted(team_games):
                ids, games_ = {}, []
                for gid, g in sorted(team_games.get(a, {}).items(), key=lambda kv: kv[1]["date"]):
                    st = (SG.get(gid) or {}).get(a)
                    if not st:
                        continue
                    for s in st:
                        for i in s[1]:
                            ids.setdefault(i, len(ids))
                        for i in s[2]:
                            ids.setdefault(int(i), len(ids))
                    games_.append([gid, g["date"], g["opp"], [[s[0], sum(1 << ids[i] for i in s[1]),
                                                               {str(ids[int(k)]): v for k, v in s[2].items()}, s[3]] for s in st]])
                inv = sorted(ids, key=lambda i: ids[i])
                onoff[a] = {"ids": [str(i) for i in inv], "names": [pnames.get(i, "") for i in inv], "games": games_,
                            "mins": {str(i): round(sum(float(r["MIN"] or 0) for r in plog if r["PLAYER_ID"] == i and r["TEAM_ABBREVIATION"] == a), 1) for i in inv}}
            od = os.path.join(os.path.dirname(OUT), "onoff")
            os.makedirs(od, exist_ok=True)
            for a, v in onoff.items():  # um ficheiro por equipa (as 30), carregado só quando é escolhida
                with open(os.path.join(od, f"{a}.json"), "w") as f:
                    json.dump(v, f, separators=(",", ":"))
            with open(os.path.join(od, "index.json"), "w") as f:
                json.dump(sorted(onoff), f)
        except Exception as e:  # noqa: BLE001
            print(f"  Aviso: onoff.json não gravado: {e}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print(f"  Aviso: league.json não gravado: {e}", file=sys.stderr)
    with open(OUT, "w") as f:
        json.dump({"updated": now.isoformat(), "season": season, "games": games_today, "teams": teams_out,
                   "defense": defense, "vs": vs_out, "avg": avg}, f, separators=(",", ":"))
    print(f"OK: {len(games_today)} jogos, {sum(len(t['players']) for t in teams_out.values())} jogadores.")


if __name__ == "__main__":
    main()
