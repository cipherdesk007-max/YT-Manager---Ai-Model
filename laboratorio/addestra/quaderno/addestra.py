"""Il motore del quaderno. Parte da training/fatti/allena.py (27/12) e aggiunge: scheda grafica, ripresa da sola, confronto base/migliorato, conversioni, pacchetto.
Il quaderno Colab lo contiene uguale: si cambia QUI e poi si rifa' il quaderno con crea_quaderno.py."""
import gc, hashlib, json, math, os, random, re, shutil, struct, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path

PEZZI = {'q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj', 'in_proj_qkv', 'in_proj_z', 'out_proj'}
VERSIONE_FORMATO = 1


def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as x:
        while b := x.read(1 << 24): h.update(b)
    return h.hexdigest()


class Registro:
    """Scrive a schermo e nel file, nello stesso formato di addestramento.log del 27/12."""
    def __init__(s, f): s.f = Path(f); s.f.parent.mkdir(parents=True, exist_ok=True)
    def __call__(s, *x):
        r = ' '.join([time.strftime('[%H:%M:%S]'), *map(str, x)]); print(r, flush=True)
        with open(s.f, 'a', encoding='utf-8') as o: o.write(r + '\n')
    def testo(s): return s.f.read_text(encoding='utf-8') if s.f.exists() else ''


# ---------------------------------------------------------------- 1. controlli e scaricamenti
def libera(esito=None):
    """Toglie dalla memoria il modello di prima. Due modelli insieme (circa 16 GB) in una T4 non ci stanno: succederebbe premendo di nuovo "Esegui tutto"."""
    if isinstance(esito, dict): esito.pop('modello', None); esito.pop('tok', None)
    for n in ('last_traceback', 'last_value', 'last_type', 'last_exc'):
        if hasattr(sys, n): setattr(sys, n, None)      # un errore di prima tiene in vita tutto quello che c'era
    gc.collect()
    try: import torch
    except ImportError: return
    if torch.cuda.is_available(): torch.cuda.empty_cache()


def controlla_gpu(minimo=14):
    import torch
    if not torch.cuda.is_available():
        raise SystemExit("\nQUI NON C'E' LA SCHEDA GRAFICA (GPU).\nDal menu in alto: Runtime -> Cambia tipo di runtime -> T4 GPU -> Salva. Poi di nuovo Runtime -> Esegui tutto.\n"
                         "Se Colab dice che non ce ne sono, oggi le ha finite o hai superato il limite gratuito: riprova fra qualche ora. Non serve pagare.")
    p = torch.cuda.get_device_properties(0); gb = p.total_memory / 2**30; nativo = torch.cuda.is_bf16_supported(including_emulation=False)
    print(f'Scheda trovata: {p.name}, {gb:.1f} GB di memoria.')
    if gb < minimo: raise SystemExit(f'Questa scheda ha solo {gb:.1f} GB: ne servono almeno {minimo}. Scegli T4 GPU.')
    return dict(scheda=p.name, memoria_gb=round(gb, 1), precisione='bfloat16' if nativo else 'float16')


def prendi_dati(dove, voci):
    """voci: {nome file: (indirizzo a revisione fissa, impronta)}. Se l'impronta non torna si ferma: niente dati diversi da quelli controllati."""
    dove = Path(dove); dove.mkdir(parents=True, exist_ok=True)
    for nome, (url, imp) in voci.items():
        f = dove / nome
        if not (f.exists() and sha(f) == imp):
            urllib.request.urlretrieve(url, str(f) + '.tmp'); Path(str(f) + '.tmp').replace(f)
        if sha(f) != imp: raise SystemExit(f'{nome}: il file scaricato non e\' quello controllato (impronta diversa). Mi fermo.')
        print(f'{nome}: impronta giusta')
    return dove


def prendi_modello(nome, revisione, impronte, dove):
    from huggingface_hub import snapshot_download
    d = Path(snapshot_download(nome, revision=revisione, local_dir=dove, token=False, allow_patterns=['*.json', '*.jinja', '*.txt', '*.safetensors', 'LICENSE']))
    for f, imp in impronte.items():
        if sha(d / f) != imp: raise SystemExit(f'{f}: impronta diversa da quella attesa. Cancella la cartella {d} e riprova.')
    print(f'Modello di partenza: {nome}, revisione {revisione[:8]}, impronte giuste.'); return d


