"""Cincos iniciais publicados pela NBA (primeiro "Expected", depois "Confirmed") -> data/cincos/AAAA-MM-DD.json (dia do jogo, hora de Nova Iorque).

A NBA troca o esperado pelo confirmado, por isso guarda-se cada mudança. Serve para medir quanto acertam os esperados antes de entrarem no modelo;
na página só mostra "banco" ou "titular". Formato: {d, at, g: {jogo: {equipa: [[hora UTC, "E" ou "C", estado do jogo (1 por começar, 2 a decorrer, 3 fim), [5 ids]], ...]}}}
Com --reserva só recolhe se o ficheiro tiver mais de 40 min (computador de casa, para o caso de a NBA bloquear o GitHub).
"""
import json, os, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

PASTA = os.path.join(os.path.dirname(__file__), "..", "data", "cincos")
URL = "https://stats.nba.com/js/data/leaders/00_daily_lineups_{}.json"


def juntar(db, feed, agora):
    """Acrescenta a db os cincos completos que mudaram; devolve quantos."""
    n = 0
    for g in feed.get("games") or []:
        for lado in ("awayTeam", "homeTeam"):
            t = g.get(lado) or {}
            c = [p for p in t.get("players") or [] if p.get("position")]
            if len(c) != 5 or not t.get("teamAbbreviation"):
                continue
            novo = ["C" if all(p.get("lineupStatus") == "Confirmed" for p in c) else "E", sorted(p["personId"] for p in c)]
            v = db["g"].setdefault(g["gameId"], {}).setdefault(t["teamAbbreviation"], [])
            if not v or [v[-1][1], v[-1][3]] != novo:
                v.append([agora, novo[0], g.get("gameStatus"), novo[1]])
                n += 1
    return n


def main():
    now = datetime.now(timezone.utc)
    d = now.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    f = os.path.join(PASTA, d + ".json")
    db = {"d": d, "at": None, "g": {}}
    if os.path.exists(f):
        with open(f, encoding="utf-8") as h:
            db = json.load(h)
    if "--reserva" in sys.argv and db.get("at") and (now - datetime.fromisoformat(db["at"])).total_seconds() < 40 * 60:
        return
    r = requests.get(URL.format(d.replace("-", "")), headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.nba.com/"}, timeout=20)
    if r.status_code == 404:
        print("Cincos: ainda nada para", d)
        return
    r.raise_for_status()
    n = juntar(db, r.json(), now.strftime("%Y-%m-%dT%H:%MZ"))
    if not db["g"]:
        print("Cincos: nenhum publicado para", d)
        return
    db["at"] = now.isoformat(timespec="seconds")
    os.makedirs(PASTA, exist_ok=True)
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        json.dump(db, h, separators=(",", ":"))
    os.replace(f + ".tmp", f)
    print(f"Cincos {d}: {n} mudanças, {len(db['g'])} jogos")


if __name__ == "__main__":
    main()
