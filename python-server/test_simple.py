# test_simple.py
import requests
import os

print("=" * 50)
print("🔍 TEST DETEKSI SEDERHANA")
print("=" * 50)

# Cek gambar yang tersedia
print("\n📸 Gambar di folder ini:")
files = [f for f in os.listdir('.') if f.endswith(('.jpg', '.jpeg', '.png'))]
for f in files:
    print(f"   - {f}")

if not files:
    print("\n❌ TIDAK ADA GAMBAR!")
    print("📌 Letakkan gambar di:", os.getcwd())
    exit()

# Pilih gambar pertama
image_path = files[0]
print(f"\n📤 Mengirim: {image_path}")

try:
    # Kirim ke server
    with open(image_path, "rb") as f:
        response = requests.post(
            "http://localhost:8000/detect",
            files={"file": f},
            timeout=60
        )
    
    print(f"📡 Response: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print("\n" + "=" * 50)
        print("📊 HASIL DETEKSI")
        print("=" * 50)
        print(f"Status: {result['status']}")
        print(f"Total Deteksi: {result['total_detections']}")
        
        if result['detections']:
            print("\n🔍 Detil:")
            for i, det in enumerate(result['detections'], 1):
                print(f"\n  Deteksi #{i}")
                print(f"    Kelas: {det['class']}")
                print(f"    Confidence: {det['confidence']:.2%}")
        else:
            print("\n❌ Tidak ada deteksi")
    else:
        print(f"❌ Error: {response.text}")
        
except requests.exceptions.ConnectionError:
    print("\n❌ GAGAL KONEKSI!")
    print("   Pastikan server berjalan:")
    print("   python app.py")
except Exception as e:
    print(f"\n❌ Error: {e}")

print("\n" + "=" * 50)