/*
  ESP32-CAM untuk Flask Web
  - Streaming via /stream
  - Capture via /capture
*/

#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "board_config.h"

// ============ KONFIGURASI ============
const char* ssid = "Krayoga";
const char* password = "katasandi";
const char* serverUrl = "http://172.20.10.3:8000/detect-binary";

WebServer server(80);

String lastResult = "Menunggu foto...";
bool potholeDetected = false;

// ============ SETUP ============
void setup() {
  Serial.begin(115200);
  Serial.println("🚀 ESP32-CAM Started");
  
  // Setup Kamera
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  
  if(psramFound()){
    config.frame_size = FRAMESIZE_VGA;
    config.jpeg_quality = 12;
    config.fb_count = 2;
    Serial.println("✅ PSRAM found!");
  } else {
    config.frame_size = FRAMESIZE_CIF;
    config.jpeg_quality = 12;
    config.fb_count = 1;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("❌ Camera init failed: 0x%x\n", err);
    ESP.restart();
  }
  Serial.println("✅ Camera initialized");
  
  // WiFi
  WiFi.begin(ssid, password);
  WiFi.setSleep(false);
  Serial.print("📡 Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n✅ WiFi connected!");
  Serial.print("📡 ESP32 IP: ");
  Serial.println(WiFi.localIP());
  
  // ===== WEB SERVER =====
  server.on("/stream", HTTP_GET, handleStream);
  server.on("/capture", HTTP_GET, handleCapture);
  server.on("/result", HTTP_GET, handleResult);
  
  server.begin();
  Serial.println("🌐 Web server started!");
  Serial.print("📷 Stream URL: http://");
  Serial.print(WiFi.localIP());
  Serial.println("/stream");
}

// ============ LOOP ============
void loop() {
  server.handleClient();
  delay(10);
}

// ============ STREAMING ============
void handleStream() {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    server.send(500, "text/plain", "Camera capture failed");
    return;
  }
  
  server.sendHeader("Content-Type", "image/jpeg");
  server.sendHeader("Cache-Control", "no-cache");
  server.sendHeader("Connection", "close");
  server.send_P(200, "image/jpeg", (const char*)fb->buf, fb->len);
  
  esp_camera_fb_return(fb);
}

// ============ CAPTURE ============
void handleCapture() {
  Serial.println("📸 Capture request received!");
  
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    server.send(500, "application/json", "{\"error\":\"Capture failed\"}");
    return;
  }
  
  // Kirim ke Python Server (YOLO)
  HTTPClient http;
  http.begin(serverUrl);
  http.addHeader("Content-Type", "image/jpeg");
  http.setTimeout(15000);
  
  int httpResponseCode = http.POST(fb->buf, fb->len);
  
  String response = "";
  bool hasPothole = false;
  
  if (httpResponseCode > 0) {
    response = http.getString();
    Serial.println("📥 Response: " + response);
    
    DynamicJsonDocument doc(2048);
    DeserializationError error = deserializeJson(doc, response);
    
    if (!error) {
      hasPothole = doc["has_pothole"] | false;
      potholeDetected = hasPothole;
      lastResult = hasPothole ? "🔴 LUBANG TERDETEKSI!" : "✅ Tidak ada lubang";
      Serial.println(lastResult);
    } else {
      lastResult = "❌ Gagal parse JSON";
    }
  } else {
    lastResult = "❌ Gagal kirim ke server";
    Serial.printf("❌ HTTP Error: %d\n", httpResponseCode);
  }
  
  http.end();
  esp_camera_fb_return(fb);
  
  String json = "{";
  json += "\"detected\":" + String(hasPothole ? "true" : "false") + ",";
  json += "\"message\":\"" + lastResult + "\"";
  json += "}";
  
  server.send(200, "application/json", json);
}

// ============ AMBIL HASIL ============
void handleResult() {
  bool detected = lastResult.indexOf("LUBANG") >= 0;
  
  String json = "{";
  json += "\"detected\":" + String(detected ? "true" : "false") + ",";
  json += "\"message\":\"" + lastResult + "\"";
  json += "}";
  
  server.send(200, "application/json", json);
}