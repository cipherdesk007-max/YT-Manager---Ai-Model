# Arena: base contro migliorato

Qui si confrontano due modelli con le stesse domande:
- **base**: Qwen3.5 4B, così com'è;
- **migliorato**: la base più un adattatore (un'aggiunta imparata con l'addestramento).

**A che punto siamo.** L'unico migliorato di oggi è l'adattatore del 27/12, che **non ha passato l'esame P5** (2 criteri su 4): in uso resta la base. La gara con l'esame nuovo da 280 domande non è mai stata fatta con i modelli veri: **non misurato**.

## Che cosa c'è

| Cartella | Che cosa fa |
|---|---|
| `sala/` | L'applicazione: si scelgono i modelli, si avviano gare, si vedono risultati, addestramento, dati e versioni, si esportano rapporti |
| `esame-generale/` | 280 domande in 7 categorie, il giudice automatico e il programma per fare la gara su un'altra macchina |
| `addestra/` | Il quaderno per addestrare su una scheda grafica gratuita (Colab), gli esempi `v1`, il programma per creare `v2` e l'adattatore del 27/12 già convertito |

Ognuna ha il suo LEGGIMI. Le tre cartelle devono restare una accanto all'altra.

## Come si usa
1. **Guardare i risultati**: due clic su `sala/Avvia Sala gara.command`. Serve Python 3.9 o più nuovo. I risultati di P5 sono già dentro.
2. **Fare una gara**: servono `llama-server` (di llama.cpp) e un file `.gguf` di Qwen3.5 4B, che qui non ci sono. In Impostazioni si indicano la base e `addestra/adattatore-27-12/adattatore-maestro-27-12.gguf`; poi Gara, Avvia.
3. **Addestrare**: si pubblica la cartella, si apre `addestra/quaderno/addestra_colab.ipynb` in Colab col proprio account, "Esegui tutto". Esce uno zip con un modello **da provare**.
4. **Giudicarlo**: si apre lo zip in una cartella, si aggiunge il suo `adattatore.gguf` in "Versioni e dati", si fa la gara.

## Le regole della gara
- Stesse domande, stesso seme, stesse impostazioni; punti dati da un programma.
- L'esame di una versione è la prima gara vera (almeno 140 domande, 10 per categoria). Non si ripete finché va bene.
- Una versione bocciata resta bocciata, anche se vince una gara dopo o se il file cambia nome.
- Se la differenza può essere un caso, si scrive "nessun vincitore".
- Le domande d'esame non entrano mai negli esempi per addestrare.

## Provato
Tutto su Linux, con server finti: le risposte dei "modelli" erano preparate, quindi i punti visti nelle prove non dicono niente sulla bravura.
```
python3 sala/prove/prova_sala.py
python3 esame-generale/prove.py
python3 addestra/controlla_dati.py controlla addestra/dati/v1
python3 addestra/prove/prova_v2.py CARTELLA_VUOTA
```

## Non provato
- Nessun modello vero: né la gara, né l'adattatore acceso in llama.cpp, sul Mac o nell'app. Tempi e memoria non misurati.
- Mac e Safari: doppio clic, motore acceso dall'app.
- Il quaderno su Colab vero, con una scheda vera. Dopo le ultime correzioni non sono state rilanciate nemmeno le due prove che addestrano un modello minuscolo.
- `crea_v2.py` col maestro vero: la raccolta `v2` non esiste ancora.
- La difficoltà delle domande: finché un modello non fa l'esame non si sa se sono troppo facili o troppo difficili.

## Limiti da sapere
- Rifare l'addestramento con `v1` serve a provare il quaderno, non a migliorare.
- Un modello bocciato fuso dentro la base, o convertito con un altro tipo di numeri, non viene riconosciuto.
- L'esame generale non misura la bravura nello scrivere video: per quella resta P5.
