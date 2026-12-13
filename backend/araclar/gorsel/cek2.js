const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const tarifler = JSON.parse(fs.readFileSync(process.env.TARIF, 'utf8'));
  const sec = process.env.SEC ? process.env.SEC.split('|') : Object.keys(tarifler);
  const cikis = process.env.CIKIS; fs.mkdirSync(cikis, { recursive: true });
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage({ viewport: { width: 800, height: 600 } });
  p.on('console', m => { if (m.type() === 'error') console.log('KONSOL', m.text()); });
  p.on('pageerror', e => console.log('HATA', e.message));
  await p.goto('http://127.0.0.1:8765/gorsel/render2.html');
  await p.waitForFunction(() => window.hazir === true, null, { timeout: 30000 });
  let el = await p.$('#sahne'); let i = 0; const t0 = Date.now();
  for (const k of sec) {
    if (!tarifler[k]) { console.log('yok', k); continue; }
    if (process.env.ATLA && fs.existsSync(`${cikis}/${k}.jpg`)) continue;
    if (i > 0 && i % 6 === 0) { await p.reload(); await p.waitForFunction(() => window.hazir === true, null, { timeout: 30000 }); }
    try { await p.evaluate(t => window.ciz(t), tarifler[k].tarif); }
    catch (e) { console.log('CIZIM HATA', k, e.message); continue; }
    el = await p.$('#sahne');
    await el.screenshot({ path: `${cikis}/${k}.jpg`, type: 'jpeg', quality: 86 });
    if (++i % 25 === 0) console.log(i, ((Date.now() - t0) / i / 1000).toFixed(2) + ' sn/görsel');
  }
  console.log('bitti', i); await b.close();
})();
