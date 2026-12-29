"""Parla con un server compatibile OpenAI (llama-server) su questo computer. Solo 127.0.0.1, niente proxy, niente reindirizzamenti."""
import hashlib, http.client, json, os, platform, re, shutil, signal, socket, subprocess, threading, time
from pathlib import Path
import pesi


class Guaio(Exception):
    """Un problema da dire all'utente. tipo: spento | rifiuto | identita | fermato"""
    def __init__(self, testo, tipo='spento'):
        super().__init__(testo)
        self.tipo = tipo


def pulito(x):
    """Toglie i caratteri Unicode rotti (mezze coppie), che non si possono scrivere su disco. Vale anche dentro elenchi e schede."""
    if isinstance(x, str):
        return re.sub('[\ud800-\udfff]', '\ufffd', x)
    if isinstance(x, list):
        return [pulito(y) for y in x]
    if isinstance(x, dict):
        return {pulito(k): pulito(v) for k, v in x.items()}
    return x


def indirizzo(s):
    m = re.fullmatch(r'(?:http://)?(127\.0\.0\.1|localhost):(\d{2,5})/?(?:v1/?)?', str(s).strip())
    if not m or not 1 <= int(m[2]) <= 65535:
        raise ValueError('L\'indirizzo deve essere su questo computer, per esempio 127.0.0.1:8080')
    return '127.0.0.1:' + m[2]


class Chiamata:
    """Una richiesta che si può interrompere da un altro filo."""
    def __init__(self):
        self.conn, self.ferma = None, threading.Event()

    def interrompi(self):
        self.ferma.set()
        c = self.conn
        try:
            if c is not None and c.sock is not None:
                c.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def fai(self, dove, metodo, via, corpo=None, attesa=10):
        h, p = dove.split(':')
        if self.ferma.is_set():
            raise Guaio('Fermato', 'fermato')
        c = self.conn = http.client.HTTPConnection(h, int(p), timeout=attesa)
        try:
            c.connect()
            if self.ferma.is_set():
                raise Guaio('Fermato', 'fermato')
            d = json.dumps(corpo).encode() if corpo is not None else None
            c.request(metodo, via, d, {'Content-Type': 'application/json'} if d else {})
            r = c.getresponse()
            t = r.read(20_000_001)
            if len(t) > 20_000_000:
                raise Guaio('Il server ha mandato una risposta troppo grande', 'rifiuto')
            try:
                j = pulito(json.loads(t.decode('utf-8', 'replace'))) if t else None
            except (ValueError, RecursionError):
                j = None
            return r.status, j
        except (OSError, http.client.HTTPException, AttributeError) as e:
            if self.ferma.is_set():
                raise Guaio('Fermato', 'fermato')
            raise Guaio('Il server non ha risposto in tempo' if isinstance(e, socket.timeout) else 'Il server su %s non risponde' % dove)
        finally:
            self.conn = None
            c.close()


