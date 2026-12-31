"""Lesões -> data/injuries.json: o estado vem do relatório oficial da NBA; a ESPN dá o texto e as equipas que o relatório ainda não tem.

A ESPN deixa muitas vezes o "Out" do jogo anterior (15–30 dez 2026, 1 h antes dos jogos: 16 dos 420 "Out" jogaram; no relatório, 0 em 451).
Sem relatório novo (falha, ou computador sem pypdf) reutiliza o último, guardado em "nba". Se a ESPN falhar, mantém o ficheiro anterior.
"""
import json, os, re, sys, unicodedata
from datetime import datetime, timedelta, timezone

import requests

import relatorio_nba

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


def oficial(now):
    """Último relatório da NBA: o de agora ou, se falhar, o guardado (até 6 horas)."""
    try:
        r = relatorio_nba.recolher(now)
        if r and r["d"]:
            return r
        print("Relatório da NBA: nenhum disponível.", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print("Relatório da NBA indisponível:", repr(e)[:200], file=sys.stderr)
    try:
        with open(OUT, encoding="utf-8") as f:
            r = json.load(f).get("nba")
        if r and now - datetime.fromisoformat(r["at"]) < timedelta(hours=6):
            return r
    except (OSError, ValueError):
        pass
    return None


def juntar(players, rel, now):
    """O relatório manda no estado do próximo jogo de cada equipa que já o entregou."""
    hoje = (now.astimezone(relatorio_nba.NY) - timedelta(hours=3)).strftime("%Y-%m-%d")  # até às 3h de Nova Iorque ainda conta a noite anterior
    feitas = set()
    for d in sorted(rel["d"]):
        if d < hoje:
            continue
        for eq, js in rel["d"][d].items():
            if eq in feitas:
                continue
            feitas.add(eq)  # só o próximo jogo, mesmo que ainda não esteja entregue
            if js is None:
                continue
            lista = {norm(n): (n, e, m) for n, e, m in js}
            for k in [k for k, v in players.items() if v["team"] == eq and k not in lista and not re.search("out", v["status"], re.I)]:
                del players[k]  # a equipa entregou o relatório e ele não está lá: não tem limitação
            for k, (n, e, m) in lista.items():
                v = players.get(k)
                if e == "Available":  # vai jogar: sai da lista
                    players.pop(k, None)
                elif e == "Out":
                    if v:
                        v.update(status="Out", team=eq)
                    elif not m.startswith("G League"):  # os two-way que estão na G League não entram
                        players[k] = {"name": n, "status": "Out", "detail": m, "team": eq, "img": ""}
                else:  # o texto da ESPN pode ser do jogo anterior, e a página lê-o: fica o motivo oficial
                    players[k] = {"name": v["name"] if v else n, "status": e, "detail": m, "team": eq, "img": v["img"] if v else ""}
    return players


def main():
    try:
        r = requests.get(URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        print("Lesões indisponíveis:", e, file=sys.stderr)
        return
    players = {}
    team_of = {}
    for tm in (data.get("injuries") or []) if isinstance(data, dict) else []:
        for it in tm.get("injuries") or []:
            team_of[id(it)] = tm.get("displayName") or ""
    for it in walk(data):
        a = it.get("athlete") or {}
        name = a.get("displayName") or a.get("fullName")
        status = it.get("status")
        if isinstance(status, dict):
            status = status.get("name") or status.get("type") or status.get("description")
        if not name or not status:
            continue
        detail = it.get("shortComment") or (it.get("details") or {}).get("type") or ""
        img = (a.get("headshot") or {}).get("href") if isinstance(a.get("headshot"), dict) else None
        players[norm(name)] = {"name": name, "status": str(status), "detail": str(detail)[:160],
                               "team": team_of.get(id(it), ""), "img": img or ""}
    if not players:
        print("Relatório de lesões vazio — não altero o ficheiro.", file=sys.stderr)
        return
    now = datetime.now(timezone.utc)
    rel = oficial(now)
    if rel:
        juntar(players, rel, now)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(timespec="minutes"), "players": players, **({"nba": rel} if rel else {})}, f,
                  separators=(",", ":"))
    print(f"OK: {len(players)} jogadores no relatório de lesões; relatório da NBA: {rel['at'] if rel else 'sem'}.")


if __name__ == "__main__":
    main()
