// Regista os picks das listas de Projeções em data/picks.json.
// Corre no GitHub Actions a seguir à recolha das linhas: abre o site (servido localmente) num Chrome sem janela
// e lê window.BLpicks(), que aplica exatamente os mesmos filtros que as listas da página.
// Cada pick guarda a 1.ª vez que apareceu (f = entrada) e a última vez antes do jogo (z).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright-core';
import { mergeProj } from './proj_store.mjs';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const OUT = path.join(ROOT, 'data', 'picks.json');
const TYPES = { '.html': 'text/html', '.json': 'application/json', '.js': 'text/javascript', '.css': 'text/css' };

const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const f = path.join(ROOT, u === '/' ? 'index.html' : u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => server.listen(8765, r));

let picks = null, proj = null, games = [], alt = [], cons = [], disp = [];
const readJ = f => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, 'data', f), 'utf8')); } catch { return null; } };
const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: 'chrome' });
try {
  const page = await browser.newPage();
  await page.route(u => !u.href.startsWith('http://localhost:8765/'), r => r.abort());  // só o próprio site (sem fotos nem fontes)
  page.on('pageerror', e => console.log('erro na página:', e.message));
  await page.goto('http://localhost:8765/index.html#projecoes', { waitUntil: 'domcontentloaded' });
  for (let i = 0; i < 60 && picks == null; i++) {
    await page.waitForTimeout(500);
    picks = await page.evaluate(() => (window.BLpicks ? window.BLpicks() : null));
  }
  try { if (picks != null) games = await page.evaluate(() => window.BLday()); } catch (e) { console.log('jogos do dia: erro na página:', e.message); }
  try { if (picks != null) alt = await page.evaluate(() => window.BLalt()) || []; } catch (e) { console.log('extra: erro na página:', e.message); }
  try { if (picks != null) disp = await page.evaluate(() => window.BLdisp()) || []; } catch (e) { console.log('disparadas: erro na página:', e.message); }
  // consenso FanDuel + DraftKings contra a 22bet: só quando as três foram recolhidas nesta corrida
  try {
    const { consFresh } = await import('./cons_store.mjs'), dk = readJ('dk.json'), bk = readJ('books.json'), ln = readJ('lines.json');
    if (picks != null && dk && consFresh(Date.now(), dk.updated, bk?.books?.['22bet']?.at, ln?.updated)) cons = await page.evaluate(d => window.BLcons(d), dk.props) || [];
  } catch (e) { console.log('consenso: erro na página:', e.message); }
  // todas as projeções; se falhar, os picks gravam-se na mesma
  try { if (picks != null) proj = await page.evaluate(() => window.BLproj()); } catch (e) { console.log('projeções: erro na página:', e.message); }
} finally { await browser.close(); server.close(); }

if (picks == null) { console.log('A página não deu picks (sem jogos ou dados por carregar).'); process.exit(0); }

const db = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT, 'utf8')) : { picks: {} };
db.picks = db.picks || {};
for (const v of Object.values(db.picks)) { delete v.fbt; delete v.zbt; }  // a Betano deixou de ser registada
const now = new Date().toISOString();
let novos = 0;
for (const p of picks) {
  const k = `${p.d}|${p.id}|${p.mk}|${p.s}`;
  const snap = { l: p.l, o: p.o, c: p.c, e: p.e, mu: p.mu, fr: p.fr, om: p.om, rk: p.rk, cn: p.cn, en: p.en, eb: p.eb, ts: now };
  if (!db.picks[k]) { db.picks[k] = { d: p.d, utc: p.utc, id: p.id, key: p.key, n: p.n, t: p.t, op: p.op, mk: p.mk, s: p.s, f: snap }; novos++; }
  db.picks[k].z = snap;
  // 22bet: 1.ª vez que a vimos com este pick (entrada) e a última antes do jogo (fecho)
  for (const [src, f, z] of [['b22', 'f22', 'z22']]) {
    const b = p[src]; if (!b || b.l == null) continue;
    const s2 = { ...b, ts: now };
    if (!db.picks[k][f]) db.picks[k][f] = s2;
    db.picks[k][z] = s2;
  }
}
// Top do dia em teste (só acrescenta k.rec e db.top); se falhar, os picks gravam-se na mesma
try { const { lockRec } = await import('./rec_store.mjs'); const r = lockRec(db, picks, games, now); console.log(`top do dia: ${r.top} escolhidos · ${r.novos} novos desde então`); } catch (e) { console.log('top do dia: não gravado:', e.message); }
try { const { lockExtra } = await import('./rec_store.mjs'); console.log(`extra (matchup 50%): ${lockExtra(db, alt, picks, now)} escolhidos`); } catch (e) { console.log('extra: não gravado:', e.message); }
try { const { lockCons } = await import('./cons_store.mjs'); if (cons.length) console.log(`consenso: ${cons.length} linhas comparadas · ${lockCons(db, cons, now)} picks novos`); } catch (e) { console.log('consenso: não gravado:', e.message); }
try { const { lockDisp } = await import('./disp_store.mjs'); console.log(`projeção disparada: ${disp.length} linhas agora · ${lockDisp(db, disp, now)} novas`); } catch (e) { console.log('disparadas: não gravado:', e.message); }
db.updated = now;
fs.writeFileSync(OUT, JSON.stringify(db));
console.log(`picks nas listas agora: ${picks.length} · novos: ${novos} · total registado: ${Object.keys(db.picks).length}`);

// todas as projeções, um ficheiro por dia de jogos (só se escreve quando há algo novo a guardar)
try {
  const DIR = path.join(ROOT, 'data', 'proj');
  const days = {};
  for (const r of proj || []) (days[r.d] = days[r.d] || []).push(r);
  for (const [d, rows] of Object.entries(days)) {
    const f = path.join(DIR, `${d}.json`);
    const { db: out, n } = mergeProj(fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null, d, rows, Date.parse(now));
    if (n) { fs.mkdirSync(DIR, { recursive: true }); fs.writeFileSync(f, JSON.stringify(out)); }
    console.log(`projeções ${d}: ${rows.length} com linha · ${n} gravadas agora · ${Object.keys(out.r).length} no ficheiro`);
  }
} catch (e) { console.log('projeções: não gravadas:', e.message); }
