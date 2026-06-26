"""
Server Deteksi Jalan Berlubang dengan YOLO + FastAPI
+ Queue + Asynchronous Processing
"""
from fastapi import FastAPI, File, UploadFile, HTTPException, Request, Form # ✅ Tambahkan Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from ultralytics import YOLO
import cv2
import numpy as np
import requests
import uvicorn
import os
import asyncio
import base64
from datetime import datetime

# ============ KONFIGURASI ============
MODEL_PATH = "models/best.pt"
LARAVEL_API_URL = "http://localhost:8001/api/road-detections"
ESP32_GPS_URL = "http://172.20.10.2:5000/trigger"

CONFIDENCE_THRESHOLD = 0.5
IMAGE_SIZE = 320  # 320x320 (lebih cepat)

# ============ INISIALISASI ============
app = FastAPI(title="Pothole Detection API")

# CORS (biar ESP32 bisa akses)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load model
if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(f"Model tidak ditemukan di {MODEL_PATH}")

model = YOLO(MODEL_PATH)
print(f"✅ Model loaded from {MODEL_PATH}")
print(f"⚡ Image size: {IMAGE_SIZE}x{IMAGE_SIZE}")

# ============ QUEUE ============
image_queue = asyncio.Queue(maxsize=10)
latest_location = {"lat": -6.2088, "lng": 106.8456}
latest_detections = []

# ============ MODEL BASE64 ============
class ImageBase64(BaseModel):
    image: str


# ============ ENDPOINT GPS ============
@app.post("/location")
async def receive_location(lat: float = Form(...), lng: float = Form(...)):
    """
    Terima koordinat dari ESP32 GPS (form data)
    ESP32 mengirim: lat=xxx&lng=xxx
    """
    global latest_location
    latest_location["lat"] = lat
    latest_location["lng"] = lng
    print(f"📍 GPS Update: {lat}, {lng}")
    return {"status": "ok", "message": "Location updated"}
# ============ ENDPOINT DETEKSI - BASE64 (UNTUK ESP32) ============
@app.post("/detect")
async def detect_pothole_base64(data: ImageBase64):
    """
    ENDPOINT UTAMA UNTUK ESP32
    Menerima gambar dalam format Base64 dari ESP32-CAM
    """
    try:
        # Decode Base64
        image_bytes = base64.b64decode(data.image)
        
        print(f"📥 Received Base64 image: {len(image_bytes)} bytes")
        
        # Cek queue penuh
        if image_queue.qsize() >= 10:
            return JSONResponse({
                "status": "busy",
                "message": "Server sibuk, coba lagi",
                "detections": []
            })
        
        # Masukkan ke queue
        await image_queue.put(image_bytes)
        
        # Ambil deteksi terbaru untuk response cepat
        detections = latest_detections.copy()
        
        return JSONResponse({
            "status": "queued",
            "message": "Image received, processing...",
            "detections": detections,
            "total_detections": len(detections)
        })
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ============ ENDPOINT DETEKSI - FILE UPLOAD (UNTUK TESTING) ============
@app.post("/detect-file")
async def detect_pothole_file(file: UploadFile = File(...)):
    """
    Endpoint untuk upload file (testing via browser/Postman)
    """
    try:
        image_bytes = await file.read()
        
        print(f"📥 Received file: {file.filename}, size: {len(image_bytes)} bytes")
        
        if image_queue.qsize() >= 10:
            return JSONResponse({
                "status": "busy",
                "message": "Server sibuk, coba lagi",
                "detections": []
            })
        
        await image_queue.put(image_bytes)
        detections = latest_detections.copy()
        
        return JSONResponse({
            "status": "queued",
            "message": "Image received, processing...",
            "detections": detections,
            "total_detections": len(detections)
        })
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============ ENDPOINT DETEKSI - BINARY (UNTUK ESP32) ============
# ============ ENDPOINT DETEKSI - BINARY (UNTUK ESP32) ============
@app.post("/detect-binary")
async def detect_pothole_binary(request: Request):
    """
    ENDPOINT UNTUK ESP32 (BINARY)
    Langsung proses YOLO dan return hasil deteksi
    """
    try:
        image_bytes = await request.body()
        
        print(f"📥 Received binary image: {len(image_bytes)} bytes")
        
        # 🔥 LANGSUNG PROSES YOLO (tanpa queue)
        detections = await process_image(image_bytes)
        
        # Simpan hasil terakhir
        global latest_detections
        latest_detections = detections
        
        # Cek ada lubang
        has_pothole = any(
            "lubang" in d["class"].lower() or "pothole" in d["class"].lower()
            for d in detections
        )
        
        if has_pothole:
            print("🔴 LUBANG TERDETEKSI!")
            
            # Ambil koordinat dari GPS
            lat = latest_location["lat"]
            lng = latest_location["lng"]
            
            # Kirim ke Laravel
            await send_to_laravel(image_bytes, detections, lat, lng)
            
            # Trigger ESP32 GPS (ambil koordinat terbaru)
            await trigger_gps()
        else:
            print("✅ Tidak ada lubang")
        
        # 🔥 KIRIM HASIL KE ESP32
        return JSONResponse({
            "status": "processed",
            "detections": detections,
            "total_detections": len(detections),
            "has_pothole": has_pothole  # ✅ ESP32 baca ini
        })
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
# ============ ENDPOINT STATUS ============
@app.get("/status")
async def get_status():
    """Cek status server"""
    return {
        "status": "healthy",
        "queue_size": image_queue.qsize(),
        "location": latest_location,
        "model": MODEL_PATH,
        "image_size": IMAGE_SIZE,
        "threshold": CONFIDENCE_THRESHOLD
    }

