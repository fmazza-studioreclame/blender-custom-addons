# blender-custom-addons

Estensioni Blender dello studio, sviluppate con AI per lavoro.
Il repository si pubblica da solo come **repository di estensioni remoto** per Blender:
chi lo aggiunge una volta riceve gli aggiornamenti direttamente da Blender.

## Installazione (una volta per ogni computer)

1. Blender → **Edit › Preferences › Get Extensions**.
2. In alto a destra apri **Repositories** → **+** → **Add Remote Repository**.
3. URL: `https://fmazza-studioreclame.github.io/blender-custom-addons/index.json`
4. Attiva **Check for Updates on Startup**.
5. Nella lista cerca l'estensione (es. *SICIM Linea 3D*) e premi **Install**.

Da quel momento, all'avvio Blender controlla il repository: se c'è una versione nuova
compare il pulsante **Update** in Get Extensions (o *Update All* per aggiornare tutto).

## Estensioni

| Estensione | Cartella | Descrizione |
| --- | --- | --- |
| SICIM Linea 3D | [`extensions/sicim_linea`](extensions/sicim_linea) | Nastro 3D a tre fasce guidato da empty, con scorrimento animato |

## Pubblicare una nuova versione

1. Modifica il codice in `extensions/<id>/`.
2. Aumenta `version` in `extensions/<id>/blender_manifest.toml` (es. `1.0.0` → `1.0.1`).
   **Senza questo passaggio Blender non vede l'aggiornamento.**
3. Merge su `main`: la GitHub Action *Pubblica repository estensioni* impacchetta tutto
   e pubblica `index.json` + zip su GitHub Pages.

## Aggiungere una nuova estensione

Crea `extensions/<id>/` con `__init__.py` e `blender_manifest.toml`
(l'`id` del manifest deve coincidere con il nome della cartella). Al merge viene pubblicata.

Per provarla in locale: `python tools/build_repo.py` crea `dist/` con zip e `index.json`;
lo zip si installa anche a mano da *Get Extensions › Install from Disk*.

## Prima configurazione del repository (già fatta una volta)

GitHub → **Settings › Pages › Build and deployment › Source: GitHub Actions**.
