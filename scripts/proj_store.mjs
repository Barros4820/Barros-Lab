// Regras de gravação de data/proj/AAAA-MM-DD.json (todas as projeções com linha, um ficheiro por dia de jogos).
// Só três momentos por projeção, para o repositório não crescer a cada recolha:
//   [0] 1.ª vez que apareceu · [1] 1.ª recolha a 10h ou menos do jogo (null se só apareceu depois disso) · [2] última antes do jogo
// Formato: p = { id: [nome, equipa, adversário, início UTC, chave] }, r = { 'id|mercado': [momento, momento, momento] }, colunas em cols.
// falta = minutos que faltavam para o jogo; pover/cover = probabilidade de over do modelo e a mostrada no site;
// l22/oo22/ou22 = linha principal da 22bet; oo22f/ou22f = odds da 22bet na linha da FanDuel, quando a principal dela é outra;
// fora: 1 = linha muito longe (outro papel), 2 = muito perto da linha, 4 = estava nas listas (somam-se); v = versão do modelo;
// mu0/min0/pover0 = o mesmo com o modelo de antes da role (até 23 dez), para comparar os dois em jogos que nenhum viu;
// cin = minutos que vieram do cinco da NBA (desde 2026-12-26a), já incluídos em min: sem ele, mu seria mu·(min−cin)/min.
export const PROJ_COLS = ['falta', 'l', 'oo', 'ou', 'mu', 'min', 'pover', 'cover', 'minOut', 'l22', 'oo22', 'ou22', 'oo22f', 'ou22f', 'fora', 'v', 'mu0', 'min0', 'pover0', 'cin'];
export const MID = 600, LAST = 90;

export function mergeProj(db, d, rows, now) {
  db = db || { d, cols: PROJ_COLS, p: {}, r: {} };
  db.cols = PROJ_COLS;  // colunas novas só se acrescentam no fim
  let n = 0;
  for (const x of rows) {
    const left = Math.round((Date.parse(x.p[3]) - now) / 60000);
    if (x.d !== d || !(left > 0)) continue;
    const k = `${x.id}|${x.mk}`, snap = [left, ...x.s];
    db.p[x.id] = x.p;
    const m = db.r[k];
    if (!m) { db.r[k] = [snap, null, left <= LAST ? snap : null]; n++; continue; }
    if (!m[1] && left <= MID && m[0][0] > MID) { m[1] = snap; n++; }
    if (left <= LAST) { m[2] = snap; n++; }
  }
  return { db, n };
}
