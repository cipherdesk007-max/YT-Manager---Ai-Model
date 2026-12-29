"""Impronta dei soli numeri di un adattatore (.gguf o .safetensors), senza nome, data e altre scritte.
Serve a riconoscere una versione già bocciata anche se il file è stato rifatto con lo stesso convertitore."""
import hashlib, json, struct

MASSIMO = 600_000_000  # gli adattatori sono piccoli: sui modelli interi non si fa
SECCHI = {0: 1, 1: 1, 7: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 10: 8, 11: 8, 12: 8}
TIPI = {0: 4, 1: 2, 30: 2}  # F32, F16, BF16: gli adattatori usano questi


def _gguf(b):
    p = 4
    def u(f):
        nonlocal p
        x = struct.unpack_from('<' + f, b, p)[0]
        p += struct.calcsize('<' + f)
        return x
    def testo():
        nonlocal p
        n = u('Q')
        if n > len(b) - p:
            raise ValueError
        p += n
        return b[p - n:p]
    def salta(t, dentro=0):
        nonlocal p
        if t in SECCHI:
            v = struct.unpack_from('<I', b, p)[0] if t == 4 else None
            p += SECCHI[t]
            return v
        if t == 8:
            testo()
        elif t == 9 and dentro < 3:
            e, n = u('I'), u('Q')
            if e in SECCHI:
                p += SECCHI[e] * n
            else:
                if n > len(b):
                    raise ValueError
                for _ in range(n):
                    salta(e, dentro + 1)
        else:
            raise ValueError
    if u('I') not in (2, 3):
        raise ValueError
    pezzi, voci = u('Q'), u('Q')
    passo, alfa = 32, b''
    for _ in range(min(voci, 100000)):
        k, t = testo(), u('I')
        da = p
        v = salta(t)
        if k == b'general.alignment' and v:
            passo = v
        if k == b'adapter.lora.alpha':
            alfa = b[da:p]  # cambia la forza dell'adattatore: fa parte dei numeri
    T = []
    for _ in range(min(pezzi, 100000)):
        n = testo()
        d = [u('Q') for _ in range(min(u('I'), 8))]
        t, o = u('I'), u('Q')
        x = TIPI[t]
        for i in d:
            x *= i
        T.append((n, str((d, t)).encode(), o, x))
    base = (p + passo - 1) // passo * passo
    return alfa, [(n, f, b[base + o:base + o + x], x) for n, f, o, x in T]


def _safetensors(b):
    n = struct.unpack_from('<Q', b)[0]
    h = json.loads(b[8:8 + n].decode('utf-8'))
    h.pop('__metadata__', None)
    return b'', [(k.encode(), str((v['shape'], v['dtype'])).encode(), b[8 + n + v['data_offsets'][0]:8 + n + v['data_offsets'][1]], v['data_offsets'][1] - v['data_offsets'][0]) for k, v in h.items()]


def impronta(percorso):
    """-> sha256, oppure None se il file è troppo grande o non si sa leggere"""
    try:
        if percorso.stat().st_size > MASSIMO:
            return None
        b = percorso.read_bytes()
        alfa, T = _gguf(b) if b[:4] == b'GGUF' else _safetensors(b)
        if not T or any(len(x) != n for _, _, x, n in T):
            return None
        h = hashlib.sha256(alfa)
        for n, f, x, _ in sorted(T):
            for y in (n, f, x):
                h.update(struct.pack('<Q', len(y)) + y)
        return h.hexdigest()
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, struct.error, MemoryError, OverflowError):
        return None
