"""Legge il registro di un addestramento (righe di allena.py) e lo trasforma in numeri. Le altre righe si ignorano."""
import ast, re, time
from pathlib import Path

N = r'(-?\d+(?:\.\d+)?|nan|inf)'


def _num(s):
    x = float(s)
    return x if x == x and abs(x) != float('inf') else None


def _lavori(s):
    try:
        d = ast.literal_eval(s)
        return {str(k): v for k, v in d.items() if isinstance(v, (int, float))} if isinstance(d, dict) else {}
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return {}


def leggi(testo):
    """-> elenco di addestramenti (di solito uno); l'ultimo e' il più recente."""
    corse, c = [], None
    nuova = lambda: dict(inizio=None, esempi=None, prova=None, token=None, passi=[], controlli=[], totale=None, ultimo=0, mancano=None, orario=None, ripreso=[], errore=None)
    for l in testo.replace('\r', '\n').split('\n'):
        m = re.match(r'\s*(?:\[(\d\d:\d\d:\d\d)\]\s*)?(.*)', l)
        ora, r = m.group(1), m.group(2)
        x = re.match(r'(\d+) train, (\d+) dev, (\d+) token', r)
        if x:
            c = nuova()
            corse.append(c)
            c.update(inizio=ora, esempi=int(x[1]), prova=int(x[2]), token=int(x[3]), orario=ora)
            continue
        if c is None:
            if not ora:
                continue
            c = nuova()
        prima = (len(c['passi']), len(c['controlli']), len(c['ripreso']))
        x = re.match(r'riprendo dal passo (\d+)', r)
        if x:
            p = int(x[1])
            # la ripresa continua la corsa di prima: i punti oltre il passo ripreso vengono rifatti
            if len(corse) > 1 and not c['passi'] and corse[-2]['ultimo'] >= p:
                corse.pop()
                c, d = corse[-1], c
                c['passi'] = [q for q in c['passi'] if q[0] <= p]
                c['controlli'] = [q for q in c['controlli'] if q['passo'] <= p]
                c['errore'] = None
            c['ripreso'].append(p)
            c['ultimo'] = p
        x = re.match(r'dev iniziale ' + N + r'\s*(\{.*\})?', r)
        if x:
            c['controlli'].append(dict(passo=0, errore=_num(x[1]), lavori=_lavori(x[2] or '{}')))
        x = re.match(r'passo (\d+)/(\d+) loss ' + N + r'(?: mancano ~(-?\d+) min)?', r)
        if x:
            c['passi'].append([int(x[1]), _num(x[3])])
            c.update(ultimo=int(x[1]), totale=int(x[2]), mancano=int(x[4]) if x[4] else None)
        x = re.match(r'salvato (.+?) dev ' + N + r'\s*(\{.*\})?', r)
        if x:
            p = re.search(r'(\d+)$', x[1])
            if p:
                p = int(p[1])
                c['controlli'].append(dict(passo=p, errore=_num(x[2]), lavori=_lavori(x[3] or '{}'), nome='passo-%d' % p))
                c['ultimo'] = max(c['ultimo'], p)
        if re.match(r'(\w+Error\b|Killed|Traceback)', r):
            c['errore'] = r[:200]
        if ora:
            c['orario'] = ora
        if c not in corse and (len(c['passi']), len(c['controlli']), len(c['ripreso'])) != prima:
            corse.append(c)
    return corse


def dal_file(p, adesso=None):
    p = Path(p)
    try:
        st = p.stat()
        with p.open('rb') as f:
            f.seek(max(0, st.st_size - 4_000_000))
            corse = leggi(f.read().decode('utf-8', 'replace'))
    except OSError:
        return dict(stato='manca', nome=p.name, corse=[])
    if not corse:
        return dict(stato='vuoto', nome=p.name, corse=[])
    c = corse[-1]
    fermo = (adesso or time.time()) - st.st_mtime
    if c['totale'] and c['controlli'] and c['controlli'][-1]['passo'] >= c['totale']:
        stato = 'finito'
    elif c['errore']:
        stato = 'errore'
    else:
        # il ritmo delle righe: se tace da molto più del previsto non si dice che va avanti
        stato = 'in corso' if fermo < 45 * 60 else 'fermo'
    return dict(stato=stato, nome=p.name, fermo_da_min=int(fermo / 60), corse=corse)
