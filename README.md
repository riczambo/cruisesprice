# ⚓ Controlla Prezzi Crociere (MSC & Costa)

Sistema automatico per monitorare **giorno per giorno** i prezzi di singole crociere **Costa Crociere** e **MSC Crociere**, salvare lo storico in JSON/CSV e visualizzare l'andamento estivo su una **dashboard web su GitHub Pages**.

## Cosa fa

- **Raccolta automatica giornaliera** tramite **GitHub Actions** (ogni mattina alle 07:00 UTC + avvio manuale `workflow_dispatch`).
- **Prezzi ufficiali Costa Crociere** direttamente da `www.costacrociere.it` (con link **"Offerta ↗"** diretto alla pagina ufficiale della singola crociera).
- **Prezzi MSC Crociere** tramite `crocierissime.it` (con dettaglio per categoria cabina: **Interna, Esterna, Balcone, Suite**).
- **Storico persistente nel repository**:
  - `data/history.json` (e copia sincronizzata in `docs/data/history.json`)
  - `data/prices.csv` (e `docs/data/prices.csv`, codifica UTF-8 con BOM pronta per Excel)
- **Dashboard Web interattiva (`docs/`)** con:
  - Grafico temporale della singola crociera (con curve attivabili per categoria cabina)
  - Modalità **Confronto Multi-Crociera** (in € o variazione %)
  - Filtri intervallo (`Tutto`, `90g`, `30g`, `7g`) e tema Chiaro/Scuro
  - Export **CSV singola crociera** o **CSV completo** direttamente dal browser

> **Nota trasparente su `msccrociere.it` vs `costacrociere.it`**:
> - **`costacrociere.it`** espone API pubbliche accessibili senza blocchi anti-bot: prezzi e link puntano direttamente al sito ufficiale Costa.
> - **`msccrociere.it`** blocca con protezione Akamai (`HTTP 401 Unauthorized`) sia le richieste HTTP sia i browser headless automatici come quelli usati su GitHub Actions. Per le crociere MSC il tracker usa quindi i dati pubblici di `crocierissime.it` (che aggrega le partenze MSC in EUR). Se preferisci monitorare solo crociere ufficiali Costa, ti basta rimuovere o disabilitare (`"enabled": false`) le voci MSC in `config/cruises.json`.

---

## Avvio rapido su GitHub (gratis, anche a PC spento)

1. **Abilita GitHub Pages**:
   - Vai su **Settings → Pages**
   - In *Build and deployment → Source*, scegli **Deploy from a branch**
   - Seleziona il branch `main` e la cartella **`/docs`**, poi clicca **Save**.
2. **Primo test manuale**:
   - Vai su **Actions → Monitoraggio Giornaliero Prezzi Crociere → Run workflow**.
   - Dopo ~30 secondi troverai i nuovi dati committati e la tua dashboard online all'indirizzo `https://<tuo-utente>.github.io/<tuo-repo>/`.

---

## Scegliere le tue crociere estive

### 1. Trova facilmente URL e date disponibili da terminale

```bash
pip install -r requirements.txt

# Cerca crociere ufficiali Costa di luglio (restituisce URL costacrociere.it)
python -m tracker search --company costa --month luglio

# Cerca crociere MSC di luglio (restituisce URL crocierissime.it)
python -m tracker search --company msc --month luglio
```

### 2. Modifica `config/cruises.json`

Esempio per una partenza **Costa Crociere** dal sito ufficiale:

```json
{
  "id": "costa-smeralda-luglio-2027",
  "name": "Costa Smeralda - Mediterraneo (15 Lug 2027)",
  "company": "Costa Crociere",
  "url": "https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html",
  "departure_date": "2027-07-15",
  "enabled": true
}
```

- `departure_date`: fissa la **data esatta di partenza** (`YYYY-MM-DD`) così il grafico segue sempre la **stessa identica crociera**.
- `offer_url` (opzionale): se impostato, il pulsante **"Offerta ↗"** nella dashboard apre questo URL invece di `url`.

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
