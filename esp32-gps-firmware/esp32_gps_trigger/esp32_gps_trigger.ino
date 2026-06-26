/*
  ESP32 GPS Trigger + OLED
  - Menunggu trigger dari Python Server
  - Baca koordinat GPS
  - Kirim ke Python Server
  - Tampilkan di OLED
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <WebServer.h>
#include <TinyGPS++.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ============ KONFIGURASI WiFi ============
const char* ssid = "WIFI_ANDA";
const char* password = "PASSWORD_WIFI";
const char* serverUrl = "http://172.20.10.3:8000/location";

// ============ PIN GPS ============
#define GPS_RX 16
#define GPS_TX 17

// ============ PIN OLED ============
#define OLED_SDA 21
#define OLED_SCL 22
#define OLED_RST -1

// ============ OLED ============
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RST);

// ============ GPS ============
TinyGPSPlus gps;
HardwareSerial SerialGPS(1);

// ============ WEB SERVER ============
WebServer server(5000);

// ============ VARIABEL ============
float currentLat = 0;
float currentLng = 0;
int currentSatellites = 0;
bool hasValidGPS = false;
bool triggerReceived = false;
unsigned long triggerTime = 0;
bool oledOK = false;

// ============ SETUP ============
void setup() {
  Serial.begin(115200);
  Serial.println("🚀 ESP32 GPS Trigger Started");
  
  // ===== 1. OLED =====
  Wire.begin(OLED_SDA, OLED_SCL);
  if(!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println("❌ OLED GAGAL! (Tetap jalan tanpa OLED)");
    oledOK = false;
  } else {
    oledOK = true;
    Serial.println("✅ OLED OK!");
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 0);
    display.println("ESP32 GPS");
    display.println("Initializing...");
    display.display();
    delay(1000);
  }
  
  // ===== 2. GPS di UART1 (pin 16, 17) =====
  SerialGPS.begin(9600, SERIAL_8N1, GPS_RX, GPS_TX);
  Serial.println("📡 GPS initialized");
  
  // ===== 3. Koneksi WiFi =====
  WiFi.begin(ssid, password);
  Serial.print("📡 Connecting to WiFi");
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 40) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✅ WiFi connected!");
    Serial.print("📡 ESP32 IP: ");
    Serial.println(WiFi.localIP());
    
    if (oledOK) {
      displayOLED("WiFi OK", WiFi.localIP().toString());
      delay(2000);
    }
  } else {
    Serial.println("\n❌ WiFi GAGAL!");
    if (oledOK) {
      displayOLED("WiFi FAILED", "Check SSID/PWD");
    }
  }
  
  // ===== 4. Endpoint trigger =====
  server.on("/trigger", HTTP_GET, handleTrigger);
  server.begin();
  Serial.println("🔄 Server running on port 5000!");
  Serial.print("📡 Trigger URL: http://");
  Serial.print(WiFi.localIP());
  Serial.println("/trigger");
  
  if (oledOK) {
    displayOLED("READY", "Waiting GPS...");
  }
}

// ============ LOOP ============
void loop() {
  // 1. Baca GPS terus-menerus
  while (SerialGPS.available() > 0) {
    gps.encode(SerialGPS.read());
  }
  
  // 2. Update koordinat jika valid
  if (gps.location.isValid()) {
    currentLat = gps.location.lat();
    currentLng = gps.location.lng();
    currentSatellites = gps.satellites.value();
    hasValidGPS = true;
  }
  
  // 3. Update OLED setiap 1 detik (hanya jika OLED OK)
  static unsigned long lastOLED = 0;
  if (oledOK && (millis() - lastOLED > 1000)) {
    lastOLED = millis();
    updateOLED();
  }
  
  // 4. Kirim lokasi ke server setiap 5 detik (update periodik)
  static unsigned long lastSend = 0;
  if (millis() - lastSend > 5000) {
    lastSend = millis();
    if (hasValidGPS) {
      sendLocationToServer();
    }
  }
  
  // 5. Handle web server (untuk trigger)
  server.handleClient();
  delay(50);
}

// ============ UPDATE OLED ============
void updateOLED() {
  if (!oledOK) return;
  
  display.clearDisplay();
  display.setCursor(0, 0);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  
  // Line 1: Status GPS
  if (hasValidGPS) {
    display.print("🟢 GPS LOCKED");
  } else {
    display.print("🔴 Searching GPS");
  }
  
  // Line 2: Jumlah satelit
  display.setCursor(0, 12);
  display.print("SAT: ");
  display.print(currentSatellites);
  display.print("  ");
  
  // Line 3-4: Koordinat
  display.setCursor(0, 24);
  if (hasValidGPS) {
    display.print("LAT: ");
    display.println(currentLat, 6);
    display.print("LNG: ");
    display.println(currentLng, 6);
  } else {
    display.println("LAT: --");
    display.println("LNG: --");
  }
  
  // Line 5: Status Trigger
  display.setCursor(0, 52);
  if (triggerReceived) {
    display.print("🔔 Trigger: YES");
  } else {
    display.print("🔔 Trigger: NO");
  }
  
  display.display();
}

// ============ DISPLAY OLED SEDERHANA ============
void displayOLED(String line1, String line2) {
  if (!oledOK) return;
  
  display.clearDisplay();
  display.setCursor(0, 0);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.println(line1);
  display.println(line2);
  display.display();
}

// ============ HANDLE TRIGGER ============
void handleTrigger() {
  Serial.println("🔔 Trigger diterima! Mengirim koordinat...");
  triggerReceived = true;
  triggerTime = millis();
  
  String json = "{";
  
  if (hasValidGPS) {
    json += "\"latitude\": " + String(currentLat, 6) + ",";
    json += "\"longitude\": " + String(currentLng, 6) + ",";
    json += "\"valid\": true,";
    json += "\"satellites\": " + String(currentSatellites);
  } else {
    json += "\"latitude\": -6.2088,";
    json += "\"longitude\": 106.8456,";
    json += "\"valid\": false,";
    json += "\"satellites\": 0";
  }
  
  json += "}";
  
  server.send(200, "application/json", json);
  Serial.println("📤 Koordinat dikirim!");
}

// ============ SEND LOCATION TO SERVER (Periodik) ============
void sendLocationToServer() {
  HTTPClient http;
  http.begin(serverUrl);
  http.addHeader("Content-Type", "application/x-www-form-urlencoded");
  
  String data = "lat=" + String(currentLat, 6) + "&lng=" + String(currentLng, 6);
  
  int response = http.POST(data);
  
  if (response > 0) {
    Serial.printf("📍 Lokasi dikirim: %f, %f\n", currentLat, currentLng);
  } else {
    Serial.printf("❌ Gagal kirim: %s\n", http.errorToString(response).c_str());
  }
  
  http.end();
}