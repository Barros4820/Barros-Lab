"""Linhas de outras casas (22bet, Betano PT) via OddsPapi -> data/books.json.

Um pedido por casa (odds-by-tournaments, a NBA inteira). Corre a horas fixas (books.yml).
Só gasta pedidos se houver jogos nas próximas 20 h (vê data/lines.json da FanDuel).
Precisa de ODDSPAPI_KEY (Secrets). Nunca grava a chave.
"""
import json, os, re, sys, time, unicodedata
from collections import Counter
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import requests

API = "https://api.oddspapi.io/v4"
KEY = os.environ.get("ODDSPAPI_KEY", "")
BOOKS = [b.strip() for b in (os.environ.get("BOOKS") or "").split(",") if b.strip()]
NBA, SPORT = 132, 11
DATA = os.path.join(os.path.dirname(__file__), "..", "data")
OUT, MKF, LINES = (os.path.join(DATA, f) for f in ("books.json", "oddspapi_markets.json", "lines.json"))
NOW = datetime.now(timezone.utc)
LISBON = NOW.astimezone(ZoneInfo("Europe/Lisbon"))
# Horário de Lisboa e casas a recolher em cada um. Muda sozinho com a hora de verão/inverno,
# porque decidimos pela hora LOCAL, não pelo UTC do cron.
SLOTS = [(8, 30, ["22bet"]), (14, 0, ["22bet"]), (16, 0, ["betano.pt"]), (17, 0, ["22bet"]),
         (20, 0, ["22bet", "betano.pt"]), (22, 30, ["22bet", "betano.pt"])]


def slot_books(now):
    m = now.hour * 60 + now.minute
    for h, mm, books in SLOTS:
        if -15 <= m - (h * 60 + mm) < 35:  # apanha o atraso do GitHub (dispara às :55, corre depois)
            return books
    return None


def get(path, **params):
    params["apiKey"] = KEY
    for _ in range(4):
        r = requests.get(f"{API}/{path}", params=params, timeout=60)
        if r.status_code != 429:
            break
        time.sleep(2)  # limite de ritmo da OddsPapi (pede para esperar uma fração de segundo)
    try:
        body = r.json()
    except ValueError:
        body = None
    return r.status_code, body


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


