# EdgeAI OpenGate Backend Demo - v1.0.0 (Novembre 2025)
# FastAPI backend con YOLOv8, EasyOCR e database SQLite
# Compatibile con Windows e Raspberry Pi
# Log persistente: backend.log

import html
import logging
import re
import time
from datetime import datetime
from pathlib import Path

import easyocr
import numpy as np
from PIL import Image
from fastapi import FastAPI, Form, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO

from database import SessionLocal, init_db, Plate, AccessLog

# === Logging persistente ===
logging.basicConfig(
    filename="backend.log",
    level=logging.DEBUG,
    format="%(asctime)s | %(levelname)-8s | %(filename)s:%(lineno)d | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("OpenGate")

# === FastAPI setup ===
app = FastAPI(title="OpenGate Backend Demo DB")
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# === Database ===
init_db()
logger.info("Database SQLite inizializzato.")

# === Modelli YOLO + OCR ===
YOLO_WEIGHTS = Path("yolo_plate.pt")
if not YOLO_WEIGHTS.exists():
    logger.info("Scarico modello YOLOv8n...")
    YOLO("yolov8n.pt")
yolo_model = YOLO(str(YOLO_WEIGHTS))
reader = easyocr.Reader(['en'], gpu=False)
logger.info("Modelli YOLOv8n ed EasyOCR caricati.")

# === Gestione targhe HTML ===
@app.get("/")
def root():
    return RedirectResponse("/plates", status_code=303)

@app.get("/plates", response_class=HTMLResponse)
def plates_page():
    with SessionLocal() as db:
        plates = db.query(Plate).all()
        rows = "".join(
            f"<tr><td>{html.escape(p.plate_number)}</td>"
            f"<td>{p.start_time.strftime('%H:%M')}</td>"
            f"<td>{p.end_time.strftime('%H:%M')}</td>"
            f"<td><form action='/plates/delete' method='post'>"
            f"<input type='hidden' name='plate_id' value='{p.id}'>"
            f"<button type='submit'>Rimuovi</button></form></td></tr>"
            for p in plates
        )
        count = len(plates)
    page_html = f"""
    <html><body style='font-family:sans-serif'>
    <h2>Targhe autorizzate ({count})</h2>
    <table border='1' cellspacing='0' cellpadding='6'>
    <tr><th>Targa</th><th>Inizio</th><th>Fine</th><th>Azioni</th></tr>
    {rows or "<tr><td colspan=4><i>Nessuna targa</i></td></tr>"}
    </table><hr>
    <form action='/plates/add' method='post'>
      <input type='text' name='plate' placeholder='Targa' required maxlength='12'>
      <input type='time' name='start' value='00:00'>
      <input type='time' name='end' value='23:59'>
      <button type='submit'>Aggiungi / Aggiorna</button>
    </form>
    <p><a href='/gallery'>Galleria</a> | <a href='/log'>Log accessi</a></p>
    </body></html>"""
    return HTMLResponse(page_html)

@app.post("/plates/add")
def add_plate(plate: str = Form(...), start: str = Form(...), end: str = Form(...)):
    with SessionLocal() as db:
        try:
            clean_plate = re.sub(r"[^A-Z0-9]", "", plate.upper())
            if clean_plate:
                s_time = datetime.strptime(start, "%H:%M").time()
                e_time = datetime.strptime(end, "%H:%M").time()
                existing = db.query(Plate).filter_by(plate_number=clean_plate).first()
                if existing:
                    existing.start_time = s_time
                    existing.end_time = e_time
                    logger.info(f"Targa aggiornata: {clean_plate} ({start}-{end})")
                else:
                    db.add(Plate(plate_number=clean_plate, start_time=s_time, end_time=e_time))
                    logger.info(f"Targa aggiunta: {clean_plate} ({start}-{end})")
                db.commit()
        except Exception:
            logger.exception("Errore inserimento targa")
    return RedirectResponse("/plates", status_code=303)

@app.post("/plates/delete")
def delete_plate(plate_id: int = Form(...)):
    with SessionLocal() as db:
        db.query(Plate).filter(Plate.id == plate_id).delete()
        db.commit()
    return RedirectResponse("/plates", status_code=303)

@app.get("/log", response_class=HTMLResponse)
def show_log():
    with SessionLocal() as db:
        logs = db.query(AccessLog).order_by(AccessLog.timestamp.desc()).limit(50).all()
        rows = "".join(
            f"<tr><td>{l.timestamp.strftime('%Y-%m-%d %H:%M:%S')}</td>"
            f"<td>{html.escape(l.plate_number or '')}</td>"
            f"<td>{'✅' if l.authorized else '❌'}</td></tr>"
            for l in logs
        )
    return HTMLResponse(
        f"<html><body><h2>Log accessi</h2>"
        f"<table border='1'><tr><th>Data</th><th>Targa</th><th>OK</th></tr>{rows}</table>"
        f"<p><a href='/plates'>Gestione targhe</a></p></body></html>"
    )


def _process_and_authorize_image(body: bytes, safe_device_id: str) -> dict:
    # --- Salvataggio file originale ---
    filename = f"{int(time.time())}_{safe_device_id}.jpg"
    file_path = UPLOAD_DIR / filename
    with open(file_path, "wb") as f:
        f.write(body)
    logger.debug(f"File salvato: {file_path}")

    # --- YOLO: inferenza sul file ---
    results = yolo_model(str(file_path), verbose=False)
    base_img = Image.open(file_path).convert("RGB")

    plate_text = "UNKNOWN"
    xyxy = None

    # Verifica se YOLO ha trovato almeno un box
    if results and len(results) > 0 and results[0].boxes is not None and len(results[0].boxes) > 0:
        xyxy = results[0].boxes.xyxy[0].tolist()  # [x1,y1,x2,y2]
        region = base_img.crop(xyxy)
        logger.debug(f"Box trovato da YOLO: {xyxy}")

        # --- OCR SOLO SE ESISTE UN BOX ---
        ocr = reader.readtext(np.array(region))
        if ocr:
            raw_text = "".join([t[1] for t in ocr])
            cleaned_text = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
            if len(cleaned_text) >= 3:
                plate_text = cleaned_text
                logger.info(f"Targa OCR rilevata: {plate_text}")
            else:
                logger.info(f"OCR scartato (troppo corto/rumore): '{raw_text}'")
        else:
            logger.info("OCR non ha trovato testo utile")
    else:
        logger.warning("Nessun box rilevato da YOLO")

    # --- Annotazione immagine ---
    annotated_filename = None
    if xyxy is not None:
        try:
            ann_bgr = results[0].plot()
            ann_rgb = Image.fromarray(ann_bgr[:, :, ::-1])
            if plate_text != "UNKNOWN":
                from PIL import ImageDraw
                draw = ImageDraw.Draw(ann_rgb)
                x1, y1, x2, y2 = map(int, xyxy)
                label = f"OCR: {plate_text}"
                tw = draw.textlength(label)
                th = 14
                pad = 4
                rect = [x1, y1 - (th + 2 * pad), x1 + int(tw) + 2 * pad, y1]
                draw.rectangle(rect, fill=(0, 0, 0))
                draw.text((x1 + pad, y1 - th - pad), label, fill=(255, 255, 255))

            annotated_filename = f"annot_{filename}"
            annotated_path = UPLOAD_DIR / annotated_filename
            ann_rgb.save(annotated_path, "JPEG", quality=90)
        except Exception:
            logger.exception("Errore annotazione immagine")

    # --- Verifica Logica per ESP32 ---
    allow = False
    plate_detected = (xyxy is not None) and (plate_text != "UNKNOWN")

    with SessionLocal() as db:
        if plate_detected:
            plate = db.query(Plate).filter_by(plate_number=plate_text.upper()).first()
            now = datetime.now().time()
            if plate:
                if plate.start_time <= plate.end_time:
                    allow = plate.start_time <= now <= plate.end_time
                else:
                    # Fascia oraria notturna che attraversa la mezzanotte (es. 22:00 -> 06:00)
                    allow = now >= plate.start_time or now <= plate.end_time

            db.add(AccessLog(plate_number=plate_text.upper(), authorized=allow))
            db.commit()

            msg = f"Targa {plate_text} - {'Autorizzata' if allow else 'Non autorizzata (o fuori orario)'}"
        else:
            msg = "Targa non rilevata o illeggibile"

    logger.info(f"Esito: {msg}")

    return {
        "plate_detected": plate_detected,
        "authorized": allow,
        "message": msg,
        "plate": plate_text,
        "url_original": f"/uploads/{filename}",
        "url_annotated": f"/uploads/{annotated_filename}" if annotated_filename else None
    }


# === Endpoint principale per l'ESP32 ===
@app.post("/api/v1/opengate/upload")
async def upload_image(request: Request, device_id: str = "UNKNOWN", distance: int = 999):
    safe_device_id = re.sub(r"[^A-Za-z0-9_-]", "", device_id)[:32] or "UNKNOWN"
    logger.info(f"Ricevuta richiesta da {safe_device_id} (Distanza: {distance}cm)")

    try:
        # --- 1. Lettura RAW BYTES dall'ESP32 ---
        body = await request.body()
        if not body:
            logger.warning("Corpo della richiesta vuoto!")
            return JSONResponse({"error": "Nessuna immagine ricevuta"}, status_code=400)

        # --- 2. Elaborazione YOLO + OCR + DB in threadpool non bloccante ---
        payload = await run_in_threadpool(_process_and_authorize_image, body, safe_device_id)
        return JSONResponse(payload)

    except Exception:
        logger.exception("Errore durante l'elaborazione dell'immagine dall'ESP32")
        return JSONResponse({"error": "Internal Server Error"}, status_code=500)

@app.get("/gallery", response_class=HTMLResponse)
def gallery():
    files = sorted(list(UPLOAD_DIR.glob("*.jpg")), key=lambda p: p.stat().st_mtime, reverse=True)
    imgs = "".join(
        f"<div style='display:inline-block;margin:10px;text-align:center'><p>{html.escape(f.name)}</p>"
        f"<img src='/uploads/{html.escape(f.name)}' width='380'></div>"
        for f in files
    )
    return HTMLResponse(f"<html><body><h2>Galleria ({len(files)})</h2>"
                        f"<a href='/plates'>Gestione targhe</a> | <a href='/log'>Log</a><br>{imgs}</body></html>")

if __name__ == "__main__":
    import uvicorn
    logger.info("Avvio OpenGate Backend Demo v1.0.0...")
    uvicorn.run(app, host="0.0.0.0", port=8080)
