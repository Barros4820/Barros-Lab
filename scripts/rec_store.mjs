// Top do dia EM TESTE: duas ordens registadas em paralelo, sem mexer nas listas nem nos campos f, z, f22 e z22 dos picks.
//   m = pela vantagem do modelo (hipótese do modelo menos a do mercado sem margem) · e = pela margem (hit chance menos a que a odd exige)
// Filtro igual nas duas: está nas listas, margem positiva (pesos novos), projeção do lado da aposta. Em cada ordem, 1 por jogador.
//   Top do dia: escolhido UMA vez, na 1.ª recolha a partir das 14h45 de Lisboa com todos os jogos do dia por começar, até 20. Não muda mais.
//   Novos (nov: 1): os que só passaram a cumprir as regras depois disso, até 20, contados à parte.
// Só acrescenta k.rec = { m?: momento, e?: momento } aos picks e db.top = { dia: { ts, m, e, late? } } (late = já havia jogos a decorrer, por isso não houve Top).
// v = versão da regra (1 = a de 22 dez às 3h, que ia acrescentando; não conta). Não mudar a regra a meio do teste; se mudar, subir REC_V.
export const REC_MAX = 20, REC_V = 2, REC_AT = '14:45';
const ORD = { m: p => p.g, e: p => p.en };
const lx = t => { const o = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Lisbon', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(t).map(x => [x.type, x.value])); return `${o.year}-${o.month}-${o.day} ${o.hour}:${o.minute}`; };

// games = todos os jogos da página [{ d, utc }], incluindo os que já começaram
export function lockRec(db, list, games, ts) {
  const now = Date.parse(ts), picks = db.picks, res = { top: 0, novos: 0 };
  for (const d of new Set(games.map(g => g.d))) {
    const utc = games.filter(g => g.d === d).map(g => Date.parse(g.utc));
    if (lx(new Date(now)) < `${d} ${REC_AT}` || !utc.some(t => t > now)) continue;
    const v = list.filter(p => p.d === d && p.en > 0 && p.g > 0 && (p.mu > p.l) === (p.s === 'o') && Date.parse(p.utc) > now);
    const day = (db.top || {})[d], late = !day && utc.some(t => t <= now), first = !day && !late, cnt = {};
    for (const [w, f] of Object.entries(ORD)) {
      const has = Object.values(picks).filter(k => k.d === d && k.rec && k.rec[w] && k.rec[w].v === REC_V), who = new Set(has.map(k => k.id));
      let c = first ? 0 : has.filter(k => k.rec[w].nov).length;
      for (const p of [...v].sort((a, b) => f(b) - f(a) || b.cn - a.cn)) {
        if (c >= REC_MAX) break;
        const k = picks[`${p.d}|${p.id}|${p.mk}|${p.s}`];
        if (!k || who.has(p.id)) continue;
        (k.rec = k.rec || {})[w] = { l: p.l, o: p.o, c: p.cn, e: p.en, mu: p.mu, g: p.g, fr: p.fr, om: p.om, rk: ++c, ts, v: REC_V, ...(first ? {} : { nov: 1 }), ...(p.b22 && p.b22.l != null ? { b22: { ...p.b22, ts } } : {}) };
        who.add(p.id); res[first ? 'top' : 'novos']++;
      }
      cnt[w] = first ? c : 0;
    }
    if (!day) (db.top = db.top || {})[d] = { ts, ...cnt, ...(late ? { late: 1 } : {}) };
  }
  return res;
}
