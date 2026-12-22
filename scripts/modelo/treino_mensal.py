"""Treino mensal: compara o modelo atual com candidatos e escreve um RELATÓRIO. Não muda nada no site nem no modelo.

  python3 scripts/modelo/treino_mensal.py [--dados PASTA] [--saida PASTA] [--teste DIAS]

1. Pesos do modelo contra o mercado (PJK), com data/proj (todas as projeções guardadas) e os resultados de data/league.json.
2. Peças da projeção com a época passada e esta: meia-vida dos minutos e do ritmo, e pontos sem a sorte dos lançamentos.
Regra: escolhe-se nos dias mais antigos e mede-se nos últimos DIAS, que a escolha não viu. Só recomenda mudar se ganhar com folga (intervalo de 99%).
Só usa a biblioteca normal do Python. Quem decide mudar é sempre uma pessoa; se mudar, subir PJVER em index.html.
"""
import argparse, collections, datetime, json, math, os, random, re

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
MK = {"pts": ["pts"], "reb": ["reb"], "ast": ["ast"], "tpm": ["tpm"], "pra": ["pts", "reb", "ast"], "pr": ["pts", "reb"], "pa": ["pts", "ast"], "ra": ["reb", "ast"]}
NOME = {"pts": "Pontos", "reb": "Ressaltos", "ast": "Assistências", "tpm": "Triplos", "pra": "PRA", "pr": "Pts+Reb", "pa": "Pts+Ast", "ra": "Reb+Ast"}
MIN_CASOS, MIN_JOGOS, MIN_TREINO = 300, 40, 14  # mínimos no teste (casos e jogos) e no treino (dias)
FATORES = [0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3]
PESOS = [i / 20 for i in range(17)]
imp = lambda o: -o / (-o + 100) if o < 0 else 100 / (o + 100)
paga = lambda o: o / 100 if o > 0 else 100 / -o
perda = lambda p, y: -math.log(max(1e-6, p if y else 1 - p))


def ler(f):
    with open(f, encoding="utf-8") as g:
        return json.load(g)


def atuais(html):
    """Pesos e versão que o site usa agora, lidos do próprio index.html."""
    k0 = {k: float(v) for k, v in re.findall(r"(\w+):([\d.]+)", re.search(r"const PJK0=\{([^}]*)\}", html)[1])}
    div = float(re.search(r"const PJK=Object\.fromEntries\(Object\.entries\(PJK0\)\.map\(\(\[k,v\]\)=>\[k,v/([\d.]+)\]\)\)", html)[1])
    return {k: v / div for k, v in k0.items()}, re.search(r"const PJVER='([^']+)'", html)[1]


def intervalo(v, n=600, semente=1):
    """v = [(jogo, valor)] -> (média, baixo, alto) a 99%, sorteando jogos inteiros (as linhas do mesmo jogo não são independentes)."""
    g = collections.defaultdict(lambda: [0.0, 0])
    for k, x in v:
        g[k][0] += x
        g[k][1] += 1
    G, rng = list(g.values()), random.Random(semente)
    m = sum(a for a, _ in G) / sum(b for _, b in G)
    z = []
    for _ in range(n):
        q = rng.choices(G, k=len(G))
        z.append(sum(a for a, _ in q) / sum(b for _, b in q))
    z.sort()
    return m, z[int(n * .005)], z[-int(n * .005) - 1]


def veredicto(ic, casos, jogos, mudou):
    if not mudou:
        return "manter (o atual já é o melhor)"
    if casos < MIN_CASOS or jogos < MIN_JOGOS:
        return "poucos dados"
    return "✅ MUDAR (provado)" if ic[2] < 0 else "❌ manter (o candidato é pior)" if ic[1] > 0 else "manter (a diferença pode ser sorte)"


