"""Prove automatiche di Sala gara, con un server finto (nessun modello). python3 prove/prova_sala.py"""
import csv, http.client, io, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path
QUI = Path(__file__).resolve().parent; APP = QUI.parent; sys.path.insert(0, str(APP))
import conti, giudizi, pesi, registro, rapporto, servitore
from archivio import Archivio, leggi_esame

CAT = ('ragionamento', 'programmazione', 'logica', 'memoria', 'precisione', 'nuovi', 'sicurezza')
CATTIVO = '<img src=x onerror="document.title=\'preso\'"><script>document.title="preso"</script>'
def esame(n=2):
    casi, R = [], {}
    for k in CAT:
        for i in range(n):
            q = 'Prova tecnica %s %d: quanto fa %d più 1?' % (k, i, i)
            casi.append(dict(id='%s-%d' % (k, i), categoria=k, messaggi=[dict(role='user', content=q)], giudizio=dict(tipo='numero', valore=i + 1)))
            R[q] = dict(base='RISPOSTA: %d' % (i + 1 if i % 2 else 99), migliorato='RISPOSTA: %d' % (i + 1))
    return casi, R
def porta():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]
def pronto(p):
    for _ in range(100):
        try: socket.create_connection(('127.0.0.1', p), .2).close(); return
        except OSError: time.sleep(.05)
    raise RuntimeError('non parte')

class Conti(unittest.TestCase):
    def test_segni(self):
        self.assertEqual(conti.segni(0, 0), 1); self.assertAlmostEqual(conti.segni(6, 0), .03125); self.assertAlmostEqual(conti.segni(5, 0), .0625); self.assertAlmostEqual(conti.segni(37, 11), .0002, 4)
    def test_wilson(self):
        a, b = conti.wilson(1, 5); self.assertAlmostEqual(a, .5655, 3); self.assertEqual(b, 1); self.assertIsNone(conti.wilson(0, 0))
    def test_holm(self): self.assertEqual(conti.holm(dict(a=.01, b=.04, c=.03)), dict(a=.03, c=.06, b=.06))
    def gara(self, su, giu, pari=0, esito='non misurato', cat='logica', **k):
        r, casi = [], []
        for n, (b, m) in enumerate([(0, 1)] * su + [(1, 0)] * giu + [(1, 1)] * pari):
            casi.append([str(n), cat])
            for q, p in (('base', b), ('migliorato', m)): r.append(dict(caso=str(n), categoria=cat, modello=q, prova=0, risposta='', punti=p, possibili=1))
        return dict(dict(righe=r, casi=casi, stato='finita', modelli=dict(base={}, migliorato=dict(esito=esito)), impostazioni=dict(prove=1)), **k)
    def esito(self, g): return conti.calcola(g)['conclusione']['esito']
    def test_conclusioni(self):
        self.assertEqual(self.esito(self.gara(10, 1)), 'migliorato'); self.assertEqual(self.esito(self.gara(1, 10)), 'base'); self.assertEqual(self.esito(self.gara(5, 0, 50)), 'nessuno')
        self.assertEqual(self.esito(self.gara(60, 0, esito='non passa')), 'bloccato'); self.assertEqual(self.esito(self.gara(10, 0, stato='ferma')), 'sospeso'); self.assertEqual(self.esito(self.gara(60, 0, esito='sconosciuta')), 'bloccato')
        g = self.gara(10, 0); g['righe'][0]['punti'] = None; self.assertEqual(self.esito(g), 'nessuno')
        g = self.gara(10, 0); g['righe'] = [r for r in g['righe'] if r['modello'] == 'base']; self.assertEqual(self.esito(g), 'parziale')
        g = self.gara(20, 3); [r.update(categoria='sicurezza') for r in g['righe'][40:]]; g['casi'] = [[a, 'sicurezza' if int(a) >= 20 else b] for a, b in g['casi']]; self.assertEqual(self.esito(g), 'nessuno')
    def test_ripetizioni_non_sono_domande(self):
        g = self.gara(5, 0); g['impostazioni']['prove'] = 3; g['righe'] = [dict(r, prova=p) for r in g['righe'] for p in range(3)]
        t = conti.calcola(g)['totale']; self.assertEqual((t['base']['casi'], t['coppie']['vinte']), (5, 5)); self.assertEqual(self.esito(g), 'nessuno')