class Impronte:
    """sha256 dei file grandi, ricordate finché il file non cambia."""
    def __init__(self, dove):
        self.dove = dove
        try:
            self.m = json.loads(dove.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.m = {}

    def di(self, percorso, ferma=None):
        p = Path(percorso)
        s = p.stat()
        k, firma = str(p.resolve()), [s.st_size, s.st_mtime_ns]
        v = self.m.get(k)
        if v and v[:2] == firma and len(v) == 4:
            return v[2]
        h = hashlib.sha256()
        with p.open('rb') as f:
            while True:
                b = f.read(1 << 22)
                if not b:
                    break
                h.update(b)
                if ferma is not None and ferma.is_set():
                    raise Guaio('Fermato', 'fermato')
        self.m[k] = firma + [h.hexdigest(), pesi.impronta(p)]
        scrivi(self.dove, self.m)
        return h.hexdigest()

    def pesi(self, percorso, ferma=None):
        """Impronta dei soli numeri, per gli adattatori. None se il file non si sa leggere."""
        self.di(percorso, ferma)
        return self.m[str(Path(percorso).resolve())][3]


def scrivi(p, d):
    """Scrittura intera o niente: se il computer si spegne a metà resta il file di prima."""
    p = Path(p)
    t = p.with_name(p.name + '.tmp')
    fd = os.open(str(t), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(pulito(json.dumps(d, ensure_ascii=False, indent=1)))
        f.flush()
        os.fsync(f.fileno())
    os.replace(str(t), str(p))


def identita(ch, dove, quale, impronte):
    """Chi risponde davvero a questo indirizzo? Non ci si fida del nome: si guardano adattatori e file."""
    st, m = ch.fai(dove, 'GET', '/v1/models')
    if st == 503:
        raise Guaio('Il server sta ancora caricando il modello. Aspetta un momento e riprova.')
    if st != 200:
        raise Guaio('A %s risponde qualcosa che non è un modello' % dove)
    out = dict(dove=dove, nome='', lora=None, adattatori=None, impronta_base=None, impronta=None, avvisi=[])
    try:
        out['nome'] = os.path.basename(str(m['data'][0]['id']))[:120]
    except (KeyError, IndexError, TypeError):
        out['nome'] = 'modello senza nome'
    st, a = ch.fai(dove, 'GET', '/lora-adapters')
    if st == 200 and isinstance(a, list):
        out['adattatori'] = len(a)
    st, p = ch.fai(dove, 'GET', '/props')
    fb = p.get('model_path') if st == 200 and isinstance(p, dict) else None
    if isinstance(fb, str) and os.path.isabs(fb) and os.path.isfile(fb):
        out['impronta_base'] = impronte.di(fb, ch.ferma)
        out['nome'] = os.path.basename(fb)[:120]
    else:
        out['avvisi'].append('Il file del modello non si può controllare: impronta non misurata.')
    if quale == 'base':
        if out['adattatori']:
            out['lora'] = [dict(id=x['id'], scale=0.0) for x in a]
        out['impronta'] = out['impronta_base']
        if out['adattatori'] is None:
            out['avvisi'].append('Questo server non dice se ha un adattatore attivo: non verificato.')
    elif out['adattatori']:
        if len(a) != 1:
            raise Guaio('Il server del migliorato ha %d adattatori caricati: ne serve uno solo, se no non si sa chi gareggia.' % len(a), 'identita')
        out['lora'] = [dict(id=a[0]['id'], scale=1.0)]
        f = str(a[0].get('path') or '')
        out['nome_adattatore'] = os.path.basename(f)[:120]
        if os.path.isabs(f) and os.path.isfile(f):
            out['impronta'], out['impronta_pesi'] = impronte.di(f, ch.ferma), impronte.pesi(f, ch.ferma)
        else:
            out['avvisi'].append('Il file dell\'adattatore non si può controllare: impronta non misurata.')
    else:
        out['impronta'] = out['impronta_base']
        out['fuso'] = True
        if out['adattatori'] is None:
            out['avvisi'].append('Questo server non dice se ha un adattatore: non verificato.')
    return out


def distinti(b, m):
    """Ferma la gara se i due concorrenti sono lo stesso modello."""
    if m.get('fuso') and (b['dove'] == m['dove'] or (b['impronta_base'] and b['impronta_base'] == m['impronta_base'])):
        raise Guaio('Il migliorato non c\'è: questo server ha solo la base, senza adattatore. Sarebbe la base contro se stessa.', 'identita')


def chiedi(ch, chi, messaggi, imp, prova=0, attesa=900):
    """-> dict(testo, tagliata, secondi, gettoni)"""
    corpo = dict(messages=messaggi, seed=imp['seme'] + prova, temperature=imp['temperatura'], max_tokens=imp['max_token'],
                 stream=False, cache_prompt=False, chat_template_kwargs=dict(enable_thinking=False))
    if chi['lora'] is not None:
        corpo['lora'] = chi['lora']
    t = time.monotonic()
    st, r = ch.fai(chi['dove'], 'POST', '/v1/chat/completions', corpo, attesa)
    s = time.monotonic() - t
    if st != 200:
        e = r.get('error') if isinstance(r, dict) else None
        e = e.get('message') if isinstance(e, dict) else e
        raise Guaio('Il server ha rifiutato la domanda (codice %d)%s' % (st, ': ' + str(e)[:200] if e else ''), 'rifiuto')
    try:
        c = r['choices'][0]
        testo = c['message'].get('content') or ''
        if not isinstance(testo, str):
            raise TypeError
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Guaio('Il server ha risposto in un modo che non si capisce', 'rifiuto')
    n = (r.get('usage') or {}).get('completion_tokens')
    return dict(testo=testo, tagliata=c.get('finish_reason') == 'length', secondi=round(s, 2), gettoni=n if isinstance(n, int) else None)


class Motore:
    """llama-server acceso e spento dall'app: un processo solo, con l'adattatore caricato a parte. Si ferma solo questo."""
    def __init__(self, registro):
        self.p, self.dove, self.registro, self.nota = None, None, registro, Path(registro).with_name('motore.json')

    def _suo(self, n):
        """Il processo segnato è ancora il nostro motore? Il numero da solo non basta: può essere passato a un altro programma."""
        try:
            r = subprocess.run(['ps', '-ww', '-o', 'command=', '-p', str(int(n['pid']))], capture_output=True, text=True, timeout=10).stdout
            return ' --port %d ' % int(n['porta']) in r + ' ' and str(n['base']) in r
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return False

    def spegni_rimasto(self):
        """Se Sala gara è stata uccisa di colpo, il suo motore è rimasto acceso: si spegne quello, e solo quello. -> True se c'era"""
        try:
            n = json.loads(self.nota.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return False
        c_era = self._suo(n)
        try:
            if c_era:
                os.kill(int(n['pid']), signal.SIGTERM)
                fine = time.monotonic() + 10
                while self._suo(n) and time.monotonic() < fine:
                    time.sleep(.1)
                if self._suo(n):
                    os.kill(int(n['pid']), signal.SIGKILL)
        except OSError:
            pass
        self.nota.unlink()
        return c_era

    def acceso(self):
        return self.p is not None and self.p.poll() is None

    def accendi(self, programma, base, adattatore):
        if self.acceso():
            return
        programma = os.path.expanduser(programma or '') or shutil.which('llama-server') or next((x for x in ('/opt/homebrew/bin/llama-server', '/usr/local/bin/llama-server') if os.path.isfile(x)), '')
        if not (os.path.isfile(programma) and os.access(programma, os.X_OK)) or os.path.basename(programma) != 'llama-server':
            raise ValueError('Non trovo il programma llama-server')
        base, adattatore = os.path.expanduser(base or ''), os.path.expanduser(adattatore or '')
        for f, n in ((base, 'del modello base'), (adattatore, 'dell\'adattatore')):
            if (f or n.startswith('del ')) and not (os.path.isfile(f) and f.endswith('.gguf')):
                raise ValueError('Non trovo il file %s (deve finire con .gguf)' % n)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            porta = s.getsockname()[1]
        c = [programma, '-m', os.path.abspath(base), '--host', '127.0.0.1', '--port', str(porta), '-c', '8192', '-np', '1']
        if adattatore:
            c += ['--lora', os.path.abspath(adattatore), '--lora-init-without-apply']
        if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
            c += ['-ngl', '0']  # sui Mac Intel la scheda grafica con llama.cpp non e' affidabile
        with open(str(self.registro), 'wb') as f:
            self.p = subprocess.Popen(c, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
        scrivi(self.nota, dict(pid=self.p.pid, porta=porta, base=os.path.abspath(base)))
        self.dove = '127.0.0.1:%d' % porta

    def spegni(self):
        p, self.p, self.dove = self.p, None, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        if p is not None:
            try:
                self.nota.unlink()
            except OSError:
                pass
