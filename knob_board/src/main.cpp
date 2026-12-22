// HapticKnob rev 0.1 firmware (ESP32-C3): spring detents with the web interface.
// Ported from the ESP32 prototype firmware in the repo's root src folder.
//
// Serial, 115200:  +  more detents    -  fewer    s  motor off    r  start or retry the motor
// The motor calibrates itself when 12 V or more is present: keep hands off the knob for about 5 s.

#include <Arduino.h>
#include <SimpleFOC.h>
#include <Wire.h>
#include <WiFi.h>
#include <ESPAsyncWebServer.h>
#include <ArduinoJson.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include "index_html.h"
#include "wifi_secrets.h"  // Generated from .env by load_env.py

// Join an existing 2.4 GHz network (falls back to the knob's own access point), or
// set to false to always create the access point at http://192.168.4.1
#define USE_STATION_MODE true
constexpr uint32_t WIFI_TIMEOUT_MS = 15000;
#define HOSTNAME "hapticknob"   // opens at http://hapticknob.local

// ===== BOARD PINS (rev 0.1) =====
constexpr int PIN_PWM_A = 4, PIN_PWM_B = 5, PIN_PWM_C = 6, PIN_DRV_EN = 7;
constexpr int PIN_LED_STAT = 8;    // active low
constexpr int PIN_NFAULT = 10;     // low = driver fault
constexpr int PIN_VM_SENSE = 3;    // 100k / 10k divider
constexpr int PIN_SDA = 0, PIN_SCL = 1;

// ===== LIMITS =====
constexpr float MAX_MOTOR_VOLTS = 2.0f;   // hard cap on push, sized for a 12 V supply limited to 0.3 A
constexpr float ALIGN_VOLTS     = 1.0f;
constexpr float VM_START = 10.0f, VM_STOP = 9.0f;

AsyncWebServer server(80);
BLDCDriver3PWM driver(PIN_PWM_A, PIN_PWM_B, PIN_PWM_C, PIN_DRV_EN);
BLDCMotor motor(7);
MagneticSensorI2C sensor(AS5600_I2C);

// ===== HAPTIC DETENT CONFIGURATION (prototype defaults) =====
// Changes from the web page are saved in flash and restored at startup.
struct Settings {
  int   numDetents      = 12;     // Detents per rotation
  float detentStrength  = 1.5f;   // Detent force (0-5); the result is capped at MAX_MOTOR_VOLTS
  float deadZone        = 0.03f;  // No torque within this distance from a detent (radians)
  float springStiffness = 0.2f;   // Higher = snappier
  float damping         = 0.02f;  // Higher = less bouncy
  float overshootAllow  = 0.8f;   // 0-1, higher = more elastic
  bool  reversed        = false;  // flips the reported angle and detent number, not the forces
} cfg;
Preferences prefs;
volatile bool settingsDirty = false;
volatile uint32_t settingsChanged = 0;

// Shared with the web server
volatile float currentAngle = 0, currentVelocity = 0, currentVM = 0;
volatile int currentDetent = 0;

enum MotorState { WAITING, CALIBRATING, RUNNING, STOPPED, FAULTED };
volatile MotorState motorState = WAITING;
const char* const STATE_TEXT[] = {"waiting", "calibrating", "on", "off", "fault"};
bool calibrated = false;
const char* volatile faultReason = "";
enum MotorRequest { REQ_NONE, REQ_ON, REQ_OFF };
volatile MotorRequest motorRequest = REQ_NONE;   // set by the web server, handled in loop()


// Calculate detent spacing
float getDetentSpacing() {
  return (2.0 * PI) / cfg.numDetents;
}

// Get the nearest detent angle for a given position
float getNearestDetent(float angle) {
  float spacing = getDetentSpacing();
  // Normalize angle to 0-2PI range
  float normAngle = fmod(angle, 2.0 * PI);
  if (normAngle < 0) normAngle += 2.0 * PI;
  // Find nearest detent
  int detentIndex = round(normAngle / spacing);
  return detentIndex * spacing;
}

// Calculate springy haptic torque
float calculateDetentTorque(float angle, float velocity) {
  float spacing = getDetentSpacing();
  float nearestDetent = getNearestDetent(angle);
  
  // Normalize current angle
  float normAngle = fmod(angle, 2.0 * PI);
  if (normAngle < 0) normAngle += 2.0 * PI;
  
  // Distance from nearest detent
  float error = normAngle - nearestDetent;
  
  // Handle wraparound
  if (error > PI) error -= 2.0 * PI;
  if (error < -PI) error += 2.0 * PI;
  
  // Dead zone - no torque when very close to detent (reduces heat!)
  if (abs(error) < cfg.deadZone && abs(velocity) < 0.5) {
    return 0;
  }
  
  // Normalize error relative to detent spacing
  float normalizedError = error / (spacing * 0.5);
  
  // Non-linear spring force using sine wave for smooth elastic feel
  // Creates a smooth "potential well" at each detent
  float springForce = -sin(normalizedError * PI * cfg.overshootAllow) * cfg.detentStrength * cfg.springStiffness;
  
  // Add velocity cfg.damping to prevent oscillation and create smooth motion
  float dampingForce = -velocity * cfg.damping;
  
  // Combine forces
  float torque = springForce + dampingForce;
  
  // Soft limit with gradual rolloff
  float maxTorque = cfg.detentStrength * 1.5;
  torque = maxTorque * tanh(torque / maxTorque);
  
  return torque;
}