def norm(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def flip(name):
    """'Porter Jr., Michael' -> 'Michael Porter Jr.'"""
    if name and "," in name:
        last, first = name.split(",", 1)
        return f"{first.strip()} {last.strip()}"
    return name or ""


def mkey(text, period):
    """Nome do mercado da OddsPapi -> mercado da página (pts, reb, ..., q1pts)."""
    t, p = (text or "").lower(), (period or "").lower()
    if t.startswith("player first") or "over under" not in t:
        return None
    t = t.replace("first quarter", "")
    if any(x in t for x in ("double", "triple", "milestone", "steal", "block", "turnover", "fantasy", "made field", "free throw", "attempt")):
        return None
    if "half" in p or "half" in t:
        return None
    if p not in ("result", "p1"):
        return None
    q1 = p == "p1"
    if "three" in t or "3-point" in t or "3 point" in t or "3pt" in t:
        b = "tpm"
    else:
        pt, rb, a = "point" in t, "rebound" in t, "assist" in t
        b = "pra" if (pt and rb and a) else "pr" if (pt and rb) else "pa" if (pt and a) else "ra" if (rb and a) else \
            "pts" if pt else "reb" if rb else "ast" if a else None
    if not b:
        return None
    return ("q1" + b) if q1 else b


def markets():
    """Definições dos mercados de props (guardadas; só se pede uma vez)."""
    M = load(MKF, None)
    if M:
        return M
    st, body = get("markets", sportId=SPORT)
    lst = body if isinstance(body, list) else (body or {}).get("data") or []
    M = {}
    for m in lst:
        if not m.get("playerProp"):
            continue
        M[str(m["marketId"])] = {"n": m.get("marketName"), "h": m.get("handicap"), "p": m.get("period"),
                                 "t": m.get("marketType"), "s": m.get("statType"),
                                 "o": {str(o["outcomeId"]): o.get("outcomeName") for o in m.get("outcomes") or []}}
    if M:
        with open(MKF, "w", encoding="utf-8") as f:
            json.dump(M, f, separators=(",", ":"))
    print(f"mercados: {st}, {len(M)} props")
    return M


def american(x):
    try:
        return round(float(x))
    except (TypeError, ValueError):
        return None


def parse(body, M, unk):
    """-> {'key|mk': {'l','o','u','name','start'}} com a linha principal (odds mais equilibradas)."""
    cand = {}
    for fx in body if isinstance(body, list) else []:
        try:
            start = datetime.fromisoformat(fx["startTime"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if not (NOW - timedelta(hours=1) < start < NOW + timedelta(hours=30)):
            continue
        for bk, v in (fx.get("bookmakerOdds") or {}).items():
            for mid, m in (v.get("markets") or {}).items():
                d = M.get(mid)
                if not d:
                    continue
                mk = mkey(f"{d['n']} {d.get('s') or ''}", d.get("p"))
                if not mk:
                    unk[d["n"]] += 1
                    continue
                for oid, o in (m.get("outcomes") or {}).items():
                    side = (d["o"].get(oid) or "").lower()
                    side = "o" if side.startswith("over") else "u" if side.startswith("under") else None
                    if not side:
                        continue
                    for pid, x in (o.get("players") or {}).items():
                        if pid == "0" or not x.get("active", True) or not x.get("playerName"):
                            continue
                        name = flip(x["playerName"])
                        k = f"{norm(name)}|{mk}"
                        c = cand.setdefault(k, {"name": name, "start": fx["startTime"], "ls": {}})
                        c["ls"].setdefault(float(d["h"]), {})[side] = american(x.get("priceAmerican"))
    out = {}
    imp = lambda a: (-a / (-a + 100)) if a < 0 else 100 / (a + 100)
    for k, c in cand.items():
        both = [(abs(imp(v["o"]) - imp(v["u"])), l, v) for l, v in c["ls"].items() if v.get("o") is not None and v.get("u") is not None]
        if not both:
            continue
        _, l, v = min(both)
        # outras linhas perto da principal, para comparar com a FanDuel na mesma linha
        alt = {f"{a:g}": [w["o"], w["u"]] for _, a, w in sorted(both, key=lambda z: z[1]) if a != l and abs(a - l) <= 3}
        out[k] = {"l": l, "o": v["o"], "u": v["u"], "name": c["name"], "start": c["start"], **({"alt": alt} if alt else {})}
    return out


def main():
    if not KEY:
        sys.exit("falta ODDSPAPI_KEY")
    force = os.environ.get("FORCE") == "1"  # ignora o filtro de jogos (só para testes à mão)
    books = BOOKS or slot_books(LISBON)  # casas explícitas (cron-job.org) ou pela hora de Lisboa
    if not books:
        print(f"fora de horário de recolha (Lisboa {LISBON:%H:%M}) — nada a fazer")
        return
    ln = load(LINES, {})
    soon = [x for x in (ln.get("props") or {}).values() if x.get("start")]
    ok = False
    for x in soon:
        try:
            s = datetime.fromisoformat(x["start"].replace("Z", "+00:00"))
        except ValueError:
            continue
        if NOW - timedelta(hours=1) < s < NOW + timedelta(hours=20):
            ok = True
            break
    if not ok and os.environ.get("FORCE") != "1":
        print("sem jogos nas próximas 20 h — não gasto pedidos")
        return
    M = markets()
    res = load(OUT, {"books": {}})
    res.setdefault("books", {})
    unk = Counter()
    for i, b in enumerate(books):
        prev = (res["books"].get(b) or {}).get("at")
        if prev and not force:  # já recolhido há pouco? salta (não gasta pedido duas vezes no mesmo horário)
            try:
                dt = datetime.strptime(prev, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
                if (NOW - dt).total_seconds() < 40 * 60:
                    print(b, "recolhido há <40min — salto")
                    continue
            except ValueError:
                pass
        if i:
            time.sleep(1.5)
        st, body = get("odds-by-tournaments", bookmaker=b, tournamentIds=NBA, oddsFormat="american")
        if st != 200:
            print(b, "erro", st, str(body)[:300])
            continue
        props = parse(body, M, unk)
        # diagnóstico: quantos jogos vieram, quantos na janela, quantos com odds desta casa
        n_fx = len(body) if isinstance(body, list) else 0
        in_win = with_book = total_mk = prop_mk = 0
        sample_mk = {}
        starts = sorted({fx.get("startTime") or "?" for fx in body} if isinstance(body, list) else [])  # quando são os jogos que vieram (para ver se o feed está parado)
        for fx in body if isinstance(body, list) else []:
            try:
                start = datetime.fromisoformat(fx["startTime"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                continue
            if NOW - timedelta(hours=1) < start < NOW + timedelta(hours=30):
                in_win += 1
                mks = (fx.get("bookmakerOdds") or {}).get(b, {}).get("markets") or {}
                if mks:
                    with_book += 1
                    total_mk += len(mks)
                    prop_mk += sum(1 for mid in mks if mid in M)  # mercados que são props de jogador (na nossa cache)
                    if not sample_mk:
                        sample_mk = {mid: {"n": M.get(mid, {}).get("n", "?"), "nout": len((m or {}).get("outcomes") or {})} for mid, m in list(mks.items())[:8]}
        res.setdefault("_diag", {})[b] = {"status": st, "jogos": n_fx, "na_janela": in_win, "com_odds": with_book, "mercados": total_mk, "mercados_prop": prop_mk, "amostra": sample_mk, "inicios": starts[:12], "props": len(props)}
        res["books"][b] = {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "props": props}
        print(b, len(props), "props", f"(jogos={n_fx} janela={in_win} com_odds={with_book})")
    res["updated"] = NOW.strftime("%Y-%m-%dT%H:%MZ")
    res["_unmapped"] = dict(unk.most_common(40))  # para afinar o mapeamento
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
