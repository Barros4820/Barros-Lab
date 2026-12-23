"""Grava as linhas de props da FanDuel (via SharpAPI) em data/lines.json.

Corre de 15 em 15 minutos no GitHub Actions. A primeira vez que uma prop aparece fica
guardada como abertura; quando o jogo começa, a última linha fica como fecho em data/history.json.
Precisa da variável de ambiente SHARPAPI_KEY (guardada nos Secrets do repositório).
"""
import json, os, re, sys, time, unicodedata
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

API = "https://api.sharpapi.io/api/v1/odds"
BOOK = os.environ.get("SPORTSBOOK", "fanduel")
ET = ZoneInfo("America/New_York")
DATA = os.path.join(os.path.dirname(__file__), "..", "data")
LINES, HIST = os.path.join(DATA, "lines.json"), os.path.join(DATA, "history.json")


def norm(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"[^a-z]", "", s)



def price(o):
    """Odd americana da seleção (a SharpAPI pode usar nomes de campo diferentes)."""
    for f in ("odds_american", "american_odds", "price_american", "american", "odds", "price"):
        v = o.get(f)
        if isinstance(v, dict):
            v = v.get("american") or v.get("us")
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if f in ("odds", "price") and 1 < v < 30:  # decimal -> americana
            v = (v - 1) * 100 if v >= 2 else -100 / (v - 1)
        return round(v)
    return None

def market(t, segment):
    """Traduz o market_type da SharpAPI para os mercados da página (jogo inteiro e 1.º período, com prefixo q1)."""
    t = (t or "").lower()
    seg = (segment or "").lower()
    if not t.startswith("player"):
        return None
    q1 = any(x in seg for x in ("1q", "q1", "1st_quarter", "first_quarter", "1st quarter", "first quarter")) or \
        any(x in t for x in ("1q", "_q1", "1st_quarter", "first_quarter"))
    if not q1 and seg and not any(x in seg for x in ("full", "game", "match")):
        return None
    if any(x in t for x in ("half", "_1h", "milestone", "attempt", "double", "triple")) or \
            (not q1 and any(x in t for x in ("first", "quarter"))):
        return None
    base = _base(t)
    return ("q1" + base) if (base and q1) else base


YESNO = {"player_double_double": "dd", "player_triple_double": "td"}  # mercados de sim/não: ficam com linha 0.5 (sim = over)


def _base(t):
    if "three" in t or "3pt" in t or "3_pt" in t:
        return "tpm"
    p, r, a = "point" in t, "rebound" in t, "assist" in t
    if "pra" in t or (p and r and a):
        return "pra"
    if p and r: return "pr"
    if p and a: return "pa"
    if r and a: return "ra"
    if p: return "pts"
    if r: return "reb"
    if a: return "ast"
    return None


def fetch(key):
    items, cursor = [], None
    for page in range(40):
        # só props e só a linha principal: muito menos páginas do que pedir tudo (e não pára a meio)
        params = {"league": "nba", "sportsbook": BOOK, "is_live": "false", "market": "props,point_spread,total_points", "is_main_line": "true", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        r = requests.get(API, params=params, headers={"X-API-Key": key}, timeout=60)
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 30)))
            continue
        r.raise_for_status()
        body = r.json()
        items += body.get("data", [])
        pg = body.get("pagination") or {}
        cursor = pg.get("next_cursor") or pg.get("cursor")
        if not cursor or not pg.get("has_more", True):
            break
        time.sleep(5.5)  # plano grátis: 12 pedidos por minuto
    print(f"{len(items)} registos em {page + 1} páginas.")
    return items


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def fix_starts(props, cand, starts, now):
    """Às vezes a SharpAPI não manda a hora do jogo. Usa a que vier depois, ou a de outra linha do mesmo jogo.
    starts = {jogo: hora}, guardado em lines.json durante uns dias. Uma linha sem hora que só apareceu com o jogo a decorrer é apagada: não é abertura nem fecho."""
    ts = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    for k, x in [*props.items(), *cand.items()]:
        if x.get("start"):
            starts[k.split("|")[0]] = x["start"]
    for k in list(props):
        p, st = props[k], starts.get(k.split("|")[0])
        if not p.get("start") and st:
            p["start"] = st
            if ts(p["open_at"]) >= ts(st):
                del props[k]
    return {e: t for e, t in starts.items() if now - ts(t) < timedelta(days=3)}


def closed_day(k, p, now):
    """Dia do jogo (hora de Nova Iorque) se ele já começou; None se ainda não. Sem hora, vale a data do código (..._2026-12-20_b3), quando esse dia já passou."""
    try:
        start = datetime.fromisoformat(str(p.get("start")).replace("Z", "+00:00"))
        return start.astimezone(ET).date().isoformat() if start <= now else None
    except ValueError:
        m = re.search(r"_(\d{4}-\d\d-\d\d)(?:_|$)", k.split("|")[0])
        return m[1] if m and m[1] < now.astimezone(ET).date().isoformat() else None


