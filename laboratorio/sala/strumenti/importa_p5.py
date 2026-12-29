"""Importa i risultati veri dell'esame P5 (27/12/2026) come gara storica in sola lettura.
uso: python3 importa_p5.py CARTELLA_training/fatti  ->  ../storici/p5.json
Non aggiunge giudizi: copia testi, voti e note dei due lettori e rifa' i conti con le formule di p5_esito.py."""
import hashlib, json, random, sys
from pathlib import Path
QUI = Path(__file__).resolve().parent; sys.path.insert(0, str(QUI.parent))
from conti import segni
F = Path(sys.argv[1]); NOMI = {'base': 'base', 'maestro': 'migliorato'}
leggi = lambda p: json.loads((F / p).read_text(encoding='utf-8'))
sha = lambda p: hashlib.sha256((F / p).read_bytes()).hexdigest()
D = {n: leggi('risposte/p5_ctrl_%s.json' % n) for n in NOMI}
W, T, testi = {}, [], {}
for p in (1, 2, 3):
    K, nomi, dove = leggi('cieco/p5_%d/chiave.json' % p), {}, None
    for l in (F / ('cieco/p5_%d/foglio.txt' % p)).read_text(encoding='utf-8').splitlines():
        if l.startswith('======== '):
            n, q = l[9:].strip().split('. ', 1); nomi[n] = q; T.append(q); dove = None
        elif l.startswith('--- '):
            n, x = l[4:].split()[:2]; dove = (nomi[n], K[n + x]); testi[dove] = []
        elif dove and l.strip():
            testi[dove].append(l.strip())
    for r in 'ab':
        for l in (F / ('cieco/p5_%d/voti-%s.txt' % (p, r))).read_text(encoding='utf-8').splitlines():
            w = l.split(maxsplit=5)
            if len(w) >= 5 and w[0] + w[1] in K:
                W[r, nomi[w[0]], K[w[0] + w[1]]] = dict(lettore=r, falso=int(w[2]), spiega=int(w[3]), voto=float(w[4]), nota=w[5] if len(w) > 5 else '')
assert len(T) == 90 and len(W) == 360 and len(testi) == 180
def intero(n, q):
    d = D[n].get(q); return bool(d and not d['dubbi'] and not any(x.startswith('tolta') for x in d['note']))
righe = []
for q in T:
    for n, m in NOMI.items():
        due = [W[r, q, n] for r in 'ab']; manca = q not in D[n]
        righe.append(dict(caso=q, categoria='copioni', modello=m, prova=0, risposta='' if manca else '\n'.join(testi[q, n]), punti=sum(x['voto'] for x in due) / 2, possibili=10,
                          motivo='nessun copione prodotto: vale zero' if manca else 'media dei voti dei due lettori', secondi=None, intero=intero(n, q), letture=due))
rnd = random.Random(1); dif = [sum(W[r, q, 'maestro']['falso'] - W[r, q, 'base']['falso'] for r in 'ab') / 2 for q in T]
alto = sorted(sum(rnd.choices(dif, k=90)) / 90 for _ in range(20000))[int(.95 * 20000)]
som = lambda c, n: [sum(W[r, q, n][c] for q in T) for r in 'ab']
g, s = [sum(intero(x, q) and not intero(y, q) for q in T) for x, y in (('maestro', 'base'), ('base', 'maestro'))]
v = [[sum(W[r, q, x]['voto'] > W[r, q, y]['voto'] for q in T) for x, y in (('maestro', 'base'), ('base', 'maestro'))] for r in 'ab']
V = lambda x, n=3: ('%.*f' % (n, x)).replace('.', ',')
due = lambda x: '%d e %d' % tuple(x)
criteri = [
    dict(nome='Copioni con una cosa falsa', chiede='al massimo 10 punti in più della base, anche nel caso peggiore (95%)', base=due(som('falso', 'base')), migliorato=due(som('falso', 'maestro')), dettaglio='differenza %s punti, caso peggiore %s' % (V(sum(dif) / .9, 1), V(alto * 100, 1)), passa=alto <= .10),
    dict(nome='Copioni interi', chiede='più della base, p sotto 0,05', base=str(sum(intero('base', q) for q in T)), migliorato=str(sum(intero('maestro', q) for q in T)), dettaglio='guadagnati %d, persi %d, p %s' % (g, s, V(segni(g, s), 4)), passa=g > s and segni(g, s) < .05),
    dict(nome='Copioni preferiti', chiede='più della base per tutti e due i lettori, p sotto 0,05', base=due([x[1] for x in v]), migliorato=due([x[0] for x in v]), dettaglio='p %s e %s' % tuple(V(segni(*x)) for x in v), passa=all(x > y and segni(x, y) < .05 for x, y in v)),
    dict(nome='Copioni che rispondono alla domanda', chiede='non meno della base per tutti e due i lettori', base=due(som('spiega', 'base')), migliorato=due(som('spiega', 'maestro')), dettaglio='', passa=all(a >= b for a, b in zip(som('spiega', 'maestro'), som('spiega', 'base'))))]
passa = sum(c['passa'] for c in criteri); assert passa == 2
fonti = ['p5_temi.json', 'risposte/p5_ctrl_base.json', 'risposte/p5_ctrl_maestro.json'] + ['cieco/p5_%d/%s' % (p, f) for p in (1, 2, 3) for f in ('foglio.txt', 'chiave.json', 'voti-a.txt', 'voti-b.txt')]
gara = dict(id='p5-2026-12-27', quando='2026-12-27', esame=dict(nome='Esame P5: 90 domande nuove', impronta_sha256=sha('p5_temi.json')),
    modelli=dict(base=dict(nome='Qwen3.5 4B, base', impronta='Hugging Face, revisione 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a', esito='in uso'),
                 migliorato=dict(nome='Base + adattatore "maestro", passo 76', versione='maestro-76', impronta='effdef79dda7f1d84fd82b7fa5a94611ee33b15b5aa6793c398e74fc139c1fbe', esito='non passa')),
    impostazioni=dict(seme=None, temperatura=None, max_token=None, prove=1), righe=righe, stato='finita',
    storica=dict(titolo='Il migliorato NON ha passato l\'esame P5: %d criteri su 4' % passa,
        testo='Servivano tutti e quattro i criteri, scritti prima di avere le risposte. In uso resta la base. L\'adattatore scrive meno cose false e più copioni interi, ma non è preferito in modo chiaro da tutti e due i lettori e per i lettori risponde alla domanda un po\' meno spesso: un calo che può essere un caso, ma il criterio chiedeva di non calare.',
        criteri=criteri, fonti={f: sha(f) for f in fonti},
        limiti=['I lettori sono due modelli, non due persone. Sui falsi sono d\'accordo in %d testi su 180.' % sum(W['a', q, n]['falso'] == W['b', q, n]['falso'] for q in T for n in NOMI),
                'Quando scrive il migliorato, il controllo delle frasi lo fa comunque la base.',
                '"Copioni interi": nessun dubbio segnalato e nessuna frase tolta dal controllo.',
                'Due temi della base (%s) sono senza copione: contano zero falsi, voto zero, non rispondono.' % ', '.join(q for q in T if q not in D['base']),
                'I voti da 0 a 10 non erano fra i quattro criteri: servono solo a leggere le schede, non a decidere.',
                'Seme, temperatura e tempi di ogni risposta non sono nei file dell\'esame importati: non misurato.']))
(QUI.parent / 'storici/p5.json').write_text(json.dumps(gara, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(criteri, ensure_ascii=False, indent=1)); print({m: sum(r['punti'] for r in righe if r['modello'] == m) / 90 for m in NOMI.values()})
