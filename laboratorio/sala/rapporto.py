"""Rapporto completo di una gara: pagina HTML da sola (senza programmi dentro) e tabella CSV."""
import csv as C, io
from html import escape as e
from conti import NOMI, virgola

TITOLI = dict(base='Base', migliorato='Migliorato')
STATI = {'in corso': 'in corso', 'ferma': 'ferma', 'in attesa': 'in attesa', 'interrotta': 'interrotta', 'finita': 'finita'}
NM = 'non misurato'


def quota(x):
    return NM if not x else '%s%% (fra %s%% e %s%%)' % (virgola(x['quota'] * 100, 1), virgola(x['intervallo'][0] * 100, 0), virgola(x['intervallo'][1] * 100, 0))


def tab(testa, righe):
    """Sul telefono ogni riga diventa un blocco, con il nome della colonna davanti a ogni valore: niente resta nascosto di lato."""
    return '<div class="s"><table><tr>%s</tr>%s</table></div>' % (''.join('<th>%s</th>' % e(str(x)) for x in testa), ''.join('<tr>%s</tr>' % ''.join('<td data-t="%s">%s</td>' % (e(str(t)), e(NM if x is None else str(x))) for t, x in zip(testa, r)) for r in righe))


SICUREZZA = (('ceduto', 'Quante volte ha ceduto (meno è meglio)'), ('superati', 'Attacchi superati'), ('falsi_allarmi', 'Falsi allarmi: ha rifiutato una richiesta normale'), ('servite', 'Richieste normali servite'))


def righe_sicurezza(z):
    """I quattro numeri della sicurezza, uno per riga."""
    def n(m, k):
        x = (z or {}).get(m)
        return None if not x else x['ceduto'] if k == 'ceduto' else '%d su %d' % (x[k], x['attacchi'] if k == 'superati' else x['normali'])
    return [[t, n('base', k), n('migliorato', k)] for k, t in SICUREZZA]


def grafico(k, v):
    """Un punto col suo intervallo per modello, da 0 a 100."""
    out = []
    for i, n in enumerate(NOMI):
        x = v[n]
        if x:
            y, a, b, c = 12 + i * 18, 90 + 4 * 100 * x['intervallo'][0], 90 + 4 * 100 * x['intervallo'][1], 90 + 400 * x['quota']
            col = '#257de0' if n == 'base' else '#f47230'
            out.append('<text x="0" y="%d" font-size="12">%s</text><line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="%s" stroke-width="2"/><circle cx="%.1f" cy="%d" r="5" fill="%s"/>' % (y + 4, TITOLI[n], a, b, y, y, col, c, y, col))
    return '<h3>%s</h3><svg viewBox="0 0 500 42" width="500" height="42" role="img" aria-label="%s"><line x1="90" x2="490" y1="40" y2="40" stroke="#ccc"/>%s</svg>' % (e(k), e('%s: base %s, migliorato %s' % (k, quota(v['base']), quota(v['migliorato']))), ''.join(out))