def main():
    key = os.environ.get("SHARPAPI_KEY")
    if not key:
        raise SystemExit("Falta SHARPAPI_KEY (Settings → Secrets and variables → Actions).")
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="minutes")
    state = load(LINES, {"props": {}})
    props = state["props"]
    hist = load(HIST, {})

    seen = 0
    types = {}
    sample, cand = {}, {}
    for o in fetch(key):
        mt = str(o.get("market_type", ""))
        tk = f'{mt} | {o.get("market_segment") or "-"}'
        types[tk] = types.get(tk, 0) + 1
        if mt in ("point_spread", "total_points"):
            # linhas do jogo (spread da equipa da casa e total), para os splits de fecho
            seg = str(o.get("market_segment") or "").lower()
            if seg and not any(x in seg for x in ("full", "game", "match")) or o.get("line") is None:
                continue
            sel = str(o.get("selection") or "")
            if mt == "point_spread" and sel != str(o.get("home_team")):
                continue
            if mt == "total_points" and (o.get("selection_type") or sel.lower()) != "over":
                continue
            gk = "spread" if mt == "point_spread" else "total"
            k = f'{o.get("event_id")}|_game|{gk}'
            line = float(o["line"])
            p = props.get(k)
            if not p:
                props[k] = {"name": "_game", "key": "_game", "mk": gk, "home": o.get("home_team"), "away": o.get("away_team"),
                            "start": o.get("event_start_time"), "open": line, "cur": line, "open_at": stamp, "cur_at": stamp,
                            "hist": [[stamp, line]]}
            elif p["cur"] != line:
                p["cur"], p["cur_at"] = line, stamp
                p["hist"] = (p["hist"] + [[stamp, line]])[-40:]
            continue
        if not o.get("is_player_prop") and not str(o.get("market_type", "")).startswith("player"):
            continue
        yn = YESNO.get(mt)
        side = (o.get("selection_type") or str(o.get("selection", "")).lower())
        if yn:
            side = {"yes": "over", "no": "under"}.get(side, side)
        if side not in ("over", "under"):
            continue
        if o.get("is_main_line") is False or (o.get("line") is None and not yn) or o.get("is_active") is False:
            continue
        mk = yn or market(o.get("market_type"), o.get("market_segment"))
        if not mk or not o.get("player_name"):
            continue
        k = f'{o.get("event_id")}|{norm(o["player_name"])}|{mk}'
        line = 0.5 if yn else float(o["line"])
        if not sample:
            sample.update({kk: o[kk] for kk in list(o)[:60]})
        # A SharpAPI pode devolver VÁRIAS linhas "principais" para o mesmo jogador/mercado (escadas e alternativas).
        # Antes ficava a última que aparecesse (ordem ao acaso → a linha oscilava 6.5↔7.5↔9.5 entre recolhas).
        # Agora junta-se tudo e escolhe-se no fim a linha mais equilibrada (over e under perto de 50/50).
        c = cand.setdefault(k, {"name": o["player_name"], "mk": mk, "home": o.get("home_team"),
                                "away": o.get("away_team"), "start": o.get("event_start_time"), "ov": {}, "un": {}})
        c["ov" if side == "over" else "un"][line] = price(o)

    def imp(a):
        return None if a is None else (-a / (-a + 100) if a < 0 else 100 / (a + 100))

    def score(c, ln):  # menor = mais equilibrada
        po, pu = imp(c["ov"].get(ln)), imp(c["un"].get(ln))
        if po is not None and pu is not None:
            return abs(po / (po + pu) - 0.5)
        return 1 + abs((po if po is not None else 0) - 0.5)  # só um lado: pior do que qualquer linha com os dois

    multi = 0
    for k, c in cand.items():
        lines = set(c["ov"])
        if not lines:
            continue
        if len(lines) > 1:
            multi += 1
        best = min(lines, key=lambda ln: (score(c, ln), ln))
        prev = (props.get(k) or {}).get("cur")
        if prev in lines and prev != best and score(c, prev) <= score(c, best) + 0.03:
            best = prev  # empate técnico: mantém a linha anterior para não oscilar
        seen += 1
        p = props.get(k)
        if not p:
            props[k] = {"name": c["name"], "key": norm(c["name"]), "mk": c["mk"], "home": c["home"], "away": c["away"],
                        "start": c["start"], "open": best, "cur": best, "open_at": stamp, "cur_at": stamp, "hist": [[stamp, best]]}
        elif p["cur"] != best:
            p["cur"], p["cur_at"] = best, stamp
            p["hist"] = (p["hist"] + [[stamp, best]])[-40:]
        props[k]["o"] = c["ov"].get(best)
        props[k]["u"] = c["un"].get(best)  # None se não houver under nesta linha (antes ficava o under antigo)
        if not p:  # odds da abertura, para se poder calcular o lucro de quem entrasse logo
            props[k]["oo"], props[k]["ou"] = props[k]["o"], props[k]["u"]
    try:  # registo dos tipos de mercado devolvidos (para descobrir os do 1.º período)
        with open(os.path.join(os.path.dirname(LINES), "markets_seen.json"), "w") as f:
            json.dump({"at": stamp, "types": dict(sorted(types.items())), "varias_linhas": multi, "sample": sample}, f, indent=1, default=str)
    except OSError:
        pass

    # Jogos que já começaram: a última linha passa a ser o fecho.
    starts = fix_starts(props, cand, state.get("starts") or {}, now)
    for k in list(props):
        p = props[k]
        d = closed_day(k, p, now)
        if d:
            if p["key"] == "_game":
                hist.setdefault("_games", {}).setdefault(f'{p["away"]}|{p["home"]}', {}).setdefault(d, {})[p["mk"]] = [p["open"], p["cur"]]
            else:
                D = hist.setdefault(p["key"], {}).setdefault(p["mk"], {})
                if p.get("start") or d not in D:  # sem hora, não substitui um fecho que já lá esteja
                    D[d] = [p["open"], p["cur"], p.get("o"), p.get("u"), p.get("oo"), p.get("ou")]  # + odds de fecho e de abertura (over, under)
            del props[k]

    os.makedirs(DATA, exist_ok=True)
    with open(LINES, "w") as f:
        json.dump({"updated": stamp, "book": BOOK, "starts": starts, "props": props}, f, separators=(",", ":"))
    with open(HIST, "w") as f:
        json.dump(hist, f, separators=(",", ":"))
    print(f"OK: {seen} linhas lidas, {len(props)} props abertas.")


if __name__ == "__main__":
    main()
