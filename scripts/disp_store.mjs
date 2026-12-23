// Lista "Projeção disparada" EM TESTE: linhas que ficam fora das listas por a projeção estar a mais de 40% da linha (linha de 3 ou mais; r.role em index.html).
// Não são picks: servem para ver, em janeiro de 2027, se estas projeções acertam. 1 por jogador e por dia, a mais distante quando apareceu; linha e odd da 1.ª vez, que não mudam mais.
// Guarda-se em db.disp = { 'dia|id|mercado|lado': { ..., f: momento, z22?: última 22bet enquanto ainda está a mais de 40% } }; não toca em picks, top, extra nem cons.
// rec: 1 = refeito a partir de data/proj (21 e 22 dez, antes de a lista existir). Não mudar a regra a meio do teste; se mudar, subir DISP_V.
export const DISP_V = 1;
const dist = r => Math.abs(r.mu / r.l - 1);
export function lockDisp(db, rows, ts) {
  const now = Date.parse(ts), X = db.disp = db.disp || {}, who = new Set(Object.values(X).map(k => `${k.d}|${k.id}`));
  let n = 0;
  for (const r of (rows || []).filter(r => r.o != null && Date.parse(r.utc) > now).sort((a, b) => dist(b) - dist(a))) {
    const k = `${r.d}|${r.id}|${r.mk}|${r.s}`, b = r.b22 && r.b22.l != null ? { ...r.b22, ts } : null;
    if (!who.has(`${r.d}|${r.id}`)) {
      who.add(`${r.d}|${r.id}`); n++;
      X[k] = { d: r.d, utc: r.utc, id: r.id, key: r.key, n: r.n, t: r.t, op: r.op, mk: r.mk, s: r.s, f: { l: r.l, o: r.o, c: r.c, e: r.e, mu: r.mu, min: r.min, fr: r.fr, om: r.om, ts, v: DISP_V, ...(b ? { b22: b } : {}) } };
    }
    if (X[k] && b) X[k].z22 = b;
  }
  return n;
}