# ---------------------------------------------------------------- 2. modello ed esempi
def codifica(tok, m):
    """Rende (gettoni, dove comincia la risposta): si impara solo la risposta, la richiesta e' coperta."""
    kw = dict(tokenize=False, enable_thinking=False); ids = lambda t: tok(t, add_special_tokens=False).input_ids
    p = ids(tok.apply_chat_template(m[:-1], add_generation_prompt=True, **kw)); f = ids(tok.apply_chat_template(m, **kw)); k = 0
    while k < min(len(p), len(f)) and p[k] == f[k]: k += 1
    assert 0 < k < len(f), 'risposta vuota'
    return f, k


def leggi(f): return [json.loads(l) for l in open(f, encoding='utf-8') if l.strip()]


def quattro_bit_simulati(model, bits=4, group=64):
    """Arrotonda i pesi come fa l'app (gruppi da 64, 4 bit), restando in memoria a 16 bit: l'adattatore impara sopra i pesi che trovera' davvero.
    Stesso calcolo di training/fatti/gen.py."""
    import torch
    n = 0; emb = getattr(model.get_input_embeddings(), 'weight', None)
    with torch.no_grad():
        for m in model.modules():
            if not isinstance(m, (torch.nn.Linear, torch.nn.Embedding)) or isinstance(m, torch.nn.Linear) and m.weight is emb: continue
            w = m.weight.data
            if w.shape[-1] % group: continue
            for r in range(0, w.shape[0], 2048):
                x = w[r:r + 2048].float(); s = x.shape; x = x.reshape(s[0], -1, group); mn, mx = x.amin(-1, keepdim=True), x.amax(-1, keepdim=True); nb = 2**bits - 1
                sc = torch.clamp((mx - mn) / nb, min=1e-7); lato = mn.abs() > mx.abs(); sc = torch.where(lato, sc, -sc); bordo = torch.where(lato, mn, mx); q0 = torch.round(bordo / sc)
                sc = torch.where(q0 != 0, bordo / torch.where(q0 == 0, torch.ones_like(q0), q0), sc); base = torch.where(q0 == 0, torch.zeros_like(bordo), bordo)
                w[r:r + 2048] = (torch.clamp(torch.round((x - base) / sc), 0, nb) * sc + base).reshape(s).to(w.dtype)
            n += 1
    return n


def prepara(cart_modello, imp, precisione, dispositivo):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(imp['seme']); tok = AutoTokenizer.from_pretrained(cart_modello)
    m = AutoModelForCausalLM.from_pretrained(cart_modello, dtype=getattr(torch, precisione), device_map={'': dispositivo}); m.config.use_cache = False
    if imp['quattro_bit']: print('strati arrotondati a 4 bit simulati:', quattro_bit_simulati(m))
    ci = {n.split('.')[-1] for n, x in m.named_modules() if isinstance(x, torch.nn.Linear)}; tot = m.config.num_hidden_layers; s = min(imp['strati'] or tot, tot)
    m = get_peft_model(m, LoraConfig(r=imp['rango'], lora_alpha=2 * imp['rango'], lora_dropout=0.0, task_type='CAUSAL_LM', target_modules=sorted(PEZZI & ci), layers_to_transform=list(range(tot - s, tot)), layers_pattern='layers'))
    for p in m.parameters():
        if p.requires_grad: p.data = p.data.float()
    m.gradient_checkpointing_enable(gradient_checkpointing_kwargs=dict(use_reentrant=False)); return m, tok


def perdita(m, f, k):
    import torch
    d = next(m.parameters()).device; ids = torch.tensor([f], device=d); pos = torch.arange(k - 1, len(f) - 1, device=d)
    return torch.nn.functional.cross_entropy(m(input_ids=ids, logits_to_keep=pos, use_cache=False).logits[0].float(), ids[0, k:])


def misura_dev(m, dev):
    import torch
    per = {}; m.eval()
    with torch.no_grad():
        for t, f, k in dev: per.setdefault(t, []).append(perdita(m, f, k).item())
    m.train(); v = [x for l in per.values() for x in l]; return sum(v) / len(v), {t: round(sum(l) / len(l), 3) for t, l in per.items()}


