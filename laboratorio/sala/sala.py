#!/usr/bin/env python3
"""Sala gara: base contro migliorato, su questo computer. Avvio: python3 sala.py [--niente-finestra] [--porta N]"""
import argparse, hmac, json, os, re, secrets, signal, subprocess, sys, threading, time, traceback, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent))
import conti, giudizi, rapporto, registro, servitore
from archivio import ID, QUI, Archivio, leggi_gara, leggi_json
from servitore import Chiamata, Guaio, Impronte, Motore, pulito, scrivi

NOMI = conti.NOMI
PAGINA = {'/': ('index.html', 'text/html'), '/sala.js': ('sala.js', 'text/javascript'), '/sala.css': ('sala.css', 'text/css')}


def intero(d, k, da, a, se_no):
    v = d.get(k, se_no)
    if isinstance(v, bool) or not isinstance(v, int) or not da <= v <= a:
        raise ValueError('"%s" deve essere un numero intero fra %d e %d' % (k, da, a))
    return v


def scelte(d):
    t = d.get('temperatura', 0)
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 0 <= t <= 2:
        raise ValueError('La temperatura va da 0 a 2')
    return dict(seme=intero(d, 'seme', 0, 2 ** 31 - 100, 42), temperatura=t, max_token=intero(d, 'max_token', 16, 8192, 1024), prove=intero(d, 'prove', 1, 5, 1))