// ===== SETTINGS =====
void markChanged() { settingsChanged = millis(); settingsDirty = true; }

template <typename T> void loadValue(T& value, T saved, T lo, T hi) {
  if (saved >= lo && saved <= hi) value = saved;
}

void loadSettings() {
  prefs.begin("knob", false);
  loadValue(cfg.numDetents, (int)prefs.getInt("detents", cfg.numDetents), 2, 36);
  loadValue(cfg.detentStrength, prefs.getFloat("strength", cfg.detentStrength), 0.0f, 5.0f);
  loadValue(cfg.deadZone, prefs.getFloat("deadzone", cfg.deadZone), 0.0f, 0.2f);
  loadValue(cfg.springStiffness, prefs.getFloat("stiffness", cfg.springStiffness), 0.1f, 3.0f);
  loadValue(cfg.damping, prefs.getFloat("damping", cfg.damping), 0.0f, 0.2f);
  loadValue(cfg.overshootAllow, prefs.getFloat("overshoot", cfg.overshootAllow), 0.1f, 1.0f);
  cfg.reversed = prefs.getBool("reversed", cfg.reversed);
}

// Writes one value per call, so the motor loop never waits for a long flash write.
void saveSettings() {
  static int step = 0;
  static uint32_t version = 0;
  if (step == 0) version = settingsChanged;
  switch (step++) {
    case 0: prefs.putInt("detents", cfg.numDetents); return;
    case 1: prefs.putFloat("strength", cfg.detentStrength); return;
    case 2: prefs.putFloat("deadzone", cfg.deadZone); return;
    case 3: prefs.putFloat("stiffness", cfg.springStiffness); return;
    case 4: prefs.putFloat("damping", cfg.damping); return;
    case 5: prefs.putFloat("overshoot", cfg.overshootAllow); return;
    case 6: prefs.putBool("reversed", cfg.reversed); return;
  }
  step = 0;
  if (version == settingsChanged) { settingsDirty = false; Serial.println("Settings saved"); }
}

// ===== WEB SERVER SETUP =====
void sendJson(AsyncWebServerRequest *request, JsonDocument& doc) {
  String response;
  serializeJson(doc, response);
  request->send(200, "application/json", response);
}

void sendParams(AsyncWebServerRequest *request) {
  JsonDocument doc;
  doc["numDetents"] = cfg.numDetents;
  doc["detentStrength"] = cfg.detentStrength;
  doc["deadZone"] = cfg.deadZone;
  doc["springStiffness"] = cfg.springStiffness;
  doc["damping"] = cfg.damping;
  doc["overshootAllow"] = cfg.overshootAllow;
  doc["reversed"] = cfg.reversed;
  doc["maxVolts"] = MAX_MOTOR_VOLTS;
  sendJson(request, doc);
}

