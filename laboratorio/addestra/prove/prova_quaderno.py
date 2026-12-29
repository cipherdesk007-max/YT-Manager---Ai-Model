"""Esegue TUTTE le celle del quaderno, in fila, senza scheda grafica: modello minuscolo a caso (fatto da prova_motore.py), Colab finto, pochi passi.
Cambia solo: la cartella /content, il controllo della scheda, lo scaricamento del modello e di llama.cpp, il numero di passi. I dati li scarica davvero.
  python prova_quaderno.py CARTELLA_DI_prova_motore CARTELLA_VUOTA CARTELLA_LLAMACPP"""
import json, os, sys, types, shutil, hashlib, zipfile
from pathlib import Path
sys.dont_write_bytecode = True; PM, W, LC = (Path(x).resolve() for x in sys.argv[1:4]); shutil.rmtree(W, ignore_errors=True); W.mkdir(parents=True); qui = Path(__file__).resolve().parents[1]
import importlib.machinery as im_
giu = []; colab = types.ModuleType('google.colab'); colab.__spec__ = im_.ModuleSpec('google.colab', None); colab.files = types.SimpleNamespace(download=giu.append, upload=dict); colab.drive = types.SimpleNamespace(mount=lambda p: Path(p, 'MyDrive').mkdir(parents=True, exist_ok=True)); sys.modules['google.colab'] = colab
def gira(drive, cade=None):
    G = {'__name__': '__main__'}
    for i, c in enumerate(json.load(open(qui / 'quaderno/addestra_colab.ipynb'))['cells']):
        s = ''.join(c['source'])
        if c['cell_type'] != 'code': continue
        s = s.replace('/content', str(W))
        if s.startswith('%%writefile'): t, s = s.split('\n', 1); Path(t.split()[1]).write_text(s); continue
        if drive: s = s.replace('usa_google_drive = False', 'usa_google_drive = True')
        if '#@title 3.' in s:
            sys.path.insert(0, str(W)); import addestra as A
            A.controlla_gpu = lambda: dict(scheda='finta', precisione='bfloat16', dispositivo='cpu'); A.prendi_modello = lambda *a: PM / 'base'; A.prendi_llamacpp = lambda *a: LC; vero = A.confronta.__wrapped__ if hasattr(A.confronta, '__wrapped__') else A.confronta
            def corto(m, t, r): return vero(m, t, r[:3], 5)
            corto.__wrapped__ = vero; A.confronta = corto
        if '#@title 4.' in s:
            if not hasattr(A, 'tutto'): A.tutto = A.leggi; A.leggi = lambda f: sorted(A.tutto(f), key=lambda r: len(str(r['messages'])))[:12 if 'train' in str(f) else 3]   # solo i piu' corti: qui si provano le celle, non il modello
            G['F']['IMPOSTAZIONI'].update(passate=2, controlli=2, salva_ogni=1, strati=2)   # 6 passi
            if cade: s = s.replace('a_ogni_salvataggio=salvato)', f'a_ogni_salvataggio=salvato, fermati_a={cade})')
        try: exec(compile(s, f'cella {i}', 'exec'), G)
        except TypeError:
            if cade: print(f'--- sessione caduta al passo {cade} (finta)'); return
            raise
    return G
gira(True, 4); G = gira(True); assert 'riprendo dal passo 4' in (W / 'lavoro/addestramento.log').read_text(); print('BENE  con Drive riparte da sola')
z = zipfile.ZipFile(G['ZIP']); assert all(hashlib.sha256(z.read(l.split('  ')[1])).hexdigest() == l.split('  ')[0] for l in z.read('IMPRONTE.txt').decode().splitlines()); print(json.dumps(json.loads(z.read('scheda.json')), ensure_ascii=False)[:1500]); assert all(v == 'fatto' for v in G['FORMATI'].values()), G['FORMATI']
assert str(G['ZIP']) in giu; giu.clear(); shutil.rmtree(W / 'drive'); shutil.rmtree(W / 'lavoro'); gira(False); assert [Path(x).name for x in giu][0] == 'ripresa.pt' and len(giu) == 2; print('BENE  senza Drive scarica il salvataggio di mezzo e lo zip'); print('QUADERNO: TUTTE LE CELLE GIRANO')
