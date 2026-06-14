# EdgeAI OpenGate Backend Demo - Simulatore ESP32-CAM
# Invia immagini al backend simulando l'hardware reale

import requests, time, os

# 1. URL aggiornato con la nuova rotta
BACKEND_URL = "http://localhost:8080/api/v1/opengate/upload"
UPLOAD_DIR = "testimages"


def send_image(filename):
    filepath = os.path.join(UPLOAD_DIR, filename)

    with open(filepath, "rb") as f:
        # Leggiamo i byte grezzi della foto (esattamente come fa l'ESP32)
        image_bytes = f.read()

    # Simuliamo i parametri che manderebbe il codice C++
    params = {
        "device_id": "SIMULATORE_PYTHON",
        "distance": 150  # Simuliamo che l'auto sia a 150 cm
    }

    # Diciamo al server che stiamo mandando un file JPEG puro
    headers = {
        "Content-Type": "image/jpeg"
    }

    print(f"[{time.strftime('%H:%M:%S')}] Inviando {filename}...")

    try:
        # Usiamo data=image_bytes invece di files=...
        r = requests.post(BACKEND_URL, params=params, data=image_bytes, headers=headers)
        print(f" => Risposta Server: {r.status_code} | {r.text}\n")
    except requests.exceptions.ConnectionError:
        print(" ❌ Errore: Impossibile connettersi al server. Hai avviato app.py?\n")


if __name__ == "__main__":
    print("=== Simulatore ESP32-CAM Avviato ===")
    print("Premi Ctrl+C per uscire.\n")

    # Controllo che la cartella esista
    if not os.path.exists(UPLOAD_DIR):
        os.makedirs(UPLOAD_DIR)
        print(f"⚠️ Cartella '{UPLOAD_DIR}' creata. Mettici dentro delle foto di auto (.jpg) e riavvia!")
    else:
        while True:
            # Prende solo i file jpg
            images = [img for img in os.listdir(UPLOAD_DIR) if img.lower().endswith((".jpg", ".jpeg"))]

            if not images:
                print(f"⚠️ Nessuna foto .jpg trovata in '{UPLOAD_DIR}'. Aggiungine qualcuna!")
                break

            for img in images:
                send_image(img)
                time.sleep(15)  # Attende 15 secondi tra una foto e l'altra (30 erano un po' troppi per i test!)