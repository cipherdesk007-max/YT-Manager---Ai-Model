#!/usr/bin/env python3
"""Unisce i pezzi di una gara fatta per categorie su macchine diverse.  python3 unisci.py --esame E.jsonl --uscita gara.json pezzo1.json pezzo2.json ...
Accetta solo pezzi con lo stesso esame, gli stessi modelli e le stesse impostazioni, senza righe doppie; se manca un caso lo dice e la gara resta non finita."""
import argparse, json, sys

def unisci(pezzi, casi):
    pezzi = sorted(pezzi, key=lambda p: p["quando"]); primo = pezzi[0]
    def uguali(p): return dict(p["impostazioni"], categorie=[]), p["esame"], {k: (m.get("nome"), m.get("impronta"), m.get("esito")) for k, m in p["modelli"].items()}
    for p in pezzi:
        if uguali(p) != uguali(primo): raise ValueError(f"il pezzo {p['id']} ha esame, modelli o impostazioni diversi")
    if primo["impostazioni"].get("massimo"): raise ValueError("i pezzi con --massimo non sono la gara intera")
    righe, viste = [], set()
    for p in pezzi:
        for r in p["righe"]:
            k = (r["caso"], r["modello"], r["prova"])
            if k in viste or r["caso"] not in casi: raise ValueError(f"riga doppia o sconosciuta: {k}")
            viste.add(k); righe.append(r)
    manca = len(casi) * 2 * primo["impostazioni"]["prove"] - len(righe)
    return dict(primo, impostazioni=dict(primo["impostazioni"], categorie=[]), righe=righe, stato="finita" if manca == 0 else "interrotta"), manca

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--esame", required=True); a.add_argument("--uscita", required=True); a.add_argument("pezzi", nargs="+"); a = a.parse_args()
    casi = {json.loads(r)["id"] for r in open(a.esame, encoding="utf-8") if r.strip()}
    try: G, manca = unisci([json.load(open(p, encoding="utf-8")) for p in a.pezzi], casi)
    except ValueError as e: sys.exit(f"Non unisco: {e}")
    json.dump(G, open(a.uscita, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(G["stato"], len(G["righe"]), "risposte, mancano", manca)
