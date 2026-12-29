"""Esami, dataset, versioni e gare. Le cose del progetto si leggono e basta; quelle dell'utente stanno nell'archivio, fuori dal progetto."""
import hashlib, json, math, os, re, sys, threading, time
from pathlib import Path
import conti, rapporto
from servitore import pulito, scrivi

QUI = Path(__file__).resolve().parent
CATEGORIE = ('ragionamento', 'programmazione', 'logica', 'memoria', 'precisione', 'nuovi', 'sicurezza')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')


def cartella():
    if os.environ.get('SALA_ARCHIVIO'):
        return Path(os.environ['SALA_ARCHIVIO'])
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/Sala gara'
    return Path.home() / '.local/share/sala-gara'


def leggi_json(p, se_no=None):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return se_no


def messaggi_giusti(m):
    return isinstance(m, list) and bool(m) and all(isinstance(x, dict) and x.get('role') in ('system', 'user', 'assistant') and isinstance(x.get('content'), str) for x in m)


def leggi_esame(b):
    """byte -> casi. Errore con la riga, se non va."""
    casi, visti = [], set()
    for n, l in enumerate(b.decode('utf-8-sig').splitlines(), 1):
        if not l.strip():
            continue
        try:
            c = json.loads(l)
        except ValueError:
            raise ValueError('Riga %d: non è un JSON leggibile' % n)
        if not isinstance(c, dict) or not isinstance(c.get('id'), str) or not c['id'] or c['id'] in visti:
            raise ValueError('Riga %d: manca il nome della domanda, o è doppio' % n)
        if c.get('categoria') not in CATEGORIE:
            raise ValueError('Riga %d: categoria sconosciuta' % n)
        if not messaggi_giusti(c.get('messaggi')) or c['messaggi'][-1]['role'] != 'user':
            raise ValueError('Riga %d: la domanda non è scritta bene' % n)
        if not isinstance(c.get('giudizio'), dict) or not isinstance(c['giudizio'].get('tipo'), str):
            raise ValueError('Riga %d: manca il modo di correggerla' % n)
        visti.add(c['id'])
        casi.append(c)
    if not casi:
        raise ValueError('Il file non contiene domande')
    return casi


def numero(x, da, a):
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x) and da <= x <= a


def intero(x, da, a):
    return isinstance(x, int) and numero(x, da, a)


def leggi_gara(testo):
    def no(x):
        raise ValueError('Questo file contiene un numero impossibile (%s)' % x)
    try:
        return pulito(json.loads(testo, parse_constant=no))
    except (json.JSONDecodeError, RecursionError):
        raise ValueError('Il file non si legge: non è un JSON')


def controlla_gara(g, propria=False):
    """Una gara fatta altrove (per esempio sulla scheda grafica) entra solo se ha il formato comune."""
    assert isinstance(g, dict) and ID.match(g['id']) and isinstance(g['quando'], str), 'nome o data'
    assert isinstance(g['esame']['nome'], str) and re.fullmatch(r'[0-9a-f]{64}', g['esame']['impronta_sha256']), 'esame'
    assert isinstance(g['modelli'], dict) and set(g['modelli']) <= {'base', 'migliorato'} and (g['modelli'] or propria), 'modelli'
    assert all(isinstance(m, dict) and isinstance(m.get('nome'), str) and all(m.get(k) is None or isinstance(m[k], str) for k in ('impronta', 'esito', 'versione', 'impronta_pesi')) for m in g['modelli'].values()), 'modelli'
    assert isinstance(g.get('impostazioni'), dict) and isinstance(g['righe'], list) and isinstance(g['stato'], str), 'impostazioni o righe'
    i = g['impostazioni']
    for k, giusto in (('seme', lambda x: intero(x, -2 ** 63, 2 ** 64)), ('temperatura', lambda x: numero(x, 0, 100)), ('max_token', lambda x: intero(x, 1, 10 ** 7)), ('prove', lambda x: intero(x, 1, 100)),
                      ('massimo', lambda x: intero(x, 0, 10 ** 6)), ('categorie', lambda x: isinstance(x, list) and all(isinstance(y, str) for y in x))):
        assert i.get(k) is None or giusto(i[k]), 'impostazioni: "%s" non va' % k
    visti = set()
    for r in g['righe']:
        assert isinstance(r['caso'], str) and isinstance(r['categoria'], str) and r['modello'] in g['modelli'] and isinstance(r['risposta'], str), 'una riga'
        assert intero(r['prova'], 0, 100) and numero(r['possibili'], 1e-9, 1e9), 'una riga'
        assert r['punti'] is None or numero(r['punti'], 0, r['possibili']), 'i punti'
        assert r.get('secondi') is None or numero(r['secondi'], 0, 1e9), 'i secondi'
        assert r.get('motivo') is None or isinstance(r['motivo'], str), 'una riga'
        k = (r['caso'], r['modello'], r['prova'])
        assert k not in visti, 'una riga doppia'
        visti.add(k)