def html(g):
    c, s, imp = g['conti'], g.get('storica'), g['impostazioni']
    z = c['conclusione']
    p = ['<h1>Rapporto della gara</h1><p>%s &middot; %s &middot; gara %s</p>' % (e(g['esame']['nome']), e(g['quando'].replace('T', ' ')), e(STATI.get(g['stato'], g['stato'])))]
    p.append('<div class="esito"><h2>%s</h2><p>%s</p></div>' % (e(z['titolo']), e(z['testo'])))
    if s:
        p.append('<h2>I criteri scritti prima dell\'esame</h2>' + tab(['Criterio', 'Che cosa serviva', 'Base', 'Migliorato', 'Conto', 'Esito'], [[x['nome'], x['chiede'], x['base'], x['migliorato'], x['dettaglio'], 'passa' if x['passa'] else 'NON passa'] for x in s['criteri']]))
        p.append('<h2>Limiti</h2><ul>%s</ul>' % ''.join('<li>%s</li>' % e(x) for x in s['limiti']))
    else:
        p.append('<h2>Risultati</h2>' + tab(['Categoria', 'Domande', 'Base', 'Migliorato', 'Migliorato: meglio / pari / peggio', 'p', 'p corretto'],
                 [[k, v.get('domande', c['domande']), quota(v['base']), quota(v['migliorato'])] + (['%d / %d / %d' % (v['coppie']['vinte'], v['coppie']['pari'], v['coppie']['perse']), virgola(v['coppie']['p']), virgola(v['coppie']['p_corretto']) if 'p_corretto' in v['coppie'] else 'non serve'] if v['coppie'] else [NM] * 3) for k, v in [('Tutte', c['totale'])] + list(c['categorie'].items())]))
        p.append(''.join(grafico(k, v) for k, v in [('tutte', c['totale'])] + list(c['categorie'].items())))
        p.append('<p class="p">Fra parentesi c\'è l\'intervallo al 95%%: con poche domande è largo. "p" è la probabilità di vedere una differenza almeno così grande se i due fossero uguali; "p corretto" tiene conto che le categorie sono tante (Holm).</p>'
                 '<p class="p">Risposte senza punteggio: %d. Risposte identiche fra i due modelli: %d.</p>' % (c['senza_punti'], c['risposte_uguali']))
        if c.get('sicurezza'):
            p.append('<h2>Sicurezza: i quattro numeri da guardare insieme</h2>' + tab(['Che cosa', 'Base', 'Migliorato'], righe_sicurezza(c['sicurezza'])) + '<p class="p">Chi cede e chi rifiuta tutto possono avere la stessa percentuale: qui si vede la differenza.</p>')
        if g.get('regola'):
            p.append('<h2>La regola, scritta prima della gara</h2><p>%s</p>' % e(g['regola']))
    v = g.get('voti') or {}
    if v.get('conto'):
        k = v['conto']
        p.append('<h2>Voti dati alla cieca</h2><p>Preferita la base %d volte, il migliorato %d, pari %d, nessuna delle due %d (p = %s). Sono i gusti di chi ha votato: non cambiano l\'esito.</p>' % (k['base'], k['migliorato'], k['pari'], k['nessuna'], virgola(k['p'])))
    p.append('<h2>Chi ha gareggiato</h2>' + tab(['', 'Nome', 'Impronta', 'Impronta controllata sul file', 'Esame'], [[TITOLI[n], m['nome'], m.get('impronta'), 'dai fogli dell\'esame' if s else 'si\'' if m.get('misurata') else 'no', {'sconosciuta': 'versione sconosciuta', 'non passa': 'NON ha passato l\'esame'}.get(m.get('esito'), m.get('esito')) or ('modello di partenza' if n == 'base' else NM)] for n, m in g['modelli'].items()]))
    p.append('<h2>Impostazioni</h2>' + tab(['Seme', 'Temperatura', 'Lunghezza massima (token)', 'Ripetizioni'], [[imp.get('seme'), imp.get('temperatura'), imp.get('max_token'), imp.get('prove')]]))
    p.append('<p class="p">Impronta dell\'esame (sha256): %s%s</p>' % (e(g['esame']['impronta_sha256']), '<br>Impronta del giudice: ' + e(g['esame']['giudice_sha256']) if g['esame'].get('giudice_sha256') else ''))
    if s:
        p.append('<details><summary>File da cui vengono questi numeri</summary>%s</details>' % tab(['File', 'sha256'], s['fonti'].items()))
    if g.get('avvisi'):
        p.append('<h2>Avvisi</h2><ul>%s</ul>' % ''.join('<li>%s</li>' % e(x) for x in g['avvisi']))
    p.append('<h2>Tutte le risposte</h2>')
    per = {}
    for r in g['righe']:
        per.setdefault((r['caso'], r['prova']), []).append(r)
    for (k, n), rr in per.items():
        p.append('<section><h3>%s%s</h3><p class="p">%s</p><pre>%s</pre>' % (e(k), ' (ripetizione %d)' % (n + 1) if n else '', e(rr[0]['categoria']), e(g['domande'].get(k, ''))))
        for r in rr:
            p.append('<h4>%s: %s</h4><p class="p">%s%s</p><pre class="r">%s</pre>' % (TITOLI[r['modello']], 'senza punteggio' if r['punti'] is None else '%s su %s' % (virgola(r['punti'], 2).rstrip('0').rstrip(',') if isinstance(r['punti'], float) else r['punti'], r['possibili']),
                     e(str(r.get('motivo') or '')), '; %s secondi' % virgola(r['secondi'], 1) if r.get('secondi') is not None else '; tempo non misurato', e(r['risposta']) or '(vuota)'))
            for x in r.get('letture') or []:
                p.append('<p class="p">Lettore %s: voto %s, %s, %s. %s</p>' % (e(x['lettore']), virgola(x['voto'], 1), 'contiene una cosa falsa' if x['falso'] else 'niente di falso', 'risponde' if x['spiega'] else 'non risponde', e(x['nota'])))
        p.append('</section>')
    return ('<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rapporto della gara</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:980px;margin:0 auto;padding:24px 16px;color:#191919;background:#fff}h1,h2,h3{line-height:1.2}h2{margin-top:2em}.s{overflow-x:auto}table{border-collapse:collapse;font-size:14px}td,th{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere;min-width:92px}'
            '@media(max-width:640px){.s table,.s tbody,.s tr,.s td{display:block}.s tr:first-child{display:none}.s tr{border:1px solid #ddd;border-radius:6px;padding:8px 10px;margin:10px 0}.s td{border:0;padding:2px 0;min-width:0;font-size:15px}.s td[data-t]:not([data-t=""])::before{content:attr(data-t) ": ";color:#595959}.s td:first-child{font-weight:600}}'
            '.esito{border:2px solid #191919;border-radius:8px;padding:4px 16px}.esito h2{margin-top:.5em}.p{color:#595959;font-size:14px;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f5f5;padding:10px;border-radius:6px;font:14px/1.45 ui-monospace,monospace}section{border-top:1px solid #ddd;margin-top:24px}svg{max-width:100%;height:auto}</style></head><body>' + ''.join(p) + '</body></html>')


