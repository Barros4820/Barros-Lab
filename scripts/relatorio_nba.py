"""Relatório oficial de lesões da NBA (PDF, sai às :00, :15, :30 e :45, hora de Nova Iorque no nome do ficheiro).

ler(pdf) -> {data: {equipa: None (ainda não entregou) ou [[nome, estado, motivo], ...]}}
recolher(now) -> {"at": hora UTC do relatório, "d": {...}} ou None. Precisa do pypdf; sem ele devolve None e quem chama reutiliza o último.
"""
import io
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

URL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{}.pdf"
NY = ZoneInfo("America/New_York")
ESTADOS = ("Out", "Questionable", "Probable", "Doubtful", "Available")
COLS = (("data", 110), ("hora", 195), ("jogo", 255), ("equipa", 415), ("nome", 575), ("estado", 660), ("motivo", 9999))  # limite direito de cada coluna


def _linhas(pagina):
    """Palavras da página juntas por linha: [(y, {coluna: texto})], de cima para baixo, sem cabeçalho nem rodapé."""
    ps = []

    def ver(t, cm, tm, _f, _s):
        if t.strip():
            ps.append((tm[5] * cm[3] + cm[5], tm[4] * cm[0] + cm[4], t.strip()))
    pagina.extract_text(visitor_text=ver)
    out = []
    for y, x, t in sorted(ps, key=lambda p: (-round(p[0]), p[1])):
        if y > 525 or y < 60:
            continue
        if not out or abs(out[-1][0] - y) > 1.5:
            out.append((y, {}))
        c = next(n for n, lim in COLS if x < lim)
        out[-1][1][c] = (out[-1][1].get(c, "") + " " + t).strip()
    return [l for l in out if l[1].get("estado") != "Current Status"]


def ler(pdf):
    from pypdf import PdfReader
    res, dia, eq, ultimo = {}, None, None, None
    for pag in PdfReader(io.BytesIO(pdf)).pages:
        ls = _linhas(pag)
        donos = []  # (y, registo) desta página, para juntar os motivos que ocupam duas linhas
        for y, c in ls:
            if c.get("data"):
                dia = datetime.strptime(c["data"], "%m/%d/%Y").strftime("%Y-%m-%d")
            if c.get("equipa"):
                eq = c["equipa"]
                res.setdefault(dia, {}).setdefault(eq, [])
            if "NOT YET" in " ".join(c.values()):
                res[dia][eq] = None
                continue
            if c.get("nome") and c.get("estado"):
                if c["estado"] not in ESTADOS or "," not in c["nome"] or not eq or not dia:
                    raise ValueError(f"linha que não percebo: {c}")
                ap, pr = c["nome"].split(",", 1)
                r = [f"{pr.strip()} {ap.strip()}", c["estado"], []]
                res[dia][eq].append(r)
                donos.append((y, r))
        for y, c in ls:
            if c.get("motivo") and "NOT YET" not in c["motivo"]:
                d = min(donos, key=lambda o: abs(o[0] - y), default=None)
                r = d[1] if d and abs(d[0] - y) < 16 else ultimo
                if r:
                    r[2].append(c["motivo"])
        if donos:
            ultimo = donos[-1][1]
    for d in res.values():
        for v in d.values():
            for r in v or []:
                r[2] = re.sub(r"^Injury/Illness - ", "", " ".join(r[2]))
    return res


def recolher(now=None):
    now = now or datetime.now(timezone.utc)
    t = now.astimezone(NY).replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % 15)
    for i in range(5):  # o mais recente; se ainda não saiu, os anteriores (até 1 hora)
        q = t - timedelta(minutes=15 * i)
        r = requests.get(URL.format(q.strftime("%Y-%m-%d_%I_%M%p")), headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return {"at": q.astimezone(timezone.utc).isoformat(timespec="minutes"), "d": ler(r.content)}
    return None
