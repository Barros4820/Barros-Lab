// Lista "Consenso" EM TESTE: a odd da 22bet paga 2 ou mais pontos acima do justo, segundo a média da FanDuel e da DraftKings sem margem.
// Não usa a projeção do modelo para escolher (só a dispersão do jogador, para passar uma probabilidade de uma linha para outra).
// Cada pick fica com a linha e a odd da 1.ª vez que cumpriu a regra, e não muda mais. Guarda-se em db.cons = { 'dia|id|mercado|lado': {..., f} }; não toca em picks, top nem extra.
// Não mudar a regra a meio do teste (até janeiro de 2027); se mudar, subir CONS_V.
export const CONS_V = 1, CONS_MIN = .02, FRESH_MS = 20 * 6e4;

// só com as três casas recolhidas na mesma corrida
export const consFresh = (now, ...ats) => ats.every(a => { const t = Date.parse(a); return t <= now + 6e4 && now - t <= FRESH_MS; });

export function lockCons(db, rows, ts) {
  const now = Date.parse(ts), X = db.cons = db.cons || {};
  let n = 0;
  for (const r of rows || []) {
    if (!(Date.parse(r.utc) > now)) continue;
    for (const [s, o, c, fp, dp] of [['o', r.o, r.p, r.fp, r.dp], ['u', r.u, 1 - r.p, 1 - r.fp, 1 - r.dp]]) {
      if (o == null || !Number.isFinite(c)) continue;
      const e = c - (o < 0 ? -o / (-o + 100) : 100 / (o + 100)), k = `${r.d}|${r.id}|${r.mk}|${s}`, x = v => +v.toFixed(4);
      if (!(e > CONS_MIN) || X[k]) continue;
      X[k] = { d: r.d, utc: r.utc, id: r.id, key: r.key, n: r.n, t: r.t, op: r.op, mk: r.mk, s, f: { l: r.l, o, c: x(c), e: x(e), fl: r.fl, fp: x(fp), dl: r.dl, dp: x(dp), mu: r.mu, ts, v: CONS_V } };
      n++;
    }
  }
  return n;
}
