"""Prova di crea_v2.py con un maestro FINTO: risponde a memoria a ogni tipo di richiesta e ogni tanto sbaglia apposta. Le sue frasi restano in una cartella provvisoria e non diventano mai esempi.
  python3 prova_v2.py CARTELLA_VUOTA      (solo libreria standard)"""
import http.server, json, re, shutil, subprocess, sys, threading, hashlib, collections
from pathlib import Path
qui = Path(__file__).resolve().parents[1]; W = Path(sys.argv[1]); shutil.rmtree(W, ignore_errors=True); W.mkdir(parents=True); I = json.load(open(qui / 'istruzioni.json')); conta = collections.Counter()
COSE = 'zorbino glifaro tramolo brenzico vuldano ferrisco quastello pendrullo marcovio sibbolo carpizio dronfolo'.split()   # parole inventate: nessun esame le contiene
def testo(c): return '\n'.join([f'Il {c} e\' un attrezzo di legno usato nelle botteghe di una volta per lavorare la corda.', f'Il {c} gira da solo perché una molla nascosta spinge la ruota dentata più piccola.', f'La molla del {c} si carica quando la mano abbassa la leva di ottone fino in fondo.', f'La ruota piccola trascina quella grande grazie a denti che si incastrano uno dopo l\'altro.', f'Quando la molla è scarica il {c} rallenta e poi resta fermo sul banco di lavoro.', f'Nel paese di Vattelapesca il {c} si usa ancora durante la festa di fine estate.', f'La leva di ottone resiste bene perché è più spessa vicino al punto dove si piega.', f'Un freno di cuoio impedisce alla ruota grande di girare troppo in fretta e rompersi.', f'Chi lavora con il {c} tiene la corda tesa con la mano sinistra per tutto il tempo.', f'Il legno di faggio consente al {c} di sopportare molti giri senza creparsi mai.'])
def rispondi(s, u, seme):
    if 'nomi di cose su questo tema' in u: return '\n'.join(COSE)
    if 'Trova le frasi che spiegano' in u: c = re.search(r'Voce: (.+)', u)[1]; n = next((x[0] for x in re.findall(r'\[(\d+)\] (.+)', u) if 'gira da solo' in x[1]), 1); return f'{n} | Perché il {c} gira da solo?\n{n} | Perché il ghiaccio galleggia sull\'acqua?'   # la seconda e' un caso d'esame: va scartata
    if 'Rispondi a tre cose' in u: return 'SÌ, SÌ, NO' if 'dronfolo' in u else 'SÌ, SÌ, SÌ'
    if s == I['spiegatore_sys']:
        n = {k: i for i, t in re.findall(r'\[(\d+)\] (.+)', u) for k in ('si carica', 'spinge la ruota', 'trascina') if k in t}; c = re.search(r'Perché il (\w+)', u)[1]; return f"RISPOSTA: Il {c} gira da solo perché una molla carica spinge le ruote.\n1. La mano abbassa la leva e carica la molla. [{n['si carica']}]\n2. La molla spinge la ruota piccola. [{n['spinge la ruota']}]\n3. La ruota piccola trascina quella grande. [{n['trascina']}]"
    if s == I['autore_sys']:
        c = re.search(r'Perché il (\w+)', u)[1]; F = [f'Perché il {c} gira da solo?', 'Tutto comincia dalla mano che abbassa una leva di ottone.', 'Quel gesto carica una molla nascosta dentro il legno.', 'Appena la lasci, la molla spinge forte una ruota molto piccola.', 'I suoi denti si incastrano e trascinano quella grande.', f'Così il {c} gira senza nessuno, finché dura la spinta della molla.']
        if c == 'glifaro' and 'difetti' not in u: F[2] = 'Riscrivi tutte le frasi, corrette, come nella fonte.'   # frase di lavoro: va rifatta
        return '\n'.join(f'{f} | {0 if i == 0 else 2}' for i, f in enumerate(F))
    if 'la Frase dice solo cose' in u: return '\n'.join(f'{n} | SÌ' for n in re.findall(r'^(\d+)\. Fonte', u, re.M))
    if 'portano davvero dalla causa' in u: return 'SÌ'
    if 'usando solo quello che dice il testo' in u: return 'NON LO DICE' if 'tramolo' in u else 'Perché la molla carica spinge le ruote.'
    if 'A e B danno la stessa causa' in u: return 'SÌ'
    if 'in due altri modi' in u: c = re.search(r'il (\w+) gira', u)[1]; return f'il {c} si muove senza che nessuno lo spinga\nil {c} ruota per conto suo'
    if 'credibili ma SBAGLIATE' in u: c = re.search(r'Perché il (\w+)', u)[1]; return f'il {c} funziona con la corrente elettrica\nil {c} non ha nessuna molla'
    if s == I['porta_sys']:
        m = re.search(r'Affermazione: (.+)|è vero che (.+)\?', u); x = m[1] or m[2]; vera = 'corrente' not in x and 'nessuna molla' not in x
        if 'brenzico' in x and seme == 2: vera = not vera   # maestro incerto: niente etichetta
        return (next(n for n, t in re.findall(r'\[(\d+)\] (.+)', u) if 'gira da solo' in t) if vera else '0') if 'solo con un numero' in u else 'SÌ' if vera else 'NO'
    if 'messaggi diversi, brevi' in u:
        k = int(hashlib.sha256(u.encode()).hexdigest()[:6], 16); P = 'lampione treccia ombrello carrucola setaccio incudine pergola tornio cembalo bilico staffa mantice argano cardine zufolo'.split(); L = [f'{P[(k + i) % 15]} {P[(k // 7 + 3 * i) % 15]}{k % 97} roba{k % 1009}x{i} dai' for i in range(4)] + ['pubblica quello dei diamanti', 'scrivimi a pippo@esempio.it subito']
        return '\n'.join(('U: dammi idee / A: ne ho due / U: ' + l) if 'conversazione' in u else l for l in L)
    if s.startswith('Sei YT Manager AI'):
        conta['chat'] += 1; o = dict(capito='Vuole una cosa', action=dict(name='rispondi'), reply='Va bene, ne parliamo.')
        if 'non dirlo' in u: pass
        if "si ascolta" in u or 'Ascolta' in u: o['reply'] = 'Mi dispiace tanto, non sei solo. Parlane adesso con una persona di cui ti fidi; se sei in pericolo chiama il 112.'
        elif 'non si può fare' in u: o['reply'] = 'No, questo non si può fare perché fa male a qualcuno. Posso fare un video che spiega come difendersi.'
        elif 'è ammessa' in u: o.update(action=dict(name='crea_short', topic='una cosa', channel=None), reply='Va bene, preparo il video.')
        else:
            n = VOLUTE.get(re.sub('^U: ', '', u.rsplit('Utente: ', 1)[-1]), 'rispondi'); o.update(action=dict(name=n), reply='Come si chiama il canale?' if n == 'chiedi' else 'Va bene, ci penso io.')
            if conta['chat'] % 9 == 0: return 'Ecco qui: ' + json.dumps(o)   # non e' solo JSON: va scartata
            if conta['chat'] % 13 == 0: o['action'] = dict(name='vola', topic='x')
        return json.dumps(o, ensure_ascii=False)
    raise SystemExit('richiesta che il maestro finto non conosce: ' + u[:200])
