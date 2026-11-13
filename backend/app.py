# EdgeAI OpenGate Backend Demo - v1.0.0 (Novembre 2025)
# FastAPI backend con YOLOv8, EasyOCR e database SQLite
# Compatibile con Windows e Raspberry Pi
# Log persistente: backend.log

import html
import logging
import re
import sys
import time
from collections import deque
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

# === Logging persistente (File + Console) ===
LOG_FILE = Path("backend.log")
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(filename)s:%(lineno)d | %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(
    level=logging.DEBUG,
    format=LOG_FORMAT,
    datefmt=LOG_DATEFMT,
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
# Riduciamo il rumore di debug delle librerie di terze parti
for noisy_logger in ("PIL", "urllib3", "matplotlib", "multipart", "ultralytics"):
    logging.getLogger(noisy_logger).setLevel(logging.WARNING)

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
t_boot = time.perf_counter()
YOLO_WEIGHTS = Path("yolo_plate.pt")
if not YOLO_WEIGHTS.exists():
    logger.info("Scarico modello YOLOv8n...")
    YOLO("yolov8n.pt")
yolo_model = YOLO(str(YOLO_WEIGHTS))
reader = easyocr.Reader(['en'], gpu=False)
logger.info(f"Modelli YOLOv8 ({YOLO_WEIGHTS}) ed EasyOCR caricati in {(time.perf_counter() - t_boot)*1000:.0f} ms.")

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
    logger.debug(f"Pagina /plates visitata ({count} targhe configurate).")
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
    <p><a href='/gallery'>Galleria</a> | <a href='/log'>Log accessi e diagnostica</a></p>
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
                    logger.info(f"[DB] Targa aggiornata: {clean_plate} (fascia {start} -> {end})")
                else:
                    db.add(Plate(plate_number=clean_plate, start_time=s_time, end_time=e_time))
                    logger.info(f"[DB] Nuova targa aggiunta: {clean_plate} (fascia {start} -> {end})")
                db.commit()
            else:
                logger.warning(f"[DB] Tentativo di inserimento targa non valida: '{plate}'")
        except Exception:
            logger.exception("Errore inserimento targa")
    return RedirectResponse("/plates", status_code=303)

@app.post("/plates/delete")
def delete_plate(plate_id: int = Form(...)):
    with SessionLocal() as db:
        plate_obj = db.query(Plate).filter(Plate.id == plate_id).first()
        if plate_obj:
            logger.info(f"[DB] Targa rimossa: {plate_obj.plate_number} (ID={plate_id})")
            db.delete(plate_obj)
            db.commit()
        else:
            logger.warning(f"[DB] Tentativo rimozione targa ID={plate_id} non trovata")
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

    tail_lines = []
    if LOG_FILE.exists():
        try:
            with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                tail_lines = list(deque(f, maxlen=100))
        except Exception:
            logger.exception("Errore lettura backend.log")
    escaped_log_tail = html.escape("".join(tail_lines)) or "Nessun log disponibile."

    return HTMLResponse(
        f"<html><body style='font-family:sans-serif'>"
        f"<p><a href='/plates'>Gestione targhe</a> | <a href='/gallery'>Galleria</a> | <a href='/log'>🔄 Aggiorna pagina</a></p>"
        f"<h2>Log accessi Database (ultimi 50)</h2>"
        f"<table border='1' cellspacing='0' cellpadding='6'>"
        f"<tr><th>Data</th><th>Targa</th><th>Autorizzato</th></tr>"
        f"{rows or '<tr><td colspan=3><i>Nessun accesso registrato</i></td></tr>'}</table>"
        f"<hr><h2>Log diagnostico di sistema (ultime 100 righe di backend.log)</h2>"
        f"<pre style='background:#1e1e1e;color:#d4d4d4;padding:12px;border-radius:6px;overflow-x:auto;max-height:500px;font-size:12px;'>"
        f"{escaped_log_tail}</pre>"
        f"</body></html>"
    )


def _process_and_authorize_image(body: bytes, safe_device_id: str, distance: int) -> dict:
    t_start = time.perf_counter()

    # --- 1. Salvataggio file originale ---
    filename = f"{int(time.time())}_{safe_device_id}.jpg"
    file_path = UPLOAD_DIR / filename
    with open(file_path, "wb") as f:
        f.write(body)

    base_img = Image.open(file_path).convert("RGB")
    img_w, img_h = base_img.size
    logger.info(
        f"[1/4 INGEST] Salvato {file_path.name} ({len(body)/1024:.1f} KB, {img_w}x{img_h}px, dist={distance}cm)"
    )

    # --- 2. YOLO: inferenza sul file ---
    t_yolo = time.perf_counter()
    results = yolo_model(str(file_path), verbose=False)
    yolo_ms = (time.perf_counter() - t_yolo) * 1000

    plate_text = "UNKNOWN"
    xyxy = None
    yolo_conf = 0.0

    # Verifica se YOLO ha trovato almeno un box
    if results and len(results) > 0 and results[0].boxes is not None and len(results[0].boxes) > 0:
        num_boxes = len(results[0].boxes)
        xyxy = results[0].boxes.xyxy[0].tolist()  # [x1,y1,x2,y2]
        yolo_conf = float(results[0].boxes.conf[0].item()) if results[0].boxes.conf is not None else 0.0
        coords_str = f"[{xyxy[0]:.0f}, {xyxy[1]:.0f}, {xyxy[2]:.0f}, {xyxy[3]:.0f}]"
        logger.info(
            f"[2/4 YOLO] Trovati {num_boxes} box in {yolo_ms:.0f} ms | "
            f"Best box={coords_str} (conf={yolo_conf:.2%})"
        )

        region = base_img.crop(xyxy)
        crop_w, crop_h = region.size

        # --- 3. OCR SOLO SE ESISTE UN BOX ---
        t_ocr = time.perf_counter()
        ocr = reader.readtext(np.array(region))
        ocr_ms = (time.perf_counter() - t_ocr) * 1000

        if ocr:
            ocr_details = ", ".join([f"'{t[1]}' ({float(t[2]):.0%})" for t in ocr])
            raw_text = "".join([t[1] for t in ocr])
            cleaned_text = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
            if len(cleaned_text) >= 3:
                plate_text = cleaned_text
                logger.info(
                    f"[3/4 OCR] Crop {crop_w}x{crop_h}px elaborato in {ocr_ms:.0f} ms | "
                    f" blocchi=[{ocr_details}] -> Targa normalizzata: '{plate_text}'"
                )
            else:
                logger.warning(
                    f"[3/4 OCR] Crop {crop_w}x{crop_h}px in {ocr_ms:.0f} ms | "
                    f"blocchi=[{ocr_details}] -> Scartato (troppo corto dopo pulizia: '{cleaned_text}')"
                )
        else:
            logger.warning(f"[3/4 OCR] Crop {crop_w}x{crop_h}px in {ocr_ms:.0f} ms -> Nessun testo rilevato da EasyOCR")
    else:
        logger.warning(f"[2/4 YOLO] Nessuna targa rilevata nell'immagine ({yolo_ms:.0f} ms)")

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
                label = f"OCR: {plate_text} ({yolo_conf:.0%})"
                tw = draw.textlength(label)
                th = 14
                pad = 4
                rect = [x1, y1 - (th + 2 * pad), x1 + int(tw) + 2 * pad, y1]
                draw.rectangle(rect, fill=(0, 0, 0))
                draw.text((x1 + pad, y1 - th - pad), label, fill=(255, 255, 255))

            annotated_filename = f"annot_{filename}"
            annotated_path = UPLOAD_DIR / annotated_filename
            ann_rgb.save(annotated_path, "JPEG", quality=90)
            logger.debug(f"Immagine annotata salvata: {annotated_filename}")
        except Exception:
            logger.exception("Errore annotazione immagine")

    # --- 4. Verifica Logica per ESP32 ---
    allow = False
    plate_detected = (xyxy is not None) and (plate_text != "UNKNOWN")

    with SessionLocal() as db:
        if plate_detected:
            plate = db.query(Plate).filter_by(plate_number=plate_text.upper()).first()
            now = datetime.now().time()
            now_str = now.strftime("%H:%M:%S")
            if plate:
                s_str = plate.start_time.strftime("%H:%M")
                e_str = plate.end_time.strftime("%H:%M")
                if plate.start_time <= plate.end_time:
                    allow = plate.start_time <= now <= plate.end_time
                else:
                    # Fascia oraria notturna che attraversa la mezzanotte (es. 22:00 -> 06:00)
                    allow = now >= plate.start_time or now <= plate.end_time
                logger.info(
                    f"[4/4 AUTH] Targa '{plate_text}' trovata nel DB (fascia {s_str}-{e_str}, "
                    f"ora attuale {now_str}) -> authorized={allow}"
                )
            else:
                logger.info(f"[4/4 AUTH] Targa '{plate_text}' NON presente nel DB (ora {now_str}) -> authorized=False")

            db.add(AccessLog(plate_number=plate_text.upper(), authorized=allow))
            db.commit()

            msg = f"Targa {plate_text} - {'Autorizzata' if allow else 'Non autorizzata (o fuori orario)'}"
        else:
            msg = "Targa non rilevata o illeggibile"
            logger.info(f"[4/4 AUTH] {msg} -> plate_detected=False, authorized=False")

    total_ms = (time.perf_counter() - t_start) * 1000
    logger.info(
        f"[ESITO FINALE] device={safe_device_id} | plate_detected={plate_detected} | "
        f"plate='{plate_text}' | authorized={allow} | tempo_totale={total_ms:.0f} ms"
    )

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
    client_ip = request.client.host if request.client else "unknown"
    logger.info(
        f"=== NUOVA RICHIESTA UPLOAD da {safe_device_id} (IP: {client_ip}, Distanza: {distance} cm) ==="
    )

    try:
        # --- 1. Lettura RAW BYTES dall'ESP32 ---
        body = await request.body()
        if not body:
            logger.warning(f"Corpo della richiesta vuoto da {safe_device_id} ({client_ip})!")
            return JSONResponse({"error": "Nessuna immagine ricevuta"}, status_code=400)

        # --- 2. Elaborazione YOLO + OCR + DB in threadpool non bloccante ---
        payload = await run_in_threadpool(_process_and_authorize_image, body, safe_device_id, distance)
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
    logger.info("Avvio OpenGate Backend Demo v1.0.0 su 0.0.0.0:8080...")
    uvicorn.run(app, host="0.0.0.0", port=8080)
