# OpenGate
Architettura e Funzionalità di EdgeAI OpenGate
1. Panoramica del Sistema
EdgeAI OpenGate è un sistema integrato per il controllo degli accessi veicolari, progettato per automatizzare l'apertura di un cancello tramite il riconoscimento ottico delle targhe (ALPR - Automatic License Plate Recognition).

Il sistema adotta un'architettura ibrida Edge-to-Core:

Edge Node (Hardware): Un dispositivo a basso costo e basso consumo installato sul perimetro (ESP32-CAM) che gestisce la sensoristica fisica, l'acquisizione delle immagini e l'azionamento dei relè.

Core Server (Backend): Un server locale che riceve le immagini, esegue l'inferenza tramite reti neurali (YOLOv8) e motori OCR (EasyOCR), interroga il database e restituisce l'esito dell'autorizzazione.

Questa separazione garantisce che il dispositivo sul campo rimanga snello e reattivo, delegando il carico computazionale dell'intelligenza artificiale a una macchina dedicata.

2. Architettura Hardware (Edge Node)
Il cuore hardware del progetto è basato su una scheda ESP32-CAM (AI-Thinker). Per garantire la massima affidabilità ed evitare conflitti fisici al boot, l'utilizzo della MicroSD è stato disabilitato, liberando così i pin necessari per la sensoristica.

Componenti e Cablaggio
Microcontrollore: ESP32-CAM con modulo fotocamera OV2640.

Sensore di Presenza (VL53L1X): Un sensore laser Time-of-Flight (ToF) montato sul bus I2C (Pin 14, 15). Misura la distanza del veicolo al millimetro, risultando immune alle variazioni di colore del veicolo o alla luce solare diretta.

Sensore di Luminosità (BH1750): Condivide il bus I2C con il sensore di distanza. Misura i Lux ambientali per determinare se attivare il flash LED della fotocamera (Pin 4), ottimizzando i consumi ed evitando foto sovraesposte di giorno.

Display Diagnostico (OLED SSD1306): Un piccolo schermo I2C integrato nel box per fornire feedback visivo istantaneo sullo stato del sistema, l'indirizzo IP e la distanza rilevata, facilitando la manutenzione in loco.

Attuatori (Relè): Due moduli relè optoisolati. Il primo (Pin 13) aziona fisicamente l'apertura del cancello. Il secondo (Pin 2) governa un semaforo rosso o una luce di segnalazione per indicare un accesso negato.

Pulsante Multi-funzione (Pin 12): Un pin di input con resistenza di pull-up. Se premuto all'avvio, innesca un BIST (Built-In Self Test) dell'hardware. Se premuto per 5 secondi durante il normale funzionamento, esegue un ripristino di fabbrica delle reti WiFi.

3. Logica Firmware (C++)
Il firmware dell'ESP32 è scritto in C++ ed è basato su una solida Macchina a Stati Finiti (FSM). Il codice è rigorosamente asincrono (non-bloccante): sfrutta la funzione millis() al posto dei classici delay(), garantendo che la lettura dei sensori e l'aggiornamento del display avvengano fluidamente senza interruzioni.

Stati della Macchina (FSM)
STATE_IDLE: Lo stato di riposo. Il sistema monitora continuamente la distanza tramite il sensore ToF. Se la distanza scende sotto una soglia predefinita (es. 100 cm), passa allo stato successivo.

STATE_PRESENT: Un veicolo è nell'area di lettura. Il semaforo rosso si accende. L'ESP32 valuta la luce ambientale, scatta una foto (attivando il flash se necessario) e invia i byte grezzi (JPEG) al server. Rimane in attesa della risposta JSON.

Se il server non rileva una targa, il sistema rimane in questo stato e scatta una nuova foto dopo un tempo minimo (ritentativo automatico).

STATE_TRANSIT: Il server ha autorizzato l'accesso. Il relè del cancello si eccita per il tempo prestabilito (es. 2 secondi) e la luce di stop si spegne.

STATE_CLOSING: Stato di attesa post-transito o post-rifiuto. Il sistema attende che l'area sorvegliata dal laser torni libera (distanza > soglia di uscita) per un tempo di sicurezza ("Detection Delay"), prima di tornare in STATE_IDLE.

Connettività Dinamica
Il dispositivo implementa WiFiManager e la libreria Preferences (NVS). Al primo avvio, l'ESP32 genera un Access Point (Captive Portal). L'utente può collegarsi tramite smartphone per inserire le credenziali della propria rete WiFi e definire l'URL esatto del backend Python, rendendo il dispositivo plug-and-play e indipendente da configurazioni cablate nel codice.

4. Architettura Software (Backend Server)
Il server è sviluppato in Python utilizzando il framework FastAPI, scelto per la sua elevata velocità e per il supporto nativo all'asincronia, ideale per gestire le richieste HTTP in arrivo dal cancello. Può essere delpoyato su un server Linux o un semplice Raspberry PI 4 (minimo).

Pipeline di Elaborazione
Ingestione (API Endpoint): L'endpoint POST /api/v1/opengate/upload riceve i byte grezzi dell'immagine e i metadati (ID dispositivo, distanza).

Object Detection (YOLOv8): L'immagine viene elaborata da un modello YOLO pre-addestrato per individuare esclusivamente la "bounding box" (le coordinate fisiche) della targa all'interno della foto.

Optical Character Recognition (EasyOCR): Se YOLO individua una targa, la regione di interesse viene ritagliata e passata a EasyOCR, che estrae la stringa alfanumerica eliminando spazi e caratteri spuri.

Validazione (Database SQLite): La stringa letta viene confrontata con una tabella di targhe autorizzate tramite l'ORM SQLAlchemy. Il sistema verifica sia l'esistenza della targa sia che l'orario corrente rientri nella finestra di accesso consentita per quello specifico veicolo.

Gestione delle Risposte
Il server comunica con l'ESP32 restituendo un payload JSON rigoroso con tre possibili scenari:

RESULT_AUTHORIZED: Targa riconosciuta e nel database. Il cancello si apre.

RESULT_DENIED: Targa riconosciuta ma non autorizzata (o fuori orario). Accesso bloccato.

RESULT_NO_PLATE: Nessuna targa individuata nell'immagine (es. foto mossa o riflesso). Il server lo comunica all'ESP32 per innescare un nuovo scatto.

Dashboard e Log
Il backend include un'interfaccia web integrata (generata con HTMLResponse di FastAPI) che offre tre funzionalità amministrative:

Gestione Targhe: Una pagina CRUD per aggiungere o rimuovere targhe autorizzate e definire gli orari di accesso.

Galleria: Un visualizzatore delle immagini scattate dal dispositivo, completo di "bounding box" disegnate in sovrimpressione sulle targhe riconosciute.

Log Accessi: Un registro storico che tiene traccia di ogni tentativo di accesso, della data, dell'ora e dell'esito dell'autorizzazione.