void setupWebServer() {
  server.on("/", HTTP_GET, [](AsyncWebServerRequest *request) {
    AsyncWebServerResponse *r = request->beginResponse(200, "text/html", (const uint8_t *)index_html, strlen_P(index_html));
    r->addHeader("Cache-Control", "no-store");
    request->send(r);
  });

  server.on("/api/data", HTTP_GET, [](AsyncWebServerRequest *request) {
    JsonDocument doc;
    doc["angle"] = (float)currentAngle;
    doc["velocity"] = (float)currentVelocity;
    doc["detent"] = currentDetent + 1;  // 1-indexed for display
    doc["numDetents"] = cfg.numDetents;
    doc["state"] = STATE_TEXT[motorState];
    doc["reason"] = (const char*)faultReason;
    doc["vm"] = (float)currentVM;
    doc["saved"] = !settingsDirty;
    sendJson(request, doc);
  });

  server.on("/api/params", HTTP_GET, sendParams);

  server.on("/api/params", HTTP_POST, [](AsyncWebServerRequest *request) {}, NULL,
    [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
      if (index != 0) return;
      JsonDocument doc;
      if (len != total || deserializeJson(doc, data, len)) {
        request->send(400, "application/json", "{\"error\":\"Invalid JSON\"}");
        return;
      }
      auto update = [&](const char* key, float& value, float lo, float hi) {
        if (!doc[key].is<float>()) return;
        float v = doc[key];
        if (v >= lo && v <= hi) value = v;
      };
      if (doc["numDetents"].is<int>()) {
        int v = doc["numDetents"];
        if (v >= 2 && v <= 36) cfg.numDetents = v;
      }
      update("detentStrength", cfg.detentStrength, 0, 5);
      update("deadZone", cfg.deadZone, 0, 0.2f);
      update("springStiffness", cfg.springStiffness, 0.1f, 3);
      update("damping", cfg.damping, 0, 0.2f);
      update("overshootAllow", cfg.overshootAllow, 0.1f, 1);
      if (doc["reversed"].is<bool>()) cfg.reversed = doc["reversed"];
      markChanged();
      sendParams(request);
    }
  );

  server.on("/api/reset", HTTP_POST, [](AsyncWebServerRequest *request) {
    cfg = Settings();
    markChanged();
    sendParams(request);
  });

  server.on("/api/motor", HTTP_POST, [](AsyncWebServerRequest *request) {
    if (!request->hasParam("on")) {
      request->send(400, "application/json", "{\"error\":\"Use ?on=1 or ?on=0\"}");
      return;
    }
    motorRequest = request->getParam("on")->value() == "1" ? REQ_ON : REQ_OFF;
    request->send(200, "application/json", "{\"status\":\"ok\"}");
  });

  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Origin", "*");
  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Headers", "Content-Type");
  server.begin();
}

// ===== WIFI (never blocks the motor loop) =====
void startName() {
  if (MDNS.begin(HOSTNAME)) MDNS.addService("http", "tcp", 80);
  else Serial.println("WiFi: could not start the hapticknob.local name, use the number address.");
}

bool wifiReported = false, apMode = false;
uint32_t wifiStart = 0;

void startAccessPoint() {
  apMode = true;
  WiFi.mode(WIFI_AP);
  WiFi.softAP(WIFI_AP_SSID, WIFI_AP_PASSWORD);
  startName();
  Serial.printf("WiFi: join the network \"%s\", then open http://%s\n", WIFI_AP_SSID,
                WiFi.softAPIP().toString().c_str());
}

void setupWiFi() {
#if USE_STATION_MODE
  WiFi.setHostname(HOSTNAME);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_STA_SSID, WIFI_STA_PASSWORD);
  wifiStart = millis();
  Serial.printf("WiFi: connecting to %s\n", WIFI_STA_SSID);
#else
  startAccessPoint();
#endif
}

void checkWiFi() {
  if (apMode) return;
  if (WiFi.status() == WL_CONNECTED) {
    if (!wifiReported) {
      wifiReported = true;
      startName();
      Serial.printf("WiFi: connected. Open http://" HOSTNAME ".local or http://%s\n",
                    WiFi.localIP().toString().c_str());
    }
  } else if (!wifiReported && millis() - wifiStart > WIFI_TIMEOUT_MS) {
    Serial.println("WiFi: could not connect, starting the knob's own access point.");
    startAccessPoint();
  }
}

// ===== MOTOR =====
float readVM() { return analogReadMilliVolts(PIN_VM_SENSE) * 11.0f / 1000.0f; }

// Knob angle in the motor's own positive direction. On this board the encoder counts the other
// way (calibration reports CCW), so the raw sensor angle would push away from the detents.
float knobAngle() { return (int)motor.sensor_direction * sensor.getAngle(); }

void motorOff(MotorState next, const char* reason = "") {
  motor.disable();
  faultReason = reason;
  motorState = next;
}

void startMotor() {
  Wire.beginTransmission(0x36);
  if (Wire.endTransmission() != 0) {
    motorOff(FAULTED, "No reply from the encoder");
    Serial.println("Motor: no reply from the encoder. Send r to retry.");
    return;
  }
  driver.voltage_power_supply = currentVM;
  motor.target = 0;
  motor.voltage.q = 0;
  motor.voltage.d = 0;
  motor.enable();
  if (!calibrated) {
    motorState = CALIBRATING;
    Serial.println("Motor: calibrating, hands off the knob...");
    motor.sensor_direction = Direction::UNKNOWN;
    motor.zero_electric_angle = NOT_SET;
    bool ok = motor.initFOC();
    if (!ok || !motor.pp_check_result || digitalRead(PIN_NFAULT) == LOW) {
      motorOff(FAULTED, "Calibration failed, keep the knob free to turn");
      Serial.println("Motor: calibration failed. Send r to retry.");
      return;
    }
    calibrated = true;
  }
  motorState = RUNNING;
  faultReason = "";
  Serial.printf("Motor: on, %d detents\n", cfg.numDetents);
}