# ============ WORKER QUEUE ============
@app.on_event("startup")
async def start_worker():
    """Jalankan worker di background"""
    asyncio.create_task(process_queue())
    print("🔄 Queue worker started!")

async def process_queue():
    """Proses antrian gambar"""
    global latest_detections
    
    while True:
        try:
            # Ambil gambar dari queue
            image_bytes = await image_queue.get()
            
            # 1. Proses deteksi
            detections = await process_image(image_bytes)
            
            # 2. Simpan hasil terakhir
            latest_detections = detections
            
            # 3. Jika ada lubang, kirim ke Laravel
            if detections:
                pothole_detected = any(
                    "lubang" in d["class"].lower() or "pothole" in d["class"].lower()
                    for d in detections
                )
                
                if pothole_detected:
                    print("🔴 LUBANG TERDETEKSI! Mengirim ke Laravel...")
                    
                    # Ambil koordinat dari GPS
                    lat = latest_location["lat"]
                    lng = latest_location["lng"]
                    
                    # Kirim ke Laravel
                    await send_to_laravel(image_bytes, detections, lat, lng)
                    
                    # Trigger ESP32 GPS (ambil koordinat terbaru)
                    await trigger_gps()
            
            image_queue.task_done()
            
        except Exception as e:
            print(f"❌ Worker error: {e}")
            image_queue.task_done()
            await asyncio.sleep(1)

# ============ PROSES GAMBAR ============
async def process_image(image_bytes):
    """Deteksi YOLO pada gambar"""
    try:
        # Konversi ke OpenCV
        nparr = np.frombuffer(image_bytes, np.uint8)
        image_cv = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image_cv is None:
            return []
        
        # Resize ke ukuran kecil
        h, w = image_cv.shape[:2]
        if h > IMAGE_SIZE or w > IMAGE_SIZE:
            scale = IMAGE_SIZE / max(h, w)
            new_w = int(w * scale)
            new_h = int(h * scale)
            image_cv = cv2.resize(image_cv, (new_w, new_h))
        
        # Deteksi YOLO
        results = model(image_cv, imgsz=IMAGE_SIZE, verbose=False)
        
        # Proses hasil
        detections = []
        for r in results:
            if r.boxes is None:
                continue
            for box in r.boxes:
                class_id = int(box.cls[0])
                class_name = r.names[class_id]
                confidence = float(box.conf[0])
                
                if confidence >= CONFIDENCE_THRESHOLD:
                    detections.append({
                        "class": class_name,
                        "confidence": round(confidence, 4),
                        "bbox": [round(x, 2) for x in box.xyxy[0].tolist()]
                    })
        
        if detections:
            print(f"📊 Deteksi: {len(detections)} objek")
            for d in detections:
                print(f"  - {d['class']}: {d['confidence']*100:.1f}%")
        
        return detections
        
    except Exception as e:
        print(f"❌ Process error: {e}")
        return []

# ============ TRIGGER GPS ============
async def trigger_gps():
    """Minta koordinat dari ESP32 GPS"""
    global latest_location
    try:
        response = requests.get(ESP32_GPS_URL, timeout=3)
        if response.status_code == 200:
            data = response.json()
            if data.get('valid', False):
                latest_location["lat"] = data.get('latitude', latest_location["lat"])
                latest_location["lng"] = data.get('longitude', latest_location["lng"])
                print(f"📍 GPS: {latest_location['lat']}, {latest_location['lng']}")
    except Exception as e:
        print(f"⚠️ GPS tidak merespon: {e}")

# ============ KIRIM KE LARAVEL ============
async def send_to_laravel(image_bytes, detections, lat, lng):
    """Kirim data ke Laravel API"""
    try:
        files = {'image': ('pothole.jpg', image_bytes, 'image/jpeg')}
        data = {
            'confidence': detections[0]['confidence'] if detections else 0,
            'latitude': lat,
            'longitude': lng,
            'detected_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        response = requests.post(LARAVEL_API_URL, files=files, data=data, timeout=10)
        
        if response.status_code in [200, 201]:
            print(f"✅ Data berhasil disimpan di Laravel!")
        else:
            print(f"❌ Gagal: {response.status_code}")
            
    except Exception as e:
        print(f"❌ Error kirim ke Laravel: {e}")

# ============ HEALTH CHECK ============
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "model": MODEL_PATH,
        "image_size": IMAGE_SIZE,
        "threshold": CONFIDENCE_THRESHOLD,
        "queue_size": image_queue.qsize()
    }

# ============ RUN SERVER ============
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)