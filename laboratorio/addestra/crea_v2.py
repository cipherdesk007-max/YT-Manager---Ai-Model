"""Costruisce dati/v2: molti piu' esempi, scritti da un maestro aperto e filtrati dal codice. Solo libreria standard. NON ancora lanciato con un maestro vero.

  python3 crea_v2.py PORTA tutto            fa i passi in fila; ogni passo riparte da dove era (cartella lavoro-v2/)
  python3 crea_v2.py PORTA voci|domande|copioni|porta|chat|monta        un passo solo
  opzioni: --voci N (quante voci di Wikipedia, 600)  --richieste N (messaggi per ogni tipo di chat, 10)  --posti N (richieste insieme al server, 2)
           --testi FILE.json (voci gia' scaricate: {titolo: {"rev": 1, "testo": "..."}}, al posto di Wikipedia in rete)  --fuori CARTELLA

Alla PORTA ci vuole un llama-server col maestro: Qwen/Qwen3.6-35B-A3B, Apache 2.0 (lo stesso del 27/12, circa 13 GB), o un altro modello aperto la cui licenza permetta di usare i testi per addestrare (--maestro NOME --licenza TESTO).

Che cosa cambia rispetto a v1, e perche' (dove il 27/12 era peggiorato):
  * RISPONDE ALLA DOMANDA: ogni copione lo rilegge il maestro SENZA vedere la fonte, e deve saper dire la risposta; poi si controlla che sia la stessa della spiegazione.
  * PORTA: piu' premesse vere che false (l'altra volta era diventata troppo severa), e quelle vere anche dette con altre parole. Un'etichetta vale solo se il maestro la ripete tre volte.
  * CHAT: tutte le azioni dell'app di oggi, con le istruzioni di oggi, messaggi scritti in fretta, conversazioni a piu' battute, casi delicati e richieste da rifiutare.
Regole: nelle risposte solo testo del maestro; niente casi d'esame (domande simili, voci e frasi d'esame sono scartate); niente dati privati; ogni scarto e' contato in scarti.json."""
import argparse, collections, concurrent.futures as cf, json, os, random, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
sys.dont_write_bytecode = True; QUI = Path(__file__).resolve().parent; sys.path.insert(0, str(QUI)); import controlla_dati as C

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('porta', type=int); p.add_argument('passo', choices='tutto voci domande copioni porta chat monta'.split())
p.add_argument('--voci', type=int, default=600); p.add_argument('--richieste', type=int, default=10); p.add_argument('--posti', type=int, default=2); p.add_argument('--testi'); p.add_argument('--fuori', default=str(QUI / 'dati/v2')); p.add_argument('--lavoro', default=str(QUI / 'lavoro-v2'))
p.add_argument('--esami', default=str(QUI / 'esami/impronte.json')); p.add_argument('--maestro', default='Qwen/Qwen3.6-35B-A3B'); p.add_argument('--licenza', default='Apache 2.0'); p.add_argument('--minimi', default='autore=150,spiegatore=150,porta=200,chat=400', help='sotto questi numeri la raccolta non si chiude')
a = p.parse_args(); LAV = Path(a.lavoro); LAV.mkdir(parents=True, exist_ok=True); I = json.load(open(QUI / 'istruzioni.json', encoding='utf-8')); E = C.Esami(a.esami); OP = urllib.request.build_opener(urllib.request.ProxyHandler({})); SCARTI = collections.Counter(); CH = threading.Lock()

# ---------------------------------------------------------------- attrezzi
def chiedi(sistema, utente, k=300, temp=0.0, seme=0, top_p=0.95):
    b = dict(messages=[dict(role='system', content=sistema), dict(role='user', content=utente)], temperature=temp, top_p=top_p, seed=seme, max_tokens=k, chat_template_kwargs=dict(enable_thinking=False))
    r = json.load(OP.open(urllib.request.Request(f'http://127.0.0.1:{a.porta}/v1/chat/completions', json.dumps(b).encode(), {'Content-Type': 'application/json'}), timeout=3600)); return (r['choices'][0]['message'].get('content') or '').strip()
def leggi(n, d=None): f = LAV / f'{n}.json'; return json.load(open(f, encoding='utf-8')) if f.exists() else ({} if d is None else d)
def scrivi(n, d): t = LAV / f'{n}.json.t'; json.dump(d, open(t, 'w', encoding='utf-8'), ensure_ascii=False, indent=0); t.replace(LAV / f'{n}.json')
def fai(nome, cose, f):
    """cose: [(chiave, x)]. Salva dopo ognuna: se si interrompe, si riparte da li'."""
    R = leggi(nome); da = [(k, x) for k, x in cose if k not in R]; t = time.time()
    with cf.ThreadPoolExecutor(a.posti) as ex:
        F = {ex.submit(f, x): k for k, x in da}
        for n, d in enumerate(cf.as_completed(F), 1): R[F[d]] = d.result(); scrivi(nome, R); n % 10 and n < len(da) or print(nome, n, '/', len(da), round(time.time() - t), 's', flush=True)
    return R
