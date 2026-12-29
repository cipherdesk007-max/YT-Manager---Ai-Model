"""Rifa' addestra_colab.ipynb da addestra.py + le impostazioni qui sotto. Solo libreria standard.
  python3 crea_quaderno.py [versione dei dati, di solito v1]
Si rifiuta se la raccolta non passa controlla_dati.py: un quaderno pubblicato usa solo dati controllati."""
import ast, json, sys
from pathlib import Path
sys.dont_write_bytecode = True; qui = Path(__file__).resolve().parent; sys.path.insert(0, str(qui.parent)); import controlla_dati as C
V = sys.argv[1] if len(sys.argv) > 1 else 'v1'; cart = qui.parent / 'dati' / V; err, _ = C.controlla(cart, qui.parent / 'esami/impronte.json')
if err: sys.exit('Quaderno non creato: prima si sistemano i dati.')
S = json.load(open(cart / 'scheda.json')); LIB = {'transformers': '5.24.1', 'peft': '0.22.0', 'accelerate': '1.16.0', 'safetensors': '0.8.0'}
FISSE = dict(
    MODELLO=dict(nome='Qwen/Qwen3.5-4B', revisione='851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a'),
    PESI={'model.safetensors-00001-of-00002.safetensors': '26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61', 'model.safetensors-00002-of-00002.safetensors': 'cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188'},
    DATI=dict(versione=V, file={n: [S['indirizzi'][n], S['impronte'][n]] for n in ('train.jsonl', 'dev.jsonl')}),
    # come il 27/12: 2 passate, rango 16, ultimi 16 strati, gruppi da 4, due controlli (passi 38 e 76)
    IMPOSTAZIONI=dict(seme=0, passate=2, velocita=1e-4, rango=16, strati=16, gruppo=4, controlli=2, salva_ogni=19, quattro_bit=True),
    # llama.cpp b12397: le versioni piu' nuove (provata b13792) uniscono due pezzi e l'adattatore non entra piu' nei file Q4 gia' in giro
    LLAMACPP=['b12397', 'e9641756539dffad314368098c78ee9c70d80b4e'],
    BASE_MLX=dict(nome='mlx-community/Qwen3.5-4B-MLX-4bit', revisione='32f3e8ecf65426fc3306969496342d504bfa13f3'))
celle = []
def testo(t): celle.append(dict(cell_type='markdown', metadata={}, source=t.strip().splitlines(True)))
def codice(t, **m): celle.append(dict(cell_type='code', metadata=dict(cellView='form', **m), execution_count=None, outputs=[], source=t.strip().splitlines(True)))