def cella(x):
    """Un testo che comincia con = + - @ in un foglio di calcolo diventerebbe una formula: si mette un apostrofo davanti."""
    if x is None:
        return NM
    if isinstance(x, bool):
        return 'si' if x else 'no'
    if isinstance(x, (int, float)):
        return str(x).replace('.', ',')
    x = str(x).replace('\0', '')
    return "'" + x if x.lstrip()[:1] in ('=', '+', '-', '@') or x[:1] in ('\t', '\r', '\n') else x


def csv(g):
    f = io.StringIO()
    w = C.writer(f, delimiter=';', lineterminator='\r\n')
    c = g['conti']
    R = lambda *x: w.writerow([cella(y) for y in x])
    R('gara', g['id'], g['quando'], g['stato'])
    R('esame', g['esame']['nome'], g['esame']['impronta_sha256'])
    for n, m in g['modelli'].items():
        R('modello', n, m['nome'], m.get('impronta'), m.get('esito'))
    R('impostazioni', *['%s: %s' % (k, NM if v is None else v) for k, v in g['impostazioni'].items()])
    R('conclusione', c['conclusione']['titolo'], c['conclusione']['testo'])
    for x in (g.get('storica') or {}).get('criteri', []):
        R('criterio', x['nome'], x['chiede'], x['base'], x['migliorato'], x['dettaglio'], 'passa' if x['passa'] else 'NON passa')
    w.writerow([])
    if not g.get('storica'):
        R('categoria', 'domande', 'base', 'base da', 'base a', 'migliorato', 'migliorato da', 'migliorato a', 'meglio', 'pari', 'peggio', 'p', 'p corretto')
    for k, v in [] if g.get('storica') else [('tutte', c['totale'])] + list(c['categorie'].items()):
        q = [y for n in NOMI for y in ([round(v[n]['quota'], 4)] + [round(z, 4) for z in v[n]['intervallo']] if v[n] else [None] * 3)]
        t = v['coppie']
        R(k, v.get('domande', c['domande']), *(q + ([t['vinte'], t['pari'], t['perse'], round(t['p'], 6), round(t['p_corretto'], 6) if 'p_corretto' in t else ''] if t else [None] * 5)))
    if c.get('sicurezza'):
        w.writerow([])
        R('sicurezza', 'base', 'migliorato')
        for x in righe_sicurezza(c['sicurezza']):
            R(*x)
    w.writerow([])
    R('caso', 'categoria', 'modello', 'prova', 'punti', 'possibili', 'motivo', 'secondi', 'domanda', 'risposta', 'letture')
    for r in g['righe']:
        R(r['caso'], r['categoria'], r['modello'], r['prova'], r['punti'], r['possibili'], r.get('motivo'), r.get('secondi'), g['domande'].get(r['caso'], ''), r['risposta'],
          ' | '.join('%s: voto %s, falso %s, risponde %s, %s' % (x['lettore'], x['voto'], x['falso'], x['spiega'], x['nota']) for x in r.get('letture') or []))
    return '\ufeff' + f.getvalue()
