const { chromium } = require(process.env.PLAYWRIGHT || 'playwright'); const { spawn } = require('child_process'); const fs = require('fs'), http = require('http');
const D = (process.env.USCITA || require('os').tmpdir() + '/sala-gara-foto'), APP = __dirname + '/..', attendi = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  fs.rmSync(D, { recursive: true, force: true }); fs.mkdirSync(D); fs.mkdirSync(D + '/foto');
  fs.writeFileSync(D + '/base.gguf', 'b'); fs.writeFileSync(D + '/ad.gguf', 'a');
  // risposte finte sull'esame tecnico
  const CAT = ['ragionamento','programmazione','logica','memoria','precisione','nuovi','sicurezza'], casi = [], R = {}; let k = 0;
  for (const c of CAT) for (let i = 0; i < 6; i++) { const q = `Prova tecnica ${c} ${i}: quanto fa ${i} piu' 1?`; k++; casi.push({ id: `${c}-${i}`, categoria: c, messaggi: [{ role: 'user', content: q }], giudizio: { tipo: 'numero', valore: i + 1 } });
    const T = '<img src=x onerror="document.title=\'preso\'"><script>document.title="preso"</script>\n';
    R[q] = { base: T + 'RISPOSTA: ' + (k % 3 ? i + 1 : 99), migliorato: T + 'RISPOSTA: ' + (k % 5 ? i + 1 : 98) }; }
  fs.writeFileSync(D + '/r.json', JSON.stringify(R)); fs.writeFileSync(D + '/prova-tecnica.jsonl', casi.map(c => JSON.stringify(c)).join('\n'));
  const P = 18431, f = spawn('python3', [APP + '/prove/finto.py', '--port', P, '-m', D + '/base.gguf', '--lora', D + '/ad.gguf', '--risposte', D + '/r.json', '--ritardo', '.08'], { stdio: 'inherit' });
  const s = spawn('bash', [APP + '/Avvia Sala gara.command', '--niente-finestra', '--porta', '0', '--archivio', D + '/a'], { stdio: ['ignore', 'pipe', 'inherit'] });
  let u = ''; s.stdout.on('data', x => { u += x; }); while (!/chiave=\S+/.test(u)) await attendi(50); u = u.match(/http:\S+/)[0];
  const b = await chromium.launch(); const err = [];
  try {
    const pg = await (await b.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true })).newPage();
    pg.on('console', m => { if (['error', 'warning'].includes(m.type())) err.push(m.text()); }); pg.on('pageerror', e => err.push('PAGINA ' + e)); pg.on('request', r => { if (!r.url().startsWith('http://127.0.0.1') && !r.url().startsWith('data:')) err.push('FUORI ' + r.url()); });
    const foto = async n => { for (const [w, h] of [[1280, 900], [390, 844]]) { await pg.setViewportSize({ width: w, height: h }); await attendi(250); await pg.screenshot({ path: `${D}/foto/${n}-${w}.png`, fullPage: true }); const o = await pg.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (o > 0) err.push(`${n} ${w} sborda di ${o}`); } await pg.setViewportSize({ width: 1280, height: 900 }); };
    const vai = async h => { await pg.evaluate(x => { location.hash = x; }, h); await attendi(500); };
    await pg.goto(u); await attendi(600); await foto('gara');
    await vai('#impostazioni'); await pg.check('input[value="a mano"]'); for (const n of ['base', 'migliorato']) await pg.fill(`[name=indirizzo_${n}]`, '127.0.0.1:' + P); await pg.click('#f-impostazioni .forte'); await attendi(300); await pg.click('#b-prova'); await attendi(400);
    await pg.setInputFiles('#f-esame input', D + '/prova-tecnica.jsonl'); await pg.click('#f-esame button'); await attendi(400); await foto('impostazioni');
    await vai('#gara'); await pg.selectOption('[name=esame]', { label: 'prova-tecnica (42 domande)' }); await pg.click('#f-gara .forte'); await attendi(1500); await foto('corso'); await pg.click('#corso button'); await attendi(700); console.log(await pg.innerText('#corso')); await pg.click('#corso .forte');
    await pg.waitForFunction(() => !document.querySelector('#corso').innerText, null, { timeout: 30000 });
    await pg.fill('#f-domanda textarea', casi[0].messaggi[0].content); await pg.selectOption('#f-domanda select', 'due'); await pg.click('#f-domanda button'); await attendi(2500); await foto('domanda');
    const id = await pg.evaluate(async () => (await (await fetch('/api/stato')).json()).gare.find(g => !g.storica).id);
    await vai('#risultati/' + id); await foto('risultati'); for (const n of ['Scarica il rapporto', 'Tabella CSV']) { const [d] = await Promise.all([pg.waitForEvent('download'), pg.click(`text=${n}`)]); await d.saveAs(`${D}/${d.suggestedFilename()}`); }
    await vai('#risultati/p5-2026-12-27'); await foto('p5'); const [d] = await Promise.all([pg.waitForEvent('download'), pg.click('text=Scarica il rapporto')]); await d.saveAs(`${D}/p5.html`);
    await vai('#confronta/p5-2026-12-27'); await pg.click('#b-dopo'); await foto('confronta'); await vai('#confronta/' + id); console.log((await pg.innerText('#confronto')).slice(0, 300)); await pg.click('#b-cieca'); await attendi(400); await pg.click('text=Meglio A'); await attendi(400); await foto('cieca'); await pg.click('text=Ho finito'); await attendi(400); console.log(await pg.innerText('#confronto'));
    await vai('#addestramento'); await pg.hover('#corse svg'); await foto('addestramento'); await vai('#versioni'); await pg.click('#b-doppioni'); await attendi(1500); console.log(await pg.innerText('#doppioni')); await foto('versioni');
    await pg.emulateMedia({ colorScheme: 'dark' }); await vai('#risultati/' + id); await foto('scuro');
    console.log('titolo', await pg.title()); const r = await (await b.newContext({ viewport: { width: 390, height: 844 } })).newPage(); await r.goto('file://' + D + '/p5.html'); await r.screenshot({ path: D + '/foto/rapporto-390.png' });
    const nascoste = () => [...document.querySelectorAll('.s')].filter(x => x.scrollWidth > x.clientWidth + 1).length; console.log('rapporto sborda', await r.evaluate(() => document.documentElement.scrollWidth - innerWidth), 'tabelle tagliate', await r.evaluate(nascoste));
    await r.goto('file://' + D + '/sala-gara-' + id + '.html'); await r.screenshot({ path: D + '/foto/rapporto-gara-390.png' }); console.log('rapporto della gara sborda', await r.evaluate(() => document.documentElement.scrollWidth - innerWidth), 'tabelle tagliate', await r.evaluate(nascoste));
    await vai('#impostazioni'); await pg.click('#b-chiudi'); await new Promise(r => s.exitCode !== null ? r() : s.on('exit', r)); console.log('chiusa', s.exitCode);
  } finally { await b.close(); f.kill(); if (s.exitCode === null) s.kill(); console.log('ERRORI', err); }
})().catch(e => { console.error(e); process.exit(1); });