# ---------- 1. pesos contra o mercado ----------
def linhas_proj(pasta, res):
    """Uma linha por projeção com resultado, no momento mais perto das 10 h antes do jogo."""
    out = []
    P = os.path.join(pasta, "proj")
    for f in sorted(os.listdir(P)) if os.path.isdir(P) else []:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f):
            continue
        j = ler(os.path.join(P, f)); c = {k: i for i, k in enumerate(j["cols"])}
        for k, m in j["r"].items():
            pid, mk = k.split("|"); s = m[1] or m[0]; r = res.get((pid, j["d"]))
            if mk not in MK or not s or not r or s[c["oo"]] is None or s[c["ou"]] is None:
                continue
            y, l = sum(r[x] or 0 for x in MK[mk]), s[c["l"]]
            if y == l:
                continue
            io, iu = imp(s[c["oo"]]), imp(s[c["ou"]]); p = j["p"][pid]; z = m[2]; zc = None
            if z and z[c["oo"]] is not None and z[c["ou"]] is not None:
                a, b = imp(z[c["oo"]]), imp(z[c["ou"]]); zc = (z[c["l"]], a / (a + b))
            out.append(dict(d=j["d"], g=(j["d"], *sorted((p[1], p[2]))), mk=mk, l=l, ov=y > l, raw=s[c["pover"]], m=io / (io + iu), io=io, iu=iu, oo=s[c["oo"]], ou=s[c["ou"]], fora=s[c["fora"]] or 0, v=s[c["v"]], zc=zc))
    return out


cal = lambda r, w: r["m"] + w * (r["raw"] - r["m"])
erro = lambda V, w: sum(perda(cal(r, w(r)), r["ov"]) for r in V) / len(V)


def picks(V, w):
    """Picks da lista (mesmas regras do site) com os pesos w: nº, acerto, ROI e quantas vezes o fecho deu razão."""
    n = c = 0; u = 0.0; f = []
    for r in V:
        over = r["raw"] >= .5; p = cal(r, w(r)); p = p if over else 1 - p
        if r["fora"] & 3 or p - (r["io"] if over else r["iu"]) <= 0:
            continue
        ok = r["ov"] == over; n += 1; c += ok; u += paga(r["oo"] if over else r["ou"]) if ok else -1
        if r["zc"]:
            dl = (r["zc"][0] - r["l"]) * (1 if over else -1); dp = (r["zc"][1] - r["m"]) * (1 if over else -1)
            if dl or abs(dp) > 1e-9:
                f.append(dl > 0 or (dl == 0 and dp > 0))
    return f"{n} picks" + (f", acerto {c / n:.1%}, ROI {u / n:+.1%}" if n else "") + (f", fecho a favor {sum(f) / len(f):.0%}" if f else "")


def pesos(R, K, ver, dias_teste):
    T = ["## 1. Peso do nosso modelo contra o mercado", ""]
    novos = [r for r in R if r["v"] == ver]; aviso = ""
    if len({r["d"] for r in novos}) >= MIN_TREINO + dias_teste:
        R = novos
    elif len({r["v"] for r in R}) > 1:
        aviso = " Junta versões diferentes do modelo, porque a atual ainda tem poucos dias."
    dias = sorted({r["d"] for r in R}); A, B = set(dias[:-dias_teste]), set(dias[-dias_teste:])
    if len(A) < MIN_TREINO:
        return T + [f"**Ainda não dá.** Dias com projeções e resultados: {len(dias)}. São precisos {MIN_TREINO + dias_teste} ({MIN_TREINO} para treinar e {dias_teste} para testar).", ""], []
    tr, te = [r for r in R if r["d"] in A], [r for r in R if r["d"] in B]
    T += [f"Treino: {min(A)} a {max(A)} ({len(tr)} linhas). Teste: {min(B)} a {max(B)} ({len(te)} linhas).{aviso}", "",
          "| Mercado | Peso atual | Melhor no treino | Linhas no teste | Erro atual → candidato | Diferença (99%) | Decisão |", "|---|---|---|---|---|---|---|"]
    rec = []

    def linha(nome, V, W, atual, cand, a, b, txt):
        if not V:
            return
        ic = intervalo([(r["g"], perda(cal(r, b(r)), r["ov"]) - perda(cal(r, a(r)), r["ov"])) for r in V])
        dec = veredicto(ic, len(V), len({r["g"] for r in V}), atual != cand)
        T.append(f"| {nome} | {txt(atual)} | {txt(cand)} | {len(V)} | {erro(V, a):.4f} → {erro(V, b):.4f} | {ic[0]:+.4f} [{ic[1]:+.4f}, {ic[2]:+.4f}] | {dec} |")
        if dec.startswith("✅"):
            rec.append(f"{nome}: peso {txt(atual)} → {txt(cand)}")

    at = lambda r: K[r["mk"]]
    fz = min(FATORES, key=lambda x: (round(erro(tr, lambda r: x * at(r)), 6), abs(x - 1)))
    todos = lambda r: fz * at(r)
    linha("**Todos juntos** (multiplicar)", te, None, 1, fz, at, todos, lambda x: f"×{x:g}")
    for mk in MK:
        a, b = [r for r in tr if r["mk"] == mk], [r for r in te if r["mk"] == mk]
        if len(a) < MIN_CASOS:
            continue
        w = min(PESOS + [K[mk]], key=lambda x: (round(erro(a, lambda r: x), 6), abs(x - K[mk])))
        linha(NOME[mk], b, None, K[mk], w, at, lambda r, w=w: w, lambda x: f"{x:.3f}".rstrip("0").rstrip(".") or "0")
    T += ["", f"- Só o mercado (peso 0) no teste: erro {erro(te, lambda r: 0):.4f}. Modelo atual: {erro(te, at):.4f}." + (" **O modelo não está a acrescentar nada ao mercado neste período.**" if erro(te, at) >= erro(te, lambda r: 0) else ""),
          f"- Lista com os pesos atuais: {picks(te, at)}.", f"- Lista com o candidato ×{fz:g}: {picks(te, todos)}.",
          "- O acerto e o ROI são só para acompanhar: com poucos picks são quase só sorte. A decisão usa o erro.", ""]
    return T, rec