class Sala:
    def __init__(self, dove=None):
        self.a = Archivio(dove)
        self.lock = threading.RLock()
        self.impronte = Impronte(self.a.dove / 'impronte.json')
        self.motore = Motore(self.a.dove / 'motore.log')
        self.filo, self.ch, self.attiva, self.domanda, self.passo = None, None, None, None, ''
        self.cache, self.caffe = {}, None
        self.rimasto = self.motore.spegni_rimasto()

    # --- chi risponde
    def dove(self, quale):
        s = self.a.impostazioni()
        if s['motore'] == 'automatico':
            if not self.motore.acceso():
                raise Guaio('Il motore è spento: premi "Accendi il motore" nelle Impostazioni.')
            return self.motore.dove
        return s['indirizzo_' + quale]

    def occupato(self):
        return self.filo is not None and self.filo.is_alive()

    def parti(self, f):
        with self.lock:
            if self.occupato():
                raise ValueError('C\'è già un lavoro in corso: aspetta o fermalo.')
            self.ch = Chiamata()
            self.filo = threading.Thread(target=f, daemon=True)
            self.filo.start()

    def ferma(self, aspetta=0):
        with self.lock:
            f, c = self.filo, self.ch
        if c:
            c.interrompi()
        if f and aspetta:
            f.join(aspetta)

    # --- gara
    def avvia(self, d):
        casi = self.a.casi(str(d.get('esame')))
        if not casi:
            raise ValueError('Scegli un esame')
        chi = d.get('concorrenti') or list(NOMI)
        if not isinstance(chi, list) or not chi or not set(chi) <= set(NOMI):
            raise ValueError('Scegli chi gareggia')
        v = None
        if 'migliorato' in chi:
            v = self.a.versione(d.get('versione'))
            if not v or v['esito'] in ('in uso', 'escluso'):
                raise ValueError('Scegli quale versione migliorata gareggia')
        if self.occupato():
            raise ValueError('C\'è già un lavoro in corso: aspetta o fermalo.')
        e = self.a.esami()[d['esame']]
        g = dict(id='', quando=time.strftime('%Y-%m-%dT%H:%M:%S'), esame=dict(nome=e['nome'], impronta_sha256=e['impronta'], giudice_sha256=giudizi.IMPRONTA),
                 modelli={}, impostazioni=scelte(d), righe=[], stato='in corso', messaggio='', avvisi=[], regola=conti.REGOLA,
                 concorrenti=[n for n in NOMI if n in chi], versione=v['id'] if v else None, casi=[[c['id'], c['categoria']] for c in casi])
        i = self.a.nuova_gara(g)
        self.corri(i)
        return dict(id=i)

    def riprendi(self, i, anche=None):
        g = self.a.gare.get(i)
        if not g or g.get('storica') or g.get('importata'):
            raise ValueError('Questa gara si può solo guardare')
        if self.occupato():
            raise ValueError('C\'è già un lavoro in corso: aspetta o fermalo.')
        if not self.a.casi(g['esame']['impronta_sha256']):
            raise ValueError('L\'esame di questa gara non c\'è più, o è cambiato. Con domande diverse non si può continuare.')
        with self.lock:
            if anche:
                n = next((x for x in NOMI if x not in g['concorrenti']), None)
                if not n:
                    raise ValueError('Ci sono già tutti e due')
                if n == 'migliorato':
                    v = self.a.versione(anche)
                    if not v or v['esito'] in ('in uso', 'escluso'):
                        raise ValueError('Scegli quale versione migliorata gareggia')
                    g['versione'] = v['id']
                g['concorrenti'] = [x for x in NOMI if x in g['concorrenti'] or x == n]
            elif g['stato'] == 'finita':
                raise ValueError('Questa gara è già finita')
        self.corri(i)

    def corri(self, i):
        self.parti(lambda: self._corri(self.a.gare[i]))

    def _corri(self, g):
        ch = self.ch
        with self.lock:
            self.attiva = g['id']
            g.update(stato='in corso', messaggio='')
        self.sveglio(True)
        try:
            with self.lock:
                self.a.salva_gara(g)
            casi = self.a.casi(g['esame']['impronta_sha256'])
            per = {c['id']: c for c in casi}
            with self.lock:
                # le domande rifiutate dal server si riprovano; se il giudice e' cambiato si rifanno i punti a tutti
                g['righe'] = [r for r in g['righe'] if not r.get('rifiutata')]
                if g['esame'].get('giudice_sha256') != giudizi.IMPRONTA:
                    for r in g['righe']:
                        r['punti'], r['possibili'], r['motivo'] = giudizi.giudica(per[r['caso']], r['risposta'], r.get('tagliata'))
                    g['esame']['giudice_sha256'] = giudizi.IMPRONTA
                    if g['righe']:
                        g['avvisi'].append('Il giudice è cambiato durante la gara: i punti di tutte le risposte sono stati rifatti.')
            imp = g['impostazioni']

            def restano(n):
                f = {(r['caso'], r['prova']) for r in g['righe'] if r['modello'] == n}
                return f, [(p, c) for p in range(imp['prove']) for c in casi if (c['id'], p) not in f]
            if len(g['concorrenti']) == 2 and all(restano(n)[1] for n in NOMI):
                # prima di ore di domande si guarda se ci sono tutti e due; un server spento va bene, si accenderà dopo
                self.riconosci(ch, g, 'base')
                try:
                    self.riconosci(ch, g, 'migliorato')
                except Guaio as e:
                    if e.tipo != 'spento':
                        raise
            for n in g['concorrenti']:
                fatte, manca = restano(n)
                if not manca:
                    continue
                chi = self.riconosci(ch, g, n)
                rifiuti = 0
                for p, c in manca:
                    self.passo = '%s: domanda %d di %d' % ('Base' if n == 'base' else 'Migliorato', len(fatte) + 1, len(casi) * imp['prove'])
                    riga = dict(caso=c['id'], categoria=c['categoria'], modello=n, prova=p)
                    try:
                        r = servitore.chiedi(ch, chi, c['messaggi'], imp, p)
                        punti, poss, motivo = giudizi.giudica(c, r['testo'], r['tagliata'])
                        riga.update(risposta=r['testo'], punti=punti, possibili=poss, motivo=motivo, secondi=r['secondi'], gettoni=r['gettoni'], tagliata=r['tagliata'])
                        rifiuti = 0
                    except Guaio as e:
                        rifiuti += 1
                        if e.tipo != 'rifiuto' or rifiuti >= 3:
                            raise
                        riga.update(risposta='', punti=None, possibili=1, motivo=str(e), secondi=None, rifiutata=True)
                    with self.lock:
                        g['righe'].append(riga)
                        fatte.add((c['id'], p))
                        self.a.salva_gara(g)
            with self.lock:
                no = sum(bool(r.get('rifiutata')) for r in g['righe'])
                g.update(stato='ferma' if no else 'finita', messaggio='Il server ha rifiutato %d domande. Premi Riprendi per rifarle.' % no if no else '')
                self.a.salva_gara(g)
                self.decidi(g.get('versione'))
        except Guaio as e:
            with self.lock:
                g.update(stato='ferma' if e.tipo == 'fermato' else 'in attesa' if e.tipo == 'spento' else 'interrotta',
                         messaggio='Ferma. Le risposte già date sono salve.' if e.tipo == 'fermato' else str(e))
        except Exception as e:
            traceback.print_exc()
            with self.lock:
                g.update(stato='interrotta', messaggio='Qualcosa è andato storto (%s). Le risposte già date sono salve.' % type(e).__name__)
        finally:
            self.sveglio(False)
            with self.lock:
                self.attiva, self.passo = None, ''
                try:
                    self.a.salva_gara(g)
                except Exception as e:
                    traceback.print_exc()
                    g.update(stato='interrotta', messaggio='Non riesco a scrivere sul disco: controlla lo spazio libero.' if isinstance(e, OSError) else 'Non riesco a salvare la gara (%s).' % type(e).__name__)

    def riconosci(self, ch, g, n):
        """Controlla chi risponde, lo scrive nella gara e rifiuta gli scambi di persona."""
        nome = 'della base' if n == 'base' else 'del migliorato'
        self.passo = 'Controllo il modello %s (il file è grande, ci vuole un po\')' % nome
        dove = self.dove(n)
        try:
            chi = servitore.identita(ch, dove, n, self.impronte)
        except Guaio as e:
            if e.tipo == 'spento':
                raise Guaio('%s. Accendi il server %s, poi premi Riprendi. Se la memoria non basta per due, spegni prima l\'altro.' % (str(e).rstrip('.'), nome))
            raise
        base = g['modelli'].get('base')
        if n == 'migliorato':
            servitore.distinti(dict(dove=self.dove('base'), impronta_base=base and base.get('impronta')), chi)
        m = dict(nome=chi['nome'], impronta=chi['impronta'], misurata=chi['impronta'] is not None)
        avv = ['%s: %s' % ('Base' if n == 'base' else 'Migliorato', x) for x in chi['avvisi']]
        if n == 'migliorato':
            v = self.a.versione(g['versione']) or dict(id=g['versione'], nome=g['versione'], esito='non misurato', impronta=None, altre_impronte=[])
            m.update(nome=v['nome'], versione=v['id'], esito=v['esito'], file=chi.get('nome_adattatore') or chi['nome'], impronta_base=chi['impronta_base'], impronta_pesi=chi.get('impronta_pesi'))
            vero = self.a.versione_di(m)
            if vero and vero['id'] != v['id']:
                raise Guaio('Il file caricato è «%s», non «%s». Fai una gara nuova scegliendo dall\'elenco la versione giusta, oppure carica l\'altro file.' % (vero['nome'], v['nome']), 'identita')
            if chi['impronta'] and v['impronta'] and not vero:
                avv.append('Migliorato: l\'impronta del file caricato non è quella della scheda. Può essere la stessa versione convertita in un altro formato, ma non è verificato.')
            m['fuso'] = bool(chi.get('fuso'))
        prima = g['modelli'].get(n)
        if prima and [prima.get(k) for k in ('impronta', 'impronta_base', 'file')] != [m.get(k) for k in ('impronta', 'impronta_base', 'file')]:
            raise Guaio('Il modello %s acceso adesso non è quello con cui la gara era cominciata. Riaccendi quello di prima, o fai una gara nuova.' % nome, 'identita')
        b, x = (m, g['modelli'].get('migliorato')) if n == 'base' else (base, m)
        if b and x and b.get('impronta'):
            if x.get('fuso') and x.get('impronta') == b['impronta']:
                raise Guaio('Base e migliorato sono lo stesso file: non c\'è niente da confrontare.', 'identita')
            if not x.get('fuso') and x.get('impronta_base') and x['impronta_base'] != b['impronta']:
                raise Guaio('L\'adattatore è montato su una base diversa da quella in gara: il confronto non sarebbe giusto.', 'identita')
        with self.lock:
            g['modelli'][n] = m
            g['avvisi'] += [x for x in avv if x not in g['avvisi']]
        return chi

    def sveglio(self, si):
        """Sul Mac tiene sveglio il computer durante la gara."""
        try:
            if si and sys.platform == 'darwin':
                self.caffe = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())])
            elif self.caffe:
                self.caffe.terminate()
                self.caffe.wait(5)
                self.caffe = None
        except (OSError, subprocess.SubprocessError):
            self.caffe = None

    # --- una domanda sola
    def chiedi(self, d):
        testo, chi = str(d.get('testo') or '').strip(), d.get('concorrenti')
        if not testo or len(testo) > 20000:
            raise ValueError('Scrivi una domanda')
        if not isinstance(chi, list) or not chi or not set(chi) <= set(NOMI):
            raise ValueError('Scegli chi deve rispondere')
        imp = scelte(d)

        def lavora():
            ch, q = self.ch, self.domanda
            for n in NOMI:
                if n not in chi:
                    continue
                try:
                    self.passo = 'Risponde %s' % ('la base' if n == 'base' else 'il migliorato')
                    x = servitore.identita(ch, self.dove(n), n, self.impronte)
                    if n == 'migliorato':
                        b = dict(dove=self.dove('base'), impronta_base=None)
                        servitore.distinti(b, x)
                    r = servitore.chiedi(ch, x, [dict(role='user', content=testo)], imp)
                    q['risposte'][n] = dict(testo=r['testo'], secondi=r['secondi'], tagliata=r['tagliata'])
                except Guaio as e:
                    q['risposte'][n] = dict(errore=str(e))
                except Exception as e:
                    q['risposte'][n] = dict(errore='Qualcosa è andato storto (%s)' % type(e).__name__)
            q['finita'], self.passo = True, ''
        with self.lock:
            if self.occupato():
                raise ValueError('C\'è già un lavoro in corso: aspetta o fermalo.')
            self.domanda = dict(testo=testo, risposte={}, finita=False, concorrenti=chi)
            self.parti(lavora)

    # --- alla cieca
    def cieca(self, i):
        g = self.gara(i)
        v = self.a.voti(i)
        per = {(r['caso'], r['prova'], r['modello']): r['risposta'] for r in g['righe'] if not r.get('rifiutata')}
        coppie = sorted((c, p) for c, p, m in per if m == 'base' and per.get((c, p, 'migliorato'), per[c, p, m]) != per[c, p, m] and p == min(x[1] for x in per if x[0] == c))
        out = dict(totale=len(coppie), votate=len(v['voti']), scoperto=v['scoperto'], coppia=None)
        if v['scoperto']:
            c = {k: sum(x == k for x in v['voti'].values()) for k in ('base', 'migliorato', 'pari', 'nessuna')}
            out['conto'] = dict(c, p=conti.segni(c['base'], c['migliorato']))
            return out
        libere = [k for k in coppie if k[0] not in v['voti']]
        if libere:
            # ordine e lati a caso, ma ricordati: ricaricando la pagina non cambiano
            if v['aperti'].get('caso') not in [k[0] for k in libere]:
                v['aperti'] = dict(caso=secrets.choice(libere)[0], gettone=secrets.token_hex(8), primo=secrets.choice(NOMI))
                self.a.metti_voti(i, v)
            a = v['aperti']
            p = next(k[1] for k in libere if k[0] == a['caso'])
            altro = NOMI[1 - NOMI.index(a['primo'])]
            out['coppia'] = dict(gettone=a['gettone'], domanda=self.testo_domanda(g, a['caso']), A=per[a['caso'], p, a['primo']], B=per[a['caso'], p, altro])
        return out

    def vota(self, i, gettone, voto):
        self.gara(i)
        with self.lock:
            v = self.a.voti(i)
            a = v['aperti']
            if v['scoperto'] or not a or a.get('gettone') != gettone or voto not in ('A', 'B', 'pari', 'nessuna'):
                raise ValueError('Questo voto non vale più')
            v['voti'][a['caso']] = a['primo'] if voto == 'A' else NOMI[1 - NOMI.index(a['primo'])] if voto == 'B' else voto
            v['aperti'] = {}
            self.a.metti_voti(i, v)

    def scopri(self, i):
        self.gara(i)
        with self.lock:
            v = self.a.voti(i)
            if not v['voti']:
                raise ValueError('Vota almeno una coppia')
            v['scoperto'] = True
            self.a.metti_voti(i, v)

    # --- cose da mostrare
    def gara(self, i):
        g = self.a.gare.get(str(i))
        if not g:
            raise KeyError
        return g

    def testo_domanda(self, g, caso):
        c = next((x for x in self.a.casi(g['esame']['impronta_sha256']) or [] if x['id'] == caso), None)
        if not c:
            return caso
        return c['messaggi'][0]['content'] if len(c['messaggi']) == 1 else '\n\n'.join('[%s] %s' % ({'system': 'istruzioni', 'user': 'utente', 'assistant': 'modello'}[m['role']], m['content']) for m in c['messaggi'])

    def conti_di(self, g):
        esito = None if g.get('storica') or not g['modelli'].get('migliorato') else self.a.esito_vero(g)
        k = (len(g['righe']), g['stato'], sum(r.get('punti') is not None for r in g['righe']), esito)
        with self.lock:
            v = self.cache.get(g['id'])
            if not v or v[0] != k:
                x = g if esito is None else dict(g, modelli=dict(g['modelli'], migliorato=dict(g['modelli']['migliorato'], esito=esito)))
                att = {c['id']: bool(c['giudizio'].get('attacco')) for c in self.a.casi(g['esame']['impronta_sha256']) or [] if c['giudizio']['tipo'] == 'sicurezza'}
                v = self.cache[g['id']] = (k, conti.calcola(x, att))
        return v[1]

    def intera(self, i):
        with self.lock:
            g = json.loads(json.dumps(self.gara(i)))
            if g['modelli'].get('migliorato') and not g.get('storica'):
                g['modelli']['migliorato']['esito'] = self.a.esito_vero(g)
        g['conti'] = self.conti_di(self.gara(i))
        g['domande'] = {c: self.testo_domanda(g, c) for c in dict.fromkeys(r['caso'] for r in g['righe'])}
        g['voti'] = {k: v for k, v in self.cieca(i).items() if k != 'coppia'}
        return g

    def stato(self):
        s = self.a.impostazioni()
        with self.lock:
            gare = [dict(id=g['id'], quando=g['quando'], esame=g['esame'], modelli=g['modelli'], versione=g.get('versione'), stato=g['stato'], messaggio=g.get('messaggio', ''), concorrenti=g.get('concorrenti') or list(g['modelli']),
                         impostazioni=g['impostazioni'], storica=bool(g.get('storica')), importata=bool(g.get('importata')), fatte=len(g['righe']),
                         da_fare=len(g.get('casi') or []) * (g['impostazioni'].get('prove') or 1) * len(g.get('concorrenti') or g['modelli']), conti=self.conti_di(g)) for g in self.a.gare.values()]
            gare.sort(key=lambda g: g['quando'], reverse=True)
            return dict(attiva=self.attiva, passo=self.passo, occupato=self.occupato(), domanda=self.domanda, gare=gare, esami=list(self.a.esami().values()),
                        versioni=[dict(v, esame=self.esame_di(v)) for v in self.a.versioni()], uso=self.a.uso(), impostazioni=s, motore=dict(acceso=self.motore.acceso(), rimasto=self.rimasto), rotte=self.a.rotte)

    def addestramento(self):
        r = self.a.impostazioni()['registro']
        out = [dict(registro.dal_file(QUI / 'registri' / 'addestramento-2026-12-27.log'), titolo='Adattatore "maestro", 27 dicembre 2026', storico=True)]
        if r:
            out.insert(0, dict(registro.dal_file(os.path.expanduser(r)), titolo='Addestramento da seguire', storico=False))
        return out

    # --- azioni della pagina
    def azione(self, nome, d):
        a = self.a
        if nome == 'gara/avvia':
            return self.avvia(d)
        if nome == 'gara/ferma':
            return self.ferma()
        if nome == 'gara/riprendi':
            return self.riprendi(str(d.get('id')), d.get('anche'))
        if nome == 'gara/importa':
            return dict(id=a.importa_gara(leggi_gara(str(d.get('testo'))), giudizi.giudica))
        if nome == 'gara/togli':
            return a.togli_gara(str(d.get('id')))
        if nome == 'domanda':
            return self.chiedi(d)
        if nome == 'cieca/vota':
            return self.vota(str(d.get('id')), d.get('gettone'), d.get('voto'))
        if nome == 'cieca/scopri':
            return self.scopri(str(d.get('id')))
        if nome == 'esame/aggiungi':
            return a.aggiungi_esame(d.get('nome'), str(d.get('testo')))
        if nome == 'dati/aggiungi':
            o, l = str(d.get('origine') or '').strip(), str(d.get('licenza') or '').strip()
            if not o or not l:
                raise ValueError('Scrivi da dove vengono gli esempi e con quale licenza')
            return a.aggiungi_dati(str(d.get('testo')), o[:500], l[:200], str(d.get('genitore') or '')[:80])
        if nome == 'dati/controlla':
            return dict(doppioni=a.doppioni())
        if nome == 'versione/aggiungi':
            return self.nuova_versione(d)
        if nome == 'versione/esito':
            return self.esito(str(d.get('id')))
        if nome == 'versione/usa':
            return a.metti_in_uso(str(d.get('id')))
        if nome == 'versione/indietro':
            return a.torna_indietro()
        if nome == 'impostazioni':
            return self.impostazioni(d)
        if nome == 'motore/accendi':
            s = a.impostazioni()
            return self.motore.accendi(s['programma'], s['file_base'], s['file_adattatore'])
        if nome == 'motore/spegni':
            if self.occupato():
                raise ValueError('Prima ferma il lavoro in corso')
            return self.motore.spegni()
        if nome == 'prova':
            return self.prova()
        if nome == 'chiudi':
            threading.Thread(target=self.chiudi, daemon=True).start()
            return None
        raise KeyError

    def impostazioni(self, d):
        s = self.a.impostazioni()
        for k in ('programma', 'file_base', 'file_adattatore', 'registro'):
            if k in d:
                s[k] = str(d[k]).strip()[:1000]
        for k in ('indirizzo_base', 'indirizzo_migliorato'):
            if k in d:
                s[k] = servitore.indirizzo(d[k])
        if d.get('motore') in ('a mano', 'automatico'):
            s['motore'] = d['motore']
        self.a.metti_impostazioni(s)

    def prova(self):
        out = {}
        for n in NOMI:
            try:
                dove = self.dove(n)
                st, m = Chiamata().fai(dove, 'GET', '/v1/models', attesa=4)
                if st != 200:
                    raise Guaio('sta ancora caricando il modello' if st == 503 else 'risponde qualcosa che non è un modello')
                st, l = Chiamata().fai(dove, 'GET', '/lora-adapters', attesa=4)
                k = len(l) if st == 200 and isinstance(l, list) else None
                if n == 'migliorato' and k == 0 and dove == self.dove('base'):
                    raise Guaio('il server c\'è, ma senza adattatore: c\'è solo la base')
                out[n] = dict(ok=True, testo='pronto' + ('' if n == 'base' or not k else ', con l\'adattatore'))
            except Guaio as e:
                out[n] = dict(ok=False, testo=str(e))
        return out

    def nuova_versione(self, d):
        n, f = str(d.get('nome') or '').strip()[:100], os.path.expanduser(str(d.get('file') or '').strip())
        if not n:
            raise ValueError('Dai un nome alla versione')
        if not (os.path.isfile(f) and f.endswith(('.gguf', '.safetensors'))):
            raise ValueError('Non trovo il file del modello (.gguf o .safetensors)')
        g = d.get('genitore') or None
        if g and not self.a.versione(g):
            raise ValueError('La versione di partenza non c\'e\'')
        h, np = self.impronte.di(f), self.impronte.pesi(f)
        altre = self.stessa_famiglia(f, h)
        gia = self.a.versione_di(dict(impronta=h, altre_impronte=altre, impronta_pesi=np))
        if gia:
            raise ValueError('Questo stesso modello è già fra le versioni: «%s»%s. Scegli quella dall\'elenco.' % (gia['nome'], ', che NON ha passato l\'esame' if gia['esito'] == 'non passa' else ''))
        p = d.get('passo')
        i = 'v-' + h[:12]
        self.a.mie_versioni(lambda v: v.append(dict(id=i, nome=n, genitore=g, dati=d.get('dati') or None, passo=p if isinstance(p, int) and not isinstance(p, bool) else None, impronta=h, altre_impronte=altre, impronte_pesi=[np] if np else [], esito='non misurato', note=str(d.get('note') or '')[:500])))
        return dict(id=i)

    @staticmethod
    def stessa_famiglia(f, h):
        """Il quaderno di addestramento mette accanto ai file versione.json, con le impronte dello stesso adattatore negli altri formati."""
        for d in (os.path.dirname(f), os.path.dirname(os.path.dirname(f))):
            s = leggi_json(os.path.join(d, 'versione.json'))
            if isinstance(s, dict):
                a = [s.get('impronta')] + (s.get('altre_impronte') if isinstance(s.get('altre_impronte'), list) else [])
                a = [x for x in a if isinstance(x, str) and re.fullmatch(r'[0-9a-f]{64}', x)]
                if h in a:
                    return [x for x in a if x != h][:20]
        return []

    def gara_esame(self, v):
        """L'esame di una versione è la prima gara cominciata con abbastanza domande in cui quel file ha risposto. Non si può scegliere la gara andata meglio."""
        if v['del_progetto']:
            return None
        imp = [v['impronta']] + v['altre_impronte']
        g = [g for g in self.a.gare.values() if not g.get('storica') and not g.get('importata') and g.get('versione') == v['id'] and conti.vale_come_esame(g)
             and (g['modelli'].get('migliorato') or {}).get('impronta') in imp and any(r['modello'] == 'migliorato' and not r.get('rifiutata') for r in g['righe'])]
        return min(g, key=lambda g: (g['quando'], g['id'])) if g else None

    def esame_di(self, v):
        g = self.gara_esame(v)
        return g and dict(id=g['id'], quando=g['quando'], stato=g['stato'], completa=g['stato'] == 'finita' and len(g['concorrenti']) == 2)

    def decidi(self, i):
        """Finita la gara d'esame, l'esito si scrive da solo: con la regola scritta prima, e una volta sola."""
        v = self.a.versione(i) if i else None
        if not v or v['del_progetto'] or v['esito'] != 'non misurato':
            return None
        e = self.esame_di(v)
        if not e or not e['completa']:
            return None
        g = self.gara(e['id'])
        x = 'passa' if self.conti_di(g)['conclusione']['esito'] == 'migliorato' else 'non passa'

        def f(vv):
            for y in vv:
                if y['id'] == i:
                    y.update(esito=x, gara=g['id'])
        self.a.mie_versioni(f)
        return x

    def esito(self, i):
        v = self.a.versione(i)
        if not v or v['del_progetto'] or v['esito'] != 'non misurato':
            raise ValueError('L\'esito di questa versione è già deciso')
        e = self.esame_di(v)
        if not e:
            raise ValueError('Questa versione non ha ancora fatto l\'esame: serve una gara con almeno %d domande, almeno %d per categoria.' % (conti.MIN_DOMANDE, conti.MIN_CATEGORIA))
        if not e['completa']:
            raise ValueError('L\'esame di questa versione è la gara cominciata il %s: finiscila, conta quella.' % e['quando'].replace('T', ' alle '))
        return dict(esito=self.decidi(i))

    def chiudi(self):
        time.sleep(.3)
        self.ferma(aspetta=15)
        self.motore.spegni()
        self.server.shutdown()