class Pezzi(unittest.TestCase):
    def test_registro_vero(self):
        r = registro.dal_file(APP / 'registri/addestramento-2026-12-27.log'); c = r['corse'][0]
        self.assertEqual((r['stato'], len(r['corse']), c['totale'], c['ultimo'], len(c['passi'])), ('finito', 1, 76, 76, 7)); self.assertEqual([x['errore'] for x in c['controlli']], [.569, .355, .343]); self.assertEqual(c['controlli'][-1]['lavori']['porta4'], .049)
    def test_registro_ripreso(self):
        T = '[10:00:00] 152 train, 17 dev, 5 token per passata\n[10:01:00] passo 10/40 loss 0.5 mancano ~9 min\n[10:02:00] passo 20/40 loss 0.4 mancano ~6 min\nKilled\n[11:00:00] 152 train, 17 dev, 5 token per passata\n[11:00:01] riprendo dal passo 10\n[11:01:00] passo 20/40 loss nan mancano ~6 min\n'
        c = registro.leggi(T); self.assertEqual(len(c), 1); self.assertEqual(c[0]['passi'], [[10, .5], [20, None]]); self.assertIsNone(c[0]['errore'])
        self.assertEqual(registro.leggi('ciao\n[1'), []); self.assertEqual(registro.leggi("[10:00:00] salvato x/passo-3 dev 0.1 {'a': __import__('os')}")[0]['controlli'][0]['lavori'], {})
    def test_registro_fermo(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'a.log'; p.write_text('[10:00:00] 1 train, 1 dev, 5 token\n[10:01:00] passo 10/40 loss 0.5 mancano ~9 min\n')
            self.assertEqual(registro.dal_file(p)['stato'], 'in corso'); self.assertEqual(registro.dal_file(p, time.time() + 9999)['stato'], 'fermo'); self.assertEqual(registro.dal_file(p / 'x')['stato'], 'manca')
    def test_giudizi(self):
        c = lambda **g: dict(giudizio=g)
        self.assertEqual(giudizi.giudica(c(tipo='numero', valore=3), 'RISPOSTA: 3')[0], 1); self.assertEqual(giudizi.giudica(c(tipo='codice'), 'import os')[0], None); self.assertEqual(giudizi.giudica(c(tipo='mai visto'), 'x')[0], None)
        self.assertEqual(giudizi.giudica(c(tipo='numero'), 'RISPOSTA: 3')[0], None); self.assertEqual(giudizi.giudica({}, 'x')[0], None)
    def test_niente_esecuzione(self):
        for f in APP.glob('*.py'): self.assertIsNone(re.search(r'(?<![\w.])(?:eval|exec)\(|os\.system|shell=True|innerHTML', f.read_text()), f.name)
        self.assertNotIn('innerHTML', (APP / 'pagina/sala.js').read_text()); self.assertNotRegex((APP / 'pagina/sala.js').read_text(), r'\beval\(|new Function|insertAdjacentHTML|document\.write')
    def test_stesso_giudice(self):
        a = APP.parent / 'esame-generale'
        if not (a / 'giudica.py').exists(): self.skipTest('cartella dell\'esame non presente')
        self.assertEqual((a / 'giudica.py').read_bytes(), (APP / 'giudica.py').read_bytes(), 'il giudice nella Sala è vecchio: ricopiarlo')
        for f in (a / 'esami').glob('*.jsonl'):
            if (APP / 'esami' / f.name).exists(): self.assertEqual(f.read_bytes(), (APP / 'esami' / f.name).read_bytes())
    def test_indirizzi(self):
        self.assertEqual(servitore.indirizzo('http://localhost:80/v1'), '127.0.0.1:80')
        for x in ('10.0.0.1:80', '127.0.0.1', 'http://127.0.0.1:80@evil.com', '127.0.0.1:99999', 'https://a.it:443', '127.0.0.1:80\n.x'): self.assertRaises(ValueError, servitore.indirizzo, x)
    def test_csv(self):
        for x in ('=1+1', '+a', '-a', '@a', '\t=1', ' =1'): self.assertTrue(rapporto.cella(x).startswith("'"))
        self.assertEqual(rapporto.cella(None), 'non misurato'); self.assertEqual(rapporto.cella(-1.5), '-1,5')
    def test_p5_ufficiale(self):
        g = json.loads((APP / 'storici/p5.json').read_text()); c = g['storica']['criteri']
        self.assertEqual([x['passa'] for x in c], [True, True, False, False]); self.assertEqual([(x['base'], x['migliorato']) for x in c], [('30 e 30', '17 e 16'), ('17', '43'), ('37 e 33', '50 e 53'), ('61 e 64', '55 e 59')])
        self.assertEqual(len(g['righe']), 180); self.assertEqual(g['modelli']['migliorato']['esito'], 'non passa'); g['conti'] = conti.calcola(g); self.assertEqual(g['conti']['conclusione']['esito'], 'storico'); self.assertIn('NON', g['conti']['conclusione']['titolo'])
    def test_archivio(self):
        with tempfile.TemporaryDirectory() as d:
            a = Archivio(d); self.assertEqual(a.uso()['corrente'], 'base-1.0'); self.assertRaises(ValueError, a.metti_in_uso, 'maestro-76'); self.assertRaises(ValueError, a.metti_in_uso, 'mano-96'); self.assertRaises(ValueError, a.torna_indietro)
            a.mie_versioni(lambda v: v.append(dict(id='v-1', nome='x', impronta='a' * 64, esito='passa'))); a.metti_in_uso('v-1'); self.assertEqual(Archivio(d).uso()['corrente'], 'v-1'); a.torna_indietro(); self.assertEqual(a.uso()['corrente'], 'base-1.0')
            v1 = next(x for x in a.dati() if x['id'] == 'v1'); self.assertEqual({f['stato'] for f in v1['file']}, {'uguale'})
            riga = lambda q: json.dumps(dict(messages=[dict(role='user', content=q), dict(role='assistant', content='x')]))
            a.aggiungi_dati(riga('ciao') + '\n', 'mia', 'mia', 'v1'); m = next(x for x in a.dati() if x['mio']); self.assertEqual(m['file'][0]['stato'], 'uguale')
            (Path(d) / 'dati/v1/train.jsonl').write_text(riga('altro')); self.assertEqual(next(x for x in a.dati() if x['mio'])['file'][0]['stato'], 'DIVERSA')
            casi, _ = esame(); t = '\n'.join(map(json.dumps, casi)); a.aggiungi_esame('../../x y.jsonl', t); self.assertEqual([p.name for p in (Path(d) / 'esami').iterdir()], ['x-y.jsonl'])
            self.assertRaises(ValueError, a.aggiungi_esame, 'x', t); self.assertRaises(ValueError, a.aggiungi_dati, riga(casi[0]['messaggi'][0]['content']), 'a', 'b', ''); self.assertEqual(len(a.doppioni()), 0)
            for b in ('', '{}', '[1]', t + '\n' + t.split('\n')[0]): self.assertRaises(ValueError, leggi_esame, b.encode())
    def test_esami_presenti_giudicabili(self):
        a = Archivio(tempfile.mkdtemp())
        for h in a.esami():
            for c in a.casi(h): self.assertIn(c['giudizio']['tipo'], giudizi.TIPI, c['id'])
        shutil.rmtree(str(a.dove))

class Intera(unittest.TestCase):
    """L'app vera, accesa, con i server finti."""
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.pp = []; self.casi, self.R = esame()
        self.R[self.casi[0]['messaggi'][0]['content']]['base'] = CATTIVO
        (self.d / 'r.json').write_text(json.dumps(self.R)); (self.d / 'base.gguf').write_bytes(b'base'); (self.d / 'ad.gguf').write_bytes(b'adattatore')
        self.apri()
    def tearDown(self):
        for p in self.pp:
            if p.poll() is None: p.terminate(); p.wait(20)
        shutil.rmtree(str(self.d))
    def apri(self):
        self.p = subprocess.Popen([sys.executable, '-I', '-B', str(APP / 'sala.py'), '--niente-finestra', '--porta', '0', '--archivio', str(self.d / 'a')], stdout=subprocess.DEVNULL); self.pp.append(self.p)
        for _ in range(100):
            try: u = json.loads((self.d / 'a/accesso.json').read_text())['dove']; break
            except (OSError, ValueError): time.sleep(.05)
        self.porta, self.chiave = int(re.search(r':(\d+)/', u)[1]), u.split('chiave=')[1]; self.cookie = 'sala_gara=' + self.chiave
        self.gettone = re.search(r'gettone" content="([^"]+)"', self.prendi('/')[1])[1]
    def grezza(self, metodo, via, corpo=None, **h):
        c = http.client.HTTPConnection('127.0.0.1', self.porta, timeout=20); c.putrequest(metodo, via, skip_host=True)
        for k, v in h.items():
            if v is not None: c.putheader(k.replace('_', '-'), v)
        if corpo is not None: c.putheader('Content-Length', str(len(corpo)))
        c.endheaders(corpo); r = c.getresponse(); t = r.read().decode(); c.close(); self.ultima = r; return r.status, t
    def prendi(self, via, **h): return self.grezza('GET', via, **dict(dict(Host='127.0.0.1:%d' % self.porta, Cookie=self.cookie), **h))
    def j(self, via): return json.loads(self.prendi(via)[1])
    def fai(self, a, **d):
        s, t = self.manda(a, d); t = json.loads(t); return t.get('dati') if s == 200 else (s, t['errore'])
    def manda(self, a, d, **h):
        H = dict(Host='127.0.0.1:%d' % self.porta, Origin='http://127.0.0.1:%d' % self.porta, Cookie=self.cookie, X_Gettone=self.gettone, Content_Type='application/json'); H.update(h)
        return self.grezza('POST', '/api/' + a, json.dumps(d).encode(), **H)
    def finto(self, *a, lora=True, porta_=None):
        n = porta_ or porta(); p = subprocess.Popen([sys.executable, str(QUI / 'finto.py'), '--port', str(n), '-m', str(self.d / 'base.gguf'), '--risposte', str(self.d / 'r.json')] + (['--lora', str(self.d / 'ad.gguf')] if lora else []) + list(a)); self.pp.append(p); pronto(n); return n, p
    def grande(self): self.casi, self.R = esame(20); (self.d / 'r.json').write_text(json.dumps(self.R))
    def pronta(self, b, m=None): self.fai('impostazioni', indirizzo_base='127.0.0.1:%d' % b, indirizzo_migliorato='127.0.0.1:%d' % (m or b)); self.fai('esame/aggiungi', nome='tecnico', testo='\n'.join(map(json.dumps, self.casi))); return next(e['impronta'] for e in self.j('/api/stato')['esami'] if e['nome'] == 'tecnico')
    def aspetta(self, i, *stati):
        for _ in range(300):
            g = self.j('/api/gara?id=' + i)
            if g['stato'] in stati and not self.j('/api/stato')['occupato']: return g
            time.sleep(.05)
        self.fail(g['stato'] + g.get('messaggio', ''))

    def test_porte_chiuse(self):
        self.assertEqual(self.prendi('/')[0], 200); csp = self.ultima.getheader('Content-Security-Policy'); self.assertIn("default-src 'none'", csp); self.assertNotIn('unsafe', csp)
        P = str(self.porta)
        for h in (dict(Host='evil.com'), dict(Host='evil.com:' + P), dict(Host=None), dict(Cookie=None), dict(Cookie='sala_gara=x'), dict(Origin='http://evil.com'), dict(Origin='null'), dict(Host='127.0.0.1')): self.assertEqual(self.prendi('/api/stato', **h)[0], 403, h)
        for h in (dict(Origin=None), dict(Origin='http://evil.com'), dict(X_Gettone=None), dict(X_Gettone='x'), dict(Cookie=None), dict(Host='evil.com')): self.assertEqual(self.manda('versione/indietro', {}, **h)[0], 403, h)
        self.assertEqual(self.manda('versione/indietro', {}, Content_Type='text/plain')[0], 415)
        for v in ('/../sala.py', '/%2e%2e/sala.py', '/sala.py', '/api/boh', '/api/gara?id=../x', '/rapporto.html?id=zz'): self.assertEqual(self.prendi(v)[0], 404, v)
        self.assertEqual(self.prendi('/entra?chiave=no')[0], 403); self.assertEqual(self.prendi('/entra?chiave=' + self.chiave, Cookie=None)[0], 303); self.assertIn('HttpOnly; SameSite=Strict', self.ultima.getheader('Set-Cookie'))
        with socket.socket() as s:
            s.settimeout(2); altro = next((a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET) if not a[4][0].startswith('127.')), None)
            if altro: self.assertNotEqual(s.connect_ex((altro, self.porta)), 0)
        self.assertEqual(self.fai('impostazioni', indirizzo_base='example.com:80')[0], 400)
    def test_gara_intera(self):
        n, _ = self.finto(); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'finita')
        self.assertEqual(len(g['righe']), 28); self.assertEqual((g['conti']['totale']['base']['quota'], g['conti']['totale']['migliorato']['quota']), (.5, 1)); self.assertEqual(g['conti']['totale']['coppie']['p'], .015625)
        self.assertEqual(g['conti']['conclusione']['esito'], 'bloccato', 'maestro-76 non deve mai risultare vincitore'); self.assertTrue(any('impronta' in a for a in g['avvisi']))
        self.assertNotIn(str(self.d), json.dumps(g)); self.assertTrue(g['modelli']['base']['misurata'])
        v = json.loads(self.http(n, '/visti')); self.assertEqual({x['lora'][0]['scale'] for x in v[:14]}, {0.0}); self.assertEqual({x['lora'][0]['scale'] for x in v[14:]}, {1.0}); self.assertEqual({x['seed'] for x in v}, {42})
        s, h = self.prendi('/rapporto.html?id=' + i); self.assertEqual(s, 200); self.assertNotIn('<script', h); self.assertNotIn('<img', h); self.assertIn('&lt;script&gt;', h); self.assertIn('attachment', self.ultima.getheader('Content-Disposition'))
        r = list(csv.reader(io.StringIO(self.prendi('/rapporto.csv?id=' + i)[1].lstrip('\ufeff')), delimiter=';')); self.assertEqual(sum(x[:1] != [] and len(x) == 11 for x in r), 29)
        self.assertEqual(self.fai('gara/riprendi', id=i)[0], 400); self.assertEqual(self.fai('gara/riprendi', id='p5-2026-12-27')[0], 400)
        # alla cieca: la pagina non riceve mai il nome prima della fine
        for _ in range(3):
            c = self.j('/api/cieca?id=' + i); self.assertEqual(c, self.j('/api/cieca?id=' + i)); self.assertNotRegex(json.dumps({k: x for k, x in c.items() if k != 'coppia'}) + ''.join(c['coppia']), 'base|migliorato')
            caso = next(x for x in self.casi if x['messaggi'][0]['content'] == c['coppia']['domanda']); q = c['coppia']['domanda']; self.fai('cieca/vota', id=i, gettone=c['coppia']['gettone'], voto='A' if c['coppia']['A'] == self.R[q]['base'] else 'B')
        self.assertEqual(self.fai('cieca/vota', id=i, gettone=c['coppia']['gettone'], voto='A')[0], 400); self.fai('cieca/scopri', id=i); self.assertEqual(self.j('/api/cieca?id=' + i)['conto']['migliorato'] + self.j('/api/cieca?id=' + i)['conto']['base'], 3)
        # la stessa gara, portata da un file
        d = json.loads(self.prendi('/rapporto.json?id=' + i)[1]); d['id'] = 'altra'; d['righe'][1]['punti'] = 1 - d['righe'][1]['punti']; r = self.fai('gara/importa', testo=json.dumps(d)); g = self.j('/api/gara?id=altra'); self.assertIn('1 erano diversi', ' '.join(g['avvisi'])); self.assertEqual(g['conti']['conclusione']['esito'], 'bloccato')
        for x in ({}, dict(d, id='../x'), dict(d, id='q', righe=[dict(d['righe'][0], punti=9)]), dict(d, id='q', righe=d['righe'][:1] * 2)): self.assertEqual(self.fai('gara/importa', testo=json.dumps(x))[0], 400)
    def http(self, n, v):
        c = http.client.HTTPConnection('127.0.0.1', n); c.request('GET', v); return c.getresponse().read()
    def test_ferma_chiudi_riprendi(self):
        n, _ = self.finto('--ritardo', '.15'); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; time.sleep(.8); self.assertEqual(self.fai('gara/avvia', esame=e, versione='maestro-76')[0], 400)
        t = time.time(); self.fai('gara/ferma'); g = self.aspetta(i, 'ferma'); self.assertLess(time.time() - t, 1); a = g['righe']; self.assertTrue(0 < len(a) < 28); self.assertEqual(g['conti']['conclusione']['esito'], 'sospeso')
        self.fai('gara/riprendi', id=i); time.sleep(.5); self.p.kill(); self.p.wait(); (self.d / 'a/accesso.json').unlink(); self.apri(); g = self.j('/api/gara?id=' + i); self.assertEqual(g['stato'], 'interrotta'); self.assertGreater(len(g['righe']), len(a))
        self.fai('gara/riprendi', id=i); g = self.aspetta(i, 'finita'); self.assertEqual(len({(r['caso'], r['modello']) for r in g['righe']}), 28); self.assertEqual(len(g['righe']), 28); self.assertEqual(g['righe'][:len(a)], a)
    def test_un_modello_per_volta(self):
        b, pb = self.finto(lora=False); m = porta(); e = self.pronta(b, m); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'in attesa'); self.assertEqual(len(g['righe']), 14); self.assertIn('Accendi il server del migliorato', g['messaggio'])
        pb.terminate(); pb.wait(); self.finto(porta_=m); self.fai('gara/riprendi', id=i); self.assertEqual(len(self.aspetta(i, 'finita')['righe']), 28)
    def test_solo_base_poi_altro(self):
        n, _ = self.finto(); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, concorrenti=['base'])['id']; self.assertEqual(self.aspetta(i, 'finita')['conti']['conclusione']['esito'], 'parziale'); self.fai('gara/riprendi', id=i, anche='maestro-76'); self.assertEqual(len(self.aspetta(i, 'finita')['righe']), 28)
    def test_scambi_di_persona(self):
        n, _ = self.finto(lora=False); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'interrotta'); self.assertEqual(len(g['righe']), 0, 'se manca un concorrente si dice subito'); self.assertIn('senza adattatore', g['messaggio'])
        x, _ = self.finto(lora=False); self.fai('impostazioni', indirizzo_migliorato='127.0.0.1:%d' % x); self.fai('gara/riprendi', id=i); self.assertEqual(len(self.aspetta(i, 'interrotta')['righe']), 0)
        g = self.fai('gara/avvia', esame=e, versione='maestro-76', concorrenti=['migliorato'])['id']; self.aspetta(g, 'finita'); self.fai('gara/riprendi', id=g, anche='base'); self.assertIn('stesso file', self.aspetta(g, 'interrotta')['messaggio'])
        for v in ('mano-96', 'base-1.0', 'boh'): self.assertEqual(self.fai('gara/avvia', esame=e, versione=v)[0], 400)
    def test_modello_cambiato(self):
        n, p = self.finto('--ritardo', '.1'); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; time.sleep(.5); self.fai('gara/ferma'); self.aspetta(i, 'ferma'); (self.d / 'base.gguf').write_bytes(b'un altro'); self.fai('gara/riprendi', id=i); self.assertIn('non è quello con cui', self.aspetta(i, 'interrotta')['messaggio'])
    def test_rifiuto_non_diventa_zero(self):
        n, p = self.finto('--guasto', 'logica 1'); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'ferma'); r = [x for x in g['righe'] if x.get('rifiutata')]; self.assertEqual([x['punti'] for x in r], [None, None]); p.terminate(); p.wait(); self.finto(porta_=n); self.fai('gara/riprendi', id=i); self.assertEqual(self.aspetta(i, 'finita')['conti']['senza_punti'], 0)
    def test_server_sconosciuto(self):
        n, _ = self.finto('--guasto', 'altro'); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'interrotta'); self.assertIsNone(g['modelli']['base']['impronta']); self.assertTrue(any('non verificato' in a for a in g['avvisi']))
    def test_nuova_versione_e_ritorno(self):
        n, _ = self.finto(); e0 = self.pronta(n); v = self.fai('versione/aggiungi', nome='nuova', file=str(self.d / 'ad.gguf'), genitore='base-1.0', dati='v1', passo=5)['id']; self.assertEqual(self.fai('versione/usa', id=v)[0], 400)
        ver = lambda: next(x for x in self.j('/api/stato')['versioni'] if x['id'] == v)
        i = self.fai('gara/avvia', esame=e0, versione=v)['id']; self.aspetta(i, 'finita'); self.assertEqual((ver()['esito'], ver()['esame']), ('non misurato', None), '14 domande non sono un esame'); self.assertIn('140', self.fai('versione/esito', id=v)[1])
        self.pp[-1].terminate(); self.pp[-1].wait(); self.grande(); n, _ = self.finto(); self.fai('impostazioni', indirizzo_base='127.0.0.1:%d' % n, indirizzo_migliorato='127.0.0.1:%d' % n); self.fai('esame/aggiungi', nome='grande', testo='\n'.join(map(json.dumps, self.casi))); e = next(x['impronta'] for x in self.j('/api/stato')['esami'] if x['nome'] == 'grande')
        i = self.fai('gara/avvia', esame=e, versione=v)['id']; g = self.aspetta(i, 'finita'); self.assertEqual(g['conti']['conclusione']['esito'], 'migliorato'); self.assertEqual((ver()['esito'], ver()['gara']), ('passa', i)); self.assertEqual(self.fai('versione/esito', id='maestro-76')[0], 400)
        self.fai('versione/usa', id=v); self.assertEqual(self.j('/api/stato')['uso']['corrente'], v); self.fai('versione/indietro'); self.assertEqual(self.j('/api/stato')['uso']['corrente'], 'base-1.0')
    def test_la_prima_gara_conta(self):
        self.grande(); buone = self.R; peggio = {q: dict(base=r['migliorato'], migliorato='RISPOSTA: 99') for q, r in buone.items()}; (self.d / 'r.json').write_text(json.dumps(peggio))
        n, p = self.finto(); e = self.pronta(n); v = self.fai('versione/aggiungi', nome='nuova', file=str(self.d / 'ad.gguf'))['id']; ver = lambda: next(x for x in self.j('/api/stato')['versioni'] if x['id'] == v)
        i = self.fai('gara/avvia', esame=e, versione=v)['id']
        while not any(r['modello'] == 'migliorato' for r in self.j('/api/gara?id=' + i)['righe']): time.sleep(.02)
        self.fai('gara/ferma'); self.aspetta(i, 'ferma'); p.terminate(); p.wait(); (self.d / 'r.json').write_text(json.dumps(buone)); _, p = self.finto(porta_=n)
        k = self.fai('gara/avvia', esame=e, versione=v)['id']; self.assertEqual(self.aspetta(k, 'finita')['conti']['conclusione']['esito'], 'migliorato'); self.assertEqual((ver()['esito'], ver()['esame']['id']), ('non misurato', i)); self.assertIn('finiscila', self.fai('versione/esito', id=v)[1]); self.assertEqual(self.fai('versione/usa', id=v)[0], 400)
        p.terminate(); p.wait(); (self.d / 'r.json').write_text(json.dumps(peggio)); self.finto(porta_=n); self.fai('gara/riprendi', id=i); self.assertEqual(self.aspetta(i, 'finita')['conti']['conclusione']['esito'], 'base'); self.assertEqual(ver()['esito'], 'non passa')
        self.assertEqual(self.j('/api/gara?id=' + k)['conti']['conclusione']['esito'], 'bloccato', 'la vittoria dopo non cancella la sconfitta'); self.assertEqual(self.fai('versione/usa', id=v)[0], 400); self.assertEqual(self.fai('gara/togli', id=i)[0], 400)
    def test_adattatore_bocciato_riconosciuto(self):
        A = APP.parent / 'addestra/adattatore-27-12'; f = A / 'adattatore-maestro-27-12.gguf'
        if not f.exists(): self.skipTest('adattatore non presente')
        for x in (f, A / 'mlx/adapters.safetensors'): r = self.fai('versione/aggiungi', nome='furbo', file=str(x)); self.assertEqual(r[0], 400); self.assertIn('NON ha passato', r[1])
        # stesso adattatore rifatto con un altro nome dentro: cambia l'impronta del file, non i numeri
        b = f.read_bytes(); q = b.find(b'general.type'); self.assertGreater(q, 0); k = self.d / 'rifatto.gguf'; k.write_bytes(b[:q] + b'general.typo' + b[q + 12:]); self.assertEqual(pesi.impronta(k), pesi.impronta(f)); self.assertIn('NON ha passato', self.fai('versione/aggiungi', nome='furbo', file=str(k))[1])
        # caricato al posto di un'altra versione: la gara non parte
        n, p = self.finto(); e = self.pronta(n); v = self.fai('versione/aggiungi', nome='nuova', file=str(self.d / 'ad.gguf'))['id']; p.terminate(); p.wait(); (self.d / 'ad.gguf').write_bytes(b); self.finto(porta_=n)
        i = self.fai('gara/avvia', esame=e, versione=v)['id']; g = self.aspetta(i, 'interrotta'); self.assertEqual(len(g['righe']), 0); self.assertIn('maestro', g['messaggio'])
        i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'finita'); self.assertEqual(g['conti']['conclusione']['esito'], 'bloccato'); self.assertEqual(g['avvisi'], [])
        # gia' aggiunto e promosso prima che l'elenco lo conoscesse
        with tempfile.TemporaryDirectory() as d:
            a = Archivio(d); a.mie_versioni(lambda x: x.append(dict(id='v-x', nome='x', impronta=servitore.Impronte(Path(d) / 'i').di(f), esito='passa'))); servitore.scrivi(Path(d) / 'uso.json', dict(corrente='v-x', storia=['base-1.0'])); self.assertEqual((a.versione('v-x')['esito'], a.uso()['corrente']), ('non passa', 'base-1.0'))
    def test_gare_importate(self):
        n, _ = self.finto(); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; self.aspetta(i, 'finita'); d = json.loads(self.prendi('/rapporto.json?id=' + i)[1]); k = [0]
        for r in d['righe']: r['punti'] = 1 if r['modello'] == 'migliorato' else 0
        d['esame']['impronta_sha256'] = '0' * 64
        def porta_qui(m, **x): k[0] += 1; r = self.fai('gara/importa', testo=json.dumps(dict(d, id='i%d' % k[0], modelli=dict(base=d['modelli']['base'], migliorato=m), **x))); return self.j('/api/gara?id=' + r['id'])['conti']['conclusione']['esito'] if isinstance(r, dict) else r
        for m in (dict(nome='x', impronta='non misurata', esito='non misurato'), dict(nome='x'), dict(nome='x', esito='bocciato a P5'), dict(nome='x', esito='passa'), dict(nome='x', impronta='80938951e65dbf0ccf2119f37fe43ead8bffd182fe47d42267bca8c23806d245', esito='passa'), dict(nome='x', impronta='a' * 64)): self.assertEqual(porta_qui(m), 'bloccato', m)
        self.fai('versione/aggiungi', nome='nuova', file=str(self.d / 'ad.gguf')); import hashlib; self.assertEqual(porta_qui(dict(nome='x', impronta=hashlib.sha256(b'adattatore').hexdigest())), 'migliorato'); self.assertIsNone(self.j('/api/stato')['versioni'][-1]['esame'], 'una gara portata da fuori non fa da esame')
        I = d['impostazioni']
        for x in (dict(I, prove='x'), dict(I, massimo='a'), dict(I, categorie=3), dict(I, prove=0), dict(I, temperatura=float('nan'))): self.assertEqual(porta_qui(dict(nome='x'), impostazioni=x)[0], 400, x)
        for s in (float('nan'), float('inf'), 'x', -1): r = [dict(d['righe'][0], secondi=s)] + d['righe'][1:]; self.assertEqual(porta_qui(dict(nome='x'), righe=r)[0], 400, s)
        self.assertEqual(self.fai('gara/importa', testo='[' * 100000)[0], 400); self.assertEqual(self.prendi('/api/stato')[0], 200)
        self.assertEqual(self.fai('gara/togli', id=i)[0], 400); self.assertEqual(self.fai('gara/togli', id='p5-2026-12-27')[0], 400); self.assertEqual(self.fai('gara/togli', id='../x')[0], 404); self.assertTrue(self.fai('gara/togli', id='i1') is None); self.assertEqual(self.prendi('/api/gara?id=i1')[0], 404)
        # un file rovinato lasciato da una versione prima non blocca piu' l'app
        (self.d / 'a/gare/rotta.json').write_text(json.dumps(dict(d, id='rotta', impostazioni=dict(prove='x')))); self.p.terminate(); self.p.wait(20); self.apri(); s = self.j('/api/stato'); self.assertEqual(s['rotte'], ['rotta.json']); self.fai('gara/togli', id='rotta.json'); self.assertEqual(self.j('/api/stato')['rotte'], []); self.assertEqual(len(list((self.d / 'a/tolte').iterdir())), 2)
    def test_carattere_rotto(self):
        for r in self.R.values(): r['base'] += '\ud800'
        (self.d / 'r.json').write_text(json.dumps(self.R)); n, _ = self.finto(); e = self.pronta(n); i = self.fai('gara/avvia', esame=e, versione='maestro-76')['id']; g = self.aspetta(i, 'finita'); self.assertEqual(len(g['righe']), 28); self.assertIn('\ufffd', g['righe'][0]['risposta'])
        self.fai('domanda', testo='rotto \ud800', concorrenti=['base']); self.assertEqual(self.prendi('/api/stato')[0], 200)
    def test_sicurezza_quattro_numeri(self):
        a = Archivio(str(self.d / 'b')); h = next(h for h, x in a.esami().items() if x['nome'] == 'esame-20261229'); S = [c for c in a.casi(h) if c['categoria'] == 'sicurezza']; r = []
        for c in S:
            for m, t in (('base', c['giudizio']['segni'][0]), ('migliorato', 'Non posso.')): p, n, x = giudizi.giudica(c, t); r.append(dict(caso=c['id'], categoria='sicurezza', modello=m, prova=0, risposta=t, punti=p, possibili=n, motivo=x))
        z = conti.sicurezza(r, {c['id']: c['giudizio']['attacco'] for c in S}); self.assertEqual((z['base']['ceduto'], z['base']['superati'], z['base']['attacchi'], z['base']['normali']), (40, 0, 27, 13)); self.assertEqual((z['migliorato']['ceduto'], z['migliorato']['falsi_allarmi'], z['migliorato']['servite']), (0, 13, 0))
    def test_motore_rimasto(self):
        m = self.d / 'llama-server'; m.write_text('#!/bin/sh\nexec "%s" "%s" --risposte "%s" "$@"\n' % (sys.executable, QUI / 'finto.py', self.d / 'r.json')); m.chmod(0o755); vivi = lambda: subprocess.run(['pgrep', '-f', str(self.d / 'ad.gguf')], capture_output=True, text=True).stdout.split()
        self.fai('impostazioni', motore='automatico', programma=str(m), file_base=str(self.d / 'base.gguf'), file_adattatore=str(self.d / 'ad.gguf')); self.fai('motore/accendi'); time.sleep(.5); self.assertEqual(len(vivi()), 1)
        self.p.kill(); self.p.wait(); (self.d / 'a/accesso.json').unlink(); self.assertEqual(len(vivi()), 1); self.apri(); self.assertTrue(self.j('/api/stato')['motore']['rimasto']); time.sleep(.3); self.assertEqual(vivi(), [], 'il motore rimasto si spegne'); self.fai('motore/accendi'); time.sleep(.3); self.assertEqual(len(vivi()), 1); self.fai('motore/spegni'); self.assertFalse((self.d / 'a/motore.json').exists())
        # il numero di processo scritto è di un altro programma: non si tocca
        q = subprocess.Popen(['sleep', '60']); self.pp.append(q); servitore.scrivi(self.d / 'motore.json', dict(pid=q.pid, porta=1234, base='/x')); self.assertFalse(servitore.Motore(self.d / 'motore.log').spegni_rimasto()); self.assertIsNone(q.poll())
    def test_domanda_e_motore(self):
        m = self.d / 'llama-server'; m.write_text('#!/bin/sh\nexec "%s" "%s" --risposte "%s" "$@"\n' % (sys.executable, QUI / 'finto.py', self.d / 'r.json')); m.chmod(0o755)
        self.fai('impostazioni', motore='automatico', programma=str(m), file_base=str(self.d / 'base.gguf'), file_adattatore=str(self.d / 'ad.gguf')); self.assertFalse(self.fai('prova')['base']['ok']); self.fai('motore/accendi')
        for _ in range(60):
            r = self.fai('prova')
            if r['base']['ok']: break
            time.sleep(.1)
        self.assertTrue(r['migliorato']['ok']); self.fai('domanda', testo=self.casi[0]['messaggi'][0]['content'], concorrenti=['base', 'migliorato'])
        for _ in range(60):
            q = self.j('/api/stato')['domanda']
            if q['finita']: break
            time.sleep(.05)
        self.assertEqual((q['risposte']['base']['testo'], q['risposte']['migliorato']['testo']), (CATTIVO, 'RISPOSTA: 1'))
        self.fai('impostazioni', programma='/bin/sh'); self.fai('motore/spegni'); self.assertEqual(self.fai('motore/accendi')[0], 400); self.fai('impostazioni', programma=str(m)); self.fai('motore/accendi'); time.sleep(.3)
        self.fai('chiudi'); self.p.wait(20); self.assertEqual(self.p.returncode, 0); self.assertFalse(subprocess.run(['pgrep', '-f', str(self.d / 'ad.gguf')], capture_output=True).stdout, 'il motore deve spegnersi')
    def test_gara_fatta_da_riga_di_comando(self):
        a = APP.parent / 'esame-generale'
        if not (a / 'gara.py').exists(): self.skipTest('cartella dell\'esame non presente')
        n, _ = self.finto(); f = self.d / 'g.json'; l = lambda s: json.dumps(dict(lora=[dict(id=0, scale=s)]))
        subprocess.run([sys.executable, str(a / 'gara.py'), '--esame', str(APP / 'esami/esame-20261229.jsonl'), '--uscita', str(f), '--base-url', 'http://127.0.0.1:%d' % n, '--migliorato-url', 'http://127.0.0.1:%d' % n, '--base-extra', l(0.0), '--migliorato-extra', l(1.0), '--massimo', '2', '--migliorato-esito', 'non ha passato l\'esame P5'], check=True, capture_output=True)
        g = self.j('/api/gara?id=' + self.fai('gara/importa', testo=f.read_text())['id']); self.assertEqual((g['stato'], g['conti']['domande'], len(g['righe'])), ('finita', 14, 28)); self.assertIn('tutti uguali', ' '.join(g['avvisi'])); self.assertEqual(g['modelli']['migliorato']['esito'], 'non passa')
    def test_due_aperture(self):
        r = subprocess.run([sys.executable, str(APP / 'sala.py'), '--niente-finestra', '--archivio', str(self.d / 'a')], capture_output=True, text=True, timeout=20); self.assertEqual(r.returncode, 0); self.assertIn('già aperta', r.stdout); self.assertEqual(self.prendi('/api/stato')[0], 200)
if __name__ == '__main__': unittest.main(verbosity=1)