# ---------- 2. peças da projeção ----------
VIDAS_MIN, VIDAS = [3, 4, 5, 7, 10, 15], [10, 15, 20, 30, 50]
TS_PAD, TS_VIDA, TS_JOGOS = 400, 35, 40


def pecas_dados(L):
    """Uma linha por jogador e jogo (5+ jogos feitos, 15+ minutos previstos), sempre só com os jogos anteriores."""
    C = L["cols_p"]; out = []; ligas = {}
    for ep in ("prev", "cur"):
        S = {}; tot = [0.0, 0.0]; dia = None; pend = []
        rows = sorted((dict(zip(C, r)) for r in (L.get(ep) or {}).get("p") or []), key=lambda r: r["date"])
        base = ligas.get("prev", 1.147)  # pontos por tentativa na liga: o da época anterior, já conhecido
        for r in rows:
            if not r["min"] or r["min"] <= 0:
                continue
            ta = (r["fga"] or 0) + .44 * (r["fta"] or 0); m = r["min"]
            s = S.setdefault(r["pid"], dict(n=0, p=0.0, t=0.0, M={h: [0.0, 0.0] for h in VIDAS_MIN}, R={h: [0.0, 0.0, 0.0, 0.0] for h in VIDAS + [TS_VIDA]}))
            if s["n"] >= 5:
                mp = {h: a / b for h, (a, b) in s["M"].items()}
                if mp[5] >= 15:
                    q = {h: v[1] / v[0] for h, v in s["R"].items()}; rb = {h: v[2] / v[0] for h, v in s["R"].items()}
                    ts = s["R"][TS_VIDA][3] / s["R"][TS_VIDA][0] * (s["p"] + TS_PAD * base) / (s["t"] + TS_PAD); w = max(0, 1 - s["n"] / TS_JOGOS)
                    out.append(dict(d=r["date"], g=(r["date"], *sorted((r["team"], r["opp"]))), ep=ep, y=dict(min=m, pts=r["pts"] or 0, reb=r["reb"] or 0), mp=mp, pts=q, reb=rb, ts=w * ts + (1 - w) * q[20]))
            for h, v in s["M"].items():
                k = .5 ** (1 / h); v[0] = v[0] * k + m; v[1] = v[1] * k + 1
            for h, v in s["R"].items():
                k = .5 ** (1 / h)
                for i, x in enumerate((m, r["pts"] or 0, r["reb"] or 0, ta)):
                    v[i] = v[i] * k + x
            s["n"] += 1; s["p"] += r["pts"] or 0; s["t"] += ta; tot[0] += r["pts"] or 0; tot[1] += ta
        if tot[1]:
            ligas[ep] = tot[0] / tot[1]
    return out


