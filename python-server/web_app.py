"""
Flask Web untuk ESP32-CAM
- Streaming video dari ESP32
- Tombol untuk ambil foto + deteksi
- Tampilkan hasil deteksi
"""

from flask import Flask, Response, render_template, jsonify
import requests
import time

app = Flask(__name__)

# ============ KONFIGURASI ============
ESP32_CAM_URL = "http://172.20.10.4"  # 🔥 GANTI DENGAN IP ESP32 ANDA
PYTHON_SERVER_URL = "http://172.20.10.3:8000"  # Server YOLO

# ============ ROUTE: HALAMAN UTAMA ============
@app.route('/')
def index():
    """Tampilkan halaman web"""
    return render_template('index.html', esp32_ip=ESP32_CAM_URL)

# ============ ROUTE: MJPEG STREAMING ============
@app.route('/mjpeg')
def mjpeg():
    """Proxy streaming dari ESP32-CAM"""
    def generate():
        while True:
            try:
                # Ambil gambar dari ESP32
                response = requests.get(f"{ESP32_CAM_URL}/stream", timeout=2)
                if response.status_code == 200:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' +
                           response.content +
                           b'\r\n')
                time.sleep(0.1)  # 10 FPS
            except Exception as e:
                print(f"⚠️ Stream error: {e}")
                time.sleep(1)
    
    return Response(generate(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

# ============ ROUTE: CAPTURE ============
@app.route('/capture')
def capture():
    """Minta ESP32-CAM ambil foto + deteksi"""
    try:
        response = requests.get(f"{ESP32_CAM_URL}/capture", timeout=20)
        return response.json()
    except Exception as e:
        return jsonify({"error": str(e), "detected": False}), 500

# ============ ROUTE: CEK HASIL ============
@app.route('/result')
def result():
    """Ambil hasil deteksi terakhir dari ESP32-CAM"""
    try:
        response = requests.get(f"{ESP32_CAM_URL}/result", timeout=5)
        return response.json()
    except Exception as e:
        return jsonify({"error": str(e), "detected": False}), 500

# ============ RUN SERVER ============
if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Flask Web Started!")
    print(f"📷 ESP32-CAM IP: {ESP32_CAM_URL}")
    print(f"🌐 Buka browser: http://172.20.10.3:5001")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5001, debug=True)