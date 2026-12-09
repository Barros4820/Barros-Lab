"""Teste da chave OddsPapi: o que o plano grátis dá para os props da NBA na Betano PT e na Betclic PT.
Grava data/oddspapi_test.json (sem a chave). Gasta ~6 pedidos dos 250 por mês."""
import json, os, sys, time
import requests

KEY = os.environ.get("ODDSPAPI_KEY", "").strip()
BASE = "https://api.oddspapi.io/v4"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "oddspapi_test.json")
res = {"at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}


def get(path, **params):
    params["apiKey"] = KEY
    try:
        r = requests.get(f"{BASE}/{path}", params=params, timeout=40)
        try:
            body = r.json()
        except ValueError:
            body = r.text[:500]
        time.sleep(1.2)
        return r.status_code, body
    except Exception as e:  # noqa: BLE001
        return None, str(e)


def short(x, n=6):
    """Encurta listas grandes para o ficheiro de teste."""
    if isinstance(x, list):
        return [short(i, n) for i in x[:n]] + ([f"... +{len(x) - n}"] if len(x) > n else [])
    if isinstance(x, dict):
        return {k: short(v, n) for k, v in list(x.items())[:80]}
    return x


if not KEY:
    sys.exit("Falta ODDSPAPI_KEY")
st, acc = get("account")
sub = ((acc or {}).get("subscriptions") or [{}])[0] if isinstance(acc, dict) else {}
bk = sub.get("bookmakers") or {}
res["account"] = {"status": st, "n_bookmakers": len(bk),  # nunca gravar a chave nem o email
                  "pt": {k: v for k, v in bk.items() if k.endswith(".pt") or "betano" in k or "betclic" in k or k in ("fanduel", "pinnacle")}}
st, sports = get("sports")
lst = sports if isinstance(sports, list) else (sports.get("data") if isinstance(sports, dict) else [])
bb = next((s for s in (lst or []) if "basket" in json.dumps(s).lower()), None)
res["sports"] = {"status": st, "basketball": bb}
sid = (bb or {}).get("sportId") or (bb or {}).get("id")
if sid:
    st, tours = get("tournaments", sportId=sid)
    tl = tours if isinstance(tours, list) else (tours.get("data") if isinstance(tours, dict) else [])
    nba = next((t for t in (tl or []) if json.dumps(t).lower().count('"nba"') or "nba" == str(t.get("tournamentName", "")).lower()
                or str(t.get("tournamentSlug", "")).lower() == "nba"), None)
    res["tournaments"] = {"status": st, "nba": nba, "n": len(tl or [])}
    tid = (nba or {}).get("tournamentId") or (nba or {}).get("id")
    if tid:
        st, fx = get("fixtures", sportId=sid, tournamentId=tid)
        fl = fx if isinstance(fx, list) else (fx.get("data") if isinstance(fx, dict) else [])
        res["fixtures"] = {"status": st, "n": len(fl or []), "first": short((fl or [])[:2])}
        up = [f for f in (fl or []) if f.get("statusId") == 0 or f.get("statusName") in ("Not started", "Scheduled")]
        up.sort(key=lambda f: f.get("startTime") or "")
        res["fixtures"]["upcoming"] = short(up[:2])
        fid = (up[0] if up else {}).get("fixtureId")
        if fid:
            st, od = get("odds", fixtureId=fid, bookmakers="22bet,betano.pt,fanduel", oddsFormat="american")
            info = {"status": st}
            if st != 200:
                info["body"] = od
            if isinstance(od, dict):
                bo = od.get("bookmakerOdds") or (od.get("data") or {}).get("bookmakerOdds") if isinstance(od.get("data"), dict) else od.get("bookmakerOdds")
                info["bookmakers"] = list((bo or {}).keys())
                for b, v in (bo or {}).items():
                    mk = (v or {}).get("markets") or {}
                    info[b] = {"n_markets": len(mk), "market_ids": list(mk)[:60], "sample": short(dict(list(mk.items())[:3]), 4)}
            else:
                info["body"] = od
            res["odds"] = info
            # a liga inteira de uma só casa num pedido (é assim que vamos usar)
            st, ot = get("odds-by-tournaments", bookmaker="22bet", tournamentIds=tid, oddsFormat="american")
            res["by_tournament_22bet"] = {"status": st, "body": short(ot, 3) if st == 200 else ot}
            st, mks = get("markets", sportId=sid)
            ml = mks if isinstance(mks, list) else (mks.get("data") if isinstance(mks, dict) else [])
            res["markets"] = {"status": st, "n": len(ml or []), "player_props": short([m for m in (ml or []) if "player" in json.dumps(m).lower()], 40)}
json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False, default=str)
print(json.dumps({k: (v.get("status") if isinstance(v, dict) else v) for k, v in res.items()}))