def pecas(D, dias_teste):
    T = ["## 2. Peças da projeção", ""]
    dias = sorted({x["d"] for x in D if x["ep"] == "cur"})
    if len(dias) < dias_teste + MIN_TREINO:
        return T + ["**Ainda não dá:** esta época tem poucos dias de jogos.", ""], []
    corte = dias[-dias_teste]; tr, te = [x for x in D if x["d"] < corte], [x for x in D if x["d"] >= corte]
    T += [f"Treino: até {max(x['d'] for x in tr)}, com a época passada ({len(tr)} casos). Teste: {corte} a {dias[-1]} ({len(te)} casos). Erro = média do que falha por jogo.", "",
          "| Peça | Atual | Melhor no treino | Erro atual → candidato | Diferença (99%) | Decisão |", "|---|---|---|---|---|---|"]
    rec = []; J = len({x["g"] for x in te})

    def testa(nome, ops, atual, f, s, txt=str):
        e = lambda V, o: sum(abs(f(x, o) - x["y"][s]) for x in V) / len(V)
        c = min(ops, key=lambda o: (round(e(tr, o), 5), o != atual))
        ic = intervalo([(x["g"], abs(f(x, c) - x["y"][s]) - abs(f(x, atual) - x["y"][s])) for x in te]); dec = veredicto(ic, len(te), J, c != atual)
        T.append(f"| {nome} | {txt(atual)} | {txt(c)} | {e(te, atual):.3f} → {e(te, c):.3f} | {ic[0]:+.3f} [{ic[1]:+.3f}, {ic[2]:+.3f}] | {dec} |")
        if dec.startswith("✅"):
            rec.append(f"{nome}: {txt(atual)} → {txt(c)}")

    testa("Minutos: meia-vida (jogos)", VIDAS_MIN, 5, lambda x, o: x["mp"][o], "min")
    testa("Pontos: meia-vida do ritmo", VIDAS, 20, lambda x, o: x["pts"][o] * x["mp"][5], "pts")
    testa("Ressaltos: meia-vida do ritmo", VIDAS, 20, lambda x, o: x["reb"][o] * x["mp"][5], "reb")
    testa("Pontos sem a sorte dos lançamentos", ["não", "sim"], "não", lambda x, o: (x["ts"] if o == "sim" else x["pts"][20]) * x["mp"][5], "pts")
    return T + ["", "- Contas simplificadas: sem defesa, ritmo do jogo, lesões nem blowout. Se alguma peça passar aqui, falta testá-la no modelo completo contra as linhas.", ""], rec


def main():
    a = argparse.ArgumentParser(description="Relatório do treino mensal (não muda nada).")
    a.add_argument("--dados", default=os.path.join(RAIZ, "data")); a.add_argument("--saida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "relatorios")); a.add_argument("--teste", type=int, default=14, help="dias de jogos guardados para o teste")
    o = a.parse_args()
    if o.teste < 5:
        a.error("--teste tem de ser 5 ou mais")
    with open(os.path.join(RAIZ, "index.html"), encoding="utf-8") as g:
        K, ver = atuais(g.read())
    L = ler(os.path.join(o.dados, "league.json")); C = L["cols_p"]
    res = {(str(r["pid"]), r["date"]): r for r in (dict(zip(C, x)) for x in L["cur"]["p"]) if r["min"] and r["min"] > 0}
    hoje = datetime.date.today().isoformat()
    A, r1 = pesos(linhas_proj(o.dados, res), K, ver, o.teste); B, r2 = pecas(pecas_dados(L), o.teste); rec = r1 + r2
    ajuda = ["**O que é isto?** Uma vez por mês, o robô do Barros Lab (o teu site de props da NBA) vê se o modelo das projeções pode melhorar com os jogos que já aconteceram. É só um relatório: não mudou nada.", "",
             "**O que tens de fazer:** " + ("há uma mudança para ver. Abre o Claude Code no projeto e escreve **\"vê o treino mensal\"**. Nada muda sem o teu OK." if rec else "nada. Se quiseres que te explique os números, abre o Claude Code no projeto e escreve **\"vê o treino mensal\"**."), ""]
    T = [f"# Treino mensal · {hoje}", "", *ajuda, f"Modelo atual: versão {ver}.", "", "## Conclusão", ""]
    T += [f"- {x}" for x in rec] + ["", "Antes de mudar: confirmar no modelo completo, discutir, e subir `PJVER`."] if rec else ["**Não mudar nada.** Nenhum candidato ganhou com folga suficiente."]
    T += [""] + A + B
    os.makedirs(o.saida, exist_ok=True); f = os.path.join(o.saida, f"treino-{hoje}.md")
    with open(f, "w", encoding="utf-8") as g:
        g.write("\n".join(T))
    print("\n".join(T)); print("Guardado em", os.path.abspath(f))


if __name__ == "__main__":
    main()
