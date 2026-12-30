"""Linhas da 22bet via OddsPapi -> data/books.json.

Um pedido traz a NBA inteira. Corre a seguir a cada recolha da FanDuel (lines.yml) e decide se vale a pena gastar um:
  - horas fixas (SLOTS): apanhar as aberturas da manhã e acompanhar o dia;
  - alarme: a linha da FanDuel mexeu em picks das listas, ou um jogador habitual passou a OUT (ou deixou de estar);
  - repetição: a última recolha perdeu de repente muitas linhas de jogos por começar (falha da OddsPapi); repete uma só vez.
Nunca passa de MAX_DAY pedidos por dia (plano grátis: 250 por mês). Precisa de ODDSPAPI_KEY (Secrets). Nunca grava a chave.
"""
import json, os, re, sys, time, unicodedata
from collections import Counter
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import requests

API = "https://api.oddspapi.io/v4"
KEY = os.environ.get("ODDSPAPI_KEY", "")
BOOK = "22bet"
NBA, SPORT = 132, 11
DATA = os.path.join(os.path.dirname(__file__), "..", "data")
OUT, MKF, LINES, INJ, STATS, PICKS = (os.path.join(DATA, f) for f in (
    "books.json", "oddspapi_markets.json", "lines.json", "injuries.json", "stats.json", "picks.json"))
NOW = datetime.now(timezone.utc)
LX = ZoneInfo("Europe/Lisbon")  # decidimos pela hora LOCAL: muda sozinho com a hora de verão/inverno
SLOTS = [(8, 0), (10, 0), (12, 0), (17, 0), (22, 30)]  # às 2h30 só 39% das props estavam abertas e às 6h 75% das que há às 10h (6 dias, 22–28 dez): passou para as 8h; as 12h foram a melhor troca (105 jogos, 6–21 dez; rever em janeiro)
MAX_DAY, MAX_MONTH = 8, 245
EVENT_FROM, EVENT_GAP, MOVED = 12, 75, 3  # alarmes: só das 12h à meia-noite, com 75 min de intervalo, e com 3+ jogadores das listas a mexer
DROP, DROP_MIN = .30, 60  # repetir: faltam 30% (e 60+) das linhas de jogos por começar; em 61 recolhas (20–30 dez) a falha de 29 dez perdeu 52% e a maior quebra normal foi 17%


def when(s):
    try:
        t = datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def used(res, now):
    """Pedidos já gastos hoje e este mês (hora de Lisboa)."""
    q, d = res.get("_quota") or {}, now.astimezone(LX).strftime("%Y-%m-%d")
    return (q.get("n", 0) if q.get("d") == d else 0), (q.get("nm", 0) if (q.get("d") or "")[:7] == d[:7] else 0)


def spend(res, now):
    n, nm = used(res, now)
    res["_quota"] = {"d": now.astimezone(LX).strftime("%Y-%m-%d"), "n": n + 1, "nm": nm + 1}


def dropped(old, new, now):
    """Quantas linhas de jogos por começar se perderam desde a recolha anterior, se forem demasiadas; senão 0."""
    a, b = (sum((when(x.get("start")) or now) > now for x in p.values()) for p in (old, new))
    return a - b if a - b >= max(DROP_MIN, DROP * a) else 0


def outs(inj):
    return sorted(k for k, v in (inj.get("players") or {}).items() if re.search("out", v.get("status") or "", re.I))


def regulars(stats, now):
    """Jogadores habituais (15+ min em 3 dos últimos 5 jogos) das equipas que ainda vão jogar."""
    teams = {t for g in stats.get("games") or [] if (when(g.get("utc")) or now) > now for t in (g["a"], g["h"])}
    out = set()
    for t in teams:
        T = (stats.get("teams") or {}).get(t) or {}
        last = (T.get("games") or [])[-5:]
        for p in T.get("players") or []:
            if sum(((g["rows"].get(str(p["id"])) or {}).get("min") or 0) >= 15 for g in last) >= 3:
                out.add(norm(p["name"]))
    return out


