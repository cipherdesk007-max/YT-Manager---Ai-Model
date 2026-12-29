"""Prende le istruzioni dell'app dai file Swift, parola per parola, e le mette in istruzioni.json (le usa crea_v2.py). Solo libreria standard.
  python3 leggi_istruzioni.py CARTELLA_DELL_APP        (quella che contiene CanaliAI/Agents)
Da rifare quando l'app cambia una frase: gli esempi devono usare le stesse parole del telefono."""
import hashlib, json, re, sys
from pathlib import Path


def blocco(src, dopo):
    """Il primo testo fra tre virgolette dopo `dopo`, senza il rientro, come fa Swift. #\"\"\" = niente da interpretare."""
    a = src.index(dopo); a = src.index('"""', a); crudo = src[a - 1] == '#'; b = src.index('"""', a + 3); r = src[a + 4:b].split('\n'); rientro = r[-1]
    t = '\n'.join(l[len(rientro):] if l.startswith(rientro) else l for l in r[:-1]); return t if crudo else t.replace('\\"', '"').replace('\\n', '\n')
def riga(src, nome): return re.search(re.escape(nome) + r' = "((?:[^"\\]|\\.)*)"', src)[1].replace('\\"', '"')
def segni(t): return re.sub(r'\\\((?:numerate\()?(\w+)\)?\)', lambda m: '{{' + m[1] + '}}', t)


if __name__ == '__main__':
    ag = Path(sys.argv[1]) / 'CanaliAI/Agents'; f = {'chat': ag / 'ChatBrain.swift', 'metodo': ag / 'Giro/MetodoFrasi.swift'}; c, m = (x.read_text(encoding='utf-8') for x in f.values())
    I = dict(chat=blocco(c, 'static let istruzioni'), segno_stato=riga(c, 'segnoStato').replace('\\n', '\n'), spiegatore_sys=riga(m, 'spiegatoreSystem'), autore_sys=riga(m, 'autoreSystem'), porta_sys=riga(m, 'portaSystem'),
             spiega=segni(blocco(m, 'static func spiega(')), racconta=segni(blocco(m, 'static func racconta(')).replace('{{esempio}}', blocco(m, 'let esempio')),
             porta_cerca=segni(blocco(m, 'static func portaCerca(')), porta_conferma=segni(blocco(m, 'static func portaConferma(')), porta_insieme=segni(blocco(m, 'static func portaInsieme(')), porta_saputa=segni(blocco(m, 'static func portaSaputa(')))
    I['azioni'] = re.findall(r'^- ([a-z_]+)(?=: )', I['chat'].split('QUELLE CHE SI CONFONDONO')[0], re.M)
    attesi = dict(spiega={'domanda', 'fonti'}, racconta={'domanda', 'fonti', 'catena'}, porta_cerca={'affermazione', 'fonti'}, porta_conferma={'affermazione', 'frase'}, porta_insieme={'affermazione', 'fonti'}, porta_saputa={'affermazione'})
    for k, v in attesi.items(): assert set(re.findall(r'\{\{(\w+)\}\}', I[k])) == v and '\\(' not in I[k], f'{k}: l\'app e\' cambiata, da guardare a mano'
    assert len(I['azioni']) > 20; I['da'] = {x.name: hashlib.sha256(x.read_bytes()).hexdigest() for x in f.values()}
    out = Path(__file__).parent / 'istruzioni.json'; json.dump(I, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('scritto', out, '-', len(I['azioni']), 'azioni:', ', '.join(I['azioni']))