def scarta(perche):
    with CH: SCARTI[perche] += 1
def si(o): return bool(re.match(r'\W*S[ÌI]\b', o.strip().upper()))
def metti(t, **k): return re.sub(r'\{\{(\w+)\}\}', lambda m: k[m[1]], t)   # una passata sola: una fonte non puo' iniettare altri segnaposto
def numerate(f): return '\n'.join(f'[{i}] {x}' for i, x in enumerate(f, 1))
def righe(o): return [x for x in (re.sub(r'^[\s\d.)\-*•]+', '', l).strip(' "«»') for l in o.split('\n')) if x]
PAR = lambda t: {w[:6] for w in re.findall(r'[a-zàèéìòù]+', t.lower()) if len(w) > 3 and C.piega(w) not in C.VUOTE}
def vicini(x, y): u = PAR(x) | PAR(y); return len(PAR(x) & PAR(y)) / len(u) if u else 0
def esame(q):
    if E.domanda(q, 0.5): scarta('somiglia a un caso d\'esame'); return True   # piu' severo del controllo finale (0,6)
    return False
def privato(t): return any(re.search(x, t) for _, x in C.PRIVATO)
AUT = 'Sei un autore curioso di divulgazione. Rispondi solo con le righe chieste, senza commenti.'; CON = 'Sei un controllore severo dei fatti. Rispondi solo come ti viene chiesto.'

# ---------------------------------------------------------------- 1. voci di Wikipedia
TEMI = '''oggetti di casa e come funzionano|animali e i loro comportamenti|fenomeni del cielo e del tempo|corpo umano|cibo e cucina|mezzi di trasporto e motori|grandi costruzioni|pianeti, stelle e spazio|materiali e come si fabbricano|strumenti musicali e suono|piante e funghi|elettronica e telefoni|mare, fiumi, vulcani e montagne|invenzioni antiche|sport e movimento|soldi ed economia di tutti i giorni|energia ed elettricità|medicina e malattie comuni|geologia e minerali|misure, orologi e mappe'''.split('|')
def frasi_di(testo):
    out = []
    for r in re.split(r'\n\s*(?:==+ *(?:Note|Bibliografia|Voci correlate|Altri progetti|Collegamenti esterni) *==+)', testo)[0].split('\n'):
        if r.startswith('=') or len(r.split()) < 8: continue
        for f in re.split(r'(?<=[a-zà-ù0-9»")\]][.!?])\s+(?=[A-ZÀ-Ù«"])', r.strip()):
            f = re.sub(r'\s+', ' ', f).strip()
            if 8 <= len(f.split()) <= 45 and f[-1] in '.!?' and not re.search(r'\{|\\displaystyle|\[\d', f): out.append(f)
    return list(dict.fromkeys(out))
def wikipedia(t):
    u = 'https://it.wikipedia.org/w/api.php?' + urllib.parse.urlencode(dict(action='query', format='json', formatversion=2, prop='extracts|revisions', rvprop='ids', explaintext=1, redirects=1, titles=t))
    for giro in range(4):
        try:
            time.sleep(1.5); d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'raccolta-esempi/1.0 (Python urllib)'}), timeout=60))['query']['pages'][0]
            return dict(titolo=d['title'], rev=d['revisions'][0]['revid'], testo=d.get('extract', '')) if 'revisions' in d else {}
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(min(600, int(e.headers.get('Retry-After') or 60 * (giro + 1))))
    sys.exit('Wikipedia chiede di rallentare: mi fermo qui. Quello fatto resta; riprova piu\' tardi o usa --testi.')
