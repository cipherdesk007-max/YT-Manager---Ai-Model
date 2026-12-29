# L'adattatore del 27 dicembre, pronto per essere messo in gara

**Non ha passato l'esame P5 (2 criteri su 4) e non va nell'app.** Sta qui solo come concorrente "migliorato" da mostrare con questo esito. Numeri in `training/fatti/RISULTATI.md`, ramo `lavori/modello`.

È lo stesso adattatore di `training/fatti/non-consegnato/adattatore-maestro` (impronta `ecf5e34f...3947`), cambiato solo di formato. **Nessuno dei due formati è stato ancora acceso o misurato.**

| File | A che serve | Impronta sha256 |
|---|---|---|
| `adattatore-maestro-27-12.gguf` | llama.cpp: si accende sopra la base con `--lora` | `80938951e65dbf0ccf2119f37fe43ead8bffd182fe47d42267bca8c23806d245` |

- Fatto con `convert_lora_to_gguf.py` di llama.cpp **b12397**. Con la versione b13792 due pezzi vengono uniti in uno (`attn_qkv_gate`) e 12 pezzi dell'adattatore non trovano posto nei file Q4 comuni: non usarla.
- Controllato: tutti i 200 pezzi hanno il loro posto in un file Q4 di Qwen3.5-4B.
- Per la gara: stesso file di partenza per tutti e due, `--lora` solo per il "migliorato". Così cambia una cosa sola.
- Nell'esame P5 l'adattatore stava sopra pesi a 4 bit "simulati": sopra un file Q4 di llama.cpp i risultati possono essere un po' diversi.

Base: Qwen/Qwen3.5-4B, Apache 2.0. Esempi scritti da Qwen3.6-35B-A3B, Apache 2.0, su frasi di Wikipedia in italiano, CC BY-SA.
