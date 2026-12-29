# Riprendere l'addestramento

Qui c'è tutto per insegnare ancora al modello su una scheda grafica gratuita, perché sul computer di lavoro non ce n'è una. **Non è ancora stato addestrato niente di nuovo**: il quaderno è pronto, ma va aperto da una persona col proprio account Google.

## Per chi lo usa (niente programmazione)

1. Quando questa cartella è pubblicata su GitHub, si apre il quaderno da questo indirizzo:
   `https://colab.research.google.com/github/cipherdesk007-max/YT-Manager---Ai-Model/blob/main/laboratorio/addestra/quaderno/addestra_colab.ipynb`
2. **Runtime → Esegui tutto**. Non servono chiavi, password o pagamenti.
3. Alla fine si scarica un file `.zip`. È un modello **da provare**: diventa "migliore" solo se vince la gara.

Con Google Drive acceso (lo sceglie l'utente, di serie è spento) riparte da solo se la sessione cade. Senza Drive, a metà strada scarica `ripresa.pt` (circa 250 MB): si ricarica quello, oppure si ricomincia.

## Che cosa c'è

| Cosa | A che serve |
|---|---|
| `quaderno/addestra_colab.ipynb` | Il quaderno da aprire in Colab |
| `quaderno/addestra.py`, `fondi_mlx.py`, `crea_quaderno.py` | Il motore, e il programma che rifà il quaderno. Si cambia qui, mai nel quaderno |
| `dati/v1/` | I 152 esempi (più 17 di controllo) usati il 27/12, con scheda, impronte e attribuzione |
| `controlla_dati.py`, `esami/impronte.json` | Controllano che nessuna domanda d'esame sia finita fra gli esempi. L'elenco contiene impronte, non le domande |
| `crea_v2.py`, `istruzioni.json`, `leggi_istruzioni.py` | Costruiscono la raccolta `dati/v2`. Pronto, **mai lanciato con un maestro vero** |
| `adattatore-27-12/` | L'adattatore del 27/12 già convertito per la gara. **Non ha passato l'esame P5** |
| `prove/` | Le prove dei programmi |

## Le impostazioni

Come il 27/12: modello `Qwen/Qwen3.5-4B` a revisione fissa, 2 passate, 76 passi, due controlli (passi 38 e 76) fra cui si tiene il migliore, LoRA di rango 16 sugli ultimi 16 strati, sopra pesi a 4 bit simulati. La velocità è 0,0001, il valore di serie di `allena.py`: il registro del 27/12 non la riporta, quindi non è certo che fosse quella. Differenze: gira su scheda grafica e, su una T4, a mezza precisione `float16`; se i numeri non tornano passa da solo all'altro formato. Per questo il risultato sarà simile a quello del 27/12, non identico.

**Rifare v1 non basta per migliorare**: con gli stessi dati ci si aspetta lo stesso esito. Serve a provare il quaderno; il miglioramento si cerca con v2.

Librerie fissate, controllate su PyPI il 29/12/2026: transformers 5.24.1, peft 0.22.0, accelerate 1.16.0, safetensors 0.8.0 (le stesse già presenti in Colab, quindi niente conflitti), mlx 0.32.2. PyTorch resta quello di Colab, oggi 2.14.1.

## Colab gratuito: che cosa aspettarsi

La pagina ufficiale (research.google.com) non si apre da questo computer. Quello che segue viene dai risultati di ricerca del 29/12/2026 e da una citazione datata 11/10/2026: **da riguardare sulla pagina ufficiale prima di partire**.

- È gratis, ma risorse e tempi non sono garantiti e Google non pubblica limiti precisi. La scheda può non esserci: si riprova più tardi.
- Una sessione dura al massimo 12 ore, anche meno. Se la pagina resta ferma si chiude; il tempo esatto non è pubblicato.
- Nella versione gratuita sono vietati, fra l'altro: controllo a distanza (SSH, desktop remoto), usare soprattutto un'altra pagina web al posto del quaderno, far parte di reti di calcolo distribuito. Questo quaderno non fa niente di tutto ciò.
- Non si tiene acceso Colab con trucchi: l'account può essere bloccato.

Fonti: [FAQ di Colab](https://research.google.com/colaboratory/faq.html) (da rileggere), [citazione delle FAQ di Colab e delle regole di Kaggle, 11/10/2026](https://github.com/robhunter/agentdeals/issues/2697), [versioni installate in Colab](https://github.com/googlecolab/backend-info).
Alternativa gratuita: [Kaggle](https://www.kaggle.com/docs/efficient-gpu-usage), circa 30 ore di scheda grafica a settimana. Il quaderno però è fatto e provato per la forma di Colab, non per Kaggle.

## Passo 2: la raccolta v2

Il 27/12 il modello era peggiorato in tre punti. `crea_v2.py` li prende uno per uno:

| Dove era peggiorato | v1 | v2, al massimo | Filtro nuovo |
|---|---|---|---|
| Rispondere alla domanda | 18 copioni | 400 | Uno che legge solo il copione deve saper dare la risposta, e deve essere quella giusta |
| Porta (fermava domande vere) | 72 | 460 | Più affermazioni vere che false, anche dette con altre parole; vale solo se il maestro risponde uguale tre volte |
| Chat | 42, con istruzioni vecchie | circa 1.100 | Le 29 azioni dell'app di oggi, messaggi scritti in fretta, casi delicati, richieste da rifiutare |

I numeri sono quantità massime decise prima, non risultati: quanti esempi passeranno i filtri **non è misurato**.

Come si lancia, quando c'è un computer adatto (il maestro del 27/12 pesa circa 13 GB):
1. si accende `llama-server` col maestro `Qwen3.6-35B-A3B` (Apache 2.0);
2. `python3 leggi_istruzioni.py CARTELLA_APP`, se l'app è cambiata;
3. `python3 controlla_dati.py impronte ESAMI...` per ogni esame nuovo: si aggiunge a quelli già in elenco. Oggi ci sono 15 file, compresi l'esame generale del 29/12 (280 casi) e i casi nuovi dell'esame passo per passo (`nuovi.json`, `nuovi2.json`);
4. `python3 crea_v2.py PORTA tutto`. Se si interrompe, si rilancia e continua;
5. leggere a mano almeno 50 esempi presi a caso;
6. pubblicare `dati/v2`, scrivere nella scheda gli indirizzi a revisione fissa, poi `python3 quaderno/crea_quaderno.py v2`.

Le risposte da imparare sono solo del maestro. Le regole date al maestro sono nostre e non restano negli esempi. I messaggi di chat sono inventati dal maestro: nessuna chat vera.

## Provato e non provato

Provato qui, senza scheda grafica, con le stesse versioni delle librerie e un modello minuscolo a caso con la forma di Qwen3.5:
- il quaderno intero, cella per cella, con Colab finto: con Drive e sessione caduta, e senza Drive;
- interrotto e ripreso dà gli stessi numeri di mai interrotto;
- i pesi fusi danno le stesse uscite di base più adattatore; conversione per llama.cpp e MLX; impronte dello zip;
- i 152 esempi diventano 105.918 pezzi di testo, il più lungo 1.403: come nel registro del 27/12;
- `crea_v2.py` con un maestro finto che sbaglia apposta.

Il 29/12 sono cambiati il formato per iPhone e Mac, lo svuotamento della memoria quando si ripreme "Esegui tutto", il numero dei controlli e `versione.json`. Dopo queste modifiche le due prove che addestrano il modello minuscolo (`prova_motore.py`, `prova_quaderno.py`) **non sono state rilanciate**. Provato a parte: sull'adattatore del 27/12 il formato per iPhone e Mac esce identico, byte per byte, a quello del convertitore dell'app.

**Non provato**:
- il quaderno su Colab vero, con una scheda vera: durata, memoria e formato `float16` sulla T4;
- lo scaricamento del modello vero da 9,3 GB, Google Drive vero e i download del browser;
- l'opzione "modello intero" (compilare llama.cpp, fusione MLX dentro il quaderno);
- accendere gli adattatori convertiti in llama.cpp o su Mac, e nell'app per iPhone;
- `crea_v2.py` con il maestro vero e con Wikipedia in rete (da qui risponde "troppe richieste");
- il peso dei testi: nell'addestramento un numero solo conta come un copione intero, come il 27/12.

## Limiti del controllo sugli esami

Confronta le parole: trova domande uguali o simili, voci e frasi copiate, non la stessa idea detta con parole tutte diverse. In v1 non ha trovato casi di P1, P1b, P5, dell'esame passo per passo e dell'esame generale del 29/12. Ha trovato una richiesta di chat sui vulcani, argomento anche della vecchia prova automatica, e due esempi ripetuti: restano, scritti nella scheda, perché v1 è la copia esatta di ciò che è stato usato.