def decide(now, res, lines, inj, stats, picks):
    """Razão para gastar um pedido agora, ou None."""
    loc = now.astimezone(LX)
    n, nm = used(res, now)
    if n >= MAX_DAY or nm >= MAX_MONTH:
        return None
    last = when((res.get("books", {}).get(BOOK) or {}).get("at")) or now - timedelta(days=9)
    tried = max(last, when(res.get("_try")) or last)
    starts = [t for t in (when(x.get("start")) for x in (lines.get("props") or {}).values()) if t]
    if now - tried < timedelta(minutes=25):
        return None
    # horas fixas: fica por fazer até haver recolha (a FanDuel serve de sinal de que os jogos já abriram)
    slots = [loc.replace(hour=h, minute=m, second=0, microsecond=0) for h, m in SLOTS]
    past = [t for t in slots if t <= loc]
    left = len(slots) - len(past)
    if past and last < past[-1]:
        lo = timedelta(hours=8) if past[-1].hour < 12 else timedelta(0)  # de madrugada interessam os jogos do dia seguinte, não os que estão a decorrer
        if any(lo < t - now < timedelta(hours=28) for t in starts):
            return f"hora fixa {past[-1]:%H:%M}"
    # daqui para baixo, sem gastar os pedidos reservados para as horas fixas que faltam hoje
    if n + left + 1 > MAX_DAY:
        return None
    rep = res.get("_rep") or {}
    if when(rep.get("at")) and now - when(rep["at"]) < timedelta(minutes=100):
        return f"repetir: faltaram {rep.get('n')} linhas"
    if loc.hour < EVENT_FROM or now - tried < timedelta(minutes=EVENT_GAP):
        return None
    if "_out" in res:
        ch = sorted((set(res["_out"]) ^ set(outs(inj))) & regulars(stats, now))
        if ch:
            return "lesões: " + ", ".join(ch[:5])
    live = {}
    for k in (picks.get("picks") or {}).values():
        z, u = when((k.get("z") or {}).get("ts")), when(k.get("utc"))
        if z and u and u > now and now - z < timedelta(minutes=100):  # ainda estava nas listas na última recolha
            live[k.get("key"), k["mk"]] = u
    moved = {x["key"] for x in (lines.get("props") or {}).values() if (x["key"], x["mk"]) in live
             and any((when(h[0]) or last) > last for h in (x.get("hist") or [])[1:])}
    if len(moved) >= MOVED:
        return "linhas a mexer: " + ", ".join(sorted(moved)[:5])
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
    if p == "result" and "players_double_double" in t:
        return "dd"
    if p == "result" and "players_triple_double" in t:
        return "td"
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


def parse(body, M, unk, ms=None):
    """-> {'key|mk': {'l','o','u','name','start'}} com a linha principal (odds mais equilibradas).
    ms (se for dado) recebe os "N ou mais", que só têm over: {'key|mk': {'start', 'ls': {'6.5': odd do 7+}}}."""
    cand, plus = {}, {}

    def add(name, mk, start, l, odd):
        if odd is not None and -500 <= odd <= 600:  # odds entre 1.20 e 7.00: o resto não interessa
            ls = plus.setdefault(f"{norm(name)}|{mk}", {"start": start, "ls": {}})["ls"]
            ls[f"{l:g}"] = max(odd, ls.get(f"{l:g}", odd))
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
                    # "Player Rebounds", com resultados "3+", "5+", "7+"...: 7+ é o mesmo que over 6.5
                    m2 = mkey(f"over under {d['n']} {d.get('s') or ''}", d.get("p")) if (d.get("t") or "").startswith("players-") else None
                    n0 = 0
                    for oid, o in (m.get("outcomes") or {}).items():
                        q = re.fullmatch(r"(\d+)\+", d["o"].get(oid) or "")
                        if not m2 or not q:
                            continue
                        for pid, x in (o.get("players") or {}).items():
                            if pid != "0" and x.get("active", True) and x.get("playerName"):
                                add(flip(x["playerName"]), m2, fx["startTime"], int(q[1]) - .5, american(x.get("priceAmerican")))
                                n0 += 1
                    if not n0:
                        unk[d["n"]] += 1
                    continue
                for oid, o in (m.get("outcomes") or {}).items():
                    side = (d["o"].get(oid) or "").lower()
                    side = "o" if side.startswith(("over", "yes")) else "u" if side.startswith(("under", "no")) else None
                    if not side:
                        continue
                    for pid, x in (o.get("players") or {}).items():
                        if pid == "0" or not x.get("active", True) or not x.get("playerName"):
                            continue
                        name = flip(x["playerName"])
                        k = f"{norm(name)}|{mk}"
                        c = cand.setdefault(k, {"name": name, "start": fx["startTime"], "ls": {}})
                        c["ls"].setdefault(0.5 if mk in ("dd", "td") else float(d["h"]), {})[side] = american(x.get("priceAmerican"))
    out = {}
    imp = lambda a: (-a / (-a + 100)) if a < 0 else 100 / (a + 100)
    for k, c in cand.items():
        yes = c["ls"].get(0.5, {})
        if k.endswith(("|dd", "|td")):  # sim/não: serve mesmo que só haja o "sim"
            if yes.get("o") is not None:
                out[k] = {"l": 0.5, "o": yes["o"], "u": yes.get("u"), "name": c["name"], "start": c["start"]}
            continue
        nm = c["name"]
        for l, v in c["ls"].items():  # over sem under: também é um "N ou mais"
            if v.get("o") is not None and v.get("u") is None:
                add(nm, k.split("|")[1], c["start"], l, v["o"])
        both = [(abs(imp(v["o"]) - imp(v["u"])), l, v) for l, v in c["ls"].items() if v.get("o") is not None and v.get("u") is not None]
        if not both:
            continue
        _, l, v = min(both)
        # outras linhas perto da principal, para comparar com a FanDuel na mesma linha
        alt = {f"{a:g}": [w["o"], w["u"]] for _, a, w in sorted(both, key=lambda z: z[1]) if a != l and abs(a - l) <= 3}
        out[k] = {"l": l, "o": v["o"], "u": v["u"], "name": c["name"], "start": c["start"], **({"alt": alt} if alt else {})}
    if ms is not None:
        ms.update({k: {"start": x["start"], "ls": dict(sorted(x["ls"].items(), key=lambda z: float(z[0])))} for k, x in plus.items()})
    return out


