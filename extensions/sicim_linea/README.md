# SICIM Linea 3D

Nastro 3D a tre fasce (centrale *Interno* + laterali *Esterno*) che corre lungo un percorso
definito da empty, con animazione di scorrimento procedurale.

Pannello: **Viewport 3D › Sidebar (N) › SICIM Linea**. Tutti i comandi hanno un suggerimento al passaggio del mouse.

## Flusso di lavoro

1. Disegna il percorso con una normale curva Bezier. Il **tilt** dei punti decide la rotazione
   iniziale del nastro, il **radius** la larghezza iniziale.
2. Seleziona la curva → **Nuova linea dalla curva**. Viene creato un empty per ogni punto di controllo
   (collezione `SICIM_Linee/<linea>_Punti`).
3. Da qui lavori sugli empty, in Object Mode:
   - **G** sposta il punto, la linea lo segue;
   - **R Y Y** (o i pulsanti *Torsione*) torce il nastro attorno alla direzione di marcia;
   - **Larghezza** e **Tensione** si regolano dal pannello (la scala dell'empty è bloccata apposta);
   - **Inserisci dopo** / **Rimuovi** aggiungono o tolgono punti e rinumerano da soli;
   - gli empty si possono animare con i keyframe: la linea si muove con loro.
4. Se modifichi di nuovo la curva sorgente, **Rigenera punti** riposiziona gli empty
   riusandoli in ordine (animazioni, larghezza e tensione restano; la rotazione a scelta).

## Animazione di scorrimento

Per ogni linea: modalità (*Disegna*, *Scia*, *Disegna e cancella*, *Manuale*), fotogramma di inizio,
durata e una **curva di velocità** (nodo Float Curve) modificabile direttamente nel pannello, con preset.

## Più linee

Ogni linea ha oggetto, collezione di punti e node group propri, quindi forma, materiali e tempi
sono indipendenti. *Nuova linea* con una linea già selezionata ne copia le impostazioni.

## Dopo un aggiornamento dell'addon

*Avanzate › Aggiorna nodi* ricostruisce il node group con la nuova versione conservando
parametri, materiali e curva di velocità.

## Dettagli tecnici

- L'ordine dei punti lungo la linea segue il **nome** degli empty (`<linea>_P000`, `_P001`, …).
- Convenzione dell'empty: **X** = larghezza del nastro, **Y** = direzione di marcia, **Z** = faccia.
  Scala X = larghezza, scala Y = tensione.
- L'orientamento è calcolato punto per punto dagli empty (nessun Minimum Twist), quindi è
  stabile in qualsiasi direzione e muovere un punto cambia solo i tratti vicini.
