"""Prova del motore SENZA scheda grafica: un modello minuscolo con pesi a caso, stessa forma di Qwen3.5 (testo, immagini, strati lineari e pieni).
Non dice niente sulla bravura: controlla che ogni pezzo giri, che la ripresa dia lo stesso risultato e che le conversioni non perdano numeri.
  python prova_motore.py CARTELLA_SCHEDE_QWEN CARTELLA_VUOTA [CARTELLA_LLAMACPP]     (servono torch, transformers, peft)"""
import json, os, sys, shutil
from pathlib import Path
sys.dont_write_bytecode = True; qui = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(qui / 'quaderno'))
import torch, addestra as A
from transformers import AutoConfig, AutoModelForCausalLM, Qwen3_5ForConditionalGeneration
torch.set_num_threads(2); schede, W = Path(sys.argv[1]), Path(sys.argv[2]); W.mkdir(parents=True, exist_ok=True)
def bene(n, v): print('BENE ' if v else 'MALE ', n, flush=True); assert v, n

# modello minuscolo
c = AutoConfig.from_pretrained(schede); t = c.text_config; v = c.vision_config
t.hidden_size, t.intermediate_size, t.num_hidden_layers, t.num_attention_heads, t.num_key_value_heads, t.head_dim = 64, 128, 4, 4, 2, 16
t.layer_types = ['linear_attention', 'linear_attention', 'linear_attention', 'full_attention']; t.linear_num_key_heads, t.linear_num_value_heads, t.linear_key_head_dim, t.linear_value_head_dim = 2, 4, 16, 16
t.rope_parameters = dict(t.rope_parameters, mrope_section=[1, 1, 0]); v.depth, v.hidden_size, v.intermediate_size, v.num_heads, v.out_hidden_size = 1, 32, 64, 2, 64
torch.manual_seed(1); B = W / 'base'; Qwen3_5ForConditionalGeneration(c).to(torch.bfloat16).save_pretrained(B)
for f in ('tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja', 'vocab.json', 'merges.txt'): shutil.copy(schede / f, B)

(B / 'LICENSE').write_text('prova')

# pochi esempi veri, uno per lavoro
D = W / 'dati'; D.mkdir(exist_ok=True)
for n, q in (('train', 14), ('dev', 6)):
    R, visti = [], {}
    for r in sorted(A.leggi(qui / f'dati/v1/{n}.jsonl'), key=lambda r: len(str(r['messages']))):
        if visti.setdefault(r['task'], 0) < 3: visti[r['task']] += 1; R.append(r)
    (D / f'{n}.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in R[:q]))
imp = dict(seme=0, passate=2, velocita=1e-3, rango=4, strati=2, gruppo=2, controlli=2, salva_ogni=3, quattro_bit=True); gpu = dict(precisione='bfloat16', dispositivo='cpu'); ch = dict(dati=dict(v='prova'), modello=dict(nome='minuscolo', revisione='x'))

r = A.leggi(D / 'dev.jsonl')[0]; from transformers import AutoTokenizer; tok = AutoTokenizer.from_pretrained(B); f, k = A.codifica(tok, r['messages'])
bene('si impara solo la risposta', tok.decode(f[k:]).strip().startswith(r['messages'][-1]['content'][:8]) and r['messages'][1]['content'][-20:] in tok.decode(f[:k]))
X = A.addestra(B, D, W / 'a/ripresa.pt', W / 'a', imp, gpu, ch)
bene('dopo l\'addestramento l\'errore scende', X['dev_migliorato'] < X['dev_base'])
bene('si ferma a meta\'', A.addestra(B, D, W / 'b/ripresa.pt', W / 'b', imp, gpu, ch, fermati_a=8) is None)
Y = A.addestra(B, D, W / 'b/ripresa.pt', W / 'b', imp, gpu, ch); from safetensors.torch import load_file
a, b = (load_file(W / z / 'adattatore/adapter_model.safetensors') for z in 'ab')
bene('interrotto e ripreso = mai interrotto, numero per numero', a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)); bene('il registro racconta la ripresa', 'riprendo dal passo 7' in (W / 'b/addestramento.log').read_text())
try: A.addestra(B, D, W / 'b/ripresa.pt', W / 'b', dict(imp, velocita=9), gpu, ch); ok = False
except SystemExit: ok = True
bene('non riprende un lavoro diverso', ok)
bene('solo gli ultimi strati', {int(k.split('.layers.')[1].split('.')[0]) for k in a} == {2, 3})
P = A.confronta(X['modello'], X['tok'], A.leggi(D / 'dev.jsonl'), 6); json.dump(P, open(W / 'a/prova-dev.json', 'w')); bene('base e migliorato rispondono', len(P['risposte']) == 6)

# fusione: i pesi fusi devono dare le stesse uscite di base + adattatore (qui senza 4 bit)
F = A.fondi(B, X['adattatore'], W / 'fuso'); from peft import PeftModel; ids = torch.tensor([f[:60]])
with torch.no_grad():
    base = AutoModelForCausalLM.from_pretrained(B, dtype=torch.float32); u0 = base(ids).logits; u1 = PeftModel.from_pretrained(base, X['adattatore'])(ids).logits; u2 = AutoModelForCausalLM.from_pretrained(F, dtype=torch.float32)(ids).logits
print('spostamento dovuto all\'adattatore', (u1 - u0).abs().max().item(), 'differenza fra fuso e adattatore', (u1 - u2).abs().max().item()); bene('fuso = base + adattatore', (u1 - u2).abs().max() < 0.05 * (u1 - u0).abs().max())
M = A.adattatore_mlx(X['adattatore'], W / 'a/adattatore-mlx', dict(nome='minuscolo', revisione='x'), 'prova'); m = load_file(M / 'adapters.safetensors'); bene('formato MLX: stessi pezzi, girati', len(m) == len(a) and all(m[k].shape[1 if k.endswith('_a') else 0] == 4 for k in m) and json.load(open(M / 'canaliai.json'))['base'] == 'minuscolo')
if len(sys.argv) > 3: bene('adattatore per llama.cpp', A.adattatore_gguf(sys.argv[3], X['adattatore'], B, W / 'a/adattatore.gguf').stat().st_size > 1000)
if len(sys.argv) > 3:
    A.comando(sys.executable, Path(sys.argv[3]) / 'convert_hf_to_gguf.py', F, '--outtype', 'f16', '--outfile', W / 'fuso.gguf', env=dict(os.environ, PYTHONPATH=str(Path(sys.argv[3]) / 'gguf-py'))); bene('modello fuso per llama.cpp', True)
Z = A.pacchetto(W / 'a', W / 'pacchetto.zip', dict(id='prova', nome='prova', genitore='minuscolo', dati='prova', passo=X['passo'])); import zipfile, hashlib
with zipfile.ZipFile(Z) as z: bene('impronte del pacchetto', all(hashlib.sha256(z.read(l.split('  ')[1])).hexdigest() == l.split('  ')[0] for l in z.read('IMPRONTE.txt').decode().splitlines())); print(z.namelist())
g = A.giudica; bene('giudice', [g('porta4', 'SÌ', 'SÌ.'), g('porta4', 'NO', 'NON LO DICE'), g('porta3', '0', '4'), g('porta3', '3', '2'), g('chat_si', '{"reply":"a","action":{"name":"x"}}', 'Ecco {"reply":"b","action":{"name":"x"}}'), g('chat_no', '{"reply":"a","action":null}', 'no'), g('autore', 'a', 'a')] == [1, 1, 0, 1, 1, 0, None])
print('TUTTE LE PROVE PASSATE')