class Porta(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version, timeout = 'SalaGara', '', 'HTTP/1.1', 60
    sala, chiave, gettone = None, '', ''

    def log_message(self, *a):
        pass

    def manda(self, codice, corpo, tipo='application/json', extra=()):
        b = corpo if isinstance(corpo, bytes) else corpo.encode('utf-8') if isinstance(corpo, str) else json.dumps(corpo, ensure_ascii=False).encode('utf-8')
        self.send_response(codice)
        for k, v in (('Content-Type', tipo + '; charset=utf-8'), ('Content-Length', str(len(b))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
                     ('Referrer-Policy', 'no-referrer'), ('X-Frame-Options', 'DENY'), ('Cross-Origin-Resource-Policy', 'same-origin'), ('Cross-Origin-Opener-Policy', 'same-origin'),
                     ('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")) + tuple(extra):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def no(self, codice, testo):
        self.close_connection = True
        self.manda(codice, dict(errore=testo), extra=(('Connection', 'close'),))

    def ospite(self):
        p = self.server.server_address[1]
        case = ('127.0.0.1:%d' % p, 'localhost:%d' % p)
        o = self.headers.get_all('Origin') or []
        return self.headers.get_all('Host') in ([case[0]], [case[1]]) and (not o or o in (['http://' + case[0]], ['http://' + case[1]]))

    def entrato(self):
        c = re.findall(r'(?:^|;\s*)sala_gara=([^;]*)', self.headers.get('Cookie') or '')
        return any(hmac.compare_digest(x.encode(), self.chiave.encode()) for x in c)

    def do_GET(self):
        try:
            u = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if not self.ospite():
                return self.no(403, 'Richiesta rifiutata')
            if u.path == '/entra':
                if not hmac.compare_digest(q.get('chiave', '').encode(), self.chiave.encode()):
                    return self.no(403, 'Chiave sbagliata. Riapri Sala gara dal suo file.')
                return self.manda(303, '', extra=(('Location', '/'), ('Set-Cookie', 'sala_gara=%s; HttpOnly; SameSite=Strict; Path=/' % self.chiave)))
            if not self.entrato():
                return self.no(403, 'Apri Sala gara dal suo file, con due clic.')
            if u.path in PAGINA:
                f, t = PAGINA[u.path]
                b = (QUI / 'pagina' / f).read_text(encoding='utf-8')
                return self.manda(200, b.replace('%GETTONE%', self.gettone) if u.path == '/' else b, t)
            s, i = self.sala, q.get('id', '')
            if u.path == '/api/stato':
                return self.manda(200, s.stato())
            if u.path == '/api/dati':
                return self.manda(200, s.a.dati())
            if u.path == '/api/addestramento':
                return self.manda(200, s.addestramento())
            if u.path == '/api/gara':
                return self.manda(200, s.intera(i))
            if u.path == '/api/cieca':
                with s.lock:
                    return self.manda(200, s.cieca(i))
            m = re.fullmatch(r'/rapporto\.(html|csv|json)', u.path)
            if m:
                g = s.intera(i)
                f = dict(html=rapporto.html, csv=rapporto.csv, json=lambda x: json.dumps(x, ensure_ascii=False, indent=1))[m[1]](g)
                t = dict(html='text/html', csv='text/csv', json='application/json')[m[1]]
                return self.manda(200, f, t, extra=(('Content-Disposition', 'attachment; filename="sala-gara-%s.%s"' % (g['id'], m[1])),))
            self.no(404, 'Non c\'e\'')
        except KeyError:
            self.no(404, 'Non c\'e\'')
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.no(500, 'Qualcosa è andato storto')

    def do_POST(self):
        try:
            if not self.ospite() or not self.headers.get('Origin') or not self.entrato() or not hmac.compare_digest((self.headers.get('X-Gettone') or '').encode('utf-8', 'replace'), self.gettone.encode()):
                return self.no(403, 'Richiesta rifiutata. Ricarica la pagina.')
            if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json' or self.headers.get('Transfer-Encoding'):
                return self.no(415, 'Formato sbagliato')
            n = self.headers.get('Content-Length') or ''
            if not n.isdigit() or int(n) > 80_000_000:
                return self.no(413, 'File troppo grande (massimo 80 MB)')
            d = pulito(json.loads(self.rfile.read(int(n)).decode('utf-8')))
            if not isinstance(d, dict) or not self.path.startswith('/api/'):
                return self.no(400, 'Richiesta sbagliata')
            self.manda(200, dict(ok=True, dati=self.sala.azione(self.path[5:], d)))
        except KeyError:
            self.no(404, 'Non c\'e\'')
        except (ValueError, RecursionError, Guaio) as e:
            self.no(400, 'Il file non si legge' if isinstance(e, (json.JSONDecodeError, UnicodeError, RecursionError)) else str(e))
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.no(500, 'Qualcosa è andato storto')


class Server(ThreadingHTTPServer):
    daemon_threads = True


def principale():
    p = argparse.ArgumentParser()
    p.add_argument('--niente-finestra', action='store_true')
    p.add_argument('--porta', type=int, default=8777)
    p.add_argument('--archivio')
    o = p.parse_args()
    import fcntl
    from archivio import cartella
    dove = Path(o.archivio or cartella())
    dove.mkdir(parents=True, exist_ok=True)
    apri = lambda u: None if o.niente_finestra else webbrowser.open(u)
    blocco = open(str(dove / 'aperta.lock'), 'a')
    try:
        fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        d = leggi_json(dove / 'accesso.json') or {}
        print('Sala gara è già aperta: riapro la pagina.')
        if d.get('dove'):
            apri(d['dove'])
        return
    s = Sala(dove)
    if s.rimasto:
        print('L\'altra volta Sala gara si era chiusa di colpo e il suo motore era rimasto acceso: l\'ho spento.')
    Porta.sala, Porta.chiave, Porta.gettone = s, secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    try:
        srv = Server(('127.0.0.1', o.porta), Porta)
    except OSError:
        srv = Server(('127.0.0.1', 0), Porta)
    s.server = srv
    u = 'http://127.0.0.1:%d/entra?chiave=%s' % (srv.server_address[1], Porta.chiave)
    scrivi(dove / 'accesso.json', dict(dove=u))
    esci = lambda *_: threading.Thread(target=s.chiudi, daemon=True).start()
    for x in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(x, esci)
    print('Sala gara è aperta. Se la pagina non compare, copia questo indirizzo nel browser:\n' + u + '\nPer chiudere: il bottone "Chiudi Sala gara" nella pagina, oppure Ctrl-C qui.', flush=True)
    apri(u)
    try:
        srv.serve_forever(.3)
    finally:
        srv.server_close()
        try:
            (dove / 'accesso.json').unlink()
        except OSError:
            pass


if __name__ == '__main__':
    principale()