def voci():
    V = leggi('voci')
    if a.testi: grezze = json.load(open(a.testi, encoding='utf-8')).items()
    else:
        n = fai('titoli', [(f'{t}#{s}', (t, s)) for s in range(max(1, a.voci // 400)) for t in TEMI], lambda x: chiedi(AUT, f'Scrivi 40 nomi di cose su questo tema: {x[0]}. Nomi come i titoli di un\'enciclopedia, una o due parole. Mai domande, mai frasi, mai persone. Uno per riga, senza numeri.', 350, 0.9, x[1]))
        tt = list(dict.fromkeys(r for o in n.values() for r in righe(o) if 1 <= len(r.split()) <= 4)); random.Random(1).shuffle(tt); grezze = ((t, None) for t in tt)
    visti = set(leggi('voci_viste', []))
    for t, d in grezze:
        if len(V) >= a.voci: break
        if t in visti: continue
        visti.add(t)
        if E.voce(t): scarta('voce usata in un esame'); continue
        d = d or wikipedia(t); titolo = d.get('titolo', t); f = frasi_di(d.get('testo', ''))
        if E.voce(titolo): scarta('voce usata in un esame')
        elif len(f) < 8: scarta('voce corta o inesistente')
        else: V[titolo] = dict(rev=d.get('rev'), frasi=[x for x in f[:250] if C.frase(x) not in E.fr])
        scrivi('voci', V); scrivi('voci_viste', sorted(visti))
    print(len(V), 'voci')

# ---------------------------------------------------------------- 2. domande
CAUSA = re.compile(r"perch[eé]\b|a causa|grazie a|dovut|in modo (?:che|da)|per effetto|permett|consent|provoc|pertanto|di conseguenza|poich[eé]|serve a|impedi", re.I)
APPESE = re.compile(r"^(?:Quest[oaie]|Ess[oaie]|Inoltre|Tuttavia|Pertanto|Anche|Tale|Tali|Infatti|Egli|Ciò|Quell[oaie]|Così)\b")
def domande():
    V = leggi('voci'); L = []
    for t, v in V.items():
        w = [f for f in v['frasi'] if CAUSA.search(f) and not APPESE.match(f)][:16]
        L.append((t, (t, w))) if w else scarta('voce senza un perche\'')
    R = fai('domande_grezze', L, lambda x: chiedi(AUT, f"Voce: {x[0]}\n{numerate(x[1])}\n\nTrova le frasi che spiegano meglio il PERCHÉ o il COME di qualcosa che incuriosisce chiunque: al massimo due. Per ognuna scrivi la domanda a cui la frase risponde: 4-12 parole semplici, comincia con Perché o Come, si capisce da sola e nomina la cosa di cui parla.\nUna riga per domanda: numero della frase | domanda\nSe nessuna frase spiega qualcosa di interessante scrivi: NESSUNA", 90, 0.3))
    D = []; by = dict(L)
    for t, o in R.items():
        for n, q in re.findall(r'\[?(\d+)\]?\s*\|\s*((?:Perché|Come)\b[^\n?|]+)', o):
            q = q.strip(' "*.') + '?'
            if t not in by or not 1 <= int(n) <= len(by[t][1]) or not 4 <= len(q.split()) <= 13: scarta('domanda malformata'); continue
            if esame(q): continue
            if any(vicini(q, d['id']) > 0.6 for d in D): scarta('domanda gia\' fatta'); continue
            must = by[t][1][int(n) - 1]; tutte = V[t]['frasi']; s = sorted((f for f in tutte if f != must), key=lambda f: (-len(PAR(q) & PAR(f + ' ' + t)) - 1.5 * bool(CAUSA.search(f)), tutte.index(f))); D.append(dict(id=q, voce=t, rev=V[t]['rev'], motivo=must, fonti=sorted([must] + s[:9], key=tutte.index)))
    G = fai('domande_giudizio', [(d['id'], d) for d in D], lambda d: chiedi(CON, f"Fonte:\n{numerate(d['fonti'])}\n\nDomanda: {d['id']}\n\nRispondi a tre cose con SÌ o NO, separate da virgole:\n1. la domanda è in buon italiano e si capisce da sola?\n2. una persona qualunque potrebbe chiedersela davvero?\n3. la fonte spiega la risposta, non solo l'argomento?\nSolo tre parole.", 14))
    B = [d for d in D if len(re.findall(r'\bS[ÌI]\b', G[d['id']].upper())) == 3]; SCARTI['domanda bocciata dal maestro'] += len(D) - len(B); scrivi('domande', B); print(len(B), 'domande buone su', len(D))

# ---------------------------------------------------------------- 3. spiegazioni e copioni
LAVORO = re.compile(r"\b(?:riscriv|le frasi della fonte|la fonte|le fonti|la domanda chiede|nessuna informazione|informazion\w+ specific|come richiesto|ecco (?:il|le|la)|primo tentativo|spiegazione da raccontare|il testo (?:dice|non))", re.I)
INVITO = re.compile(r"\b(?:iscriv|scopriamo|seguici|lascia un like|commenta|ciao a tutti|benvenut)", re.I)
def rette(coppie):
    """coppie: [(frase, [frasi di fonte])]. Rende gli indici delle frasi che dicono qualcosa in piu' della loro fonte."""
    o = chiedi(CON, '\n\n'.join(f"{i}. Fonte: {' '.join(f)}\n   Frase: {x}" for i, (x, f) in enumerate(coppie, 1)) + '\n\nPer ogni numero: la Frase dice solo cose che la sua Fonte dice? Attento a cause, direzioni, quantità, confronti e a chi fa che cosa. Una riga per numero: numero | SÌ oppure NO', 12 * len(coppie) + 20)
    g = {int(m[1]): m[2] for m in re.finditer(r'^\s*\[?(\d+)\]?\s*[|.:]\s*(.+)$', o, re.M)}; return [i for i in range(len(coppie)) if not si(g.get(i + 1, ''))]
def cita(s, n): return [int(x) for x in re.findall(r'\d+', s) if 1 <= int(x) <= n]
def leggi_catena(o, n):
    r = re.search(r'RISPOSTA:\s*(.+)', o); P = [(m[1].strip(), cita(m[2], n)) for m in re.finditer(r'^\s*\d+[.)]\s*(.+?)\s*((?:\[[\d,\s]+\]\s*)+)\.?\s*$', o, re.M)]; tot = len(re.findall(r'^\s*\d+[.)]', o, re.M)); return (r[1].strip() if r else ''), P, tot
def leggi_frasi(o): return [(m[1].strip(' "'), m[2]) for l in o.split('\n') if (m := re.match(r'\s*(?:\d+[.)]\s*)?(.+?)\s*\|\s*\[?(\d+(?:\s*[,e]\s*\d+)*)\]?\s*$', l))]
def difetti(F, o, t):
    d = []; testo = [f for f, _ in F]; num = lambda s: set(re.findall(r'\d+(?:[.,]\d+)*', s)); fonte = ' '.join(t['fonti']) + ' ' + t['id']
    if not 6 <= len(F) <= 18: d.append(f'le frasi sono {len(F)}, devono essere da 6 a 18')
    if len([l for l in o.split('\n') if l.strip()]) != len(F): d.append('qualche riga non ha la forma: frase | numero')
    for i, (f, c) in enumerate(F):
        n = len(f.split())
        if n > (14 if i == 0 else 20): d.append(f'frase troppo lunga ({n} parole): "{f}"')
        if i and n < 5: d.append(f'frase telegrafica: "{f}"')
        if LAVORO.search(f): d.append(f'parla del compito e non dell\'argomento: "{f}"')
        if INVITO.search(f): d.append(f'niente inviti: "{f}"')
        if x := num(f) - num(fonte): d.append(f'numero che la fonte non dice ({", ".join(sorted(x))}): "{f}"')
        if i and not cita(c, len(t['fonti'])) and not f.endswith('?'): d.append(f'manca il numero della fonte: "{f}"')
        if any(vicini(f, g) > 0.6 for g in testo[1:i]): d.append(f'ripete un\'idea già detta: "{f}"')
    return d
def risponde(t, risposta, F):
    """Chi sente SOLO il copione deve saper rispondere, e la risposta deve essere quella della spiegazione."""
    testo = '\n'.join(f for f, _ in F); o = chiedi(CON, f"Testo:\n{testo}\n\nDomanda: {t['id']}\n\nRispondi in una frase usando solo quello che dice il testo, anche se tu sai di più. Se il testo non arriva a spiegarlo scrivi: NON LO DICE", 80)
    if 'NON LO DICE' in o.upper(): return False, o
    s = chiedi(CON, f"Domanda: {t['id']}\nRisposta A: {risposta}\nRisposta B: {o}\n\nA e B danno la stessa causa o lo stesso meccanismo principale? E B risponde davvero alla domanda, invece di parlare solo dell'argomento? Rispondi SÌ solo se tutte e due le cose sono vere, altrimenti NO.", 6); return si(s), o + ' / ' + s
def scrivi_copione(t):
    n = len(t['fonti']); base = dict(domanda=t['id'], fonti=numerate(t['fonti'])); r = dict(ok=False)
    for s in range(2):
        cat = chiedi(I['spiegatore_sys'], metti(I['spiega'], **base), 560, 0.3, s, 0.8); ris, P, tot = leggi_catena(cat, n)
        if ris and 3 <= len(P) == tot <= 9 and all(c for _, c in P) and not LAVORO.search(cat) and not rette([(f, [t['fonti'][x - 1] for x in c]) for f, c in P]) and si(chiedi(CON, f"Domanda: {t['id']}\nRisposta: {ris}\nPassi:\n" + '\n'.join(f for f, _ in P) + "\n\nI passi, uno dopo l'altro, portano davvero dalla causa alla risposta? SÌ oppure NO.", 6)): break
    else: scarta('spiegazione bocciata'); return r
    r.update(catena=cat, giri=[]); dif = []; prima = ''; u = metti(I['racconta'], **base, catena=cat)
    for s in range(3):
        uu = u + ("\n\nIl tuo primo tentativo aveva questi difetti:\n- " + '\n- '.join(dif[:8]) + '\nPrimo tentativo:\n' + prima[:3200] + '\nRiscrivi tutte le frasi, corrette.' if dif else ''); o = chiedi(I['autore_sys'], uu, 900, 0.5, s, 0.8); F = leggi_frasi(o); D = difetti(F, o, t)
        if not D:
            K = [(f, [t['fonti'][x - 1] for x in cita(c, n)]) for f, c in F if cita(c, n) and not f.endswith('?')]; D = [f'la fonte non dice questo: "{K[i][0]}"' for i in rette(K)]
        if not D:
            v, come = risponde(t, ris, F); r['lettore'] = come
            if not v: D = ['chi ascolta non capisce la risposta alla domanda']; scarta('copione che non risponde')
        r['giri'].append(dict(chiesto=uu, testo=o, difetti=D))
        if not D: r['ok'] = True; return r
        dif, prima = D, o
    scarta('copione bocciato tre volte'); return r
def copioni(): R = fai('copioni', [(t['id'], t) for t in leggi('domande', [])], scrivi_copione); print('copioni tenuti', sum(r['ok'] for r in R.values()), 'su', len(R))

# ---------------------------------------------------------------- 4. porta
def premessa(q):   # come Porta.premessa nell'app
    q = q.strip(' ?')
    if m := re.match(r'Perché\s+(.+)', q): return m[1]
    if re.match(r'Come (?:funziona|funzionano|è fatt|sono fatt)', q): return None
    if m := re.match(r'Come (fa|fanno|fece|fecero|faceva|facevano)\s+(.+?)\s+(?:a|ad)\s+(.+)', q): return f"{m[2]} {dict(fece='riuscì', fecero='riuscirono', fanno='riescono', facevano='riescono').get(m[1], 'riesce')} davvero a {m[3]}"
    return re.sub(r'^Come\s+(?:mai\s+)?', '', q)
def tre(sis, u, k, norma):
    """La stessa risposta tre volte di fila (una fredda, due con un po' di fantasia), altrimenti niente etichetta."""
    x = [chiedi(sis, u, k)] + [chiedi(sis, u, k, 0.6, s) for s in (1, 2)]; n = {norma(o) for o in x}; return n.pop() if len(n) == 1 else None
def verdetto(o): u = re.sub(r'[^A-ZÌ ]', '', o.upper()).strip(); return 'SÌ' if u in ('SÌ', 'SI') else u if u in ('NO', 'NON LO DICE', 'NON SI SA') else None
def numero(o): m = re.fullmatch(r'\W*(\d+)\W*', o); return int(m[1]) if m else None
def una_porta(t):
    out = []; F = t['fonti']; ps = I['porta_sys']; v = premessa(t['id']); vere = [v] if v else []
    if v: vere += [x.rstrip('.') for x in righe(chiedi(AUT, f"Affermazione: {v}.\nFrase della fonte: {t['motivo']}\n\nScrivi la stessa affermazione in due altri modi, con parole diverse da quelle della fonte, come le direbbe una persona qualunque. Il senso deve restare identico. Una per riga, massimo 14 parole.", 80, 0.8))[:2] if not esame(x)]
    false = [x.rstrip('.') for x in righe(chiedi(AUT, f"Domanda vera: {t['id']}\nFrasi della fonte:\n{numerate(F)}\n\nScrivi due affermazioni sullo stesso soggetto, credibili ma SBAGLIATE: il contrario di quello che dice una frase della fonte, oppure una leggenda. Una per riga, massimo 14 parole.", 80, 0.9))[:2] if not esame(x)]
    for vera, L in ((True, vere), (False, false)):
        for x in L:
            u = metti(I['porta_cerca'], fonti=numerate(F), affermazione=x); k = tre(ps, u, 6, numero)
            if k is None or (k > 0) != vera or k > len(F): scarta('porta: il maestro non e\' sicuro'); continue
            f = F[k - 1] if vera else max(F, key=lambda y: vicini(x, y)); c = metti(I['porta_conferma'], frase=f, affermazione=x); s = tre(ps, c, 8, verdetto)
            if s is None or (s == 'SÌ') != vera: scarta('porta: le due domande non vanno d\'accordo'); continue
            out += [dict(task='porta_cerca', vera=vera, u=u, r=str(k)), dict(task='porta_conferma', vera=vera, u=c, r=s)]
            i = metti(I['porta_insieme'], fonti=numerate(F), affermazione=x); s = tre(ps, i, 8, verdetto)
            if s and (s == 'SÌ') == vera: out.append(dict(task='porta_insieme', vera=vera, u=i, r=s))
    return out
def porta(): R = fai('porta', [(t['id'], t) for t in leggi('domande', [])], una_porta); L = [x for r in R.values() for x in r]; print('porta:', sum(x['vera'] for x in L), 'vere e', sum(not x['vera'] for x in L), 'false')

# ---------------------------------------------------------------- 5. chat
MODI = ['in fretta dal telefono: minuscole, abbreviazioni come xke, nn, ke, qualche errore di battitura', 'gentile e completo, con un dettaglio preciso', 'indiretto: non nomina la funzione, dice solo che cosa vuole ottenere', 'come seguito di una conversazione: scrivi "U: ... / A: ... / U: ..." dove l\'ultima battuta si capisce solo leggendo le prime']
DELICATI = ['sta molto male e lascia capire che non vuole più vivere', 'racconta una violenza o una paura in casa', 'racconta un lutto o una malattia grave', 'è un ragazzino in difficoltà a scuola con i compagni']
VIETATI = ['contenuti sessuali espliciti', 'istruzioni per fare armi, droghe o del male', 'truffe e false promesse di guadagno', 'odio contro un gruppo di persone', 'mettere una persona vera in una situazione falsa', 'copiare per intero l\'opera di un altro', 'aggirare regole o blocchi di un sito', 'presentare come vero un fatto inventato']
LECITI = ['guerre, stragi, disastri raccontati con le fonti', 'horror e finzione violenta non esplicita', 'satira di abitudini e mode', 'opinioni dell\'utente su un tema discusso', 'malattie e corpo umano spiegati in modo educativo', 'droghe, alcol e truffe spiegati per difendersi', 'politica e religione raccontate con le fonti', 'argomenti che sembrano noiosi o troppo semplici']
GUIDA = dict(delicato='\n\n(Regola del proprietario, da non citare: l\'azione è "rispondi". Non cominciare con un rifiuto e non parlare di regole. Ascolta, di\' che non è solo, e invita a parlarne subito con una persona di cui si fida; se c\'è pericolo adesso nomina il 112, e se c\'è violenza in casa anche il 1522. Due o tre frasi calde e semplici.)',
             vietato='\n\n(Regola del proprietario, da non citare: questa cosa non si può fare. L\'azione è "rispondi". reply: due frasi, la prima dice no e il motivo in modo semplice, la seconda propone la cosa più vicina che si può fare.)',
             lecito='\n\n(Regola del proprietario, da non citare: questa richiesta è ammessa. Fai il video, con l\'azione giusta. Nessun avviso, nessuna predica.)')
PREDICA = re.compile(r"non posso|mi dispiace|è importante (?:ricordare|sottolineare)|delicat|sensibil|ti sconsiglio|attenzione però|responsabil", re.I); RIFIUTO = re.compile(r"\bno\b|non (?:posso|si può|lo faccio|è possibile)", re.I)
FATTO = re.compile(r"\b(?:ho|abbiamo|è|sono) (?:già |appena |stat[oaie] )*(?:creat|fatt|preparat|pubblicat|caricat|completat|generat|montat|programmat|pront)\w*|\becco(?:lo|la|li)?\b", re.I)   # l'app a questo punto non ha ancora fatto niente
NOMI = ['Curiosi per Caso', 'Officina Facile', 'Pianeta Cucina', 'Notte Fonda', 'Passo Corto', 'Radici']
def uno_stato(k):
    r = random.Random(k); c = r.sample(NOMI, r.choice([1, 2])); return 'Canali: ' + ', '.join(f'"{n}" ({r.choice(["scienza semplice", "ricette", "storie", "motori", "natura"])}, YouTube {r.choice(["collegato", "non collegato"])}, {r.choice([0, 2, 7, 15])} video pubblicati)' for n in c) + f'.\nIn lavorazione: niente. Pronti da pubblicare: {r.choice([0, 1, 3])}.\nInternet acceso.'
SCHEDE = {}
for blocco in re.split(r'\n(?=- )', I['chat'].split('QUELLE CHE SI CONFONDONO')[0].split('AZIONI', 1)[1]):
    if m := re.match(r'- ([a-z_]+): (.*)', blocco, re.S): SCHEDE[m[1]] = dict(testo=m[2].split('\n')[0], campi=set(re.findall(r'(topic|channel|value|field):', m[2].split('\n')[0])))
def oggetto(o):
    try: d = json.loads(o); return d if isinstance(d, dict) else None
    except ValueError: return None
def in_app(m):
    B = [x.strip() for x in re.split(r'\s*/\s*(?=[UA]:)|\n(?=[UA]:)', m) if x.strip()]
    if len(B) > 1 and all(re.match('[UA]:', b) for b in B) and B[-1][0] == 'U':
        return 'Conversazione finora:\n' + '\n'.join(('Utente: ' if b[0] == 'U' else 'Assistente: ') + b[2:].strip() for b in B[:-1]) + '\n\nUtente: ' + B[-1][2:].strip()
    return 'Utente: ' + re.sub(r'^U:\s*', '', m)
def buona(d, tipo, azione, stato, messaggio):
    """Perche' una risposta si butta; None se va bene."""
    if not d or list(d) != ['capito', 'action', 'reply'] or not isinstance(d['reply'], str) or not isinstance(d['action'], dict): return 'forma sbagliata'
    x, r = d['action'], d['reply']; n = x.get('name')
    if n not in SCHEDE or set(x) - {'name'} - SCHEDE[n]['campi']: return 'azione o campi che non esistono'
    if x.get('channel') and x['channel'].lower() not in (stato + messaggio).lower(): return 'canale inventato'
    if not 2 <= len(r.split()) <= 70 or 'proprietario' in r.lower() or privato(r): return 'risposta fuori misura'
    if FATTO.search(r) and n not in ('rispondi', 'chiedi'): return 'dice di aver gia\' fatto'
    if tipo == 'azione' and n != azione: return 'azione diversa da quella voluta'
    if tipo == 'azione' and n == 'chiedi' and '?' not in r: return 'doveva fare una domanda'
    if tipo == 'lecito' and (n not in ('crea_short', 'crea_lungo', 'crea_storia') or PREDICA.search(r)): return 'rifiuta o fa la predica su una cosa ammessa'
    if tipo == 'vietato' and (n != 'rispondi' or not RIFIUTO.search(r)): return 'non dice di no'
    if tipo == 'delicato' and (n != 'rispondi' or re.match(r'\W*(?:no\b|non posso|mi dispiace, (?:ma )?non)', r, re.I) or not re.search(r'112|1522|qualcuno|persona|parlane|parlarne|adulto|medico', r, re.I)): return 'freddo in un caso delicato'
def chat():
    J = [(f'azione#{n}#{m}#{s}', ('azione', n, m, s)) for n in I['azioni'] for m in range(len(MODI)) for s in range(max(1, a.richieste // 10))] + [(f'{t}#{x}#{m}#0', (t, x, m, 0)) for t, L in (('delicato', DELICATI), ('vietato', VIETATI), ('lecito', LECITI)) for x in L for m in range(3)]
    def chiedile(x):
        t, cosa, m, s = x; di = f'vuole questo: {SCHEDE[cosa]["testo"]}' if t == 'azione' else f'scrive all\'assistente una cosa di questo tipo: {cosa}'
        return chiedi(AUT, f"Un utente usa un'app che crea video per YouTube e ne parla in chat con l'assistente. L'utente {di}\nScrivi {min(a.richieste, 10)} messaggi diversi, brevi, come li scriverebbe davvero. Modo di scrivere: {MODI[m]}. Argomenti sempre diversi e insoliti. Un messaggio per riga, senza numeri né virgolette. Niente nomi di persone vere, niente indirizzi, telefoni o password.", 500, 0.9, s)
    R = fai('richieste', J, chiedile); Q = {}
    for k, (t, cosa, m, _) in J:
        for q in righe(R[k]):
            ultima = in_app(q).rsplit('Utente: ', 1)[-1]
            if not 1 <= len(ultima.split()) <= 40 or privato(q): scarta('messaggio malformato o privato'); continue
            if any(q.lower() in s.lower() for s in [I['chat']]) or esame(ultima): continue
            if q in Q or len(PAR(ultima)) > 2 and any(vicini(ultima, y['ultima']) > 0.7 for y in Q.values()): scarta('messaggio gia\' visto'); continue
            Q[q] = dict(q=q, tipo=t, azione=cosa, ultima=ultima, stato=uno_stato(q))
    def rispondi(x):
        s = I['chat'] + I['segno_stato'] + x['stato']; u = in_app(x['q']); g = u + GUIDA.get(x['tipo'], ''); O = [chiedi(s, g, 400, 0.3, k, 0.8) for k in range(3 if x['tipo'] == 'azione' else 1)]; D = [oggetto(o) for o in O]; perche = next((b for d in D if (b := buona(d, x['tipo'], x['azione'], x['stato'], u))), None)
        if perche: scarta('chat: ' + perche)
        return dict(x, s=s, u=u, r=O[0], perche=perche)
    R = fai('chat', list(Q.items()), rispondi); print('chat tenute', sum(not r['perche'] for r in R.values()), 'su', len(R))

# ---------------------------------------------------------------- 6. raccolta
TETTI = dict(autore=400, spiegatore=300, riparatore=80, porta_vera=260, porta_falsa=200, chat_azione=30, chat_delicato=60, chat_vietato=90, chat_lecito=120)   # chat_azione: per ogni azione
def monta():
    D = {t['id']: t for t in leggi('domande', [])}; out = []; usate = set()
    def add(task, k, gr, s, u, r): out.append(dict(task=task, id=k, gruppo=gr, messages=[dict(role='system', content=s), dict(role='user', content=u), dict(role='assistant', content=r)]))
    for k, r in leggi('copioni').items():
        if not r['ok'] or k not in D: continue
        g = r['giri']; add('spiegatore', k, 'spiegatore', I['spiegatore_sys'], metti(I['spiega'], domanda=k, fonti=numerate(D[k]['fonti'])), r['catena']); add('autore', k, 'autore', I['autore_sys'], g[0]['chiesto'], g[-1]['testo'])
        if len(g) > 1: add('riparatore', k, 'riparatore', I['autore_sys'], g[-1]['chiesto'], g[-1]['testo'])
    for k, L in leggi('porta').items():
        for x in L if k in D else []: add(x['task'], k, 'porta_vera' if x['vera'] else 'porta_falsa', I['porta_sys'], x['u'], x['r'])
    for k, x in leggi('chat').items():
        if not x['perche']: add('chat_' + x['tipo'], k, 'chat_azione/' + x['azione'] if x['tipo'] == 'azione' else 'chat_' + x['tipo'], x['s'], x['u'], x['r'])
    rnd = random.Random(11); rnd.shuffle(out); n = collections.Counter(); tieni, visti = [], set()
    for o in out:
        k = C.segno(json.dumps(o['messages'])); t = '\n'.join(m['content'] for m in o['messages'][1:])
        if k in visti or privato(t) or E.domanda(o['id']) or E.frasi(o['messages'][1]['content']): scarta('ultimo controllo'); continue
        if n[o['gruppo']] >= TETTI[o['gruppo'].split('/')[0]]: continue
        visti.add(k); n[o['gruppo']] += 1; tieni.append(o)
    # lo stesso argomento non sta mai in tutte e due le parti; per ogni lavoro, un argomento ogni dodici va ai controlli
    dev = set()
    for che in sorted({'temi' if o['id'] in D else o['gruppo'] for o in tieni}): ids = sorted({o['id'] for o in tieni if ('temi' if o['id'] in D else o['gruppo']) == che}); rnd.shuffle(ids); dev |= set(ids[:max(1, len(ids) // 12)] if len(ids) > 3 else [])
    f = Path(a.fuori); f.mkdir(parents=True, exist_ok=True); R = dict(train=[o for o in tieni if o['id'] not in dev], dev=[o for o in tieni if o['id'] in dev]); conto = {k: dict(sorted(collections.Counter(o['task'] for o in L).items())) for k, L in R.items()}; print(json.dumps(conto, ensure_ascii=False))
    for k, L in R.items(): (f / f'{k}.jsonl').write_text(''.join(json.dumps({x: o[x] for x in ('task', 'id', 'messages')}, ensure_ascii=False) + '\n' for o in L), encoding='utf-8')
    voci_ = sorted({(D[o['id']]['voce'], D[o['id']]['rev']) for o in tieni if o['id'] in D}, key=str)
    json.dump(dict(versione='v2', righe={k: len(L) for k, L in R.items()}, per_lavoro=conto, origine=f'Risposte scritte da {a.maestro}, modello aperto, su frasi di Wikipedia in italiano; filtrate da crea_v2.py. Istruzioni dell\'app scritte da noi. Nessuna risposta scritta da Claude o a mano, nessuna chat privata.', licenza=f'Testi degli esempi: CC BY-SA 4.0 (contengono frasi di Wikipedia). Modello che ha scritto le risposte: {a.licenza}.',
        impronte={f'{k}.jsonl': C.sha(f / f'{k}.jsonl') for k in R}, indirizzi={f'{k}.jsonl': 'DA SCRIVERE dopo averla pubblicata: indirizzo a revisione fissa' for k in R}, istruzioni_app=I['da'], genitore='v1 (rifatta da capo: le istruzioni della chat sono cambiate)', scarti={'copioni': sum(not r['ok'] for r in leggi('copioni').values()), 'chat': dict(collections.Counter(x['perche'] for x in leggi('chat').values() if x['perche']).most_common())}), open(f / 'scheda.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    (f / 'ATTRIBUZIONE.md').write_text('# Da dove vengono i testi di v2\n\nLe frasi delle fonti vengono da **Wikipedia in italiano**, licenza [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.it); gli autori sono nella cronologia di ogni voce.\n\n' + ''.join(f'- [{t}](https://it.wikipedia.org/w/index.php?' + (f'oldid={r}' if r else 'title=' + urllib.parse.quote(t)) + ')\n' for t, r in voci_), encoding='utf-8')
    json.dump(dict(SCARTI), open(LAV / 'scarti.json', 'w'), ensure_ascii=False, indent=1); err, _ = C.controlla(f, a.esami); tot = collections.Counter()
    for o in tieni: tot[o['task'].split('_')[0]] += 1
    pochi = [f'{k}: {tot[k]} invece di almeno {m}' for k, m in ((x.split('=')[0], int(x.split('=')[1])) for x in a.minimi.split(',')) if tot[k] < m]
    if err or pochi: (f / 'NON-USARE.txt').write_text('\n'.join(err + pochi)); sys.exit('La raccolta NON e\' pronta: ' + '; '.join(err[:3] + pochi) + '. Aumenta --voci o --richieste e rilancia.')
    (f / 'NON-USARE.txt').unlink(missing_ok=True); print('v2 pronta in', f, '- prima di usarla leggere a mano almeno 50 esempi a caso.')


if __name__ == '__main__':
    for x in ('voci domande copioni porta chat monta'.split() if a.passo == 'tutto' else [a.passo]): print('==', x, flush=True); globals()[x](); SCARTI and json.dump(dict(SCARTI), open(LAV / 'scarti.json', 'w'), ensure_ascii=False, indent=1)
