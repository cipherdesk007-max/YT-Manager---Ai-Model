"""Controlla una raccolta di esempi prima di addestrare. Solo libreria standard.

  python3 controlla_dati.py impronte ESAME.json... --fuori esami/impronte.json   (aggiunge un esame all'elenco, quando ne nasce uno nuovo)
  python3 controlla_dati.py controlla dati/v1                                     (esce con errore se qualcosa non va)

Che cosa guarda:
  1. le impronte sha256 dei file sono quelle scritte nella scheda;
  2. ogni riga ha system/user/assistant, nessun doppione, nessun tema sia in train sia in dev;
  3. nessun caso d'esame dentro: ne' la domanda (uguale o simile), ne' una frase d'esame copiata;
  4. niente email, telefoni, chiavi o indirizzi di computer.
L'elenco degli esami NON contiene i testi: ogni parola e' un'impronta corta. Cosi' puo' viaggiare insieme ai dati
di addestramento senza portarci dentro le domande dell'esame."""
import argparse, hashlib, json, re, sys, unicodedata
from pathlib import Path

VUOTE = set('''perche come cosa quando dove quale quali chi che per con senza una uno gli del della dello dei delle degli dal dalla nel nella nei
sul sulla sono era erano essere hai hanno non piu meno dell all alla allo alle agli dai anche molto tutto tutti cosi questo questa quello quella loro suo sua suoi
fa fanno fare fatto fatta funziona funzionano succede forma formano video short lungo canale fammi crea vorrei voglio puoi fai mio mia ogni solo stesso nell nasce nascono crea creare creano formare spiega spiegami spiegatemi spiegare spieghi riesce riescono davvero sapere racconta raccontami breve'''.split())
PRIVATO = [('email', r'[\w.+-]+@[\w-]+\.[a-z]{2,}'), ('telefono', r'(?<![\d.,-])(?:\+39\s?)?3\d{2}[\s.]?\d{6,7}(?!\d)'), ('chiave', r'\b(?:sk-|hf_|ghp_|AIza|AKIA)[\w-]{10,}'),
           ('indirizzo di rete', r'\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b'), ('cartella di un computer', r'(?:/Users/|/home/|C:\\\\Users)\w+')]


def piega(t): return ''.join(c for c in unicodedata.normalize('NFD', t.lower()) if not unicodedata.combining(c))
def segno(t): return hashlib.sha256(('esame:' + t).encode()).hexdigest()[:10]
def parole(t): return {segno(w[:5]) for w in re.findall(r'[a-z0-9]+', piega(t)) if len(w) > 2 and w not in VUOTE}
def frase(t): return segno(' '.join(re.findall(r'[a-z0-9]+', piega(t))))
def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as x:
        while b := x.read(1 << 20): h.update(b)
    return h.hexdigest()
def leggi(f): return [json.loads(l) for l in open(f, encoding='utf-8') if l.strip()]


def domande_esame(f):
    """(domanda, frasi della fonte, titoli delle voci) di ogni caso, da tutti i formati usati finora."""
    if str(f).endswith('.jsonl'):
        for r in leggi(f):
            yield [m['content'] for m in r['messaggi'] if m['role'] == 'user'][-1], [], []
        return
    d = json.load(open(f, encoding='utf-8'))
    if isinstance(d, dict) and 'short' in d: d = d['short'] + d.get('lunghi', [])
    if isinstance(d, dict): d = d.get('casi') or [dict(id=k) for k in d]
    for x in d:
        if 'messaggi' in x: q = [m['content'] for m in x['messaggi'] if m['role'] == 'user'][-1]
        else: q = x.get('q') or x.get('d') or x.get('topic') or x.get('cosa') or x.get('id') or ''
        if x.get('task') == 'chat' and x.get('prompt'): q = x['prompt'].rsplit('Utente:', 1)[-1]
        fonti = [y[1] if isinstance(y, list) else y for y in x.get('facts', [])] + [y for y in x.get('fonti', []) if isinstance(y, str)]
        yield q.strip(), fonti, sorted({y[0] for y in x.get('facts', []) if isinstance(y, list)} | ({x['titolo']} if x.get('titolo') else set()) | (set(x.get('voci', [])) if x.get('facts') or 'topic' in x else set()))


def crea_impronte(files, fuori):
    out = json.load(open(fuori)) if Path(fuori).exists() else {}   # si aggiunge: gli esami gia' in elenco restano
    for f in files:
        f = Path(f); c = list(domande_esame(f)); fr = sorted({frase(y) for _, z, _ in c for y in z if len(y.split()) >= 8})
        out[f.name] = dict(sha256=sha(f), casi=len(c), domande=[sorted(parole(q)) for q, _, _ in c if parole(q)], frasi=fr, voci=sorted({frase(y) for _, _, z in c for y in z if y}))
        print(f'{f.name}: {len(c)} casi, {len(fr)} frasi di fonte')
    Path(fuori).parent.mkdir(parents=True, exist_ok=True); json.dump(out, open(fuori, 'w'), separators=(',', ':'))


