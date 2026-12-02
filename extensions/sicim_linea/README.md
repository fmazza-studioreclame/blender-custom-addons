# SICIM Linea 3D

Nastro 3D a tre fasce (centrale *Interno* + laterali *Esterno*) che corre lungo un percorso
definito da empty, con animazione di scorrimento procedurale.

Pannello: **Viewport 3D › Sidebar (N) › SICIM Linea**. Tutti i comandi hanno un suggerimento al passaggio del mouse.

## Flusso di lavoro

1. Disegna il percorso con una normale curva Bezier. Il **tilt** dei punti decide la rotazione
   iniziale del nastro, il **radius** la larghezza iniziale.
   In alternativa **Nuova da forma** crea una spirale (raggio e passo iniziale/finale, giri),
   una sinusoide (ampiezza iniziale/finale, frequenza, fase) o un cerchio/ellisse/arco:
   la curva si vede già mentre regoli i parametri, e i parametri restano modificabili dopo
   (pannello, con la curva o la linea selezionata). La linea creata su una forma è **vincolata**:
   gli empty seguono la forma e si possono solo torcere (R Z Z) e scalare.
   **Svincola dalla forma** li rende di nuovo liberi; **Vincola alla forma** li rimette sulla forma.
2. Seleziona la curva → **Nuova linea dalla curva**. Viene creato un empty per ogni punto di controllo
   (collezione `SICIM_Linee/<linea>_Punti`).
3. Da qui lavori sugli empty, in Object Mode:
   - **G** sposta il punto, la linea lo segue;
   - **R Z Z** (o i pulsanti *Torsione*) torce il nastro attorno alla direzione di marcia;
   - gli empty si allineano da soli alla curva; il primo e l'ultimo sono **a direzione libera**
     (freccia singola): ruotali per decidere da dove entra ed esce la linea;
   - **S** scala le maniglie della Bezier in quel punto (0 = spigolo, 1 = morbida, oltre = più ampia);
     la **Larghezza** si regola dal pannello;
   - gli empty sono in X-ray: si vedono e si selezionano anche dietro il nastro;
   - **Inserisci dopo** / **Rimuovi** aggiungono o tolgono punti e rinumerano da soli;
   - gli empty si possono animare con i keyframe: la linea si muove con loro.
4. **Ripristina dalla curva** riporta i punti selezionati dove sono sulla curva sorgente
   (finché la linea ha lo stesso numero di punti della curva).
5. Se modifichi di nuovo la curva sorgente, **Rigenera punti** riposiziona gli empty
   riusandoli in ordine (animazioni, larghezza e tensione restano; la rotazione a scelta).

## Animazione di scorrimento

Per ogni linea: modalità (*Disegna*, *Scia*, *Disegna e cancella*, *Manuale*), fotogramma di inizio,
durata e una **curva di velocità** (nodo Float Curve) modificabile direttamente nel pannello, con preset.

## Empty all'inizio e alla fine del nastro

Ogni linea ha due empty, `<linea>_Inizio` e `<linea>_Fine`, che seguono l'inizio e la fine del
**tratto visibile** mentre il nastro scorre (in *Disegna* la Fine è la punta che disegna).
Sono **sferici**, per distinguerli dai punti. Assi come i punti: **Z** = direzione di marcia, **X** = larghezza, **Y** = faccia.
Pannello **Empty inizio / fine** per selezionarli.

- Imparenta all'empty un oggetto (Ctrl+P › Object) o usalo come istanza di una collezione.
- Imparenta un emettitore di particelle per una scia: l'emettitore viaggia con la testa del nastro.
- Puoi spostarli, ruotarli e scalarli: il valore resta come offset rispetto al nastro.

Funzionano con il parent *Vertex (Triangle)* su sei vertici sciolti che i nodi mettono in testa alla
mesh (non si vedono nel render). Non cambiare il tipo di parent né i vertici.

## Più linee

Ogni linea ha oggetto, collezione di punti e node group propri, quindi forma, materiali e tempi
sono indipendenti. *Nuova linea* con una linea già selezionata ne copia le impostazioni.

## Dopo un aggiornamento dell'addon

*Avanzate › Aggiorna nodi* ricostruisce il node group con la nuova versione conservando
parametri, materiali e curva di velocità.

## Novita'

**1.5.1**
- Gli empty *Inizio* / *Fine* sono sferici, per non confonderli con i punti della linea (quelli dei file già fatti si convertono da soli all'apertura).

**1.5.0**
- Empty `<linea>_Inizio` e `<linea>_Fine` che seguono le estremità del nastro mentre scorre, per imparentare oggetti o un emettitore di particelle (scia).
- **Dopo l'aggiornamento** premi *Avanzate › Aggiorna nodi di tutte le linee*: le linee esistenti ricevono i due empty.

**1.4.0**
- Spirale: *Profilo* (il raggio si stringe in modo morbido invece che a cono dritto) e *Coda* (tratto d'ingresso tangente al primo giro, con *Curva coda* per farlo ad arco).

**1.3.1**
- Funziona anche su Blender 5.2 (prima richiedeva la 5.3).

**1.3.0**
- *Nuova da forma*: anteprima dal vivo della curva mentre regoli i parametri.
- I parametri restano salvati sulla curva e si modificano dal pannello: la curva si ricostruisce.
- Linee vincolate alla forma: posizione e direzione degli empty vengono dalla forma, resta la torsione
  di ogni punto (anche se cambi numero di punti, tilt o sposti la curva). Pulsanti *Svincola* / *Vincola*.

**1.2.0**
- La scala dell'empty (tasto S) regola le maniglie della Bezier in quel punto.
- Curve parametriche: spirale, sinusoide, cerchio/ellisse.
- *Ripristina dalla curva* per i punti selezionati.
- Empty in X-ray: visibili e selezionabili anche dietro il nastro.
- Dopo l'aggiornamento: *Avanzate › Aggiorna nodi di tutte le linee* (converte da sola tensione e visualizzazione).

**1.1.0**
- Nastro continuo: corretta l'estrusione che lo divideva in blocchi, fondo saldato alle pareti.
- Niente piu' ondulazioni (risoluzione alta della Bezier prima del campionamento).
- Gli empty si allineano da soli alla curva: resta libera solo la torsione (R Z Z).
- Estremita' a direzione libera (freccia singola): ruotale per orientare inizio e fine della linea.
  Casella *Direzione libera* per farlo anche su un punto intermedio.
- Casella *Fascia centrale* per includere o escludere la fascia centrale.
- Node group ordinato in frame commentati.
- **Dopo l'aggiornamento** premi *Avanzate › Aggiorna nodi di tutte le linee*: le linee create con la 1.0.0
  vengono convertite alla nuova convenzione degli empty senza cambiare forma.

## Dettagli tecnici

- L'ordine dei punti lungo la linea segue il **nome** degli empty (`<linea>_P000`, `_P001`, …).
- Convenzione dell'empty: **X** = larghezza del nastro, **Z** = direzione di marcia (la freccia), **Y** = faccia.
  Scala X = larghezza (dal pannello), scala Z = lunghezza maniglie (tasto S).
- L'orientamento è calcolato punto per punto dagli empty (nessun Minimum Twist), quindi è
  stabile in qualsiasi direzione e muovere un punto cambia solo i tratti vicini.