# ---------------------------------------------------------------- 3. addestramento, con ripresa
def scrivi_stato(f, d):
    import torch
    f = Path(f); f.parent.mkdir(parents=True, exist_ok=True); t = Path(str(f) + '.tmp'); torch.save(d, t); t.replace(f)   # o tutto o niente: se cade a meta' resta quello di prima


def firma(imp, dati, modello):
    """Che cosa si sta facendo: si riprende solo se e' identico."""
    return hashlib.sha256(json.dumps([VERSIONE_FORMATO, {k: imp[k] for k in sorted(imp) if k not in ('salva_ogni',)}, dati, modello], sort_keys=True).encode()).hexdigest()[:16]


def carica_modello_provato(cart_modello, imp, gpu, dev_righe, log):
    """Se a mezza precisione (T4) il modello di partenza da' numeri impossibili, si ricarica nell'altro formato, piu' lento ma sicuro."""
    import torch
    disp = gpu.get('dispositivo', 0)
    for prec in dict.fromkeys([gpu['precisione'], 'bfloat16']):
        m, tok = prepara(cart_modello, imp, prec, disp); dev = [(r['task'],) + codifica(tok, r['messages']) for r in dev_righe]; v, per = misura_dev(m, dev)
        if math.isfinite(v): return m, tok, dev, v, per, prec
        log(f'con {prec} i numeri non tornano: riprovo in un altro formato'); del m; gc.collect(); torch.cuda.empty_cache() if torch.cuda.is_available() else None
    raise SystemExit('Il modello di partenza non da\' numeri validi in nessun formato: mi fermo, meglio nessun risultato che uno sbagliato.')