def simile(a, b):
    """Somiglianza fra due domande: parole in comune su parole in tutto. Con una parola sola conta solo se sono identiche."""
    if not a or not b: return 0
    return len(a & b) / len(a | b)


class Esami:
    def __init__(s, f):
        s.d = json.load(open(f)); s.dom = [(n, i, set(q)) for n, e in s.d.items() for i, q in enumerate(e['domande'])]; s.fr = {x: n for n, e in s.d.items() for x in e['frasi']}; s.voci = {x for e in s.d.values() for x in e['voci']}
    def domanda(s, q, soglia=0.6):
        p = parole(q); return max(((simile(p, x), n, i) for n, i, x in s.dom if simile(p, x) >= soglia), default=None)
    def voce(s, t): return frase(t) in s.voci or frase(re.sub(r'\(.*', '', t)) in s.voci
    def frasi(s, t):
        """Frasi di una fonte d'esame ritrovate nel testo (righe '[n] ...')."""
        r = [re.sub(r'^\[\d+\]\s*', '', l) for l in t.split('\n')] + re.findall(r'dalla voce "[^"]*": (.*)', t); return sorted({s.fr[frase(l)] for l in r if len(l.split()) >= 8 and frase(l) in s.fr})


def controlla(cart, esami, parla=True):
    cart = Path(cart); scheda = json.load(open(cart / 'scheda.json', encoding='utf-8')); err = []; avv = []
    for n, v in scheda['impronte'].items():
        if not (cart / n).exists(): err.append(f'manca il file {n}')
        elif sha(cart / n) != v: err.append(f'{n}: impronta diversa da quella della scheda')
    E = Esami(esami); R = {n: leggi(cart / f'{n}.jsonl') for n in ('train', 'dev')}; visti = set()
    for n, righe in R.items():
        if scheda['righe'].get(n) != len(righe): err.append(f"{n}: {len(righe)} righe, la scheda dice {scheda['righe'].get(n)}")
        for i, r in enumerate(righe, 1):
            m = r.get('messages', [])
            if [x['role'] for x in m] != ['system', 'user', 'assistant'] or not all(x['content'].strip() for x in m): err.append(f'{n} riga {i}: forma sbagliata'); continue
            k = segno(json.dumps(m, sort_keys=True))
            if k in visti: err.append(f'{n} riga {i}: doppione')
            visti.add(k); t = '\n'.join(x['content'] for x in m[1:])
            for q in {r['id'].strip(), r.get('domanda', r['id'])} | ({m[1]['content'].rsplit('Utente:', 1)[-1].strip()} if r['task'].startswith('chat') else set()):
                if s := E.domanda(q): err.append(f'{n} riga {i}: "{q[:70]}" somiglia ({s[0]:.2f}) al caso {s[2] + 1} di {s[1]}')
            if f := E.frasi(m[1]['content']): avv.append(f'{n} riga {i}: "{r["id"][:60]}" usa una frase di fonte che sta anche in {", ".join(f)}')
            for nome, p in PRIVATO:
                if g := re.search(p, t): err.append(f'{n} riga {i}: sembra un dato privato ({nome}): {g[0][:12]}...')
    ok = scheda.get('eccezioni', {}); note = [e for e in err if any(e.startswith(k) for k in ok)]; err = [e for e in err if e not in note]
    avv += [f'{e} (accettato nella scheda: {ok[k]})' for e in note for k in ok if e.startswith(k)]
    comuni = {r['id'] for r in R['train']} & {r['id'] for r in R['dev']}
    if comuni: err.append(f'{len(comuni)} temi stanno sia in train sia in dev')
    if parla:
        print(f"{cart}: {len(R['train'])} esempi per imparare, {len(R['dev'])} per controllare; esami guardati: {', '.join(E.d)} ({len(E.dom)} domande)")
        for a in avv: print('ATTENZIONE', a)
        for e in err: print('ERRORE', e)
        print('TUTTO A POSTO' if not err else f'{len(err)} ERRORI: non usare questa raccolta')
    return err, avv


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = p.add_subparsers(dest='che', required=True); qui = Path(__file__).parent
    a = q.add_parser('impronte'); a.add_argument('file', nargs='+'); a.add_argument('--fuori', default=str(qui / 'esami/impronte.json'))
    b = q.add_parser('controlla'); b.add_argument('cartella'); b.add_argument('--esami', default=str(qui / 'esami/impronte.json')); x = p.parse_args()
    if x.che == 'impronte': crea_impronte(x.file, x.fuori)
    else: sys.exit(bool(controlla(x.cartella, x.esami)[0]))
