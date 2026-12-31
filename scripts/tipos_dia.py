"""Tipos de lançamento concedidos em L5/L10/L15, somados jogo a jogo -> cache em data/tipos.json.

A NBA às vezes já conta o jogo de ontem mas ainda não somou os lançamentos dele (24 de 32 recolhas, 21–30 dez), e a média
"dos últimos 10" saía de 9 jogos a dividir por 10. Aqui um jogo só entra depois de bater certo com a ficha; até lá usam-se os n
jogos completos anteriores, e o dia volta a ser pedido na recolha seguinte.
Cache: {data: {equipa que defende: [[cestos, triplos, lançamentos, triplos tentados ou null] por tipo]}}.
"""
import json, os

PATH = os.path.join(os.path.dirname(__file__), "..", "data", "tipos.json")
TOL = .03     # lançamentos da NBA contra a ficha: em 1812 casos a diferença foi no máximo 1.4%
LAST = 16     # jogos por equipa que interessam: 15, mais um para quando falta o de ontem
MAX_ASK = 5   # dias pedidos por recolha, no máximo (3 pedidos cada)


def load(path=PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(cache, path=PATH):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cache, f, separators=(",", ":"), sort_keys=True)
    os.replace(path + ".tmp", path)


def games(team_games):
    """{equipa: [(data, lançamentos do adversário na ficha)]}, só jogos acabados, por data."""
    by = {}
    for a, gs in team_games.items():
        for gid, g in gs.items():
            by.setdefault(gid, {})[a] = g
    out = {}
    for v in by.values():
        if len(v) != 2 or any((g.get("min") or 0) < 230 for g in v.values()):  # jogo a meio
            continue
        (a, x), (b, y) = v.items()
        out.setdefault(a, []).append((x["date"], y["fga"] or 0))
        out.setdefault(b, []).append((y["date"], x["fga"] or 0))
    return {a: sorted(v) for a, v in out.items()}


def pack(tipos, fga):
    """Junta as linhas da NBA (uma por tipo) de uma equipa num dia, ou None se faltar um tipo ou não bater certo com a ficha."""
    if not fga or any(not r or r.get("FGA") is None for r in tipos):
        return None
    for r in tipos:
        fr = r.get("FGA_FREQUENCY") or 0
        if (r["FGA"] and not fr) or (fr and abs(r["FGA"] / fr / fga - 1) > max(TOL, .001 / fr)):  # a frequência só traz 3 casas
            return None
    if not any(r["FGA"] for r in tipos):
        return None
    return [[r["FGM"] or 0, r.get("FG3M") or 0, r["FGA"], r.get("FG3A")] for r in tipos]


def update(cache, team_games, ask):
    """Pede os dias que faltam (os mais recentes primeiro). ask(data) -> [{equipa: linha da NBA} por tipo]; pode falhar."""
    gm, falta = games(team_games), {}
    for a, v in gm.items():
        for d, fga in v[-LAST:]:
            if a not in cache.get(d, {}):
                falta.setdefault(d, {})[a] = fga
    for d in sorted(falta, reverse=True)[:MAX_ASK]:
        try:
            q = ask(d)
            got = {a: pack([t.get(a) for t in q], fga) for a, fga in falta[d].items()}
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"  Aviso: tipos de lançamento de {d} indisponíveis: {e}")
            break  # a NBA não responde: segue-se com o que há
        for a, x in got.items():
            if x:
                cache.setdefault(d, {})[a] = x
        n = sum(1 for x in got.values() if x)
        if n < len(falta[d]):
            print(f"  tipos de lançamento de {d}: {n} de {len(falta[d])} equipas completas, tento outra vez na próxima")
    old = min((v[-LAST:][0][0] for v in gm.values()), default="")
    for d in [d for d in cache if d < old]:  # já não interessa a nenhuma equipa
        del cache[d]
    return cache


def window(cache, team_games, n):
    """{equipa: [{m, fg, f, p, (f2, f3)} por tipo]} com os últimos n jogos completos; sem jogos que cheguem, a equipa não entra."""
    out = {}
    for a, v in games(team_games).items():
        ok = [(cache[d][a], fga) for d, fga in v if a in cache.get(d, {})]
        k = min(n, len(v))
        if len(ok) < k:
            continue
        ok, res = ok[-k:], []
        tot = sum(fga for _, fga in ok)
        for i in range(len(ok[0][0])):
            m, m3, fa = (sum(x[i][j] for x, _ in ok) for j in range(3))
            r = {"m": round(m / k, 2), "fg": round(100 * m / fa, 1) if fa else 0, "f": round(100 * fa / tot, 1), "p": round((2 * m + m3) / k, 3)}
            if all(x[i][3] is not None for x, _ in ok):
                a3 = sum(x[i][3] for x, _ in ok)
                r["f2"], r["f3"] = round(100 * (fa - a3) / tot, 1), round(100 * a3 / tot, 1)
            res.append(r)
        out[a] = res
    return out