def addestra(cart_modello, cart_dati, stato, lavoro, imp, gpu, chiavi, a_ogni_salvataggio=None, fermati_a=None):
    """imp: seme, passate, velocita, rango, strati, gruppo, controlli, salva_ogni, quattro_bit. chiavi: dict(dati=..., modello=...) con versioni e impronte.
    fermati_a: solo per le prove, finge che la sessione cada a quel passo."""
    import torch
    lavoro, stato = Path(lavoro), Path(stato); log = Registro(lavoro / 'addestramento.log'); fir = firma(imp, chiavi['dati'], chiavi['modello']); rip = None
    if stato.exists():
        rip = torch.load(stato, weights_only=True, map_location='cpu')
        if rip['firma'] != fir: raise SystemExit(f'In {stato} c\'e\' un addestramento a meta\' fatto con impostazioni o dati diversi. Rimetti quelli di prima oppure sposta quel file, poi riprova.')
        log.f.write_text(rip['registro'], encoding='utf-8')
    m, tok, dev, v0, per0, prec = carica_modello_provato(cart_modello, imp, gpu, leggi(Path(cart_dati) / 'dev.jsonl'), log)
    train = [(r['task'],) + codifica(tok, r['messages']) for r in leggi(Path(cart_dati) / 'train.jsonl')]
    P = [p for p in m.parameters() if p.requires_grad]; totale = math.ceil(len(train) * imp['passate']); passi = max(1, totale // imp['gruppo'])
    opt = torch.optim.AdamW(P, lr=imp['velocita'], weight_decay=0.0)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / max(1, passi // 12)) * max(0.05, 0.5 * (1 + math.cos(math.pi * s / passi))))
    scala = torch.amp.GradScaler('cuda', enabled=prec == 'float16' and torch.cuda.is_available(), init_scale=2.0**12)
    storia, migliore, passo, saltati = [], None, 0, 0
    if rip:
        for p, v in zip(P, rip['pesi']): p.data.copy_(v)
        opt.load_state_dict(rip['opt']); sch.load_state_dict(rip['sch']); scala.load_state_dict(rip['scala']) if rip['scala'] else None
        passo, storia, migliore, saltati = rip['passo'], json.loads(rip['storia']), rip['migliore'], rip['saltati']; log(f'riprendo dal passo {passo}')
    else:
        log(f'{len(train)} train, {len(dev)} dev, {sum(len(x[1]) for x in train)} token per passata, il piu lungo {max(len(x[1]) for x in train)}'); log(f'dev iniziale {v0:.3f} {per0}')
        storia.append(dict(passo=0, dev=v0, per_lavoro=per0))
    ordine, e = [], 0
    while len(ordine) < totale: o = list(range(len(train))); random.Random(imp['seme'] + e).shuffle(o); ordine += o; e += 1
    segni = {round(passi * (i + 1) / imp['controlli']) for i in range(imp['controlli'])}; m.train(); t0, s0, corsa = time.time(), passo, list(rip['corsa']) if rip else []
    def salva(): scrivi_stato(stato, dict(firma=fir, passo=passo, pesi=[p.data.cpu() for p in P], opt=opt.state_dict(), sch=sch.state_dict(), scala=scala.state_dict(), storia=json.dumps(storia), migliore=migliore, saltati=saltati, corsa=corsa, registro=log.testo()))
    while passo < passi:
        for i in ordine[passo * imp['gruppo']:(passo + 1) * imp['gruppo']]:
            l = perdita(m, *train[i][1:]); scala.scale(l / imp['gruppo']).backward(); corsa.append(l.item())
        if not math.isfinite(sum(corsa)): raise SystemExit('La misura e\' diventata impossibile (numeri infiniti): mi fermo. L\'ultimo salvataggio buono resta.')
        scala.unscale_(opt); torch.nn.utils.clip_grad_norm_(P, 1.0); prima = scala.get_scale(); scala.step(opt); scala.update(); saltati += scala.get_scale() < prima; opt.zero_grad(set_to_none=True); sch.step(); passo += 1
        if passo % 10 == 0 or passo == passi: log(f'passo {passo}/{passi} loss {sum(corsa) / len(corsa):.3f} mancano ~{(time.time() - t0) / (passo - s0) * (passi - passo) / 60:.0f} min'); corsa = []
        if passo in segni:
            v, per = misura_dev(m, dev); storia.append(dict(passo=passo, dev=v, per_lavoro=per)); log(f'salvato passo-{passo} dev {v:.3f} {per}')
            if migliore is None or v < migliore['dev']: migliore = dict(dev=v, passo=passo, pesi=[p.data.cpu().clone() for p in P])
        if passo % max(imp['salva_ogni'], passi // 6) == 0 or passo in segni or passo == passi:
            salva(); a_ogni_salvataggio and a_ogni_salvataggio(passo, passi)
        if fermati_a and passo >= fermati_a: return None
    for p, v in zip(P, migliore['pesi']): p.data.copy_(v)
    log(f"scelto il passo {migliore['passo']}: errore sui dev {v0:.3f} -> {migliore['dev']:.3f}"); saltati and log(f'passi saltati per numeri fuori scala: {saltati}')
    ad = lavoro / 'adattatore'; shutil.rmtree(ad, ignore_errors=True); m.save_pretrained(ad); mezza_precisione(ad); json.dump(storia, open(lavoro / 'storia.json', 'w'), indent=1)
    c = json.load(open(ad / 'adapter_config.json')); c['base_model_name_or_path'] = chiavi['modello']['nome']; c['revision'] = chiavi['modello'].get('revisione'); json.dump(c, open(ad / 'adapter_config.json', 'w'), indent=1)
    return dict(modello=m, tok=tok, passo=migliore['passo'], passi=passi, dev_base=v0, dev_migliorato=migliore['dev'], precisione=prec, storia=storia, adattatore=ad, saltati=saltati)


def mezza_precisione(ad):
    import torch
    from safetensors.torch import load_file, save_file
    f = Path(ad) / 'adapter_model.safetensors'; w = {k: v.to(torch.float16).contiguous() for k, v in load_file(f).items()}; save_file(w, f, metadata={'format': 'pt'})


# ---------------------------------------------------------------- 4. confronto sui dev
def rispondi(m, tok, messaggi, massimo):
    import torch
    t = tok(tok.apply_chat_template(messaggi, tokenize=False, add_generation_prompt=True, enable_thinking=False), add_special_tokens=False, return_tensors='pt').to(next(m.parameters()).device)
    fine = {tok.eos_token_id, tok.convert_tokens_to_ids('<|im_end|>')} - {None}
    with torch.no_grad(): g = m.generate(**t, max_new_tokens=massimo, do_sample=False, use_cache=True, pad_token_id=tok.pad_token_id or tok.eos_token_id, eos_token_id=sorted(fine))
    return tok.decode(g[0, t.input_ids.shape[1]:], skip_special_tokens=True).strip()


def oggetto(t):
    try: d = json.loads(re.search(r'\{.*\}', t, re.S)[0]); return d if isinstance(d, dict) else None
    except Exception: return None


def giudica(task, attesa, data):
    """1 / 0 dove il codice puo' decidere, None dove serve un lettore."""
    if task in ('porta3', 'porta_cerca'):
        a, b = re.search(r'\d+', attesa), re.search(r'\d+', data); return int(bool(b) and (a[0] == '0') == (b[0] == '0'))   # conta fermare o far passare, non quale frase
    if task.startswith('porta'):
        u = lambda t: {'SÌ': 'si', 'SI': 'si', 'NO': 'no', 'NON LO DICE': 'no', 'NON SI SA': 'no'}.get(t.strip(' .').upper()); return int(u(data) is not None and u(data) == u(attesa))   # conta fermare o far passare
    if task.startswith('chat'):
        a, b = oggetto(attesa), oggetto(data); n = lambda x: ((x.get('action') or {}).get('name') if isinstance(x.get('action'), (dict, type(None))) else '?') or 'rispondi'; return int(bool(b) and bool(b.get('reply')) and n(a) == n(b))
    return None


def confronta(m, tok, righe, massimo=420):
    """Le stesse domande a base e migliorato, senza fantasia (temperatura 0). Sono gli esempi di controllo, NON la gara: servono solo a vedere se qualcosa si e' rotto."""
    m.eval(); m.gradient_checkpointing_disable(); out = []
    for r in righe:
        x = dict(id=r['id'], lavoro=r['task'], attesa=r['messages'][-1]['content'])
        with m.disable_adapter(): x['base'] = rispondi(m, tok, r['messages'][:-1], massimo)
        x['migliorato'] = rispondi(m, tok, r['messages'][:-1], massimo); x['punti'] = {n: giudica(r['task'], x['attesa'], x[n]) for n in ('base', 'migliorato')}; out.append(x)
    tab = {}
    for x in out:
        t = tab.setdefault(x['lavoro'], dict(casi=0, base=0, migliorato=0, misurato=x['punti']['base'] is not None)); t['casi'] += 1
        if t['misurato']: t['base'] += x['punti']['base']; t['migliorato'] += x['punti']['migliorato']
    print(f"{'lavoro':12} casi  base  migliorato")
    for k, t in tab.items(): print(f"{k:12} {t['casi']:4}  " + (f"{t['base']:4}  {t['migliorato']:4}" if t['misurato'] else 'non misurato: va letto da una persona'))
    print('Pochi casi: questi numeri dicono solo se qualcosa si e\' rotto. Chi vince lo decide la gara, con domande mai viste.'); return dict(tabella=tab, risposte=out)


# ---------------------------------------------------------------- 5. conversioni
def comando(*a, **k):
    print('$', ' '.join(map(str, a))[:200], flush=True); r = subprocess.run(list(map(str, a)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **k)
    if r.returncode: raise RuntimeError(r.stdout[-2500:])
    return r.stdout


def prendi_llamacpp(dove, versione, commit):
    dove = Path(dove)
    if not (dove / 'convert_lora_to_gguf.py').exists(): comando('git', 'clone', '-q', '--depth', '1', '--branch', versione, 'https://github.com/ggml-org/llama.cpp', dove)
    c = comando('git', '-C', dove, 'rev-parse', 'HEAD').strip()
    if c != commit: raise RuntimeError(f'llama.cpp {versione} non e\' quello atteso: {c}')
    return dove


def adattatore_gguf(lcpp, ad, cart_modello, fuori):
    """L'adattatore per llama.cpp: si accende sopra la base con --lora, cosi' base e migliorato usano lo stesso identico file di partenza.
    Il convertitore vuole solo le schede del modello (config e vocabolario), non i pesi."""
    schede = Path(fuori).parent / 'schede-base'; schede.mkdir(parents=True, exist_ok=True)
    for f in Path(cart_modello).iterdir():
        if f.suffix in ('.json', '.jinja', '.txt') and not f.name.endswith('.index.json'): shutil.copy(f, schede)
    comando(sys.executable, Path(lcpp) / 'convert_lora_to_gguf.py', '--base', schede, '--outtype', 'f16', '--outfile', fuori, ad, env=dict(os.environ, PYTHONPATH=str(Path(lcpp) / 'gguf-py'))); shutil.rmtree(schede); return Path(fuori)


def leggi_pesi(f):
    """{nome: (tipo, forma, byte)} di un file .safetensors, senza altre librerie."""
    b = Path(f).read_bytes(); n = struct.unpack('<Q', b[:8])[0]; h = json.loads(b[8:8 + n]); h.pop('__metadata__', None)
    return {k: (v['dtype'], v['shape'], b[8 + n + v['data_offsets'][0]:8 + n + v['data_offsets'][1]]) for k, v in h.items()}


def adattatore_mlx(ad, fuori, base, nome):
    """L'adattatore come lo legge l'app per iPhone e Mac (e mlx-lm): tabelle girate, numeri in bfloat16, e la scheda canaliai.json che dice per quale modello e'.
    Senza quella scheda l'app lo prenderebbe per un adattatore del modello piccolo (2B). Stesso formato di training/pc/converti_adattatore.py dell'app.
    base: dict(nome, revisione) del modello MLX che usa l'app."""
    import numpy as np
    fuori = Path(fuori); shutil.rmtree(fuori, ignore_errors=True); fuori.mkdir(parents=True); c = json.load(open(Path(ad) / 'adapter_config.json')); w, chiavi, strati = {}, set(), set()
    for k, (tipo, forma, b) in leggi_pesi(Path(ad) / 'adapter_model.safetensors').items():
        x = re.fullmatch(r'base_model\.model\.model\.(?:language_model\.)?layers\.(\d+)\.(.+)\.lora_([AB])\.weight', k)
        if not x: raise RuntimeError(f'pezzo che non conosco: {k}')
        if tipo == 'BF16': u = np.frombuffer(b, '<u2')
        else:
            v = np.frombuffer(b, {'F16': '<f2', 'F32': '<f4'}[tipo]).astype('<f4')
            if not np.isfinite(v).all(): raise RuntimeError(f'numeri impossibili in {k}')
            u = v.view('<u4').astype(np.uint64); u = ((u + 0x7FFF + ((u >> 16) & 1)) >> 16).astype('<u2')   # al valore piu' vicino, a pari distanza quello pari
        w[f'language_model.model.layers.{x[1]}.{x[2]}.lora_{x[3].lower()}'] = u.reshape(forma).T; chiavi.add(x[2]); strati.add(int(x[1]))
    testa, dove = {'__metadata__': {'format': 'mlx'}}, 0
    for k in sorted(w): testa[k] = dict(dtype='BF16', shape=list(w[k].shape), data_offsets=[dove, dove + w[k].size * 2]); dove += w[k].size * 2
    h = json.dumps(testa, separators=(',', ':')).encode(); h += b' ' * (-len(h) % 8); corpo = b''.join([struct.pack('<Q', len(h)), h] + [w[k].tobytes() for k in sorted(w)])
    (fuori / 'adapters.safetensors').write_bytes(corpo); quando = time.strftime('%Y%m%d-%H%M%S')
    json.dump(dict(fine_tune_type='lora', num_layers=max(strati) + 1, lora_parameters=dict(rank=c['r'], scale=c['lora_alpha'] / c['r'], dropout=0.0, keys=sorted(chiavi))), open(fuori / 'adapter_config.json', 'w'), indent=1)
    json.dump(dict(id=hashlib.sha256(corpo).hexdigest()[:16], nome=nome, versione=quando, tipo='adattatore', base=base['nome'], base_revisione=base['revisione'], byte=len(corpo)), open(fuori / 'canaliai.json', 'w'), ensure_ascii=False, indent=1)
    (fuori / 'canaliai-versione.txt').write_text(quando + '\n'); return fuori


def fondi(cart_modello, ad, fuori):
    """Modello intero = pesi di partenza + adattatore, un file alla volta per non riempire la memoria. Nomi, forme e schede restano quelli di partenza."""
    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file, save_file
    cart_modello, fuori = Path(cart_modello), Path(fuori); fuori.mkdir(parents=True, exist_ok=True); c = json.load(open(Path(ad) / 'adapter_config.json')); s = c['lora_alpha'] / c['r']; A = load_file(Path(ad) / 'adapter_model.safetensors'); usati = set()
    for f in sorted(cart_modello.glob('*.safetensors')):
        W = {}
        with safe_open(f, 'pt') as x:
            for k in x.keys():
                w = x.get_tensor(k); n = re.search(r'layers\.\d+\..+(?=\.weight$)', k); a = f'base_model.model.model.{n[0]}.lora_A.weight' if n and 'visual' not in k and 'mtp' not in k else None
                if a in A: w = (w.float() + s * (A[a.replace('lora_A', 'lora_B')].float() @ A[a].float())).to(w.dtype); usati.add(a)
                W[k] = w
        save_file(W, fuori / f.name, metadata={'format': 'pt'}); del W; gc.collect()
    manca = {k for k in A if 'lora_A' in k} - usati
    if manca: raise RuntimeError(f'pezzi dell\'adattatore senza posto: {sorted(manca)[:3]}')
    for f in cart_modello.iterdir():
        if f.is_file() and f.suffix != '.safetensors': shutil.copy(f, fuori)
    return fuori


def intero_gguf(lcpp, cart_fusa, fuori):
    lcpp, fuori = Path(lcpp), Path(fuori); f16 = fuori.with_name('fuso-f16.gguf')
    comando(sys.executable, lcpp / 'convert_hf_to_gguf.py', cart_fusa, '--outtype', 'f16', '--outfile', f16, env=dict(os.environ, PYTHONPATH=str(lcpp / 'gguf-py')))
    comando('cmake', '-S', lcpp, '-B', lcpp / 'build', '-DCMAKE_BUILD_TYPE=Release', '-DLLAMA_CURL=OFF', '-DLLAMA_BUILD_TESTS=OFF'); comando('cmake', '--build', lcpp / 'build', '--target', 'llama-quantize', '-j', os.cpu_count())
    comando(lcpp / 'build/bin/llama-quantize', f16, fuori, 'Q4_K_M'); f16.unlink(); return fuori


# ---------------------------------------------------------------- 6. pacchetto
def pacchetto(lavoro, file_zip, scheda, licenze=()):
    """Un file solo: adattatore nei formati riusciti, registro, storia, risposte di controllo, scheda, versione e impronte di tutto."""
    lavoro = Path(lavoro); p = lavoro / 'pacchetto'; shutil.rmtree(p, ignore_errors=True); p.mkdir(parents=True)
    for n in ('adattatore', 'adattatore-mlx', 'adattatore.gguf', 'intero', 'addestramento.log', 'storia.json', 'prova-dev.json'):
        f = lavoro / n
        if f.is_dir(): shutil.copytree(f, p / n, copy_function=os.link if n == 'intero' else shutil.copy2)
        elif f.exists(): shutil.copy2(f, p)
    for f in licenze: shutil.copy(f[0], p / f[1])
    (p / 'adattatore' / 'README.md').unlink(missing_ok=True); imp = sha(p / 'adattatore' / 'adapter_model.safetensors'); scheda = dict(scheda, impronta=imp); json.dump(scheda, open(p / 'scheda.json', 'w'), ensure_ascii=False, indent=1)
    altre = {n: sha(p / f) for n, f in (('adattatore.gguf', 'adattatore.gguf'), ('adattatore-mlx', 'adattatore-mlx/adapters.safetensors')) if (p / f).exists()}   # lo stesso adattatore in altri formati: la Sala gara lo riconosce
    json.dump(dict(id=scheda['id'], nome=scheda['nome'], genitore=scheda['genitore'], dati=scheda['dati'], passo=scheda['passo'], impronta=imp, altre_impronte=sorted(altre.values()), esito='non misurato', note='Appena addestrato: prima della gara non si sa se e\' migliore. Non va nell\'app.'), open(p / 'versione.json', 'w'), ensure_ascii=False, indent=1)
    ff = sorted(f for f in p.rglob('*') if f.is_file()); (p / 'IMPRONTE.txt').write_text(''.join(f'{sha(f)}  {f.relative_to(p)}\n' for f in ff), encoding='utf-8')
    with zipfile.ZipFile(file_zip, 'w', zipfile.ZIP_STORED, allowZip64=True) as z:
        for f in ff + [p / 'IMPRONTE.txt']: z.write(f, f.relative_to(p))
    print(f'{file_zip}: {Path(file_zip).stat().st_size / 1e6:.0f} MB, impronta {sha(file_zip)}'); return Path(file_zip)
