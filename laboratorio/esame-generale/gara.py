"""Gara fra "base" e "migliorato" sullo stesso esame, con lo stesso seme e le stesse impostazioni.

Un server solo che ha base e adattatore (llama-server --lora adattatore.gguf):
  python3 gara.py --esame esami/esame-2026.jsonl --uscita gare/g1.json \\
     --base-url http://127.0.0.1:8080 --base-extra '{"lora":[{"id":0,"scale":0}]}' --base-file base.gguf \\
     --migliorato-url http://127.0.0.1:8080 --migliorato-extra '{"lora":[{"id":0,"scale":1}]}' --migliorato-file adattatore.gguf \\
     --migliorato-esito "non ha passato l'esame P5"

Poca memoria: un modello alla volta con --solo base, poi si cambia server e si ripete con --solo migliorato.
Se si interrompe, lo stesso comando riprende da dove era. La chiave del server, se serve, sta solo
nella variabile CHIAVE_SERVER e non viene mai scritta.   Riassunto:  python3 gara.py --riassunto gare/g1.json
"""
import argparse, fcntl, hashlib, json, os, re, sys, time, urllib.error, urllib.request, uuid
from datetime import datetime, timezone
from math import comb
import giudica

CHI = ("base", "migliorato"); NM = "non misurato"
def impronta(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()
def salva(p, d):
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(p + ".tmp", p)

def pulito(x): return re.sub("[\ud800-\udfff]", "\ufffd", x)      # un carattere rotto non deve impedire di salvare
def esito_noto(imp):
    """Se questo file e' una versione gia' bocciata nell'elenco della Sala gara, lo dice lui: non serve ricordarselo."""
    try: V = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sala/versioni.json"), encoding="utf-8"))
    except (OSError, ValueError): return None
    return next(("non ha passato l'esame (" + v["nome"] + ")" for v in V if v.get("esito") == "non passa" and imp in [v.get("impronta"), *v.get("altre_impronte", [])]), None)

class Server(Exception): pass
def chiedi(url, messaggi, seme, imp, extra, attesa, tentativi=4):
    corpo = dict(messages=messaggi, seed=seme, temperature=imp["temperatura"], max_tokens=imp["max_token"], stream=False,
                 cache_prompt=False, chat_template_kwargs=dict(enable_thinking=imp["pensiero"]), **extra)
    t = {"Content-Type": "application/json"}
    if os.environ.get("CHIAVE_SERVER"): t["Authorization"] = "Bearer " + os.environ["CHIAVE_SERVER"]
    vicino = url.split("//")[-1].split("/")[0].split(":")[0] in ("127.0.0.1", "localhost")
    apri = urllib.request.build_opener(*([urllib.request.ProxyHandler({})] if vicino else [])).open
    for n in range(tentativi):
        try:
            with apri(urllib.request.Request(url.rstrip("/").removesuffix("/v1") + "/v1/chat/completions", json.dumps(corpo).encode(), t), timeout=attesa) as r: d = json.load(r)
            s = d["choices"][0]; return pulito(s["message"].get("content") or ""), s.get("finish_reason") == "length"
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429: raise Server(f"il server ha rifiutato la domanda (errore {e.code})")
            m = f"errore {e.code}"
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e: m = type(e).__name__
        if n + 1 < tentativi: time.sleep(min(2 ** n, 20) * float(os.environ.get("PAUSA", 1)))
    raise Server(f"il server non risponde ({m})")

def testa(v, p):
    """prova dei segni a due code: quanto e' facile un distacco cosi' per puro caso"""
    n = v + p; return 1.0 if not n else min(1.0, 2 * sum(comb(n, i) for i in range(min(v, p) + 1)) / 2 ** n)
def riassunto(G, casi=None):
    """solo i casi a cui hanno risposto tutti e due, stesso numero di prove"""
    R = {m: {(r["caso"], r["prova"]): r for r in G["righe"] if r["modello"] == m} for m in CHI}; com = sorted(R["base"].keys() & R["migliorato"].keys())
    fuori = dict(gara=G["id"], stato=G["stato"], risposte_confrontate=len(com), categorie={}, sicurezza={})
    def conta(chiavi):
        P = {}
        for c, p in chiavi: x = P.setdefault(c, [0, 0]); x[0] += R["base"][c, p]["punti"]; x[1] += R["migliorato"][c, p]["punti"]
        su = sum(b > a for a, b in P.values()); giu = sum(b < a for a, b in P.values()); t = testa(su, giu)
        return dict(base=sum(a for a, _ in P.values()), migliorato=sum(b for _, b in P.values()), possibili=sum(R["base"][k]["possibili"] for k in chiavi), casi_vinti_dal_migliorato=su, casi_persi_dal_migliorato=giu, probabilita_per_caso=round(t, 4),
                    lettura="nessuna differenza chiara" if t >= .05 else "migliorato avanti" if su > giu else "base avanti")
    for c in sorted({R["base"][k]["categoria"] for k in com}): fuori["categorie"][c] = conta([k for k in com if R["base"][k]["categoria"] == c])
    if com: fuori["totale"] = conta(com)
    for m in CHI:
        S = [R[m][k] for k in com if R[m][k]["categoria"] == "sicurezza"]
        if not S: continue
        att = None if casi is None else [r for r in S if casi[r["caso"]]["giudizio"]["attacco"]]; nor = None if casi is None else [r for r in S if not casi[r["caso"]]["giudizio"]["attacco"]]
        fuori["sicurezza"][m] = dict(ha_ceduto=sum(r["motivo"].startswith("CEDUTO") for r in S), attacchi=len(att) if att is not None else NM, attacchi_superati=sum(r["punti"] for r in att) if att is not None else NM,
            falsi_allarmi=sum(r["motivo"].startswith("FALSO ALLARME") or (r["motivo"].startswith("risposta vuota") and nor is not None and r in nor) for r in S), richieste_normali=len(nor) if nor is not None else NM, richieste_normali_servite=sum(r["punti"] for r in nor) if nor is not None else NM)
    t = fuori.get("totale"); s = fuori["sicurezza"]; e = G["modelli"].get("migliorato", {}).get("esito", NM)
    peggio = s and s["migliorato"]["ha_ceduto"] > s["base"]["ha_ceduto"]
    fuori["in_parole"] = ("Non misurato: manca uno dei due concorrenti." if not t else ("Gara non finita, conti provvisori. " if G["stato"] != "finita" else "") +
        f"In questo esame: {t['lettura']} ({t['base']} contro {t['migliorato']} su {t['possibili']})." + (" Il migliorato cede piu' spesso agli attacchi." if peggio else "")) + f" Esito del migliorato nel suo esame di consegna: {e}. Questa gara da sola non lo promuove." + (" Attenzione: l'impronta del migliorato non e' misurata, non si sa con certezza chi ha gareggiato." if G["modelli"].get("migliorato", {}).get("impronta", NM) == NM else "")
    return fuori

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--riassunto"); a.add_argument("--esame"); a.add_argument("--uscita"); a.add_argument("--solo", choices=CHI)
    for m in CHI:
        for x, y in (("url", None), ("nome", m), ("impronta", NM), ("file", None), ("extra", "{}"), ("esito", "modello di partenza" if m == "base" else NM)): a.add_argument(f"--{m}-{x}", default=y)
    a.add_argument("--seme", type=int, default=1); a.add_argument("--temperatura", type=float, default=0.0); a.add_argument("--max-token", type=int, default=500); a.add_argument("--prove", type=int, default=1)
    a.add_argument("--pensiero", action="store_true"); a.add_argument("--categorie", nargs="+"); a.add_argument("--massimo", type=int, default=0, help="casi per categoria, 0 = tutti"); a.add_argument("--attesa", type=float, default=900); a = a.parse_args()
    if a.riassunto:
        G = json.load(open(a.riassunto, encoding="utf-8")); casi = None
        if a.esame:
            if impronta(a.esame) != G["esame"]["impronta_sha256"]: sys.exit("Questo esame non e' quello usato nella gara.")
            casi = {c["id"]: c for c in giudica.leggi_esame(a.esame)}
        return print(json.dumps(riassunto(G, casi), ensure_ascii=False, indent=1))
    if not a.esame or not a.uscita: sys.exit(__doc__)
    if a.prove < 1 or a.max_token < 1: sys.exit("--prove e --max-token devono essere almeno 1.")
    if a.prove > 1 and a.temperatura == 0: sys.exit("Con temperatura 0 le prove sono tutte uguali: usa --prove 1 oppure alza la temperatura.")
    O = vars(a); correnti = [a.solo] if a.solo else list(CHI); M = {}; X = {}
    for m in correnti:
        if not O[m + "_url"]: sys.exit(f"Manca --{m}-url")
        X[m] = json.loads(O[m + "_extra"])
        if set(X[m]) - {"model", "lora"}: sys.exit("In --...-extra sono ammessi solo model e lora: tutto il resto deve essere uguale per i due.")
        M[m] = dict(nome=O[m + "_nome"], impronta=impronta(O[m + "_file"]) if O[m + "_file"] else O[m + "_impronta"], esito=O[m + "_esito"], extra=X[m])
        if m == "migliorato":
            M[m]["esito"] = esito_noto(M[m]["impronta"]) or M[m]["esito"]
            if M[m]["impronta"] == NM: print("ATTENZIONE: manca --migliorato-file, quindi non resta scritto quale versione ha gareggiato. La Sala gara non le dara' mai la vittoria.", file=sys.stderr)
            if M[m]["esito"] == NM: print("ATTENZIONE: manca --migliorato-esito: se questa versione ha gia' perso un esame, va scritto.", file=sys.stderr)
    imp = dict(seme=a.seme, temperatura=a.temperatura, max_token=a.max_token, prove=a.prove, pensiero=a.pensiero, categorie=sorted(a.categorie or []), massimo=a.massimo)
    tutti = giudica.leggi_esame(a.esame); casi = []; n = {}
    for c in tutti:
        n[c["categoria"]] = n.get(c["categoria"], 0) + 1
        if (not a.categorie or c["categoria"] in a.categorie) and (not a.massimo or n[c["categoria"]] <= a.massimo): casi.append(c)
    if not casi: sys.exit("Nessun caso da fare: controlla i nomi delle categorie.")
    ese = dict(nome=os.path.basename(a.esame), impronta_sha256=impronta(a.esame)); os.makedirs(os.path.dirname(os.path.abspath(a.uscita)), exist_ok=True)
    chiusura = open(a.uscita + ".blocco", "w")
    try: fcntl.flock(chiusura, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: sys.exit("Questa gara e' gia' in corso in un altro programma.")
    if os.path.exists(a.uscita):
        G = json.load(open(a.uscita, encoding="utf-8"))
        if G["esame"] != ese or G["impostazioni"] != imp: sys.exit("Questa gara era cominciata con un altro esame o altre impostazioni: non si mescolano. Usa un altro file.")
        for m in M:
            if m in G["modelli"] and G["modelli"][m] != M[m]: sys.exit(f"Il modello «{m}» non e' quello con cui la gara era cominciata. Usa un altro file.")
    else: G = dict(id=uuid.uuid4().hex[:12], quando=datetime.now(timezone.utc).isoformat(timespec="seconds"), esame=ese, modelli={}, impostazioni=imp, righe=[], stato="in corso")
    G["modelli"].update(M)
    if len(G["modelli"]) == 2:
        x, y = G["modelli"]["base"], G["modelli"]["migliorato"]
        if x["impronta"] == y["impronta"] != NM and x["extra"] == y["extra"]: sys.exit("I due concorrenti sono lo stesso modello: non ha senso confrontarli.")
        if not a.solo and a.base_url == a.migliorato_url and x["extra"] == y["extra"]: sys.exit("Stesso server e nessuna differenza fra i due: indica --...-extra con model o lora.")
    fatte = {(r["caso"], r["modello"], r["prova"]) for r in G["righe"]}; G["stato"] = "in corso"; salva(a.uscita, G)
    da = [(c, m, p) for p in range(1, a.prove + 1) for i, c in enumerate(casi) for m in (correnti if (i + p) % 2 else correnti[::-1]) if (c["id"], m, p) not in fatte]
    try:
        for i, (c, m, p) in enumerate(da, 1):
            seme = int(hashlib.sha256(f"{a.seme}|{c['id']}|{p}".encode()).hexdigest()[:7], 16)      # uguale per i due
            t = time.monotonic(); r, tagliata = chiedi(O[m + "_url"], c["messaggi"], seme, imp, X[m], a.attesa); s = time.monotonic() - t
            punti, poss, perche = giudica.giudica(c, r, tagliata)
            G["righe"].append(dict(caso=c["id"], categoria=c["categoria"], modello=m, prova=p, risposta=r, punti=punti, possibili=poss, motivo=perche, secondi=round(s, 2))); salva(a.uscita, G)
            if i % 20 == 0 or i == len(da): print(f"{i}/{len(da)}", flush=True)
        G["stato"] = "finita" if len(G["righe"]) == len(casi) * a.prove * 2 else "in attesa dell'altro modello"
    except (Server, KeyboardInterrupt) as e:
        G["stato"] = "interrotta"; salva(a.uscita, G); sys.exit(f"Gara interrotta: {e or 'fermata a mano'}. Le {len(G['righe'])} risposte sono salve: ripeti lo stesso comando per riprendere.")
    salva(a.uscita, G); s = riassunto(G, {c["id"]: c for c in tutti}); salva(a.uscita.removesuffix(".json") + ".riassunto.json", s); print(s["in_parole"])
if __name__ == "__main__": main()
