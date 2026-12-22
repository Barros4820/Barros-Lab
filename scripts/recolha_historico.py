"""Teste único (branch teste-pinnacle): histórico grátis da OddsPapi nos jogos acabados.
Não gasta pedidos do plano e não altera dados do site: escreve só historico.json.gz."""
import gzip, json, os, sys, time
from datetime import datetime, timezone
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_books import mkey

API, KEY = "https://api.oddspapi.io/v4", os.environ.get("ODDSPAPI_KEY", "")
CASAS, OUT = "pinnacle,draftkings,22bet", "historico.json.gz"
t0 = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def pausa_robo():
    """O robô das linhas usa a mesma chave às :00 e :30: não o atrapalhar."""
    while datetime.now(timezone.utc).minute % 30 < 4:
        time.sleep(10)


def pedir(fid):
    st = 0
    for i in range(4):
        pausa_robo()
        try:
            r = requests.get(f"{API}/historical-odds", params={"fixtureId": fid, "bookmakers": CASAS, "apiKey": KEY}, timeout=90)
            st = r.status_code
            if st == 200:
                return st, r.json()
        except (requests.RequestException, ValueError):
            st = 0
        if st in (401, 403, 404):
            break
        time.sleep(6 * (i + 1))
    return st, None


def resumir(b, M, inicio):
    """{casa: {'mk|linha|jogador': {'o': [[min antes do jogo, odd, ativa]], 'u': [...]}}}; o último preço de cada 10 min."""
    out, ini = {}, t0(inicio)
    for casa, v in (b.get("bookmakers") or {}).items():
        c = out[casa] = {}
        for mid, m in (v.get("markets") or {}).items():
            d = M.get(str(mid))
            mk = d and mkey(f"{d['n']} {d.get('s') or ''}", d.get("p"))
            if not mk or mk.startswith("q1"):
                continue
            for oid, o in (m.get("outcomes") or {}).items():
                nome = (d["o"].get(str(oid)) or "").lower()
                lado = "o" if nome.startswith("over") else "u" if nome.startswith("under") else None
                if not lado:
                    continue
                for pid, h in (o.get("players") or {}).items():
                    if pid == "0":
                        continue
                    s = {}
                    for x in sorted((x for x in h if x.get("createdAt")), key=lambda x: x["createdAt"]):
                        a = (ini - t0(x["createdAt"])) / 60
                        if a > 0:
                            s[int(a // 10)] = [round(a, 1), x.get("price"), int(x.get("active") is not False)]
                    if s:
                        c.setdefault(f"{mk}|{d['h']:g}|{pid}", {})[lado] = list(s.values())
    return out


def main():
    if not KEY:
        sys.exit("falta ODDSPAPI_KEY")
    M = json.load(open("data/oddspapi_markets.json", encoding="utf-8"))
    ids, res, falhas = json.load(open("scripts/jogos_teste.json")), {}, []
    for n, (fid, ini, a, b) in enumerate(ids, 1):
        t = time.time(); st, body = pedir(fid)
        if body:
            res[fid] = {"start": ini, "p1": a, "p2": b, "casas": resumir(body, M, ini)}
            print(n, len(ids), a, b, st, {k: len(v) for k, v in res[fid]["casas"].items()}, flush=True)
        else:
            falhas.append([fid, st]); print(n, len(ids), a, b, "FALHOU", st, flush=True)
        body = None
        time.sleep(max(0.5, 3.4 - (time.time() - t)) if t else 3.4)
        if n % 15 == 0 or n == len(ids):
            with gzip.open(OUT, "wt", encoding="utf-8") as g:
                json.dump({"jogos": res, "falhas": falhas}, g, separators=(",", ":"))
    print("jogos", len(res), "falhas", falhas)


if __name__ == "__main__":
    main()
