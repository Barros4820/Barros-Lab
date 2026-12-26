"""Titulares de cada jogo desta época (primeiro cinco em campo) -> data/titulares.json: {equipa: {data: [5 ids]}}.

Corre depois da recolha das estatísticas. O site usa-o para saber se um jogador costuma ser titular ou suplente e ajustar os minutos ao cinco de hoje.
"""
import json, os, sys

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


def titulares(stints, league):
    c = league["cols_p"]
    g, t, d = c.index("gid"), c.index("team"), c.index("date")
    out = {}
    for gid, team, dia in sorted({(r[g], r[t], r[d]) for r in league["cur"]["p"]}):
        s = (stints.get(gid) or {}).get(team)
        if s and len(set(s[0][1])) == 5:
            out.setdefault(team, {})[dia] = s[0][1]
    return out


def main():
    with open(os.path.join(DATA, "pbp_stints.json"), encoding="utf-8") as f:
        stints = json.load(f)["games"]
    with open(os.path.join(DATA, "league.json"), encoding="utf-8") as f:
        league = json.load(f)
    out = titulares(stints, league)
    if not out:
        sys.exit("Titulares: sem dados, fica o ficheiro anterior.")
    dest = os.path.join(DATA, "titulares.json")
    with open(dest + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    print(f"Titulares: {sum(map(len, out.values()))} jogos de {len(out)} equipas.")


if __name__ == "__main__":
    main()