def prova_a_mostrarla(g):
    """Una gara che non si sa mostrare non deve entrare: bloccherebbe tutta la pagina."""
    x = dict(g, conti=conti.calcola(g), domande={}, voti={})
    json.dumps(x, allow_nan=False)
    rapporto.html(x), rapporto.csv(x)


def normale(s):
    return re.findall(r'\w+', s.casefold())


BOCCIATO = re.compile(r'\bnon\b.*\b(?:pass|super|promoss)|bocciat|respint|fallit|scartat|esclus|\bperso\b|\bno\b', re.I)


class Archivio:
    def __init__(self, dove=None):
        self.dove = Path(dove or cartella())
        for d in ('', 'gare', 'esami', 'dati', 'voti'):
            (self.dove / d).mkdir(parents=True, exist_ok=True)
        os.chmod(str(self.dove), 0o700)
        self.lock, self._casi, self._sha = threading.RLock(), {}, {}
        self.gare, self.rotte = {}, []
        for p, storica in [(p, True) for p in sorted((QUI / 'storici').glob('*.json'))] + [(p, False) for p in sorted((self.dove / 'gare').glob('*.json'))]:
            g = leggi_json(p)
            if not storica:
                try:
                    g = leggi_gara(p.read_text(encoding='utf-8'))
                    controlla_gara(g, True)
                    assert not g.get('storica') and p.stem == g['id']
                    prova_a_mostrarla(g)
                except Exception:  # un file rovinato si mette da parte: il resto deve funzionare
                    self.rotte.append(p.name)
                    continue
            if g['stato'] == 'in corso':
                g.update(stato='interrotta', messaggio='Sala gara si è chiusa durante la gara. Le risposte già date sono salve: premi Riprendi.')
            self.gare[g['id']] = g

    # --- impostazioni
    def impostazioni(self):
        s = dict(motore='a mano', indirizzo_base='127.0.0.1:8080', indirizzo_migliorato='127.0.0.1:8080', programma='', file_base='', file_adattatore='', registro='')
        s.update({k: v for k, v in (leggi_json(self.dove / 'impostazioni.json') or {}).items() if k in s})
        return s

    def metti_impostazioni(self, s):
        scrivi(self.dove / 'impostazioni.json', s)

    # --- impronte dei file piccoli
    def sha(self, p):
        s = p.stat()
        k = (str(p), s.st_size, s.st_mtime_ns)
        if k not in self._sha:
            self._sha[k] = hashlib.sha256(p.read_bytes()).hexdigest()
        return self._sha[k]

    # --- esami
    def esami(self):
        out = {}
        posti = sorted((QUI / 'esami').glob('*.jsonl')) + sorted(QUI.parent.glob('esame*/esami/*.jsonl')) + sorted((self.dove / 'esami').glob('*.jsonl'))
        for p in posti:
            try:
                h = self.sha(p)
                if h not in self._casi:
                    self._casi[h] = leggi_esame(p.read_bytes())
            except (OSError, ValueError, UnicodeDecodeError):
                continue
            if h not in out:
                per = {}
                for c in self._casi[h]:
                    per[c['categoria']] = per.get(c['categoria'], 0) + 1
                out[h] = dict(impronta=h, nome=p.stem, domande=len(self._casi[h]), categorie=per)
        return out

    def casi(self, impronta):
        if impronta not in self._casi:
            self.esami()
        return self._casi.get(impronta)

    def aggiungi_esame(self, nome, testo):
        b = testo.encode('utf-8')
        leggi_esame(b)
        h = hashlib.sha256(b).hexdigest()
        if h in self.esami():
            raise ValueError('Questo esame c\'è già')
        p = self.dove / 'esami' / (self._nome(nome, self.dove / 'esami', '.jsonl') + '.jsonl')
        p.write_bytes(b)

    @staticmethod
    def _nome(nome, dove, coda=''):
        n = re.sub(r'[^A-Za-z0-9._-]+', '-', re.sub(r'\.jsonl?$', '', str(nome))).strip('.-')[:50] or 'senza-nome'
        x, i = n, 2
        while (dove / (x + coda)).exists():
            x, i = '%s-%d' % (n, i), i + 1
        return x

    # --- gare
    def salva_gara(self, g):
        assert not g.get('storica')
        scrivi(self.dove / 'gare' / (g['id'] + '.json'), g)

    def nuova_gara(self, g):
        with self.lock:
            base = time.strftime('gara-%Y%m%d-%H%M%S')
            i, n = base, 2
            while i in self.gare:
                i, n = '%s-%d' % (base, n), n + 1
            g['id'] = i
            self.gare[i] = g
            self.salva_gara(g)
        return i

    def togli_gara(self, i):
        """Solo le gare portate da un file, o i file rovinati. Quelle fatte qui restano: non si nasconde una sconfitta. Il file si sposta, non si cancella."""
        with self.lock:
            g = self.gare.get(i)
            if g and not g.get('importata'):
                raise ValueError('Le gare fatte qui non si tolgono: fanno parte della storia della versione.')
            if not g and i not in self.rotte:
                raise KeyError
            n = i + '.json' if g else i
            (self.dove / 'tolte').mkdir(exist_ok=True)
            os.replace(str(self.dove / 'gare' / n), str(self.dove / 'tolte' / (time.strftime('%Y%m%d-%H%M%S-') + n)))
            if g:
                del self.gare[i]
            else:
                self.rotte.remove(i)

    def importa_gara(self, g, giudica):
        try:
            controlla_gara(g)
        except (AssertionError, KeyError, TypeError, AttributeError) as e:
            raise ValueError('Questo file non è una gara nel formato giusto (%s)' % (e if isinstance(e, AssertionError) else 'manca qualcosa'))
        with self.lock:
            if g['id'] in self.gare:
                raise ValueError('Questa gara c\'è già')
            g = {k: g[k] for k in ('id', 'quando', 'esame', 'modelli', 'impostazioni', 'righe', 'stato')}
            casi = self.casi(g['esame']['impronta_sha256'])
            g['modelli'] = {n: dict({k: m[k] for k in ('nome', 'impronta', 'impronta_pesi', 'esito', 'versione', 'file') if m.get(k)}, misurata=False) for n, m in g['modelli'].items()}
            for m in g['modelli'].values():
                if not re.fullmatch(r'[0-9a-f]{64}', m.get('impronta') or ''):
                    m['impronta'] = None
            g['importata'] = True
            g.setdefault('avvisi', []).append('Gara fatta su un\'altra macchina e portata qui da un file.')
            primo = min([r['prova'] for r in g['righe']] or [0])
            for r in g['righe']:
                r['prova'] -= primo
            if casi:
                # gara fatta solo su una parte dell'esame: si conta quella
                solo, massimo, n, parte = g['impostazioni'].get('categorie') or [], g['impostazioni'].get('massimo') or 0, {}, []
                for c in casi:
                    n[c['categoria']] = n.get(c['categoria'], 0) + 1
                    if (not solo or c['categoria'] in solo) and (not massimo or n[c['categoria']] <= massimo):
                        parte.append(c)
                if len(parte) < len(casi):
                    g['avvisi'].append('Gara fatta su %d domande delle %d dell\'esame.' % (len(parte), len(casi)))
                casi = parte
                per, diverse = {c['id']: c for c in casi}, 0
                for r in g['righe']:
                    if r['caso'] not in per:
                        raise ValueError('La gara contiene domande che non sono nell\'esame')
                    p, n, m = giudica(per[r['caso']], r['risposta'], 'tagliata' in str(r.get('motivo')))
                    diverse += (p, n) != (r['punti'], r['possibili'])
                    r.update(punti=p, possibili=n, motivo=m, categoria=per[r['caso']]['categoria'])
                g['casi'] = [[c['id'], c['categoria']] for c in casi]
                g['avvisi'].append('Punti rifatti qui su %d risposte: %s.' % (len(g['righe']), 'tutti uguali' if not diverse else '%d erano diversi, valgono quelli rifatti qui' % diverse))
                fatte = {(r['caso'], r['modello'], r['prova']) for r in g['righe']}
                prove = max([r['prova'] for r in g['righe']] or [0]) + 1
                g['impostazioni']['prove'] = prove
                g['stato'] = 'finita' if len(fatte) == len(casi) * prove * len(g['modelli']) else 'ferma'
            else:
                g['avvisi'].append('L\'esame di questa gara non è fra quelli dell\'app: i punti non sono stati ricontrollati.')
                g['stato'] = 'finita' if g['stato'] in ('finita', 'finito', 'completa') else 'ferma'
            if 'migliorato' in g['modelli']:
                m = g['modelli']['migliorato']
                # una bocciatura scritta nel file resta, anche se la versione non si riconosce
                m['esito'] = 'non passa' if BOCCIATO.search(m.get('esito') or '') else 'non misurato'
                m['esito'] = self.esito_vero(g)
                if m['esito'] == 'sconosciuta':
                    g['avvisi'].append('Il file non dice con certezza quale versione migliorata ha gareggiato, oppure quella versione non è nell\'elenco: non può risultare vincitrice.')
            try:
                prova_a_mostrarla(g)
            except Exception:
                raise ValueError('Questa gara ha dei dati che non si riescono a mostrare: non è stata aggiunta')
            self.gare[g['id']] = g
            self.salva_gara(g)
        return g['id']

    # --- voti alla cieca
    def voti(self, i):
        return leggi_json(self.dove / 'voti' / (i + '.json')) or dict(voti={}, aperti={}, scoperto=False)

    def metti_voti(self, i, v):
        scrivi(self.dove / 'voti' / (i + '.json'), v)

    # --- versioni
    def versioni(self):
        out = []
        for p, fissa in ((QUI / 'versioni.json', True), (QUI.parent / 'addestra' / 'versioni.json', True), (self.dove / 'versioni.json', False)):
            d = leggi_json(p) or []
            for v in d.get('versioni', []) if isinstance(d, dict) else d:
                if isinstance(v, dict) and isinstance(v.get('id'), str) and ID.match(v['id']) and v['id'] not in [x['id'] for x in out]:
                    out.append(dict({k: v.get(k) for k in ('id', 'nome', 'genitore', 'dati', 'passo', 'impronta', 'esito', 'note')}, del_progetto=fissa,
                                    nome=str(v.get('nome') or v['id']), esito=str(v.get('esito') or 'non misurato'), gara=v.get('gara'), altre_impronte=v.get('altre_impronte') or [], impronte_pesi=v.get('impronte_pesi') or []))
        fisse = [v for v in out if v['del_progetto'] and v['esito'] in ('non passa', 'escluso')]
        for v in out:  # lo stesso file aggiunto prima che l'elenco lo conoscesse
            u = next((x for x in fisse if not v['del_progetto'] and self._stesso(x, v)), None)
            if u:
                v.update(esito=u['esito'], note='È lo stesso adattatore di «%s». %s' % (u['nome'], u['note'] or ''))
        return out

    @staticmethod
    def _stesso(a, b):
        imp = lambda v: {x for x in [v.get('impronta')] + (v.get('altre_impronte') or []) if x}
        num = lambda v: {x for x in [v.get('impronta_pesi')] + (v.get('impronte_pesi') or []) if x}
        return bool(imp(a) & imp(b) or num(a) & num(b))

    def versione(self, i):
        return next((v for v in self.versioni() if v['id'] == i), None)

    def versione_di(self, m):
        """La versione a cui appartiene questo file, riconosciuta dalle impronte (del file, o dei soli numeri). Il nome non conta."""
        return next((v for v in self.versioni() if self._stesso(v, m or {})), None)

    def esito_vero(self, g):
        """L'esito del migliorato com'è adesso: una bocciatura arrivata dopo vale anche per le gare già fatte."""
        m = g['modelli'].get('migliorato') or {}
        v, n = self.versione_di(m), self.versione(m.get('versione'))
        for x in (v, n):
            if x and x['esito'] in ('non passa', 'escluso'):
                return 'non passa'
        if m.get('esito') == 'non passa':
            return 'non passa'
        if g.get('importata') and not v:
            return 'sconosciuta'
        return (v or n or {}).get('esito') or m.get('esito') or 'non misurato'

    def mie_versioni(self, f):
        with self.lock:
            v = leggi_json(self.dove / 'versioni.json') or []
            f(v)
            scrivi(self.dove / 'versioni.json', v)

    def uso(self):
        u = leggi_json(self.dove / 'uso.json')
        if not u:
            b = next((v['id'] for v in self.versioni() if v['esito'] == 'in uso'), None)
            return dict(corrente=b, storia=[])
        buone = {v['id'] for v in self.versioni() if v['esito'] in ('in uso', 'passa')}
        storia = [x for x in u['storia'] if x in buone]
        if u['corrente'] not in buone:  # è risultata bocciata: si torna a quella prima
            return dict(corrente=storia[-1] if storia else next((v['id'] for v in self.versioni() if v['esito'] == 'in uso'), None), storia=storia[:-1])
        return dict(corrente=u['corrente'], storia=storia)

    def metti_in_uso(self, i):
        v = self.versione(i)
        if not v:
            raise ValueError('Questa versione non c\'e\'')
        if v['esito'] not in ('in uso', 'passa'):
            raise ValueError('Questa versione non ha passato un esame: non si mette in uso.')
        u = self.uso()
        if u['corrente'] == i:
            raise ValueError('È già in uso')
        scrivi(self.dove / 'uso.json', dict(corrente=i, storia=u['storia'] + [u['corrente']]))

    def torna_indietro(self):
        u = self.uso()
        if not u['storia']:
            raise ValueError('Non c\'è una versione prima di questa')
        scrivi(self.dove / 'uso.json', dict(corrente=u['storia'][-1], storia=u['storia'][:-1]))

    # --- dataset
    def cartelle_dati(self):
        visti = {}
        for r, mio in ((QUI / 'dati', False), (QUI.parent / 'addestra' / 'dati', False), (self.dove / 'dati', True)):
            for p in sorted(r.glob('*/scheda.json')) if r.is_dir() else []:
                visti.setdefault(p.parent.name if not mio else 'mio-' + p.parent.name, p.parent)
        return visti

    def dati(self):
        out = []
        for i, d in self.cartelle_dati().items():
            s = leggi_json(d / 'scheda.json') or {}
            f = {p.name: p for p in sorted(d.iterdir()) if p.suffix in ('.jsonl', '.json') and p.name != 'scheda.json'}
            att = s.get('impronte') if isinstance(s.get('impronte'), dict) else {}
            file = []
            for n in sorted(set(f) | set(att)):
                a = att.get(n)
                a = a.get('sha256') if isinstance(a, dict) else a
                ora = self.sha(f[n]) if n in f else None
                file.append(dict(nome=n, impronta=ora or a, stato='manca il file' if not ora else 'non dichiarata' if not a else 'uguale' if a == ora else 'DIVERSA',
                                 righe=sum(1 for l in f[n].read_bytes().splitlines() if l.strip()) if ora and n.endswith('.jsonl') else None))
            r = s.get('righe')
            t = lambda x: None if x is None else x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
            out.append(dict(id=i, versione=str(s.get('versione') or i), righe=', '.join('%s %s' % (k, v) for k, v in r.items()) if isinstance(r, dict) else r, origine=t(s.get('origine')), licenza=t(s.get('licenza')), genitore=t(s.get('genitore')), file=file, mio=i.startswith('mio-')))
        return out

    def aggiungi_dati(self, testo, origine, licenza, genitore):
        n = 0
        for k, l in enumerate(testo.splitlines(), 1):
            if l.strip():
                try:
                    ok = messaggi_giusti(json.loads(l)['messages'])
                except (ValueError, KeyError, TypeError):
                    ok = False
                if not ok:
                    raise ValueError('Riga %d: serve {"messages": [...]} con ruoli e testi' % k)
                n += 1
        if not n:
            raise ValueError('Il file non contiene esempi')
        r = self.dove / 'dati'
        i = 1 + max([int(p.name[1:]) for p in r.glob('v*') if p.name[1:].isdigit()] or [0])
        nome = 'v%d' % i
        doppi = self.doppioni([(nome, testo)])
        if doppi:
            raise ValueError('Dentro ci sono %d domande d\'esame: questi esempi non si possono usare per addestrare.' % len(doppi))
        (r / nome).mkdir()
        b = testo.encode('utf-8')
        (r / nome / 'train.jsonl').write_bytes(b)
        scrivi(r / nome / 'scheda.json', dict(versione=nome, righe=n, origine=origine, licenza=licenza, impronte={'train.jsonl': hashlib.sha256(b).hexdigest()}, genitore=genitore or None))

    def doppioni(self, testi=None):
        """Domande d'esame ritrovate negli esempi: testo uguale, o metà delle sequenze di 8 parole in comune."""
        if testi is None:
            testi = [(i, p.read_text(encoding='utf-8', errors='replace')) for i, d in self.cartelle_dati().items() for p in sorted(d.glob('*.jsonl'))]
        esempi = []
        for i, t in testi:
            for l in t.splitlines():
                try:
                    m = json.loads(l)['messages']
                    w = normale(' '.join(x['content'] for x in m if x['role'] == 'user'))
                except (ValueError, KeyError, TypeError):
                    continue
                esempi.append((i, ' '.join(w), {tuple(w[k:k + 8]) for k in range(len(w) - 7)}))
        out = []
        for h, e in self.esami().items():
            for c in self.casi(h):
                w = normale(' '.join(x['content'] for x in c['messaggi'] if x['role'] == 'user'))
                t, g = ' '.join(w), {tuple(w[k:k + 8]) for k in range(len(w) - 7)}
                for i, x, y in esempi:
                    if t == x or (g and len(g & y) / len(g) >= .5):
                        out.append(dict(esame=e['nome'], domanda=c['id'], dataset=i))
                        break
        return out
