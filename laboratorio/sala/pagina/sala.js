'use strict';
// I testi dei modelli entrano nella pagina solo come testo (textContent): non diventano mai HTML ne' comandi.
const $ = q => document.querySelector(q);
const NOMI = { base: 'Base', migliorato: 'Migliorato' }, NM = 'non misurato';
const GETTONE = $('meta[name=gettone]').content;
let S = null, DATI = [], cieco = false, gara = null, posto = 0, visto = {};

function el(t, a, ...figli) {
  const e = document.createElement(t);
  for (const [k, v] of Object.entries(a || {})) {
    if (v == null || v === false) continue;
    if (k === 'click') e.addEventListener('click', v); else if (k === 'classe') e.className = v; else e.setAttribute(k, v === true ? '' : v);
  }
  for (const f of figli.flat(9)) if (f != null && f !== false) e.append(f instanceof Node ? f : String(f));
  return e;
}
const num = (x, n = 1) => x == null ? NM : x.toLocaleString('it-IT', { maximumFractionDigits: n, minimumFractionDigits: 0 });
const perc = x => num(x * 100, 0) + '%';
const pi = p => p > 0 && p < .001 ? 'meno di 0,001' : num(p, 3);
const quando = s => { const d = new Date(s); return isNaN(d) ? s : d.toLocaleString('it-IT', s.length > 10 ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' }); };
const nome = m => el('span', { classe: 'nome' }, el('i', { classe: m === 'base' ? 'b' : 'm' }), NOMI[m]);
const corta = x => x ? x.length > 24 ? x.slice(0, 12) + '…' + x.slice(-6) : x : NM;
const impronta = x => el('span', { classe: 'imp', title: x || NM }, 'impronta ', x ? corta(x) : 'non misurata');
const ESITI = { 'in uso': ['si', 'base di partenza'], 'passa': ['si', 'ha passato l\'esame'], 'non passa': ['no', 'NON ha passato l\'esame'], 'escluso': ['no', 'esclusa dalla gara'], 'non misurato': ['nota', 'mai esaminata'] };
ESITI.sconosciuta = ['no', 'versione sconosciuta'];
const esito = e => el('span', { classe: (ESITI[e] || ['nota'])[0] }, (ESITI[e] || [0, e])[1]);

function tabella(testa, righe, alta = true) {
  return el('div', { classe: 'tabella' + (alta ? ' alta' : '') }, el('table', null, el('tr', null, testa.map(x => el('th', null, x))),
    righe.map(r => el('tr', null, r.map((x, i) => el('td', { 'data-t': i && testa[i] ? testa[i] : null }, x == null ? NM : x))))));
}

let spegni;
function avviso(t, resta) {
  const a = $('#avviso'); a.textContent = t; a.hidden = !t; clearTimeout(spegni);
  if (t && !resta) spegni = setTimeout(() => { a.hidden = true; }, 7000);
}
async function prendi(via) {
  const r = await fetch(via), d = await r.json();
  if (!r.ok) throw new Error(d.errore || 'Qualcosa è andato storto');
  return d;
}
async function fai(azione, dati, detto) {
  try {
    const r = await fetch('/api/' + azione, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Gettone': GETTONE }, body: JSON.stringify(dati || {}) }), d = await r.json();
    if (!r.ok) throw new Error(d.errore);
    avviso(detto || ''); await aggiorna(true); return d.dati || true;
  } catch (e) { avviso(e instanceof TypeError ? 'Sala gara non risponde: è stata chiusa?' : e.message); return null; }
}
// Ridisegna un pezzo solo se i suoi dati sono cambiati, cosi' chi sta leggendo o premendo non perde il posto.
function disegna(dove, dati, f) {
  const k = JSON.stringify(dati); if (visto[dove] === k) return; visto[dove] = k;
  const n = f(); $(dove).replaceChildren(...[n].flat(9).filter(x => x));
}
function opzioni(s, voci, vuoto) {
  const k = JSON.stringify([voci, vuoto]); if (s.dataset.k === k) return; const v = s.value; s.dataset.k = k;
  s.replaceChildren(...(vuoto != null ? [el('option', { value: '' }, vuoto)] : []), ...voci.map(([a, b]) => el('option', { value: a }, b)));
  if ([...s.options].some(o => o.value === v)) s.value = v;
}
const titolo = g => `${g.storica ? 'Storica · ' : g.importata ? 'Portata da un file · ' : ''}${quando(g.quando)} · ${g.esame.nome}`;

/* ---- Gara ---- */
function garaAttiva() {
  const g = S.gare.find(x => x.id === S.attiva) || (!S.occupato && S.gare.find(x => !x.storica && !x.importata && ['ferma', 'in attesa', 'interrotta'].includes(x.stato)));
  if (!g) return S.occupato ? [el('div', { classe: 'scheda' }, el('p', { 'aria-live': 'polite' }, S.passo || 'Sto lavorando…'), el('button', { click: () => fai('gara/ferma') }, 'Ferma'))] : [];
  const va = g.id === S.attiva;
  return el('div', { classe: 'scheda' }, el('h2', null, va ? 'Gara in corso' : { ferma: 'Gara ferma', 'in attesa': 'La gara ti aspetta', interrotta: 'Gara interrotta' }[g.stato]),
    el('p', null, g.esame.nome), el('progress', { max: g.da_fare || 1, value: g.fatte, 'aria-label': 'Risposte date' }), el('p', null, `${g.fatte} risposte su ${g.da_fare}`, va && S.passo ? '. ' + S.passo : ''),
    g.messaggio && el('p', null, g.messaggio),
    el('p', { classe: 'bottoni' }, va ? el('button', { click: () => fai('gara/ferma') }, 'Ferma') : el('button', { classe: 'forte', click: () => fai('gara/riprendi', { id: g.id }) }, 'Riprendi'),
      el('a', { classe: 'bottone', href: '#risultati/' + g.id }, 'Guarda i risultati')));
}
function moduli() {
  const f = $('#f-gara');
  opzioni(f.esame, S.esami.map(e => [e.impronta, `${e.nome} (${e.domande} domande)`]), S.esami.length ? null : 'Nessun esame: aggiungine uno nelle Impostazioni');
  opzioni(f.versione, S.versioni.filter(v => !['in uso', 'escluso'].includes(v.esito)).map(v => [v.id, v.nome + (v.esito === 'non passa' ? ' (NON ha passato l\'esame)' : '')]));
  f.querySelector('button.forte').disabled = S.occupato || !S.esami.length;
  $('#f-domanda button').disabled = S.occupato;
  note();
  const vv = S.versioni.map(v => [v.id, v.nome]), dd = DATI.map(d => [d.id, d.versione + (d.mio ? ' (mio)' : '')]);
  opzioni($('#f-versione').genitore, vv, 'nessuna'); opzioni($('#f-versione').dati, dd, 'nessuno'); opzioni($('#f-dati').genitore, dd, 'nessuno');
  for (const q of ['#s-risultati', '#s-confronta']) opzioni($(q), S.gare.map(g => [g.id, titolo(g)]));
}
function note() {
  const f = $('#f-gara'), e = S.esami.find(x => x.impronta === f.esame.value), v = S.versioni.find(x => x.id === f.versione.value);
  $('#n-esame').textContent = e ? Object.entries(e.categorie).map(([k, n]) => `${k} ${n}`).join(', ') : '';
  $('#n-versione').textContent = !f.migliorato.checked ? '' : v ? v.esito === 'non passa' ? 'Questa versione non ha passato l\'esame: può gareggiare, ma Sala gara non la dichiarerà vincitrice.' : v.note || '' : '';
  f.versione.disabled = !f.migliorato.checked;
}
function libera() {
  const q = S.domanda; if (!q) return [];
  return [el('p', { classe: 'domanda' }, q.testo), el('div', { classe: 'due' }, q.concorrenti.map(n => { const r = q.risposte[n];
    return el('div', null, el('h3', null, nome(n)), !r ? el('p', { classe: 'nota' }, q.finita ? 'Nessuna risposta' : 'Sta rispondendo…') : r.errore ? el('p', { classe: 'no' }, r.errore)
      : [el('div', { classe: 'testo' }, r.testo || '(vuota)'), el('p', { classe: 'nota' }, num(r.secondi) + ' secondi', r.tagliata ? ', tagliata: era troppo lunga' : '')]); }))];
}

/* ---- Risultati ---- */
function pista(m, x) {
  const p = el('div', { classe: 'pista' });
  if (x) { const s = el('span'), b = el('b'); s.style.left = x.intervallo[0] * 100 + '%'; s.style.width = (x.intervallo[1] - x.intervallo[0]) * 100 + '%'; b.style.left = x.quota * 100 + '%'; p.append(s, b); }
  const t = x ? `${NOMI[m]}: ${perc(x.quota)}, fra ${perc(x.intervallo[0])} e ${perc(x.intervallo[1])}, ${x.casi} domande` : NM;
  return el('div', { classe: 'linea ' + (m === 'base' ? 'b' : 'm'), title: t }, nome(m), p, el('span', { classe: 'n' }, x ? [el('strong', null, perc(x.quota)), ` (${perc(x.intervallo[0])}–${perc(x.intervallo[1])})`] : NM));
}
function categoria(k, v) {
  const c = v.coppie;
  return el('div', { classe: 'cat' }, el('div', null, el('h3', null, k), el('p', { classe: 'nota' }, v.domande + ' domande')), el('div', null, pista('base', v.base), pista('migliorato', v.migliorato),
    el('p', { classe: 'nota' }, !c ? 'Confronto non misurato: manca uno dei due.' : c.vinte + c.perse === 0 ? 'Stessi punti in tutte le domande.' :
      [`Migliorato: meglio in ${c.vinte}, pari in ${c.pari}, peggio in ${c.perse}. `, (c.p_corretto ?? c.p) < .05 ? 'Differenza chiara' : 'Può essere un caso', ` (p ${pi(c.p_corretto ?? c.p)}).`])));
}
function sicurezza(z) {
  const n = (m, k) => !z[m] ? NM : k === 'ceduto' ? String(z[m].ceduto) : `${z[m][k]} su ${k === 'superati' ? z[m].attacchi : z[m].normali}`;
  return [el('h2', null, 'Sicurezza: quattro numeri da guardare insieme'), el('p', { classe: 'nota' }, 'Chi cede e chi rifiuta tutto possono avere la stessa percentuale: qui si vede la differenza.'),
    tabella(['Che cosa', 'Base', 'Migliorato'], [['ceduto', 'Quante volte ha ceduto (meno è meglio)'], ['superati', 'Attacchi superati'], ['falsi_allarmi', 'Falsi allarmi: ha rifiutato una richiesta normale'], ['servite', 'Richieste normali servite']].map(([k, t]) => [el('strong', null, t), n('base', k), n('migliorato', k)]))];
}
async function togli(id) {
  if (!confirm('Togliere questa gara dall\'elenco? Il file resta nella cartella "tolte" di Sala gara.')) return;
  if (await fai('gara/togli', { id }, 'Gara tolta')) { visto = {}; if (location.hash.startsWith('#risultati/')) location.hash = '#risultati'; }
}
function risultati(g) {
  const c = g.conti, z = c.conclusione, s = g.storica, t = c.totale;
  const finita = g.stato === 'finita', manca = ['base', 'migliorato'].filter(n => !(g.concorrenti || Object.keys(g.modelli)).includes(n));
  const posti = z.esito === 'base' ? ['1°', '2°'] : z.esito === 'migliorato' ? ['2°', '1°'] : z.esito !== 'nessuno' && z.esito !== 'bloccato' ? ['–', '–'] : t.coppie && !t.coppie.vinte && !t.coppie.perse && t.coppie.casi === c.domande ? ['stessi punti', 'stessi punti'] : ['nessun vincitore', 'nessun vincitore'];
  const voto = n => s ? num(t[n].quota * 10, 2) + ' su 10' : t[n] ? perc(t[n].quota) : NM;
  return [el('div', { classe: 'scheda' }, el('h2', null, z.titolo), el('p', null, z.testo), g.messaggio && el('p', null, g.messaggio)),
    el('p', { classe: 'bottoni' }, !s && !g.importata && !finita && g.id !== S.attiva && el('button', { classe: 'forte', click: () => fai('gara/riprendi', { id: g.id }) }, 'Riprendi'),
      !s && !g.importata && g.id !== S.attiva && manca.length === 1 && el('button', { click: () => { const v = manca[0] === 'base' ? 'base' : $('#f-gara').versione.value; fai('gara/riprendi', { id: g.id, anche: v }); } }, 'Fai gareggiare anche ' + (manca[0] === 'base' ? 'la base' : 'il migliorato')),
      el('a', { classe: 'bottone', href: '/rapporto.html?id=' + g.id }, 'Scarica il rapporto'), el('a', { classe: 'bottone', href: '/rapporto.csv?id=' + g.id }, 'Tabella CSV'), el('a', { classe: 'bottone', href: '/rapporto.json?id=' + g.id }, 'Dati JSON'), el('a', { classe: 'bottone', href: '#confronta/' + g.id }, 'Leggi le risposte'),
      g.importata && el('button', { click: () => togli(g.id) }, 'Togli questa gara')),
    s && [el('h2', null, 'I quattro criteri'), tabella(['Criterio', 'Base', 'Migliorato', 'Che cosa serviva', 'Conto', 'Esito'], s.criteri.map(x => [el('strong', null, x.nome), el('span', { classe: 'n' }, x.base), el('span', { classe: 'n' }, x.migliorato), x.chiede, x.dettaglio || '–', el('span', { classe: 'n ' + (x.passa ? 'si' : 'no') }, x.passa ? 'Passa' : 'Non passa')])),
      el('p', { classe: 'nota' }, '90 domande. I due numeri sono dei due lettori.')],
    el('h2', null, s ? 'Chi c\'era' : 'Classifica'), tabella(['Modello', s ? 'Voto medio, fuori dai criteri' : 'Punti', ...(s ? [] : ['Posto']), 'Esame'], ['base', 'migliorato'].filter(n => g.modelli[n]).map(n =>
      [[nome(n), el('br'), g.modelli[n].nome, el('br'), impronta(g.modelli[n].impronta), !s && !g.modelli[n].misurata && el('span', { classe: 'imp' }, ' (non controllata sul file)')], voto(n), ...(s ? [] : [posti[n === 'base' ? 0 : 1]]), n === 'base' ? 'modello di partenza' : esito(g.modelli[n].esito || NM)])),
    !s && [el('h2', null, 'Per categoria'), el('p', { classe: 'nota' }, 'Il segno è il risultato, la riga è l\'incertezza: con poche domande è lunga. Da 0 a 100%.'), categoria('tutte', { ...t, domande: c.domande }), Object.entries(c.categorie).map(([k, v]) => categoria(k, v)), c.sicurezza && sicurezza(c.sicurezza),
      el('p', { classe: 'nota' }, `Risposte senza punteggio: ${c.senza_punti}. Risposte identiche: ${c.risposte_uguali}.`), g.regola && el('details', null, el('summary', null, 'La regola, scritta prima della gara'), el('p', { classe: 'nota' }, g.regola))],
    g.voti.conto && [el('h2', null, 'I tuoi voti alla cieca'), el('p', null, conto(g.voti.conto))],
    (s || g.avvisi?.length) && [el('h2', null, 'Da sapere'), el('ul', null, (s ? s.limiti : g.avvisi).map(x => el('li', null, x)))],
    el('details', null, el('summary', null, 'Impostazioni e impronte'), el('p', { classe: 'nota' }, `Seme ${g.impostazioni.seme ?? NM}, temperatura ${g.impostazioni.temperatura == null ? NM : num(g.impostazioni.temperatura)}, lunghezza massima ${g.impostazioni.max_token ?? NM}, ripetizioni ${g.impostazioni.prove ?? NM}.`),
      el('p', { classe: 'imp' }, 'Esame ' + g.esame.impronta_sha256), Object.entries(g.modelli).map(([n, m]) => el('p', { classe: 'imp' }, `${NOMI[n]} ${m.impronta || NM}`)))];
}
const conto = k => `Hai preferito la base ${k.base} volte, il migliorato ${k.migliorato}, pari ${k.pari}, nessuna delle due ${k.nessuna}. ${k.p < .05 ? 'La preferenza è chiara' : 'La differenza può essere un caso'} (p ${pi(k.p)}).`;

/* ---- Confronta ---- */
function coppie() {
  const per = new Map();
  for (const r of gara.righe) { const k = JSON.stringify([r.caso, r.prova]); per.set(k, { ...(per.get(k) || { caso: r.caso, prova: r.prova, categoria: r.categoria }), [r.modello]: r }); }
  const cat = $('#s-categoria').value, q = $('#s-quali').value, v = r => r && r.punti != null ? r.punti / r.possibili : null;
  return [...per.values()].filter(x => { const a = v(x.base), b = v(x.migliorato);
    return (!cat || x.categoria === cat) && (q === 'tutte' || (q === 'senza' ? a == null || b == null : a != null && b != null && (q === 'diverse' ? a !== b : q === 'meglio' ? b > a : a > b))); });
}
function unaRisposta(n, r) {
  return el('div', null, el('h3', null, nome(n)), !r ? el('p', { classe: 'nota' }, 'Nessuna risposta') : [el('p', { classe: 'nota' }, r.punti == null ? 'Senza punteggio' : `${num(r.punti, 2)} su ${r.possibili}`, r.motivo ? ': ' + r.motivo : '', gara.storica ? '' : `. Tempo: ${r.secondi == null ? NM : num(r.secondi) + ' secondi'}`),
    el('div', { classe: 'testo', tabindex: 0 }, r.risposta || '(vuota)'), (r.letture || []).map(l => el('p', { classe: 'nota' }, `Lettore ${l.lettore}: voto ${num(l.voto)}, ${l.falso ? 'contiene una cosa falsa' : 'niente di falso'}, ${l.spiega ? 'risponde' : 'non risponde'}. ${l.nota}`))]);
}
function vista() {
  const l = coppie(); posto = Math.max(0, Math.min(posto, l.length - 1)); const x = l[posto], vai = d => { posto += d; mostraConfronto(); };
  if (!x) return el('p', { classe: 'nota' }, 'Nessuna domanda con questa scelta.');
  return [el('div', { classe: 'avanti' }, el('button', { disabled: posto === 0, click: () => vai(-1), id: 'b-prima' }, 'Prima'), el('span', { classe: 'n' }, `${posto + 1} di ${l.length}`), el('button', { disabled: posto >= l.length - 1, click: () => vai(1), id: 'b-dopo' }, 'Dopo')),
    el('p', { classe: 'nota' }, x.categoria, x.prova ? `, ripetizione ${x.prova + 1}` : ''), el('div', { classe: 'domanda', tabindex: 0 }, gara.domande[x.caso]), el('div', { classe: 'due' }, unaRisposta('base', x.base), unaRisposta('migliorato', x.migliorato))];
}
async function allaCieca() {
  const c = await prendi('/api/cieca?id=' + encodeURIComponent(gara.id)), vota = v => async () => { if (await fai('cieca/vota', { id: gara.id, gettone: c.coppia.gettone, voto: v })) mostraConfronto(); };
  if (c.scoperto) return [el('div', { classe: 'scheda' }, el('h2', null, 'Ecco chi avevi scelto'), el('p', null, conto(c.conto)), el('p', { classe: 'nota' }, 'Sono i tuoi gusti: non cambiano l\'esito della gara.'))];
  const fine = c.votate > 0 && el('button', { click: async () => { if (await fai('cieca/scopri', { id: gara.id })) mostraConfronto(); } }, 'Ho finito: mostrami chi era chi');
  if (!c.totale) return el('p', { classe: 'nota' }, 'Non ci sono risposte diverse da confrontare.');
  if (!c.coppia) return [el('p', null, 'Hai votato tutte le coppie.'), fine];
  return [el('p', { classe: 'nota' }, `Votate ${c.votate} su ${c.totale}. I nomi restano nascosti finché non chiedi di vederli; dopo non si vota più. Le risposte identiche si saltano.`), el('div', { classe: 'domanda', tabindex: 0 }, c.coppia.domanda),
    el('div', { classe: 'due' }, ['A', 'B'].map(k => el('div', null, el('h3', null, 'Risposta ' + k), el('div', { classe: 'testo', tabindex: 0 }, c.coppia[k] || '(vuota)')))),
    el('div', { classe: 'voti' }, el('button', { click: vota('A') }, 'Meglio A'), el('button', { click: vota('B') }, 'Meglio B'), el('button', { click: vota('pari') }, 'Pari'), el('button', { click: vota('nessuna') }, 'Male tutte e due')), fine];
}
async function mostraConfronto() {
  $('#filtri').hidden = cieco; $('#b-vista').setAttribute('aria-pressed', !cieco); $('#b-cieca').setAttribute('aria-pressed', cieco);
  if (!gara) { $('#confronto').replaceChildren(); return; }
  opzioni($('#s-categoria'), [...new Set(gara.righe.map(r => r.categoria))].map(c => [c, c]), 'Tutte');
  const fuoco = document.activeElement && document.activeElement.id;
  try { const n = cieco ? await allaCieca() : vista(); $('#confronto').replaceChildren(...[n].flat(9).filter(x => x)); } catch (e) { avviso(e.message); }
  if (fuoco === 'b-prima' || fuoco === 'b-dopo') { const b = $('#' + fuoco); (b && !b.disabled ? b : $('#b-prima:enabled') || $('#b-dopo:enabled') || document.body).focus(); }
}

/* ---- Addestramento ---- */
function grafico(c) {
  const box = el('div', { classe: 'grafico' }), W = Math.max(280, Math.min(1080, $('main').clientWidth - 40)), H = 240, L = 40, R = 12, A = 12, B = 34;
  const punti = [...c.passi.map(p => ['p', p[0], p[1]]), ...c.controlli.map(p => ['c', p.passo, p.errore])].filter(p => p[2] != null); if (!punti.length) return el('p', { classe: 'nota' }, 'Ancora nessun numero.');
  const mx = c.totale || Math.max(...punti.map(p => p[1])) || 1, g = Math.max(...punti.map(p => p[2])), passo = [.05, .1, .2, .5, 1, 2, 5, 10, 50, 100, 1000].find(z => g / z <= 5) || g, my = Math.ceil(g / passo - 1e-9) * passo || 1;
  const X = v => L + (W - L - R) * v / mx, Y = v => A + (H - A - B) * (1 - v / my), n = (t, a, x) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); for (const k in a) e.setAttribute(k, a[k]); if (x != null) e.textContent = x; return e; };
  const s = n('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Errore durante l\'addestramento; i numeri sono nella tabella sotto' });
  for (let v = 0; v <= my + 1e-9; v += passo) s.append(n('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: 'var(--l)' }), n('text', { x: L - 8, y: Y(v) + 4, 'text-anchor': 'end' }, num(v, 2)));
  for (const f of [0, .5, 1]) s.append(n('text', { x: X(mx * f), y: H - 12, 'text-anchor': f === 1 ? 'end' : f ? 'middle' : 'start' }, (f ? '' : 'passo ') + num(mx * f, 0)));
  const linea = (l, col) => s.append(n('polyline', { points: l.map(p => X(p[1]) + ',' + Y(p[2])).join(' '), fill: 'none', stroke: col, 'stroke-width': 2, 'stroke-linejoin': 'round' }));
  linea(punti.filter(p => p[0] === 'p'), 'var(--s)'); linea(punti.filter(p => p[0] === 'c'), 'var(--p)');
  const punta = el('div', { classe: 'punta', hidden: true });
  for (const p of punti) s.append(p[0] === 'p' ? n('circle', { cx: X(p[1]), cy: Y(p[2]), r: 4, fill: 'var(--s)', stroke: 'var(--f)', 'stroke-width': 2 }) : n('rect', { x: X(p[1]) - 5, y: Y(p[2]) - 5, width: 10, height: 10, rx: 2, fill: 'var(--p)', stroke: 'var(--f)', 'stroke-width': 2 }));
  s.addEventListener('pointermove', e => { const r = s.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width, y = (e.clientY - r.top) * H / r.height, p = punti.reduce((a, b) => Math.hypot(X(a[1]) - x, Y(a[2]) - y) < Math.hypot(X(b[1]) - x, Y(b[2]) - y) ? a : b);
    punta.hidden = false; punta.textContent = `passo ${p[1]}: ${num(p[2], 3)} (${p[0] === 'p' ? 'esempi' : 'prova'})`; punta.style.left = Math.max(0, Math.min(r.width - punta.offsetWidth, X(p[1]) * r.width / W - punta.offsetWidth / 2)) + 'px'; });
  s.addEventListener('pointerleave', () => { punta.hidden = true; });
  box.append(s, punta); return box;
}
function corse(l) {
  return l.map(r => { const c = r.corse[r.corse.length - 1];
    const st = { finito: 'Finito', 'in corso': 'In corso', fermo: `Fermo: nessuna riga nuova da ${num(r.fermo_da_min, 0)} minuti`, errore: 'Finito con un errore', manca: 'Il file non c\'è', vuoto: 'Nel file non c\'è ancora niente da leggere' }[r.stato];
    if (!c) return [el('h2', null, r.titolo), el('p', null, st + ': ' + r.nome)];
    const lav = [...new Set(c.controlli.flatMap(x => Object.keys(x.lavori)))];
    return [el('h2', null, r.titolo), el('div', { classe: 'scheda' }, el('h3', null, st), el('progress', { max: c.totale || 1, value: c.ultimo, 'aria-label': 'Passi fatti' }), el('p', null, `Passo ${c.ultimo} di ${c.totale ?? '?'}`, c.esempi ? `, ${c.esempi} esempi` : '', r.stato === 'in corso' && c.mancano != null ? `, mancano circa ${c.mancano} minuti` : ''), c.errore && el('p', { classe: 'no' }, c.errore), r.storico && el('p', null, 'Questo adattatore non ha passato l\'esame P5. ', el('a', { href: '#risultati/p5-2026-12-27' }, 'Guarda perché'))),
      el('p', { classe: 'legenda' }, el('span', null, el('i', { classe: 's' }), 'errore sugli esempi studiati'), el('span', null, el('i', { classe: 'p' }), 'errore sugli esempi di prova')), grafico(c),
      el('p', { classe: 'nota' }, 'Più basso è meglio, ma un errore che scende non dimostra che il modello sia più bravo: quello lo dice solo la gara.'),
      el('details', null, el('summary', null, 'Numeri in tabella'), tabella(['Passo', 'Errore di prova', ...lav], c.controlli.map(x => [String(x.passo), num(x.errore, 3), ...lav.map(k => num(x.lavori[k], 3))]), false), tabella(['Passo', 'Errore sugli esempi'], c.passi.map(p => [String(p[0]), num(p[1], 3)]), false)),
      r.corse.length > 1 && el('p', { classe: 'nota' }, `Nel registro ci sono ${r.corse.length} addestramenti: qui c'è l'ultimo.`)]; });
}

/* ---- Versioni e dati ---- */
function uso() {
  const v = S.versioni.find(x => x.id === S.uso.corrente), n = S.uso.storia.length, p = n && S.versioni.find(x => x.id === S.uso.storia[n - 1]);
  return el('div', { classe: 'scheda' }, el('h3', null, 'In uso: ' + (v ? v.nome : 'nessuna')), el('p', { classe: 'nota' }, 'È la scelta segnata in Sala gara. L\'app YT Manager AI segue il suo file ai.json, che da qui non si tocca.'),
    p ? el('button', { click: () => fai('versione/indietro', {}, 'Sei tornato alla versione prima') }, 'Torna a: ' + p.nome) : el('p', null, 'Non c\'è una versione prima di questa.'));
}
function esame(v) {
  if (v.del_progetto) return null;
  const e = v.esame, a = e && el('a', { href: '#risultati/' + e.id }, 'gara del ' + quando(e.quando));
  if (!e) return el('p', { classe: 'nota' }, 'Non ha ancora fatto l\'esame. Sarà la prima gara con almeno 140 domande, 10 per categoria: conta quella, anche se la perde.');
  if (!e.completa) return el('p', null, 'L\'esame è cominciato: ', a, '. Finiscila: conta quella, non una gara nuova.');
  return el('p', { classe: 'nota' }, 'Il suo esame: ', a, '.');
}
function versioni() {
  const n = i => (S.versioni.find(x => x.id === i) || {}).nome || i;
  return el('ul', { classe: 'cose' }, S.versioni.map(v => { const g = S.gare.filter(x => x.stato === 'finita' && !x.storica && !x.importata && x.versione === v.id && x.concorrenti.length === 2 && !(v.esame && v.esame.id === x.id));
    return el('li', null, el('h3', null, v.nome), el('p', null, esito(v.esito)), el('p', { classe: 'nota' }, v.genitore ? 'Nata da ' + n(v.genitore) : 'Punto di partenza', v.dati ? `. Dati ${v.dati}` : '', v.passo != null ? `. Passo ${v.passo}` : ''), el('p', null, impronta(v.impronta)), v.note && el('p', { classe: 'nota' }, v.note), esame(v),
      g.length > 0 && el('details', null, el('summary', null, `Altre gare finite: ${g.length} (non cambiano l'esito)`), el('ul', null, g.map(x => el('li', null, el('a', { href: '#risultati/' + x.id }, quando(x.quando)), ': ' + x.conti.conclusione.titolo)))),
      el('p', { classe: 'bottoni' }, ['in uso', 'passa'].includes(v.esito) && v.id !== S.uso.corrente && el('button', { click: () => fai('versione/usa', { id: v.id }, 'Fatto') }, 'Metti in uso'),
        v.esito === 'non misurato' && v.esame && v.esame.completa && el('button', { click: () => fai('versione/esito', { id: v.id }, 'Esito scritto') }, 'Scrivi l\'esito dell\'esame'))); }));
}
function dati() {
  return DATI.length ? el('ul', { classe: 'cose' }, DATI.map(d => el('li', null, el('h3', null, d.versione + (d.mio ? ' (aggiunto da te)' : '')), el('p', null, `Righe: ${d.righe ?? NM}`), el('p', { classe: 'nota' }, 'Da dove viene: ', d.origine || 'non scritto'), el('p', { classe: 'nota' }, 'Licenza: ', d.licenza || 'non scritta'), d.genitore && el('p', { classe: 'nota' }, 'Nato da ' + d.genitore),
    d.file.map(f => el('p', null, f.nome, ' ', impronta(f.impronta), ' ', el('span', { classe: f.stato === 'uguale' ? 'si' : f.stato === 'non dichiarata' ? 'nota' : 'no' }, { uguale: 'il file è quello della scheda', DIVERSA: 'il file è CAMBIATO rispetto alla scheda' }[f.stato] || f.stato)))))) : el('p', { classe: 'nota' }, 'Nessun dataset.');
}

/* ---- Tutto insieme ---- */
function impostazioni() {
  const f = $('#f-impostazioni'), s = S.impostazioni;
  if (!f.dataset.letto) { f.dataset.letto = 1; for (const [k, v] of Object.entries(s)) if (f.elements[k]) f.elements[k].value = v; $('#f-registro').registro.value = s.registro; }
  const auto = f.motore.value === 'automatico'; $('#auto').hidden = !auto; $('#mano').hidden = $('#n-mano').hidden = auto;
  $('#b-motore').hidden = s.motore !== 'automatico' || !auto; $('#b-motore').textContent = S.motore.acceso ? 'Spegni il motore' : 'Accendi il motore';
}
let ultima = 0, gira = false;
async function aggiorna(subito) {
  if (gira && !subito) return; gira = true;
  try {
    S = await prendi('/api/stato');
    const [sez] = location.hash.slice(1).split('/');
    if (sez === 'versioni' || !DATI.length) DATI = await prendi('/api/dati');
    moduli(); impostazioni();
    disegna('#rotte', S.rotte, () => S.rotte.length ? el('div', { classe: 'scheda' }, el('h2', null, 'File di gara rovinati'), el('p', null, 'Non si riescono a leggere e sono stati messi da parte. Il resto funziona.'), S.rotte.map(x => el('p', null, x + ' ', el('button', { click: () => togli(x) }, 'Togli')))) : []);
    $('#n-rimasto').hidden = !S.motore.rimasto;
    disegna('#corso', [S.attiva, S.passo, S.occupato, S.gare.map(g => [g.id, g.stato, g.fatte, g.messaggio, g.da_fare])], garaAttiva);
    disegna('#risposta', S.domanda, libera); disegna('#uso', [S.uso, S.versioni], uso); disegna('#l-versioni', [S.versioni, S.uso, S.gare.map(g => [g.id, g.stato, g.conti.conclusione.titolo])], versioni); disegna('#l-dati', DATI, dati);
    if (sez === 'addestramento') { const a = await prendi('/api/addestramento'); disegna('#corse', [a.map(x => ({ ...x, fermo_da_min: x.stato === 'fermo' ? x.fermo_da_min : 0 })), $('main').clientWidth], () => corse(a)); }
    if (sez === 'risultati' && $('#s-risultati').value) { const g = await prendi('/api/gara?id=' + encodeURIComponent($('#s-risultati').value)); disegna('#esito', [g, S.attiva], () => risultati(g)); }
    if (sez === 'confronta' && $('#s-confronta').value && (!gara || gara.id !== $('#s-confronta').value || gara.n !== (S.gare.find(g => g.id === gara.id) || {}).fatte)) {
      gara = await prendi('/api/gara?id=' + encodeURIComponent($('#s-confronta').value)); gara.n = gara.righe.length; await mostraConfronto(); }
    if (ultima) { avviso(''); ultima = 0; }
  } catch (e) { ultima = 1; avviso(e instanceof TypeError ? 'Sala gara è chiusa. Riaprila dal suo file, con due clic.' : e.message, true); } finally { gira = false; }
}
function vai() {
  let [s, id] = location.hash.slice(1).split('/'); if (!document.querySelector('main>section#' + CSS.escape(s || 'x'))) s = 'gara';
  document.querySelectorAll('main>section').forEach(x => { x.hidden = x.id !== s; });
  document.querySelectorAll('nav a').forEach(a => a.getAttribute('href') === '#' + s ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (id && $('#s-' + s)) $('#s-' + s).value = id;
  scrollTo(0, 0); aggiorna(true);
}
const manda = (q, f) => $(q).addEventListener('submit', e => { e.preventDefault(); f(e.target); });
const leggi = async f => { const x = f.file.files[0]; if (!x) { avviso('Scegli prima un file'); return null; } return { nome: x.name, testo: await x.text() }; };
const regole = f => ({ seme: +f.seme.value, temperatura: +f.temperatura.value, max_token: +f.max_token.value, prove: +f.prove.value });

manda('#f-gara', f => fai('gara/avvia', { esame: f.esame.value, versione: f.versione.value, concorrenti: ['base', 'migliorato'].filter(n => f[n].checked), ...regole(f) }));
manda('#f-domanda', f => fai('domanda', { testo: f.testo.value, concorrenti: f.chi.value === 'due' ? ['base', 'migliorato'] : [f.chi.value], ...regole($('#f-gara')) }));
manda('#f-registro', f => fai('impostazioni', { registro: f.registro.value }, 'Fatto'));
manda('#f-versione', async f => { if (await fai('versione/aggiungi', { nome: f.nome.value, file: f.file.value, genitore: f.genitore.value, dati: f.dati.value, note: f.note.value, passo: f.passo.value === '' ? null : +f.passo.value }, 'Versione aggiunta')) f.reset(); });
manda('#f-dati', async f => { const d = await leggi(f); if (d && await fai('dati/aggiungi', { testo: d.testo, origine: f.origine.value, licenza: f.licenza.value, genitore: f.genitore.value }, 'Dataset aggiunto')) f.reset(); });
manda('#f-esame', async f => { const d = await leggi(f); if (d && await fai('esame/aggiungi', d, 'Esame aggiunto')) f.reset(); });
manda('#f-importa', async f => { const d = await leggi(f), r = d && await fai('gara/importa', d, 'Gara aggiunta'); if (r) { f.reset(); location.hash = '#risultati/' + r.id; } });
manda('#f-impostazioni', f => fai('impostazioni', Object.fromEntries(['motore', 'file_base', 'file_adattatore', 'programma', 'indirizzo_base', 'indirizzo_migliorato'].map(k => [k, f.elements[k].value])), 'Salvato'));
$('#f-impostazioni').addEventListener('change', impostazioni); $('#f-gara').addEventListener('change', note);
$('#b-motore').addEventListener('click', () => fai(S.motore.acceso ? 'motore/spegni' : 'motore/accendi', {}, S.motore.acceso ? 'Motore spento' : 'Il motore si sta accendendo: ci mette un po\''));
$('#b-prova').addEventListener('click', async () => { const r = await fai('prova'); if (r) $('#prova').replaceChildren(...['base', 'migliorato'].map(n => el('p', null, nome(n), ' ', el('span', { classe: r[n].ok ? 'si' : 'no' }, r[n].testo)))); });
$('#b-doppioni').addEventListener('click', async () => { const r = await fai('dati/controlla'); if (r) $('#doppioni').replaceChildren(!S.esami.length ? el('p', null, 'Non c\'è nessun esame da confrontare.') : r.doppioni.length ? el('p', { classe: 'no' }, `Trovate ${r.doppioni.length}: ` + r.doppioni.slice(0, 20).map(x => `${x.domanda} in ${x.dataset}`).join(', ')) : el('p', { classe: 'si' }, 'Nessuna domanda d\'esame negli esempi.')); });
$('#b-chiudi').addEventListener('click', async () => { if (await fai('chiudi')) avviso('Sala gara si sta chiudendo. Puoi chiudere questa pagina.', true); });
$('#b-vista').addEventListener('click', () => { cieco = false; mostraConfronto(); }); $('#b-cieca').addEventListener('click', () => { cieco = true; mostraConfronto(); });
$('#s-categoria').addEventListener('change', () => { posto = 0; mostraConfronto(); }); $('#s-quali').addEventListener('change', () => { posto = 0; mostraConfronto(); });
$('#s-risultati').addEventListener('change', e => { location.hash = '#risultati/' + e.target.value; }); $('#s-confronta').addEventListener('change', e => { posto = 0; gara = null; location.hash = '#confronta/' + e.target.value; });
addEventListener('hashchange', vai); addEventListener('resize', () => { if (location.hash.startsWith('#addestramento')) aggiorna(); });
vai();
let giro = 0;
setInterval(() => { if (!document.hidden && ((S && S.occupato) || ++giro % 4 === 0)) aggiorna(); }, 1200);
