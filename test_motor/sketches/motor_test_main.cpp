// HapticKnob rev 0.1 - charge pump check + gentle first spin (open loop, encoder not used)
// Bench supply 12 V. Serial 115200. Outputs are held at 0 V for the first second of startup,
// then the driver is OFF until you send a command.
//
//   h        all three outputs held HIGH (no PWM). Use this to measure the charge pump.
//   g        spin gently: ramps 0 -> 1 V over 2 s, at 3 rad/s, stops itself after 10 s
//   g 1.5    same, with a different voltage (0.2 to 2.0)
//   s        stop, driver off

#include <Arduino.h>
#include <SimpleFOC.h>

constexpr int PIN_PWM_A = 4, PIN_PWM_B = 5, PIN_PWM_C = 6, PIN_DRV_EN = 7;
constexpr int PIN_LED_STAT = 8;    // active low
constexpr int PIN_NFAULT = 10;     // low = fault
constexpr int PIN_VM_SENSE = 3;    // 100k / 10k divider

constexpr float    SPEED     = 3.0f;    // rad/s
constexpr float    MAX_VOLTS = 2.0f;
constexpr uint32_t RAMP_MS   = 2000;
constexpr uint32_t RUN_MS    = 10000;

BLDCDriver3PWM driver(PIN_PWM_A, PIN_PWM_B, PIN_PWM_C, PIN_DRV_EN);
BLDCMotor motor(7);

enum Mode { MODE_OFF, MODE_HIGH, MODE_SPIN };
Mode mode = MODE_OFF;
float spinVolts = 1.0f, vmMin = 99.0f;
uint32_t modeStart = 0;

float readVM() { return analogReadMilliVolts(PIN_VM_SENSE) * 11.0f / 1000.0f; }

void allOff() {
  driver.setPwm(0, 0, 0);
  driver.disable();
  mode = MODE_OFF;
}

void reportFault() {
  uint32_t ran = millis() - modeStart;
  allOff();
  // The VM reading lags by about 1 ms (R9/R10/C12), so catch the bottom of the dip.
  for (int i = 0; i < 20; i++) { vmMin = min(vmMin, readVM()); delay(1); }
  delay(300);
  bool latched = digitalRead(PIN_NFAULT) == LOW;
  Serial.printf("\n!! nFAULT after %lu ms. Lowest VM %.2f V, VM now %.2f V\n",
                (unsigned long)ran, vmMin, readVM());
  if (latched)
    Serial.println("   Still faulted with the driver off: overcurrent or overheating. Turn the 12 V supply off.");
  else if (vmMin < 8.5f)
    Serial.println("   Cleared by itself and VM dipped near 8 V: undervoltage (supply hit its current limit).");
  else
    Serial.println("   Cleared by itself without a big VM dip. Send me this line.");
}

bool okToStart() {
  float vm = readVM();
  if (vm < 10.0f || vm > 14.0f) {
    Serial.printf("VM is %.2f V. Set the bench supply to 12 V first.\n", vm);
    return false;
  }
  if (digitalRead(PIN_NFAULT) == LOW) {
    Serial.println("nFAULT is already low. Turn the 12 V supply off and on, then retry.");
    return false;
  }
  return true;
}

void startHold() {
  allOff();
  if (!okToStart()) return;
  driver.enable();
  // Slightly over 1 (truncates to 1024 of 1023 steps) makes the 10-bit PWM a true constant HIGH, with no short low pulse left in it.
  constexpr float FULL_ON = 1024.5f / 1023.0f;
  _writeDutyCycle3PWM(FULL_ON, FULL_ON, FULL_ON, driver.params);
  vmMin = 99; modeStart = millis(); mode = MODE_HIGH;
  float vm = readVM();
  Serial.printf("\nAll outputs HIGH. Black probe on TP6 (GND), then read:\n"
                "  C16 upper end          expect about %.1f V\n"
                "  C16 lower end          expect about %.0f V or a little less\n"
                "  TP17 / TP18 / TP19     expect about %.1f V\n", vm, vm + 10, vm);
}

void startSpin(float volts) {
  allOff();
  if (!okToStart()) return;
  spinVolts = constrain(volts, 0.2f, MAX_VOLTS);
  motor.voltage_limit = 0;
  motor.enable();
  vmMin = 99; modeStart = millis(); mode = MODE_SPIN;
  Serial.printf("\nSpinning: ramp to %.1f V, %.1f rad/s, 10 s\n", spinVolts, SPEED);
}

void handleLine(String line) {
  line.trim();
  if (line == "h") startHold();
  else if (line == "s") { allOff(); Serial.println("Stopped, driver off."); }
  else if (line.startsWith("g")) {
    float v = line.substring(1).toFloat();
    startSpin(v > 0 ? v : 1.0f);
  }
  else if (line.length()) Serial.println("Commands: h, g, g 1.5, s");
}

void setup() {
  pinMode(PIN_DRV_EN, OUTPUT);
  digitalWrite(PIN_DRV_EN, LOW);
  pinMode(PIN_LED_STAT, OUTPUT);
  pinMode(PIN_NFAULT, INPUT_PULLUP);
  analogReadResolution(12);

  Serial.begin(115200);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);

  driver.voltage_power_supply = 12.0f;
  driver.voltage_limit = 12.0f;
  driver.pwm_frequency = 25000;
  if (!driver.init()) {
    Serial.println("driver.init() failed");
    while (true) delay(1000);
  }
  motor.linkDriver(&driver);
  motor.controller = MotionControlType::velocity_openloop;
  motor.voltage_limit = 0;
  motor.init();
  // Keep the average phase voltage low: sine centred on 2.25 V instead of 6 V.
  driver.voltage_limit = 4.5f;
  allOff();
  Serial.println("\nReady, driver off. Commands: h (charge pump), g (spin), s (stop)");
}

void loop() {
  if (mode == MODE_SPIN) {
    uint32_t t = millis() - modeStart;
    motor.voltage_limit = spinVolts * min(1.0f, t / (float)RAMP_MS);
    motor.move(SPEED);
    if (t > RUN_MS) {
      allOff();
      Serial.printf("Finished 10 s with no fault. Lowest VM %.2f V\n", vmMin);
    }
  }
  if (mode != MODE_OFF) {
    vmMin = min(vmMin, readVM());
    if (digitalRead(PIN_NFAULT) == LOW) reportFault();
  }

  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { handleLine(line); line = ""; }
    else line += c;
  }

  static uint32_t last = 0;
  if (millis() - last > 1000) {
    last = millis();
    digitalWrite(PIN_LED_STAT, !digitalRead(PIN_LED_STAT));
    const char* names[] = {"off", "all HIGH", "spinning"};
    Serial.printf("VM %.2f V  nFAULT %s  %s\n", readVM(),
                  digitalRead(PIN_NFAULT) ? "ok" : "FAULT", names[mode]);
  }
}
