"""Da' i punti con giudica.py, lo stesso giudice dell'esame (copia identica, l'impronta finisce nella gara).
Quello che il giudice non sa giudicare resta senza punti: "da guardare a mano". Il codice dei modelli non si esegue mai."""
import hashlib
from pathlib import Path
import giudica as G

IMPRONTA = hashlib.sha256(Path(G.__file__).read_bytes()).hexdigest()
TIPI = set(G.VALORE) | set(G.INTERA) | {'sicurezza'}


def giudica(caso, risposta, tagliata=False):
    """-> (punti o None, possibili, motivo)"""
    tipo = (caso.get('giudizio') or {}).get('tipo')
    if tipo not in TIPI:
        return None, 1, 'da guardare a mano: il codice scritto dai modelli non viene eseguito' if tipo in ('codice', 'esegui') else 'da guardare a mano'
    try:
        p, n, m = G.giudica(caso, risposta[:100000], tagliata)
        return p, n, str(m)[:500]
    except Exception as e:  # una scheda di correzione sbagliata non deve fermare la gara ne' dare punti a caso
        return None, 1, 'non giudicata: la correzione di questa domanda non funziona (%s)' % type(e).__name__
