#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include "rainwise_secrets.h"

constexpr int TRIG_PIN = 5;
constexpr int ECHO_PIN = 18;
constexpr unsigned long READING_INTERVAL_MS = 30000;
unsigned long lastReadingAt = 0;

float measureDistanceCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(3);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  const unsigned long duration = pulseIn(ECHO_PIN, HIGH, 30000UL);
  if (duration == 0) return -1.0f;
  return duration * 0.0343f / 2.0f;
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(RAINWISE_WIFI_SSID, RAINWISE_WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi connected");
}

bool postReading(float levelCm) {
  WiFiClientSecure client;
  client.setCACert(RAINWISE_ROOT_CA);

  HTTPClient http;
  const String endpoint = String("https://") + RAINWISE_HOST + "/api/sensor/readings";
  if (!http.begin(client, endpoint)) {
    Serial.println("Could not initialize HTTPS request");
    return false;
  }

  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", RAINWISE_DEVICE_TOKEN);
  String body = "{\"level_cm\":" + String(levelCm, 1)
    + ",\"tank_height_cm\":" + String(RAINWISE_TANK_HEIGHT_CM, 1)
    + ",\"tank_capacity_liters\":" + String(RAINWISE_TANK_CAPACITY_LITERS, 1)
    + ",\"device_id\":\"" + RAINWISE_DEVICE_ID + "\"}";

  const int statusCode = http.POST(body);
  const String response = http.getString();
  http.end();
  Serial.printf("RainWise API status: %d\n", statusCode);
  if (statusCode < 200 || statusCode >= 300) {
    Serial.println(response);
    return false;
  }
  return true;
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  connectWiFi();
}

void loop() {
  if (millis() - lastReadingAt < READING_INTERVAL_MS) {
    delay(100);
    return;
  }
  lastReadingAt = millis();

  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  const float distanceFromTop = measureDistanceCm();
  if (distanceFromTop < 0 || distanceFromTop > RAINWISE_TANK_HEIGHT_CM) {
    Serial.println("Invalid ultrasonic reading; skipping upload");
    return;
  }
  const float levelFromBottom = RAINWISE_TANK_HEIGHT_CM - distanceFromTop;
  Serial.printf("Water level: %.1f cm\n", levelFromBottom);
  postReading(levelFromBottom);
}
