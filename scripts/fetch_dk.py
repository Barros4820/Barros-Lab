"""Linhas de props da DraftKings (via SharpAPI, plano grátis) -> data/dk.json. Só para a lista "Consenso", EM TESTE.

Corre depois da 22bet e só pede alguma coisa se ela acabou de ser recolhida (no máximo 8 vezes por dia).
Não gasta pedidos da OddsPapi nem mexe nas linhas da FanDuel. Precisa de SHARPAPI_KEY (Secrets). Nunca grava a chave.
"""
import json, os, sys, time
from datetime import datetime, timedelta, timezone

import requests

from fetch_lines import API, DATA, load, market, norm, price

OUT, BOOKS = os.path.join(DATA, "dk.json"), os.path.join(DATA, "books.json")
FRESH, PAGES, LIMIT = 12, 45, 300  # min desde a 22bet; máximo de páginas; segundos no total
# nomes exatos: a DraftKings também manda props de dois jogadores somados (combo, each, either, h2h), que não servem
TYPES = {"player_points", "player_rebounds", "player_assists", "player_made_threes", "player_points_+_rebounds", "player_points_+_assists",
         "player_rebounds_+_assists", "player_points_+_rebounds_+_assists"}


def recent(books, now):
    """A 22bet foi recolhida nesta mesma corrida?"""
    try:
        at = datetime.fromisoformat(books["books"]["22bet"]["at"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    return timedelta(0) <= now - at + timedelta(minutes=1) <= timedelta(minutes=FRESH)


def fetch(key):
    """Todas as páginas, ou None se não vier completo (mais vale não ter do que ter metade)."""
    items, cursor, t0 = [], None, time.monotonic()
    for _ in range(PAGES):
        if time.monotonic() - t0 > LIMIT:
            return None
        p = {"league": "nba", "sportsbook": "draftkings", "is_live": "false", "market": "props", "is_main_line": "true", "limit": 200}
        if cursor:
            p["cursor"] = cursor
        r = requests.get(API, params=p, headers={"X-API-Key": key}, timeout=30)
        if r.status_code == 429:
            try:
                time.sleep(min(60, int(r.headers.get("Retry-After", 30))))
            except ValueError:
                time.sleep(30)
            continue
        r.raise_for_status()
        body = r.json()
        items += body.get("data") or []
        pg = body.get("pagination") or {}
        cursor = pg.get("next_cursor") or pg.get("cursor")
        if not cursor or not pg.get("has_more", True):
            return items
        time.sleep(5.5)  # plano grátis: 12 pedidos por minuto
    return None


def parse(items):
    """-> {'jogador|mercado': {'start', 'ls': {linha: [over, under]}}}, só linhas com os dois lados."""
    out = {}
    for o in items:
        side = str(o.get("selection_type") or o.get("selection") or "").lower()
        if o.get("market_type") not in TYPES or side not in ("over", "under") or o.get("line") is None or not o.get("player_name") or o.get("is_active") is False:
            continue
        mk, pr = market(o["market_type"], o.get("market_segment")), price(o)
        if not mk or mk.startswith("q1") or pr is None or not o.get("event_start_time"):
            continue
        k = f'{norm(o["player_name"])}|{mk}'
        x = out.setdefault(k, {"start": o["event_start_time"], "ls": {}})
        if x["start"] != o["event_start_time"]:
            if x["start"] < o["event_start_time"]:
                continue  # dois jogos do mesmo jogador: fica o primeiro
            x = out[k] = {"start": o["event_start_time"], "ls": {}}
        x["ls"].setdefault(f'{float(o["line"]):g}', [None, None])[side == "under"] = pr
    for k in list(out):
        out[k]["ls"] = {l: v for l, v in out[k]["ls"].items() if None not in v}
        if not out[k]["ls"]:
            del out[k]
    return out


def main():
    now = datetime.now(timezone.utc)
    if not recent(load(BOOKS, {}), now):
        print("DraftKings: a 22bet não foi recolhida agora, não é preciso.")
        return
    key = os.environ.get("SHARPAPI_KEY")
    if not key:
        sys.exit("Falta SHARPAPI_KEY.")
    items = fetch(key)
    props = parse(items) if items else {}
    if not props:
        print("DraftKings: sem linhas ou resposta incompleta; fica a recolha anterior.")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(timespec="minutes"), "props": props}, f, separators=(",", ":"))
    print(f"DraftKings: {len(items)} registos, {len(props)} linhas com over e under.")


if __name__ == "__main__":
    main()
