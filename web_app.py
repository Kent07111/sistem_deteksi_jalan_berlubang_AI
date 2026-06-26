from flask import Flask, Response, render_template_string, jsonify, request
import requests
import time
import cv2
import numpy as np
from io import BytesIO

app = Flask(__name__)

# Konfigurasi
ESP32_CAM_URL = "http://172.20.10.4"  # Ganti dengan IP ESP32
PYTHON_SERVER_URL = "http://172.20.10.3:8000"  # ✅ IP laptop
# ============ HALAMAN UTAMA ============
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Pothole Detection - ESP32-CAM</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', Arial, sans-serif;
            background: #0a0a0a;
            color: white;
            min-height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
        }
        .container {
            max-width: 900px;
            width: 100%;
            padding: 20px;
        }
        h1 {
            text-align: center;
            color: #00ff88;
            margin-bottom: 20px;
            font-size: 28px;
        }
        .card {
            background: #1a1a1a;
            border-radius: 15px;
            padding: 20px;
            box-shadow: 0 4px 30px rgba(0, 255, 136, 0.1);
        }
        .video-container {
            background: #000;
            border-radius: 10px;
            overflow: hidden;
            aspect-ratio: 4/3;
            border: 2px solid #333;
        }
        .video-container img {
            width: 100%;
            height: 100%;
            object-fit: contain;
        }
        .status-bar {
            padding: 15px;
            border-radius: 10px;
            margin: 15px 0;
            text-align: center;
            font-size: 20px;
            font-weight: bold;
            min-height: 60px;
            display: flex;
            align-items: center;
            justify-content: center;
            border: 2px solid #333;
        }
        .status-bar.waiting { border-color: #ffaa00; color: #ffaa00; }
        .status-bar.detected { border-color: #ff4444; color: #ff4444; }
        .status-bar.clear { border-color: #00ff88; color: #00ff88; }
        .controls {
            display: flex;
            gap: 10px;
            justify-content: center;
            flex-wrap: wrap;
        }
        .btn {
            padding: 15px 30px;
            border: none;
            border-radius: 10px;
            font-size: 16px;
            font-weight: bold;
            cursor: pointer;
            transition: all 0.3s;
            text-transform: uppercase;
        }
        .btn-primary {
            background: #00ff88;
            color: #0a0a0a;
        }
        .btn-primary:hover { background: #00cc77; transform: scale(1.05); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .btn-secondary { background: #333; color: white; }
        .btn-secondary:hover { background: #444; }
        .fps-info {
            text-align: center;
            color: #888;
            font-size: 14px;
            margin-top: 10px;
        }
        @media (max-width: 600px) {
            h1 { font-size: 20px; }
            .btn { padding: 12px 20px; font-size: 14px; }
        }
    </style>
</head>
<body>
<div class="container">
    <h1>🚗 Pothole Detection System</h1>
    
    <div class="card">
        <div class="video-container">
            <img id="stream" src="{{ url_for('mjpeg_stream') }}" alt="Streaming">
        </div>
        
        <div class="status-bar waiting" id="status">⏳ Menunggu...</div>
        <div class="fps-info" id="fps">FPS: 0</div>
        
        <div class="controls">
            <button class="btn btn-primary" id="captureBtn" onclick="capture()">
                📸 Ambil Foto & Deteksi
            </button>
            <button class="btn btn-secondary" onclick="refreshStream()">
                🔄 Refresh
            </button>
        </div>
    </div>
</div>

<script>
    const streamImg = document.getElementById('stream');
    const statusEl = document.getElementById('status');
    const fpsEl = document.getElementById('fps');
    const captureBtn = document.getElementById('captureBtn');
    
    let frameCount = 0;
    let lastFpsUpdate = Date.now();
    
    function refreshStream() {
        streamImg.src = "{{ url_for('mjpeg_stream') }}?" + new Date().getTime();
        frameCount++;
        
        const now = Date.now();
        if (now - lastFpsUpdate > 1000) {
            fpsEl.textContent = 'FPS: ' + frameCount;
            frameCount = 0;
            lastFpsUpdate = now;
        }
    }
    
    setInterval(refreshStream, 200);
    
    setInterval(checkStatus, 3000);
    
    async function checkStatus() {
        try {
            const response = await fetch('/result');
            const data = await response.json();
            
            if (data.detected) {
                statusEl.className = 'status-bar detected';
                statusEl.textContent = '🔴 LUBANG TERDETEKSI!';
            } else if (data.message && data.message.includes('Tidak ada')) {
                statusEl.className = 'status-bar clear';
                statusEl.textContent = '✅ Tidak ada lubang';
            }
        } catch (error) {}
    }
    
    async function capture() {
        captureBtn.disabled = true;
        captureBtn.innerHTML = '⏳ Memproses...';
        statusEl.className = 'status-bar waiting';
        statusEl.textContent = '⏳ Mengambil foto & mendeteksi...';
        
        try {
            const response = await fetch('/capture');
            const data = await response.json();
            
            if (data.detected) {
                statusEl.className = 'status-bar detected';
                statusEl.textContent = '🔴 LUBANG TERDETEKSI!';
            } else {
                statusEl.className = 'status-bar clear';
                statusEl.textContent = '✅ Tidak ada lubang';
            }
        } catch (error) {
            statusEl.className = 'status-bar waiting';
            statusEl.textContent = '❌ Error: ' + error.message;
        }
        
        captureBtn.disabled = false;
        captureBtn.innerHTML = '📸 Ambil Foto & Deteksi';
    }
    
    document.addEventListener('keydown', (e) => {
        if (e.code === 'Space' && !captureBtn.disabled) {
            e.preventDefault();
            capture();
        }
    });
</script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

# ============ MJPEG STREAMING (PROXY) ============
@app.route('/mjpeg_stream')
def mjpeg_stream():
    def generate():
        while True:
            try:
                response = requests.get(f"{ESP32_CAM_URL}/stream", timeout=2)
                if response.status_code == 200:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' +
                           response.content +
                           b'\r\n')
                time.sleep(0.1)
            except Exception as e:
                print(f"Stream error: {e}")
                time.sleep(1)
    
    return Response(generate(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

# ============ CAPTURE ============
@app.route('/capture')
def capture():
    try:
        response = requests.get(f"{ESP32_CAM_URL}/capture", timeout=15)
        return response.json()
    except Exception as e:
        return jsonify({"error": str(e), "detected": False}), 500

# ============ RESULT ============
@app.route('/result')
def result():
    try:
        response = requests.get(f"{ESP32_CAM_URL}/result", timeout=5)
        return response.json()
    except Exception as e:
        return jsonify({"error": str(e), "detected": False}), 500

if __name__ == '__main__':
    print(f"🚀 Flask Proxy Started!")
    print(f"📷 ESP32-CAM: {ESP32_CAM_URL}")
    print(f"🌐 Buka: http://172.20.10.4:5001")
    app.run(host='0.0.0.0', port=5001, debug=True)