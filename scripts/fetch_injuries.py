"""Relatório de lesões da NBA (ESPN) -> data/injuries.json.

Corre com a recolha das linhas (de 15 em 15 minutos). Se falhar, mantém o ficheiro anterior.
"""
import json, os, re, sys, unicodedata
from datetime import datetime, timezone

import requests

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "injuries.json")
URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def norm(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def walk(x):
    """Procura em qualquer nível os registos com atleta e estado."""
    if isinstance(x, dict):
        if "athlete" in x and "status" in x:
            yield x
        for v in x.values():
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)


def main():
    try:
        r = requests.get(URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        print("Lesões indisponíveis:", e, file=sys.stderr)
        return
    players = {}
    for it in walk(data):
        a = it.get("athlete") or {}
        name = a.get("displayName") or a.get("fullName")
        status = it.get("status")
        if isinstance(status, dict):
            status = status.get("name") or status.get("type") or status.get("description")
        if not name or not status:
            continue
        detail = it.get("shortComment") or (it.get("details") or {}).get("type") or ""
        players[norm(name)] = {"name": name, "status": str(status), "detail": str(detail)[:160]}
    if not players:
        print("Relatório de lesões vazio — não altero o ficheiro.", file=sys.stderr)
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "players": players}, f,
                  separators=(",", ":"))
    print(f"OK: {len(players)} jogadores no relatório de lesões.")


if __name__ == "__main__":
    main()
