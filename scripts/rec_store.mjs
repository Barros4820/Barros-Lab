// Recomendados EM TESTE: duas ordens registadas em paralelo, sem mexer nas listas nem nos campos f, z, f22 e z22 dos picks.
//   m = pela vantagem do modelo (hipótese do modelo menos a do mercado sem margem) · e = pela margem (hit chance menos a que a odd exige)
// Filtro igual nas duas: está nas listas, margem positiva (pesos novos), projeção do lado da aposta, jogo por começar.
// Em cada ordem: 1 por jogador e até 20 por dia de jogos (rk = ordem de escolha; os 10 primeiros são os mesmos que com limite de 10). Um pick já fixado nunca sai nem é trocado.
// Só acrescenta k.rec = { m?: momento, e?: momento }, com a linha e a odd de quando foi escolhido.
// Não mudar a regra a meio do teste; se mudar, subir REC_V.
export const REC_MAX = 20, REC_V = 1;
const ORD = { m: p => p.g, e: p => p.en };

export function lockRec(picks, list, ts) {
  const now = Date.parse(ts), days = {};
  let n = 0;
  for (const p of list) if (p.en > 0 && p.g > 0 && (p.mu > p.l) === (p.s === 'o') && Date.parse(p.utc) > now) (days[p.d] = days[p.d] || []).push(p);
  for (const [d, v] of Object.entries(days)) for (const [w, f] of Object.entries(ORD)) {
    const has = Object.values(picks).filter(k => k.d === d && k.rec && k.rec[w]), who = new Set(has.map(k => k.id));
    let c = has.length;
    for (const p of [...v].sort((a, b) => f(b) - f(a) || b.cn - a.cn)) {
      if (c >= REC_MAX) break;
      const k = picks[`${p.d}|${p.id}|${p.mk}|${p.s}`];
      if (!k || who.has(p.id)) continue;
      (k.rec = k.rec || {})[w] = { l: p.l, o: p.o, c: p.cn, e: p.en, mu: p.mu, g: p.g, fr: p.fr, om: p.om, rk: ++c, ts, v: REC_V, ...(p.b22 && p.b22.l != null ? { b22: { ...p.b22, ts } } : {}) };
      who.add(p.id); n++;
    }
  }
  return n;
}
