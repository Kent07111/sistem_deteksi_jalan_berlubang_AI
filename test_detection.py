# test_quick.py
import requests

image_path = "test.jpg"  # Ganti dengan nama gambar Anda

with open(image_path, "rb") as f:
    files = {"file": f}
    response = requests.post("http://localhost:8000/detect", files=files)

result = response.json()
print(f"Total deteksi: {result['total_detections']}")
if result['detections']:
    for det in result['detections']:
        print(f"{det['class']}: {det['confidence']:.2%}")