# Sala gara

Mette a confronto due modelli sulle stesse domande: la **base** (Qwen3.5 4B, non modificato) e il **migliorato** (la base con un adattatore). Gira solo sul tuo computer.

**Oggi l'unico migliorato è l'adattatore del 27/12, che non ha passato l'esame P5** (2 criteri su 4). Può gareggiare, ma Sala gara non lo dichiara mai vincitore. I risultati veri di P5 sono dentro, in sola lettura. La gara con l'esame nuovo da 280 domande non è ancora stata fatta: non misurato.

## Aprirla
Due clic su **Avvia Sala gara.command**. Se il Mac dice che non può aprirlo: clic destro, Apri. Serve Python 3.9 o più nuovo: se manca, la finestra spiega che cosa fare. Nient'altro da installare per guardare i risultati.

## Fare una gara
1. **Impostazioni**. Due modi:
   - *Sala gara accende il motore*: indichi il file del modello base e quello dell'adattatore, tutti e due `.gguf`. Il programma `llama-server` (di llama.cpp) deve già esserci. Un motore solo fa rispondere tutti e due, quindi la memoria serve una volta sola.
   - *I server li accendi tu*: uno o due indirizzi `127.0.0.1:porta`. Se la memoria non basta per due, accendi quello della base; quando la gara si mette in attesa, spegnilo, accendi l'altro e premi Riprendi.
2. **Gara**: scegli esame e versione, poi Avvia. Si ferma e si riprende quando vuoi; le risposte già date restano anche se il computer si spegne.
3. **Risultati**: conclusione, categorie con l'incertezza, rapporto HTML, tabella CSV, dati JSON.
4. **Confronta**: le risposte fianco a fianco, o alla cieca col tuo voto.

L'adattatore del 27/12 è già pronto per `llama-server`: `../addestra/adattatore-27-12/adattatore-maestro-27-12.gguf`. Sala gara lo riconosce dall'impronta. Non è ancora stato acceso con un modello vero.

## Chi vince
La regola è scritta in `conti.py` e copiata in ogni gara prima che parta. Serve una gara completa, il test dei segni sotto 0,05, nessuna categoria che peggiora in modo chiaro e la sicurezza non in perdita. Se no: nessun vincitore. I voti alla cieca non cambiano l'esito.

**L'esame di una versione è uno solo**: la prima gara cominciata con almeno 140 domande, 10 per ognuna delle 7 categorie. L'esito si scrive da solo alla fine. Se la perde, le gare dopo non lo cambiano; se la fermi a metà, va finita quella. Le gare fatte qui non si possono togliere; quelle portate da un file sì, e non fanno da esame. Una versione aggiunta da te può andare "in uso" solo se passa il suo esame; "Torna a" rimette quella di prima. È una scelta segnata qui: l'app YT Manager AI segue il suo `ai.json`.

## Sicurezza
- Si apre solo su 127.0.0.1, con una chiave nuova a ogni avvio; le altre pagine del browser non possono comandarla.
- I testi dei modelli si mostrano come testo. Il codice che scrivono non viene mai eseguito.
- Prima di cominciare Sala gara controlla che i due concorrenti ci siano, siano davvero diversi e siano gli stessi quando riprendi.
- Una versione bocciata si riconosce dall'impronta del file o da quella dei suoi numeri: cambiarle nome non serve.
- Una gara portata da un file che non dice con certezza chi era il migliorato non ha mai un vincitore. Un file rovinato viene messo da parte e il resto funziona.
- Se Sala gara viene chiusa di colpo, alla riapertura spegne il motore che aveva lasciato acceso (solo il suo).
- Gare, voti e file tuoi stanno in `~/Library/Application Support/Sala gara`, fuori dal progetto pubblico.

## File
| File | Che cosa fa |
|---|---|
| `sala.py` | programma e pagina |
| `servitore.py` | parla con i server, controlla chi risponde |
| `conti.py`, `giudizi.py`, `giudica.py` | conti e punti; `giudica.py` è la copia identica di `../esame-generale` |
| `pesi.py` | impronta dei soli numeri di un adattatore |
| `archivio.py`, `registro.py`, `rapporto.py` | dati salvati, registro dell'addestramento, rapporti |
| `storici/p5.json` | l'esame P5, fatto da `strumenti/importa_p5.py` con i file del ramo `lavori/modello` |
| `versioni.json`, `dati/`, `esami/`, `registri/` | versioni, esempi, esame, registro del 27/12 |

Prove: `python3 prove/prova_sala.py` (server finto, nessun modello). `node prove/guarda_pagina.js` usa la pagina vera con Playwright e fotografa tutto a 1280 e 390 punti.

## Limiti
- Provata su Linux con Python 3.9 e 3.13, Chromium e server finti. Non ancora provata su un Mac, né con un modello vero.
- Sui Mac Intel il motore acceso da Sala gara usa solo il processore: 280 domande per due modelli possono richiedere molte ore. Tempo non misurato.
- Se il server non dice quale file ha caricato, l'impronta resta "non misurata" e la gara lo scrive.
- Se una versione bocciata viene fusa dentro la base, o convertita con un altro tipo di numeri, Sala gara non la riconosce e la tratta come nuova: usa i file già pronti.
- Chi cancella a mano i file nella cartella delle gare cancella anche la storia: Sala gara non può accorgersene.
- "Cerca domande d'esame" trova le copie, non le domande riscritte con altre parole.
