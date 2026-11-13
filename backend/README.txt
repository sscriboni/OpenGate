EdgeAI OpenGate Backend Demo - v1.0.0 (Novembre 2025)
=====================================================

Sistema di riconoscimento targhe e controllo accessi con YOLOv8 + EasyOCR + FastAPI + SQLite.

──────────────────────────────
📂 Contenuto del pacchetto
──────────────────────────────
app.py               → backend principale (FastAPI)
database.py          → gestione database SQLite
simula_esp32_cam.py  → simulatore per test da PC
requirements.txt     → librerie necessarie
testimages/          → cartella immagini di test per il simulatore
uploads/             → cartella immagini ricevute dal server
opengate.db          → database SQLite demo
backend.log          → log automatico persistente

──────────────────────────────
💻 Installazione su Windows
──────────────────────────────
1. Apri il prompt dei comandi (cmd) o PowerShell.
2. Crea e attiva l’ambiente virtuale:
   python -m venv venv
   venv\Scripts\activate
3. Installa le dipendenze:
   pip install -r requirements.txt
4. Avvia il backend:
   python app.py
5. Apri nel browser:
   http://localhost:8080/plates

──────────────────────────────
🐧 Installazione su Raspberry Pi
──────────────────────────────
1. Aggiorna il sistema:
   sudo apt update && sudo apt install -y python3-venv python3-pip libgl1 libglib2.0-0
2. Crea il progetto e attiva l’ambiente:
   python3 -m venv venv
   source venv/bin/activate
3. Installa le dipendenze:
   pip install -r requirements.txt
4. Avvia il backend:
   python3 app.py
5. Accedi da un browser di rete:
   http://<IP_RASPBERRY>:8080/plates

──────────────────────────────
⚡ Simulatore ESP32-CAM
──────────────────────────────
Per testare il backend senza ESP32:
1. Inserisci alcune immagini .jpg nella cartella testimages/
2. Verifica o modifica l’indirizzo del server nel file simula_esp32_cam.py:
   BACKEND_URL = "http://localhost:8080/api/v1/opengate/upload"
3. Avvia il simulatore:
   python simula_esp32_cam.py
4. Le richieste POST verranno inviate al backend ogni 15 secondi.

──────────────────────────────
🧩 Interfacce web
──────────────────────────────
/plates   → gestione targhe e orari
/log      → visualizza ultimi accessi
/gallery  → immagini ricevute

──────────────────────────────
📋 Database demo incluso
──────────────────────────────
AA123AA | 08:00–20:00 | autorizzata
BB456BB | 00:00–23:59 | autorizzata
CC789CC | 09:00–17:00 | autorizzata

──────────────────────────────
🪶 Licenza e note
──────────────────────────────
Questo pacchetto è una demo CC0 (uso libero).
Immagini incluse: targhe internazionali generiche (licenza CC0).
Compatibile con Raspberry Pi 4/5 e Windows 10/11.

──────────────────────────────
🔧 Supporto futuro
──────────────────────────────
Versioni future includeranno:
- autenticazione web
- dashboard in tempo reale
- gestione utenti e RFID
- protocollo HTTPS sicuro
──────────────────────────────
