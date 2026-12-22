"""Teste único (branch teste-pinnacle): a chave grátis da SharpAPI traz as props da DraftKings?
Só lê; escreve apenas draftkings.json. Nunca mostra a chave (vai no cabeçalho)."""
import json, os, sys, time
from collections import Counter
from datetime import datetime, timezone
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_lines import API, market, norm, price

KEY, OUT = os.environ.get("SHARPAPI_KEY", ""), "draftkings.json"
agora = lambda: datetime.now(timezone.utc)
limpa = lambda s: str(s).replace(KEY, "***") if KEY else str(s)


def pausa_robo():
    """O robô usa a mesma chave às :00 e :30 (12 pedidos por minuto): não o atrapalhar."""
    while agora().minute % 30 < 4 or agora().minute % 30 > 26:
        time.sleep(10)


def pedir(casas, principal=True):
    """(resumo, registos) com todas as páginas, ao ritmo do plano grátis."""
    items, cursor, t, est, pag, erro = [], None, time.time(), [], 0, None
    for _ in range(25):
        pausa_robo()
        p = {"league": "nba", "sportsbook": casas, "is_live": "false", "market": "props", "limit": 200}
        if principal:
            p["is_main_line"] = "true"
        if cursor:
            p["cursor"] = cursor
        try:
            r = requests.get(API, params=p, headers={"X-API-Key": KEY}, timeout=60); est.append(r.status_code)
            if r.status_code == 429:
                time.sleep(min(60, int(r.headers.get("Retry-After") or 30))); continue
            b = r.json()
        except (requests.RequestException, ValueError) as e:
            erro = type(e).__name__; break
        if r.status_code != 200:
            erro = limpa(json.dumps(b))[:400]; break
        items += b.get("data") or []; pag += 1
        g = b.get("pagination") or {}; cursor = g.get("next_cursor") or g.get("cursor")
        if not cursor or not g.get("has_more", True):
            break
        time.sleep(5.5)
    time.sleep(5.5)
    return {"casas": casas, "estados": dict(Counter(map(str, est))), "paginas": pag, "segundos": round(time.time() - t), "erro": erro, "registos": len(items)}, items


def linhas(items):
    """{casa: {'jogador|mercado': {linha: [over, under]}}}"""
    out = {}
    for o in items:
        mk, l = market(o.get("market_type"), o.get("market_segment")), o.get("line")
        s = str(o.get("selection_type") or o.get("selection") or "").lower()
        if not mk or l is None or s not in ("over", "under") or not o.get("player_name") or o.get("is_active") is False:
            continue
        out.setdefault(str(o.get("sportsbook")), {}).setdefault(f"{norm(o['player_name'])}|{mk}", {}).setdefault(f"{float(l):g}", [None, None])[s == "under"] = price(o)
    return out


def main():
    if not KEY:
        sys.exit("falta SHARPAPI_KEY")
    res = {"em": agora().isoformat(timespec="seconds"), "testes": []}
    for casas in ("draftkings", "fanduel,draftkings"):
        r, it = pedir(casas); L = linhas(it)
        r["por casa"] = {c: {"linhas": len(v), "com over e under": sum(any(None not in x for x in z.values()) for z in v.values()), "jogadores": len({k.split("|")[0] for k in v}), "mercados": dict(Counter(k.split("|")[1] for k in v))} for c, v in L.items()}
        r["tipos"] = dict(Counter(f"{o.get('sportsbook')} | {o.get('market_type')}" for o in it).most_common(40))
        r["linhas"] = L; r["amostra"] = it[:1]
        res["testes"].append(r); print({k: r[k] for k in ("casas", "estados", "paginas", "segundos", "erro", "registos", "por casa")}, flush=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, default=str)


if __name__ == "__main__":
    main()