def main():
    if not KEY:
        sys.exit("falta ODDSPAPI_KEY")
    res = load(OUT, {"books": {}})
    res.setdefault("books", {})
    lines, inj = load(LINES, {}), load(INJ, {})
    n, nm = used(res, NOW)
    if os.environ.get("FORCE") == "1":  # pedido à mão: ignora horas e alarmes, mas não o limite
        why = "à mão" if n < MAX_DAY and nm < MAX_MONTH else None
    else:
        why = decide(NOW, res, lines, inj, load(STATS, {}), load(PICKS, {}))
    if not why:
        print(f"22bet: nada a fazer (Lisboa {NOW.astimezone(LX):%H:%M}, pedidos hoje {n}/{MAX_DAY}, mês {nm})")
        return
    M = markets()
    spend(res, NOW)
    st, body = get("odds-by-tournaments", bookmaker=BOOK, tournamentIds=NBA, oddsFormat="american")
    unk, stamp = Counter(), NOW.strftime("%Y-%m-%dT%H:%MZ")
    res["_try"] = stamp
    res.pop("_rep", None)  # a repetição é só uma, corra bem ou mal
    ms = {}
    props = parse(body, M, unk, ms) if st == 200 else {}
    old = (res["books"].get(BOOK) or {}).get("props") or {}
    lost = dropped(old, props, NOW) if props and not why.startswith("repetir") else 0
    if lost:
        res["_rep"] = {"at": stamp, "n": lost}
        print(f"22bet: faltam {lost} linhas face à recolha anterior, repito na próxima")
    if props or (st == 200 and not any((when(x.get("start")) or NOW) > NOW for x in old.values())):
        for k, x in props.items():  # op = [linha, over, under] da 1.ª vez que vimos esta linha para este jogo
            y = old.get(k) or {}
            same = when(y.get("start")) and when(x["start"]) and abs((when(x["start"]) - when(y["start"])).total_seconds()) < 12 * 3600
            x["op"] = (y.get("op") or [y["l"], y["o"], y["u"]]) if same else [x["l"], x["o"], x["u"]]
        res["books"] = {BOOK: {"at": stamp, "props": props, "ms": ms}}  # só a 22bet: a Betano deixou de ser recolhida
        res["_out"], res["updated"], res["_unmapped"] = outs(inj), stamp, dict(unk.most_common(40))
        res["_diag"] = {BOOK: {"status": st, "porque": why, "jogos": len(body), "props": len(props), "ms": len(ms),
                               "inicios": sorted({x["start"] for x in props.values()})}}
    else:
        print("22bet: resposta sem props, fico com as anteriores", st, str(body)[:300] if st != 200 else "")
    print(f"22bet: {why} -> {len(props)} props (pedidos hoje {n + 1}/{MAX_DAY})")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
