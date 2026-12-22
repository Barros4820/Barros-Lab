"""Teste único: o histórico grátis da OddsPapi traz props de jogadores da Pinnacle e da DraftKings?
Gasta 1 pedido do plano (lista de jogos). O histórico não conta. Não altera dados do site: escreve só pinnacle_teste.json."""
import json, os, sys, time
from collections import Counter
from datetime import datetime, timedelta, timezone
import requests

API, KEY = "https://api.oddspapi.io/v4", os.environ.get("ODDSPAPI_KEY", "")
CASAS, OUT = ["pinnacle", "draftkings", "22bet"], "pinnacle_teste.json"
limpa = lambda s: str(s).replace(KEY, "***") if KEY else str(s)


def get(path, **p):
    """(estado, corpo); nunca mostra o endereço, porque leva a chave."""
    try:
        r = requests.get(f"{API}/{path}", params={**p, "apiKey": KEY}, timeout=60)
    except requests.RequestException as e:
        return 0, {"erro": type(e).__name__}
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {"erro": "resposta sem JSON"}


def resumo(casa, M, inicio):
    """Quantas props há, com over e under, e quando foram vistas."""
    pares, jog, nomes, t, n, antes = {}, set(), 0, [], Counter(), 0
    for mid, m in (casa.get("markets") or {}).items():
        d = M.get(str(mid))
        if not d:
            n["mercados que não são props conhecidas"] += 1
            continue
        for oid, o in (m.get("outcomes") or {}).items():
            for pid, v in (o.get("players") or {}).items():
                if pid == "0":
                    continue
                v = v if isinstance(v, list) else [v]
                pre = [x for x in v if x.get("createdAt") and x["createdAt"][:19] < inicio[:19]]
                if not pre:
                    continue
                antes += len(pre); jog.add(pid); nomes += any(x.get("playerName") for x in v)
                t += [x["createdAt"] for x in pre]; n[d["n"]] += 1
                pares.setdefault((mid, pid), set()).add(oid)
    return {"jogadores": len(jog), "linhas com over e under": sum(len(x) > 1 for x in pares.values()), "precos antes do jogo": antes,
            "com nome": nomes, "primeiro": min(t, default=None), "ultimo": max(t, default=None), "mercados": dict(n.most_common(12))}


def main():
    if not KEY:
        sys.exit("falta ODDSPAPI_KEY")
    M = json.load(open("data/oddspapi_markets.json", encoding="utf-8"))
    agora = datetime.now(timezone.utc); f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    st, L = get("fixtures", tournamentId=132, **{"from": f(agora - timedelta(days=16)), "to": f(agora)}, statusId=2)
    jogos = sorted((x for x in L if x.get("statusId") == 2), key=lambda x: x["startTime"]) if isinstance(L, list) else []
    res = {"em": f(agora), "lista": {"estado": st, "jogos": len(jogos)}, "ids": [[x["fixtureId"], x["startTime"], x.get("participant1Abbr"), x.get("participant2Abbr")] for x in jogos]}
    print("lista de jogos:", st, len(jogos))
    if jogos:
        x = jogos[-1]
        for lote in [CASAS] + [[c] for c in CASAS]:  # se as três juntas falharem, uma a uma
            time.sleep(4)
            st, b = get("historical-odds", fixtureId=x["fixtureId"], bookmakers=",".join(lote))
            res.setdefault("tentativas", []).append({"casas": lote, "estado": st, "erro": None if st == 200 else limpa(json.dumps(b))[:300]})
            print("historico", "+".join(lote), st)
            if st == 200 and isinstance(b, dict):
                for c, v in (b.get("bookmakers") or {}).items():
                    r = resumo(v, M, x["startTime"]); res.setdefault("casas", {})[c] = r
                    print(" ", c, {k: r[k] for k in ("jogadores", "linhas com over e under", "com nome", "primeiro", "ultimo")})
                    res.setdefault("amostra", {})[c] = limpa(json.dumps(v))[:2500]
                if len(lote) > 1:
                    break
    with open(OUT, "w", encoding="utf-8") as g:
        json.dump(res, g, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