testo(f"""
# Riprendere l'addestramento di YT Manager AI

Questa pagina insegna al nostro modello usando un computer con scheda grafica che Google presta gratis. **Non serve saper programmare.**

**Che cosa fare**
1. In alto: **Runtime → Cambia tipo di runtime → T4 GPU → Salva**. (Di solito è già scelto.)
2. In alto: **Runtime → Esegui tutto**. Se Google avvisa che la pagina non è sua, premi **Esegui comunque**.
3. Lascia la pagina aperta e il computer acceso. Passaci ogni tanto: Google può chiedere se ci sei.
4. Alla fine il browser scarica **un file .zip**. Tienilo: è il risultato.

**Se la sessione cade**: riapri la pagina e premi di nuovo **Esegui tutto**. Con Google Drive riparte da sola da dove era. Senza Drive riparte dal file scaricato a metà (vedi il passo 1), oppure da capo.

**Quanto dura**: su questa scheda non è stato ancora misurato. Dopo i primi 10 passi la pagina scrive quanti minuti mancano. Su un computer senza scheda grafica, il 27 dicembre, erano servite 2 ore e 13 minuti.

**Che cosa NON fa**: non cambia l'app, non pubblica niente, non chiede password né pagamenti. Il modello che esce è **da provare**: finché non vince la gara, nell'app resta quello di partenza.

Dati usati: raccolta **{V}** ({S['righe']['train']} esempi per imparare, {S['righe']['dev']} per controllare).
""")
codice('''
#@title 1. Le tue scelte (vanno bene anche così) { display-mode: "form" }
#@markdown **Google Drive**: se lo accendi, i salvataggi vanno nella cartella `YT-Manager-addestramento` del tuo Drive (fino a 1,5 GB, contando il cestino di Drive) e, se la sessione cade, si riparte da soli. Google ti chiederà il permesso di usare tutto il tuo Drive: se non ti va, lascialo spento.
usa_google_drive = False  #@param {type:"boolean"}
#@markdown **Riparto da un salvataggio scaricato**: accendilo solo se una sessione è caduta e hai il file `ripresa.pt` sul computer.
riparto_da_un_file = False  #@param {type:"boolean"}
#@markdown **Anche il modello intero**: oltre all'aggiunta (circa 100 MB) prepara il modello completo per computer e per iPhone. Sono altri 6 GB circa e molto tempo in più: di solito non serve.
anche_modello_intero = False  #@param {type:"boolean"}
print("Scelte lette.")
''')
codice(f'''
#@title 2. Preparo il computer (qualche minuto) {{ display-mode: "form" }}
import subprocess, sys
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", {', '.join(json.dumps(k + '==' + v) for k, v in LIB.items())}], capture_output=True, text=True)
assert r.returncode == 0, "Non riesco a installare i programmi: " + r.stderr[-800:]
print("Programmi pronti.")
''')
motore = (qui / 'addestra.py').read_text(encoding='utf-8'); mlx = (qui / 'fondi_mlx.py').read_text(encoding='utf-8')
codice('%%writefile /content/addestra.py\n' + motore); codice('%%writefile /content/fondi_mlx.py\n' + mlx)
codice(f'''
#@title 3. Controllo la scheda grafica e prendo modello e dati {{ display-mode: "form" }}
import json, os, sys, time, shutil
from pathlib import Path
sys.path.insert(0, "/content"); import addestra as A
F = json.loads({json.dumps(json.dumps(FISSE))})
SCHEDA_GPU = A.controlla_gpu()
LAVORO = Path("/content/lavoro"); LAVORO.mkdir(exist_ok=True); POSTO = LAVORO
if usa_google_drive:
    from google.colab import drive
    try: drive.mount("/content/drive"); POSTO = Path("/content/drive/MyDrive/YT-Manager-addestramento"); POSTO.mkdir(exist_ok=True)
    except Exception as e: usa_google_drive = False; POSTO = LAVORO; print("Drive non concesso: vado avanti senza.", e)
STATO = POSTO / ("ripresa-" + F["DATI"]["versione"] + ".pt")
if riparto_da_un_file and not STATO.exists():
    from google.colab import files
    print("Scegli il file ripresa.pt scaricato l'altra volta:"); os.chdir("/content"); su = files.upload(); assert len(su) == 1, "Serve un file solo."
    shutil.move("/content/" + next(iter(su)), STATO)
DATI = A.prendi_dati(LAVORO / "dati", {{k: tuple(v) for k, v in F["DATI"]["file"].items()}})
MODELLO = A.prendi_modello(F["MODELLO"]["nome"], F["MODELLO"]["revisione"], F["PESI"], "/content/modello")
print("Riprendo il lavoro lasciato a metà." if STATO.exists() else "Tutto pronto, si comincia da capo.")
''')
codice('''
#@title 4. Addestro (la parte lunga: lascia la pagina aperta) { display-mode: "form" }
A.libera(globals().get("ESITO")); ESITO = None   # se premi di nuovo "Esegui tutto", il modello di prima esce dalla memoria
gia_scaricato = False
def salvato(passo, passi):
    """Senza Drive, a metà strada scarica un salvataggio: se la sessione cade non si perde tutto."""
    global gia_scaricato
    if usa_google_drive or gia_scaricato or passo * 2 < passi or passo == passi: return
    gia_scaricato = True
    try:
        from google.colab import files
        shutil.copy(STATO, "/content/ripresa.pt"); files.download("/content/ripresa.pt"); print("Scaricato ripresa.pt: serve solo se la sessione cade.")
    except Exception as e: print("Non sono riuscito a scaricare il salvataggio di mezzo:", e)
ESITO = A.addestra(MODELLO, DATI, STATO, LAVORO, F["IMPOSTAZIONI"], SCHEDA_GPU, dict(dati=F["DATI"], modello=F["MODELLO"]), a_ogni_salvataggio=salvato)
print(f"Fatto: errore sugli esempi di controllo da {ESITO['dev_base']:.3f} a {ESITO['dev_migliorato']:.3f} (più basso è meglio, ma non basta per dire che è migliore).")
''')
codice('''
#@title 5. Stesse domande a base e migliorato { display-mode: "form" }
CONFRONTO = A.confronta(ESITO["modello"], ESITO["tok"], A.leggi(DATI / "dev.jsonl"))
json.dump(CONFRONTO, open(LAVORO / "prova-dev.json", "w"), ensure_ascii=False, indent=1)
''')
codice('''
#@title 6. Preparo i formati per computer (llama.cpp) e per iPhone e Mac (MLX) { display-mode: "form" }
A.libera(ESITO)
AD = LAVORO / "adattatore"; FORMATI = {"peft": "fatto"}
def prova(nome, f):
    """Un formato che non riesce non fa perdere il resto: si scrive nella scheda."""
    try: f(); FORMATI[nome] = "fatto"
    except Exception as e: FORMATI[nome] = "non riuscito: " + str(e)[-300:]
    print(nome, "->", FORMATI[nome])
def per_llama():
    A.adattatore_gguf(A.prendi_llamacpp("/content/llama.cpp", *F["LLAMACPP"]), AD, MODELLO, LAVORO / "adattatore.gguf")
prova("llama.cpp, aggiunta", per_llama); prova("MLX, aggiunta", lambda: A.adattatore_mlx(AD, LAVORO / "adattatore-mlx", F["BASE_MLX"], "prova"))
if anche_modello_intero:
    I = LAVORO / "intero"; I.mkdir(exist_ok=True)
    def intero_llama():
        fusa = A.fondi(MODELLO, AD, "/content/fusa"); A.intero_gguf(A.prendi_llamacpp("/content/llama.cpp", *F["LLAMACPP"]), fusa, I / "yt-manager-prova-Q4_K_M.gguf"); shutil.rmtree(fusa)
    def intero_mlx():
        from huggingface_hub import snapshot_download
        b = snapshot_download(F["BASE_MLX"]["nome"], revision=F["BASE_MLX"]["revisione"], local_dir="/content/base-mlx", token=False)
        A.comando(sys.executable, "-m", "venv", "/content/mlxenv"); A.comando("/content/mlxenv/bin/pip", "install", "-q", "mlx[cpu]==0.32.2")
        print(A.comando("/content/mlxenv/bin/python", "/content/fondi_mlx.py", b, MODELLO, AD, I / "mlx-4bit")[-600:])
    prova("llama.cpp, intero", intero_llama); prova("MLX, intero", intero_mlx)
''')
codice(f'''
#@title 7. Un file solo da tenere {{ display-mode: "form" }}
import importlib.metadata as im
quando = time.strftime("%Y%m%d-%H%M", time.gmtime()); d = ESITO
SCHEDA = dict(id="prova-" + quando, nome="YT Manager AI, prova " + quando, genitore="base-1.0", base=F["MODELLO"]["nome"] + "@" + F["MODELLO"]["revisione"], dati=F["DATI"]["versione"], impronte_dati={{k: v[1] for k, v in F["DATI"]["file"].items()}},
    passo=d["passo"], passi=d["passi"], impostazioni=F["IMPOSTAZIONI"], precisione=d["precisione"], scheda_grafica=SCHEDA_GPU, dev=dict(base=d["dev_base"], migliorato=d["dev_migliorato"]), controllo=CONFRONTO["tabella"], formati=FORMATI,
    librerie={{n: im.version(n) for n in ["torch", {', '.join(json.dumps(k) for k in LIB)}]}}, llamacpp=F["LLAMACPP"][0], licenza="Apache 2.0 (base Qwen3.5-4B, modificata). Esempi scritti da Qwen3.6-35B-A3B su frasi di Wikipedia in italiano, CC BY-SA 4.0.",
    esito="non misurato: la gara non è ancora stata fatta")
ZIP = A.pacchetto(LAVORO, Path("/content") / ("yt-manager-" + SCHEDA["id"] + ".zip"), SCHEDA, [(MODELLO / "LICENSE", "LICENZA-Qwen3.5-4B.txt")])
if usa_google_drive: shutil.copy(ZIP, POSTO); print("Copiato anche nel tuo Drive, cartella YT-Manager-addestramento.")
try:
    from google.colab import files
    files.download(str(ZIP))
except Exception as e: print("Se il download non parte: icona della cartella a sinistra, tasto destro su", ZIP.name, "-> Scarica.", e)
print("FINITO. Ora puoi chiudere: Runtime -> Disconnetti ed elimina runtime.")
''')
for i, c in enumerate(celle):
    c['id'] = f'c{i}'; s = ''.join(c['source'])
    if c['cell_type'] == 'code': ast.parse(s.split('\n', 1)[1] if s.startswith('%%writefile') else s)
nb = dict(cells=celle, metadata=dict(accelerator='GPU', colab=dict(gpuType='T4', provenance=[], name='addestra_colab.ipynb'), kernelspec=dict(name='python3', display_name='Python 3'), language_info=dict(name='python')), nbformat=4, nbformat_minor=5)
json.dump(nb, open(qui / 'addestra_colab.ipynb', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('scritto', qui / 'addestra_colab.ipynb', len(celle), 'celle')