void runMotor() {
  static int wireErrors = 0;
  motor.loopFOC();
  wireErrors = sensor.currWireError ? wireErrors + 1 : 0;
  if (wireErrors > 5) {
    motorOff(FAULTED, "Lost contact with the encoder");
    Serial.println("Motor: lost contact with the encoder, off. Send r to retry.");
    return;
  }
  float torque = calculateDetentTorque(knobAngle(), motor.shaft_velocity);
  motor.move(constrain(torque, -MAX_MOTOR_VOLTS, MAX_MOTOR_VOLTS));

  if (digitalRead(PIN_NFAULT) == LOW) {
    motorOff(FAULTED, "Driver fault, check the supply's current limit");
    delay(50);
    currentVM = readVM();
    if (currentVM < VM_STOP) { motorState = WAITING; Serial.println("Motor: 12 V lost, off."); }
    else Serial.println("Motor: driver fault, off. Check the supply's current limit, then send r.");
  }
}

void setup() {
  pinMode(PIN_DRV_EN, OUTPUT);
  digitalWrite(PIN_DRV_EN, LOW);
  pinMode(PIN_LED_STAT, OUTPUT);
  pinMode(PIN_NFAULT, INPUT_PULLUP);
  analogReadResolution(12);

  Serial.begin(115200);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 2000) delay(10);
  Serial.setTxTimeoutMs(0);   // never stall the motor loop when no monitor is open
  SimpleFOCDebug::enable(&Serial);
  Serial.println("\nHaptic knob starting");

  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  sensor.init(&Wire);

  driver.voltage_power_supply = 12.0f;
  driver.voltage_limit = 5.0f;      // sine centred on 2.5 V
  driver.pwm_frequency = 25000;
  if (!driver.init()) {
    Serial.println("driver.init() failed");
    while (true) delay(1000);
  }
  motor.linkDriver(&driver);
  motor.linkSensor(&sensor);
  motor.controller = MotionControlType::torque;
  motor.voltage_limit = MAX_MOTOR_VOLTS;
  motor.voltage_sensor_align = ALIGN_VOLTS;
  motor.LPF_velocity.Tf = 0.01f;
  motor.init();
  motor.disable();

  loadSettings();
  setupWiFi();
  setupWebServer();
}

void loop() {
  MotorRequest request = motorRequest;
  if (request != REQ_NONE) {
    motorRequest = REQ_NONE;
    if (request == REQ_OFF) motorOff(STOPPED);
    else if (motorState != RUNNING) motorState = WAITING;   // starts below once power is good
  }

  if (motorState == RUNNING) runMotor();
  else { sensor.update(); motor.move(0); }   // keep the readings live with the motor off

  // Position for the web page
  float angle = fmodf(knobAngle(), _2PI);
  if (cfg.reversed) angle = -angle;
  if (angle < 0) angle += _2PI;
  int count = cfg.numDetents;
  int detent = (int)roundf(angle / (_2PI / count)) % count;
  currentAngle = angle;
  currentVelocity = cfg.reversed ? -motor.shaft_velocity : motor.shaft_velocity;
  currentDetent = detent;

  static int lastDetent = -1;
  if (detent != lastDetent && calibrated) {
    lastDetent = detent;
    Serial.printf("Detent: %d / %d\n", detent + 1, count);
  }

  // Supply checks
  static uint32_t lastVm = 0, powerSince = 0;
  if (millis() - lastVm >= 10) {
    lastVm = millis();
    currentVM = readVM();
    if (motorState == RUNNING && currentVM < VM_STOP) {
      motorOff(WAITING);
      Serial.println("Motor: 12 V lost, off.");
    }
    if (currentVM < VM_START) powerSince = millis();
    if (motorState == WAITING && millis() - powerSince > 500) startMotor();
  }

  while (Serial.available()) {
    char c = Serial.read();
    if (c == '+' && cfg.numDetents < 36) { Serial.printf("Detents: %d\n", ++cfg.numDetents); markChanged(); }
    else if (c == '-' && cfg.numDetents > 2) { Serial.printf("Detents: %d\n", --cfg.numDetents); markChanged(); }
    else if (c == 's') { motorOff(STOPPED); Serial.println("Motor: off. Send r to start."); }
    else if (c == 'r' && motorState != RUNNING) { motorState = WAITING; }
  }

  // Save 1 s after the last change, a value at a time
  static uint32_t lastSave = 0;
  if (settingsDirty && millis() - settingsChanged > 1000 && millis() - lastSave > 30) {
    saveSettings();
    lastSave = millis();
  }

  static uint32_t lastStatus = 0;
  if (millis() - lastStatus > 2000) {
    lastStatus = millis();
    digitalWrite(PIN_LED_STAT, !digitalRead(PIN_LED_STAT));
    checkWiFi();
    Serial.printf("VM %.2f V | motor %s | detent %d/%d\n", (float)currentVM, STATE_TEXT[motorState],
                  detent + 1, count);
  }
}