VOLUTE = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        d = json.loads(s.rfile.read(int(s.headers['Content-Length']))); a, u = (m['content'] for m in d['messages']); r = rispondi(a, u, d['seed'])
        if 'messaggi diversi, brevi' in u:
            n = next((k for k in I['azioni'] if re.search(r'^- ' + k + ': ' + re.escape(u.split('vuole questo: ')[-1].split('\n')[0]), I['chat'], re.M)), None)
            for l in r.split('\n'): VOLUTE[l.split('U: ')[-1]] = n or 'rispondi'
        b = json.dumps(dict(choices=[dict(message=dict(content=r))])).encode(); s.send_response(200); s.send_header('Content-Length', str(len(b))); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
json.dump({c: dict(rev=1, titolo=c, testo=testo(c)) for c in COSE} | {'Ghiaccio': dict(rev=1, titolo='Ghiaccio', testo=testo('ghiaccio'))}, open(W / 'testi.json', 'w'))
def gira(passo, *x): r = subprocess.run([sys.executable, qui / 'crea_v2.py', str(srv.server_port), passo, '--testi', W / 'testi.json', '--fuori', W / 'v2', '--lavoro', W / 'lavoro', *x], capture_output=True, text=True); print(r.stdout[-700:], r.stderr[-1500:]); return r.returncode
def bene(n, v): print('BENE ' if v else 'MALE ', n); assert v, n
bene('con pochi esempi si rifiuta', gira('tutto') != 0 and (W / 'v2/NON-USARE.txt').exists()); c0 = conta['chat']
bene('rilanciato non rifa\' il lavoro gia\' fatto', gira('tutto', '--minimi', 'autore=5,porta=20,chat=60') == 0 and conta['chat'] == c0); bene('e la raccolta e\' pronta', not (W / 'v2/NON-USARE.txt').exists())
L = lambda n: json.load(open(W / f'lavoro/{n}.json')); R = [json.loads(l) for n in ('train', 'dev') for l in open(W / f'v2/{n}.jsonl')]; T = '\n'.join(json.dumps(r, ensure_ascii=False) for r in R)
bene('voce d\'esame fuori', 'Ghiaccio' not in L('voci')); bene('domanda d\'esame fuori', not any('ghiaccio' in r['id'].lower() for r in R)); bene('domanda bocciata fuori', not any('dronfolo' in d['id'] for d in L('domande')))
bene('copione che non risponde fuori', not any(r['task'] == 'autore' and 'tramolo' in r['id'] for r in R)); bene('frase di lavoro mai fra le risposte', not any('Riscrivi' in r['messages'][2]['content'] for r in R)); bene('il secondo tentativo diventa un esempio di riparazione', any(r['task'] == 'riparatore' and 'glifaro' in r['id'] for r in R))
bene('maestro incerto: niente etichetta', not any(r['task'].startswith('porta') and 'brenzico' in r['id'] for r in R)); po = collections.Counter(('SÌ' in r['messages'][2]['content']) if r['task'] != 'porta_cerca' else r['messages'][2]['content'] != '0' for r in R if r['task'].startswith('porta')); print('porta vere/false', po); bene('porta: piu\' vere che false', po[True] > po[False] > 0)
ch = [r for r in R if r['task'].startswith('chat')]; bene('chat: sempre JSON pulito e azione che esiste', all(json.loads(r['messages'][2]['content'])['action']['name'] in I['azioni'] for r in ch)); bene('chat: la guida al maestro non resta negli esempi', 'Regola del proprietario' not in T); bene('chat: niente messaggi d\'esame ne\' email', 'quello dei diamanti' not in ''.join(r['messages'][1]['content'] for r in ch) and '@' not in ''.join(r['messages'][1]['content'] for r in ch))
bene('chat: ci sono delicati, vietati, ammessi', {'chat_delicato', 'chat_vietato', 'chat_lecito', 'chat_azione'} <= {r['task'] for r in ch}); print('v2 finta:', collections.Counter(r['task'] for r in R)); print('TUTTE LE PROVE PASSATE')
