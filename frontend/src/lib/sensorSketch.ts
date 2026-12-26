/** The program for an ESP32 board with a capacitive soil moisture sensor. Written from the board's documentation;
 * it has not been run on a real board yet. */
export const sketch = (url: string, key: string) => `// KrishiOS soil moisture sensor: ESP32 + capacitive sensor
// Wires: sensor VCC to 3V3, GND to GND, AOUT to GPIO 34
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_NAME = "YOUR WIFI NAME";
const char* WIFI_PASSWORD = "YOUR WIFI PASSWORD";
const char* URL = "${url}";
const char* KEY = "${key}";
const int PIN = 34;
const uint64_t SLEEP_MINUTES = 15;

void setup() {
  Serial.begin(115200);
  long sum = 0;
  for (int i = 0; i < 20; i++) { sum += analogRead(PIN); delay(20); }
  int raw = sum / 20;

  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(500);
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(URL);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Sensor-Key", KEY);
    int answer = http.POST("{\\"raw\\": " + String(raw) + "}");
    Serial.printf("raw %d, answer %d\\n", raw, answer);  // 200 is good, 401 means a wrong key
    http.end();
  }
  // Sleeping saves the battery. The board starts again from setup().
  esp_sleep_enable_timer_wakeup(SLEEP_MINUTES * 60ULL * 1000000ULL);
  esp_deep_sleep_start();
}

void loop() {}
`;
