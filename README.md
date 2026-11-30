# ⚓ Controlla Prezzi Crociere (MSC & Costa)

Sistema automatico per monitorare **giorno per giorno** i prezzi di singole crociere **MSC Crociere** e **Costa Crociere**, salvare lo storico in JSON/CSV e visualizzare l'andamento estivo su una **dashboard web su GitHub Pages**.

## Cosa fa

- **Raccolta automatica giornaliera** tramite **GitHub Actions** (ogni mattina alle 07:00 UTC + avvio manuale `workflow_dispatch`).
- **Prezzi per singola data di partenza** (es. `2027-07-18`): estrae il prezzo minimo solo crociera, eventuali pacchetti volo e il dettaglio per categoria cabina (**Interna, Esterna, Balcone, Suite**), oltre a tariffa e percentuale di riempimento.
- **Storico persistente nel repository**:
  - `data/history.json` (e copia sincronizzata in `docs/data/history.json`)
  - `data/prices.csv` (e `docs/data/prices.csv`, codifica UTF-8 con BOM pronta per Excel)
- **Dashboard Web interattiva (`docs/`)** con:
  - Grafico temporale della singola crociera (con curve per categoria cabina e linea **Prezzo Target**)
  - Modalità **Confronto Multi-Crociera** (in € o variazione %)
  - Filtri intervallo (`Tutto`, `90g`, `30g`, `7g`) e tema Chiaro/Scuro
  - Export **CSV singola crociera** o **CSV completo** direttamente dal browser

> **Nota tecnica su MSC & Costa**: i domini diretti `msccrociere.it` e `costacrociere.it` applicano blocchi anti-bot (HTTP 401/403) verso gli IP cloud di GitHub Actions. L'adapter principale legge quindi i dati pubblici strutturati di `crocierissime.it` (che aggrega ufficialmente le partenze MSC e Costa in EUR con tutte le categorie cabina), garantendo esecuzioni stabili nel cloud. È comunque incluso un adapter generico HTML/JSON-LD per altri URL.

---

## Avvio rapido su GitHub (gratis, anche a PC spento)

1. **Crea un repository su GitHub** e carica questa cartella (`git init`, `git add .`, `git commit -m "init"`, `git push`).
2. **Abilita i permessi di scrittura per GitHub Actions** (di solito già attivi grazie a `permissions: contents: write` nel workflow; se servisse, controlla *Settings → Actions → General → Workflow permissions → Read and write permissions*).
3. **Attiva GitHub Pages**:
   - Vai su **Settings → Pages**
   - In *Build and deployment → Source*, scegli **Deploy from a branch**
   - Seleziona il branch `main` e la cartella **`/docs`**, poi clicca **Save**.
4. **Primo test manuale**:
   - Vai su **Actions → Monitoraggio Giornaliero Prezzi Crociere → Run workflow**.
   - Dopo ~30 secondi troverai i nuovi dati committati e la tua dashboard online all'indirizzo `https://<tuo-utente>.github.io/<tuo-repo>/`.

---

## Scegliere le tue crociere estive

### 1. Trova facilmente URL e date disponibili da terminale

```bash
pip install -r requirements.txt

# Cerca crociere MSC di luglio
python -m tracker search --company msc --month luglio

# Cerca crociere Costa per nave (es. Smeralda o Toscana)
python -m tracker search --company costa --query smeralda
```

### 2. Modifica `config/cruises.json`

Aggiungi o modifica le voci in [`config/cruises.json`](config/cruises.json):

```json
{
  "id": "msc-armonia-luglio-2027",
  "name": "MSC Armonia - Adriatico (18 Lug 2027)",
  "company": "MSC Crociere",
  "url": "https://www.crocierissime.it/offerta-crociere/crociera-msc-msc-armonia-adriatico-9717826",
  "departure_date": "2027-07-18",
  "target_price_eur": 780,
  "notes": "Partenza specifica estiva",
  "enabled": true
}
```

- `departure_date` (consigliato): fissa la **data esatta di partenza** (`YYYY-MM-DD`) così il grafico segue sempre la **stessa identica crociera**. Se omesso, viene tracciata la partenza più economica dell'itinerario.
- `target_price_eur` (opzionale): mostra una linea tratteggiata verde sul grafico.

---

## Uso in locale

```bash
# 1. Aggiorna i prezzi di oggi
python -m tracker run

# 2. Elenca le crociere configurate
python -m tracker list

# 3. Apri la dashboard web in locale (http://localhost:8000)
python -m http.server -d docs 8000

# 4. Esegui i test automatici
python -m unittest discover -s tests -v
```
