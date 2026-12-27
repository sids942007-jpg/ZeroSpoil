#include <Arduino.h>
#include <DHT.h>
#include <OneWire.h>
#include <DallasTemperature.h>

// Pin definitions
#define DHTPIN 4            // DHT22 data pin -> GPIO 4
#define DHTTYPE DHT22
#define ONE_WIRE_BUS 5      // DS18B20 probe data pin -> GPIO 5
#define BUZZER_PIN 18       // Active buzzer -> GPIO 18
#define ALERT_LED_PIN 19    // Red alert LED -> GPIO 19

// Cold-chain thresholds (2°C to 8°C)
const float MIN_SAFE_C = 2.0;
const float MAX_SAFE_C = 8.0;
const unsigned long EXCURSION_LIMIT_MS = 15000; // 15s for testing (use 300000 for 5 min in real use)

DHT dht(DHTPIN, DHTTYPE);
OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature ds18b20(&oneWire);

unsigned long excursionStartMs = 0;
bool inExcursion = false;
bool alertActive = false;

void setup() {
  Serial.begin(115200);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(ALERT_LED_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(ALERT_LED_PIN, LOW);

  dht.begin();
  ds18b20.begin();
  Serial.println("ZeroSpoil Cold Chain Monitor Ready");
}

void loop() {
  float humidity = dht.readHumidity();
  float ambientTemp = dht.readTemperature();

  ds18b20.requestTemperatures();
  float probeTemp = ds18b20.getTempCByIndex(0);

  // Check if DS18B20 probe is connected and reading a valid temperature
  bool validProbe = (probeTemp != DEVICE_DISCONNECTED_C && !isnan(probeTemp));
  String status = "OK";

  if (validProbe) {
    bool outOfRange = (probeTemp < MIN_SAFE_C || probeTemp > MAX_SAFE_C);

    if (outOfRange) {
      if (!inExcursion) {
        inExcursion = true;
        excursionStartMs = millis();
      }
      unsigned long elapsedMs = millis() - excursionStartMs;

      if (elapsedMs >= EXCURSION_LIMIT_MS) {
        alertActive = true;
        status = "ALERT";
      } else {
        alertActive = false;
        status = "WARNING"; // Out of range, waiting for timer to confirm
      }
    } else {
      // Back in safe range — reset timer and silence alarm
      inExcursion = false;
      alertActive = false;
      excursionStartMs = 0;
      status = "OK";
    }
  } else {
    status = "SENSOR_ERR";
  }

  // Trigger hardware alert outputs
  digitalWrite(BUZZER_PIN, alertActive ? HIGH : LOW);
  digitalWrite(ALERT_LED_PIN, (inExcursion || alertActive) ? HIGH : LOW);

  // Output JSON line for cloud/audit_logger.py
  Serial.print("{\"ambient_c\":");
  Serial.print(isnan(ambientTemp) ? 0.0 : ambientTemp);
  Serial.print(",\"humidity\":");
  Serial.print(isnan(humidity) ? 0.0 : humidity);
  Serial.print(",\"probe_c\":");
  Serial.print(validProbe ? probeTemp : -99.9);
  Serial.print(",\"status\":\"");
  Serial.print(status);
  Serial.println("\"}");

  delay(5000); // Read every 5 seconds
}