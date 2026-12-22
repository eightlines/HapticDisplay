// HapticKnob rev 0.1 bring-up sketch (ESP32-C3-WROOM-02)
// Checks GPIO, buttons, VM sense, I2C + AS5600 and the DRV8313 fault line.
// The motor driver stays DISABLED (DRV_EN low) the whole time.

#include <Arduino.h>
#include <Wire.h>

// Pin map from HapticKnob.kicad_pcb
constexpr int PIN_PWM_A    = 4;
constexpr int PIN_PWM_B    = 5;
constexpr int PIN_PWM_C    = 6;
constexpr int PIN_DRV_EN   = 7;   // R14 pull-down, active high
constexpr int PIN_LED_STAT = 8;   // blue D7, active low (strapping pin)
constexpr int PIN_BOOT     = 9;   // SW2, low when pressed
constexpr int PIN_NFAULT   = 10;  // DRV8313 nFAULT, low = fault
constexpr int PIN_VM_SENSE = 3;   // VM x 10k / (100k + 10k)
constexpr int PIN_IO2      = 2;   // spare, R7 pull-up
constexpr int PIN_SDA      = 0;
constexpr int PIN_SCL      = 1;

constexpr uint8_t AS5600_ADDR = 0x36;

uint8_t readReg(uint8_t reg) {
  Wire.beginTransmission(AS5600_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return 0xFF;
  Wire.requestFrom(AS5600_ADDR, (uint8_t)1);
  return Wire.available() ? Wire.read() : 0xFF;
}

uint16_t readRawAngle() {
  Wire.beginTransmission(AS5600_ADDR);
  Wire.write(0x0C);  // RAW ANGLE high byte
  if (Wire.endTransmission(false) != 0) return 0xFFFF;
  Wire.requestFrom(AS5600_ADDR, (uint8_t)2);
  if (Wire.available() < 2) return 0xFFFF;
  uint16_t hi = Wire.read();
  uint16_t lo = Wire.read();
  return ((hi << 8) | lo) & 0x0FFF;
}

void i2cScan() {
  Serial.println("I2C scan:");
  int found = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  device at 0x%02X%s\n", a, a == AS5600_ADDR ? "  (AS5600)" : "");
      found++;
    }
  }
  if (!found) Serial.println("  nothing found - check JP1/JP2 and U4");
}

void setup() {
  // Keep the driver off before anything else.
  pinMode(PIN_DRV_EN, OUTPUT);
  digitalWrite(PIN_DRV_EN, LOW);
  for (int p : {PIN_PWM_A, PIN_PWM_B, PIN_PWM_C}) {
    pinMode(p, OUTPUT);
    digitalWrite(p, LOW);
  }

  pinMode(PIN_LED_STAT, OUTPUT);
  pinMode(PIN_BOOT, INPUT_PULLUP);
  pinMode(PIN_NFAULT, INPUT_PULLUP);
  pinMode(PIN_IO2, INPUT);
  analogReadResolution(12);

  Serial.begin(115200);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);

  Serial.println("\n=== HapticKnob rev 0.1 bring-up ===");
  Serial.printf("Flash: %u MB, heap: %u bytes\n",
                ESP.getFlashChipSize() / (1024 * 1024), ESP.getFreeHeap());

  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  i2cScan();
  Serial.println("Columns: VM(V)  nFAULT  BOOT  IO2  | AS5600 magnet  raw angle");
}

void loop() {
  static bool led = false;
  led = !led;
  digitalWrite(PIN_LED_STAT, led ? LOW : HIGH);  // active low

  float vm = analogReadMilliVolts(PIN_VM_SENSE) * 11.0f / 1000.0f;
  bool nfault = digitalRead(PIN_NFAULT);
  bool boot = digitalRead(PIN_BOOT);
  bool io2 = digitalRead(PIN_IO2);

  uint8_t status = readReg(0x0B);  // MD bit5, ML bit4, MH bit3
  const char* magnet;
  if (status == 0xFF)       magnet = "no reply";
  else if (!(status & 0x20)) magnet = "none";
  else if (status & 0x10)    magnet = "too weak";
  else if (status & 0x08)    magnet = "too strong";
  else                       magnet = "OK";
  uint16_t raw = readRawAngle();

  Serial.printf("%5.2f   %s      %s    %d    | %-10s  ",
                vm, nfault ? "ok   " : "FAULT", boot ? "up  " : "DOWN", io2, magnet);
  if (raw == 0xFFFF) Serial.println("--");
  else Serial.printf("%4u (%.1f deg)\n", raw, raw * 360.0f / 4096.0f);

  delay(250);
}
