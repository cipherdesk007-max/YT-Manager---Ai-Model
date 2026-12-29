# YT Manager AI: il modello

L'intelligenza artificiale di **YT Manager AI**, l'app per iPhone e Mac che da una frase scritta in chat fa un video spiegato, con figure 3D e voce.
Gira tutta sui propri dispositivi, senza server.

- **Qui** stanno l'AI e i modelli che le servono.
- **L'app** sta in [YT-Manager-AI](https://github.com/cipherdesk007-max/YT-Manager-AI).

![Disegni fatti dall'AI dell'app](immagini/disegni.jpg)

*Figure disegnate dal modello che l'app usa, prima di diventare scene 3D.*

## La nostra AI

Partiamo da un modello aperto e lo trasformiamo in uno nostro, fatto per un lavoro solo: **usare YT Manager AI e fare video che spiegano bene**.

Che cosa saprà fare in più della base, dalla 2.0:

- **conosce i comandi dell'app**: quali figure disegnare, come metterle insieme, quale movimento far partire;
- **passa dalla frase alla scena giusta**, su qualsiasi argomento;
- **spiega fino alla fine** in 60-90 secondi, con i fatti presi dalle fonti;
- **controlla il proprio lavoro**: guarda ogni scena, trova quella sbagliata e la rifà;
- **impara dai video approvati** da chi la usa.

| Versione | Che cos'è | Stato |
|---|---|---|
| **1.0** | La base (Qwen3.5 4B), guidata dalle istruzioni e dai controlli scritti per l'app | in uso |
| **2.0** | **La nostra**: la base modificata e addestrata sui comandi dell'app finita | in lavorazione |

Una versione nuova esce solo se batte quella in uso su argomenti mai visti, con i criteri scritti prima della prova.

## Come arriva nell'app

1. L'app legge [`ai.json`](ai.json): dice qual è la versione più nuova e dove sono i suoi file.
2. Scarica i pezzi dalle [release](https://github.com/cipherdesk007-max/YT-Manager---Ai-Model/releases) e controlla l'impronta di ognuno.
3. La prova sul telefono; se non funziona resta con quella di prima.

Non serve reinstallare l'app.

## I modelli di partenza

Le copie stanno nella release [`modelli-1`](https://github.com/cipherdesk007-max/YT-Manager---Ai-Model/releases/tag/modelli-1), con l'elenco in `modelli.json`. Sono i modelli aperti da cui partiamo, ognuno col suo autore e la sua licenza: in quella release sono ancora gli originali. Le nostre versioni modificate avranno una release propria (`ai-2.0`, `ai-2.1`...), con scritto che cosa è cambiato.

| Serve a | Modello | Dove gira | Peso | Licenza |
|---|---|---|---|---|
| Capire, scrivere, guardare le figure | [Qwen3.5 4B](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit), convertito da mlx-community | iPhone | 3,1 GB | Apache 2.0 |
| Riserva quando la memoria è poca | [Qwen3.5 2B](https://huggingface.co/mlx-community/Qwen3.5-2B-4bit), convertito da mlx-community | iPhone | 1,8 GB | Apache 2.0 |
| Disegnare | [Bonsai Image 4B](https://huggingface.co/prism-ml/bonsai-image-ternary-4B-mlx-2bit) di Prism ML, da FLUX.2 klein 4B | iPhone | 3,9 GB | Apache 2.0 |
| Trasformare un disegno in oggetto 3D | [TripoSplat](https://huggingface.co/VAST-AI/TripoSplat) di VAST, con DINOv3 di Meta | iPhone | 3,0 GB | MIT; DINOv3 License |
| Parlare | [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) di Supertone | iPhone e Mac | 0,4 GB | OpenRAIL-M |
| Testi, versione grande (facoltativa) | [Bonsai 2 9B](https://huggingface.co/prism-ml/Ternary-Bonsai-2-9B-mlx-2bit) di Prism ML, da Qwen3.5 9B. Created using Bonsai by Prism ML | iPhone | 3,5 GB | Apache 2.0 |
| Testi sul Mac | [Qwen3.5 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) e [9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF), convertiti da Unsloth | Mac | 2,7 e 5,7 GB | Apache 2.0 |

I testi delle licenze sono in [`licenze/`](licenze) e nella release. Quella della voce (OpenRAIL-M) ha limiti d'uso che valgono per chiunque la usi: per esempio, non si diffonde una voce generata senza dire che è generata.

## Che cosa c'è qui

| Cartella | Contenuto |
|---|---|
| [`laboratorio/`](laboratorio/LEGGIMI.md) | L'app per far gareggiare due modelli (Sala gara), l'esame da 280 domande, il quaderno per addestrare su una scheda grafica gratuita, i dati e l'ultimo adattatore provato, che non ha passato l'esame |
| `ai.json` | La versione in uso, letta dall'app |
| `strumenti/` | Il programma che copia i modelli nella release, con revisioni fisse e impronte controllate |
| `licenze/` | I testi delle licenze |
| `.github/workflows/` | Lo stesso programma, lanciato sui server di GitHub |
