// HapticKnob rev 0.1 - encoder and closed-loop test, with the h and g tests kept
// Bench supply 12 V, 0.30 A limit. Serial 115200. Outputs are held at 0 V for the first second
// of startup, then the driver is OFF until you send a command.
//
//   e        encoder check: prints magnet strength and angle. Motor off, turn the rotor by hand.
//   c        calibrate: finds motor direction and alignment. Keep hands off, about 5 s.
//   p        hold position: push the rotor and it springs back (up to 1.5 V)
//   d        try 12 detents per turn (up to 1.5 V)
//   s        stop, driver off
//   h        all three outputs HIGH, for charge pump measurements
//   g 1.5    open-loop spin for 10 s at the given voltage (0.2 to 2.0, default 1.0)

#include <Arduino.h>
#include <Wire.h>
#include <SimpleFOC.h>

constexpr int PIN_PWM_A = 4, PIN_PWM_B = 5, PIN_PWM_C = 6, PIN_DRV_EN = 7;
constexpr int PIN_LED_STAT = 8;    // active low
constexpr int PIN_NFAULT = 10;     // low = fault
constexpr int PIN_VM_SENSE = 3;    // 100k / 10k divider

constexpr int PIN_SDA = 0, PIN_SCL = 1;   // on-board AS5600, address 0x36

constexpr float    SPEED     = 3.0f;    // rad/s
constexpr float    MAX_VOLTS = 2.0f;
constexpr uint32_t RAMP_MS   = 2000;
constexpr uint32_t RUN_MS    = 10000;

constexpr float HOLD_MAX_V   = 1.5f;    // strongest push in p and d modes
constexpr float HOLD_KP      = 5.0f;    // volts per radian of displacement (p)
constexpr float DAMPING      = 0.03f;   // volts per rad/s
constexpr int   DETENTS      = 12;      // per turn (d)
constexpr float HOLD_MAX_ERR = PI;      // p mode stops if pushed (or running away) past half a turn
constexpr float MAX_SPEED    = 100.0f;  // rad/s

BLDCDriver3PWM driver(PIN_PWM_A, PIN_PWM_B, PIN_PWM_C, PIN_DRV_EN);
BLDCMotor motor(7);
MagneticSensorI2C sensor(AS5600_I2C);

enum Mode { MODE_OFF, MODE_ENC, MODE_HIGH, MODE_SPIN, MODE_HOLD, MODE_DETENT };
Mode mode = MODE_OFF;
float spinVolts = 1.0f, vmMin = 99.0f, holdAngle = 0, encStart = 0;
bool calibrated = false;
int i2cErrors = 0;
uint32_t modeStart = 0;

float readVM() { return analogReadMilliVolts(PIN_VM_SENSE) * 11.0f / 1000.0f; }

void allOff() {
  motor.disable();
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

// ---- AS5600 ----
int asRead(uint8_t reg, int bytes) {
  Wire.beginTransmission(0x36);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return -1;
  if (Wire.requestFrom(0x36, bytes) != bytes) return -1;
  int v = 0;
  for (int i = 0; i < bytes; i++) v = (v << 8) | Wire.read();
  return v;
}

const char* magnetText(int status) {
  if (status < 0) return "NO REPLY FROM ENCODER";
  if (!(status & 0x20)) return "no magnet";
  if (status & 0x10) return "too weak";
  if (status & 0x08) return "too strong";
  return "ok";
}

bool magnetPresent() {
  int st = asRead(0x0B, 1);
  if (st >= 0 && (st & 0x20)) return true;
  Serial.printf("Encoder: %s. Send e and check the magnet first.\n", magnetText(st));
  return false;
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

void startHigh() {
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
  motor.controller = MotionControlType::velocity_openloop;
  motor.voltage_limit = 0;
  motor.enable();
  vmMin = 99; modeStart = millis(); mode = MODE_SPIN;
  Serial.printf("\nSpinning: ramp to %.1f V, %.1f rad/s, 10 s\n", spinVolts, SPEED);
}

float rotorAngle() { return (int)motor.sensor_direction * sensor.getAngle(); }

void startEncoder() {
  allOff();
  sensor.update();
  encStart = sensor.getAngle();
  mode = MODE_ENC;
  Serial.println("\nEncoder check, motor off. Turn the rotor slowly one full turn by hand. Send s to stop.");
}

void calibrate() {
  allOff();
  calibrated = false;
  if (!okToStart() || !magnetPresent()) return;
  Serial.println("\nCalibrating. Hands off the rotor...");
  motor.controller = MotionControlType::torque;
  motor.voltage_limit = HOLD_MAX_V;
  motor.voltage_sensor_align = 1.0f;
  motor.sensor_direction = Direction::UNKNOWN;
  motor.zero_electric_angle = NOT_SET;
  motor.target = 0;
  motor.enable();
  bool ok = motor.initFOC();
  bool fault = digitalRead(PIN_NFAULT) == LOW;   // before allOff, in case it clears
  allOff();
  if (fault) Serial.println("CALIBRATION FAILED: nFAULT is low.");
  else if (!ok) Serial.println("CALIBRATION FAILED: the encoder did not see the rotor move.");
  else if (!motor.pp_check_result) Serial.println("CALIBRATION FAILED: the rotor moved the wrong amount (see the PP check line).");
  else {
    calibrated = true;
    Serial.printf("CALIBRATED: direction %s, zero angle %.3f rad. Now try p.\n",
                  motor.sensor_direction == Direction::CW ? "CW" : "CCW", motor.zero_electric_angle);
  }
}

void startClosedLoop(Mode m) {
  allOff();
  if (!calibrated) { Serial.println("Calibrate first: send c."); return; }
  if (!okToStart() || !magnetPresent()) return;
  motor.controller = MotionControlType::torque;
  motor.voltage_limit = HOLD_MAX_V;
  motor.voltage.q = 0; motor.voltage.d = 0; motor.target = 0;
  sensor.update();
  holdAngle = motor.shaft_angle = rotorAngle();
  i2cErrors = 0;
  motor.enable();
  vmMin = 99; modeStart = millis(); mode = m;
  Serial.println(m == MODE_HOLD ? "\nHolding position. Push the rotor gently and let go. Send s to stop."
                                : "\nDetents on, 12 per turn. Turn the rotor. Send s to stop.");
}

void runClosedLoop() {
  motor.loopFOC();
  if (sensor.currWireError != 0) {
    if (++i2cErrors > 5) { allOff(); Serial.println("STOPPED: lost contact with the encoder."); return; }
  } else i2cErrors = 0;

  float a = rotorAngle(), v = motor.shaft_velocity, u;
  if (mode == MODE_HOLD) {
    float err = holdAngle - a;
    if (fabsf(err) > HOLD_MAX_ERR) {
      allOff();
      Serial.println("STOPPED: rotor moved more than half a turn from its hold position.");
      return;
    }
    u = HOLD_KP * err;
  } else {
    u = -HOLD_MAX_V * sinf(DETENTS * (a - holdAngle));
  }
  if (fabsf(v) > MAX_SPEED) { allOff(); Serial.println("STOPPED: too fast."); return; }
  motor.move(constrain(u - DAMPING * v, -HOLD_MAX_V, HOLD_MAX_V));
}

void printEncoder() {
  int st = asRead(0x0B, 1), agc = asRead(0x1A, 1);
  Serial.printf("magnet %-10s  gain %3d/128  angle %6.1f deg  turned %+7.1f deg\n", magnetText(st), agc,
                degrees(sensor.getMechanicalAngle()), degrees(sensor.getAngle() - encStart));
}

void handleLine(String line) {
  line.trim();
  if (line == "h") startHigh();
  else if (line == "e") startEncoder();
  else if (line == "c") calibrate();
  else if (line == "p") startClosedLoop(MODE_HOLD);
  else if (line == "d") startClosedLoop(MODE_DETENT);
  else if (line == "s") { allOff(); Serial.println("Stopped, driver off."); }
  else if (line.startsWith("g")) {
    float v = line.substring(1).toFloat();
    startSpin(v > 0 ? v : 1.0f);
  }
  else if (line.length()) Serial.println("Commands: e, c, p, d, s, h, g 1.5");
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

  SimpleFOCDebug::enable(&Serial);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  sensor.init(&Wire);

  driver.voltage_power_supply = 12.0f;
  driver.voltage_limit = 12.0f;
  driver.pwm_frequency = 25000;
  if (!driver.init()) {
    Serial.println("driver.init() failed");
    while (true) delay(1000);
  }
  motor.linkDriver(&driver);
  motor.linkSensor(&sensor);
  motor.LPF_velocity.Tf = 0.02f;
  motor.controller = MotionControlType::velocity_openloop;
  motor.voltage_limit = 0;
  motor.init();
  // Keep the average phase voltage low: sine centred on 2.25 V instead of 6 V.
  driver.voltage_limit = 4.5f;
  allOff();
  Serial.println("\nReady, driver off. Start with e (encoder), then c (calibrate), p (hold), d (detents). s stops.");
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
  if (mode == MODE_ENC) {
    sensor.update();
    static uint32_t lastEnc = 0;
    if (millis() - lastEnc > 250) { lastEnc = millis(); printEncoder(); }
  }
  if (mode == MODE_HOLD || mode == MODE_DETENT) runClosedLoop();

  if (mode != MODE_OFF && mode != MODE_ENC) {
    static uint32_t lastVm = 0;
    if (millis() - lastVm >= 5) { lastVm = millis(); vmMin = min(vmMin, readVM()); }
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
    const char* names[] = {"off", "encoder", "all HIGH", "spinning", "holding", "detents"};
    if (mode == MODE_HOLD || mode == MODE_DETENT)
      Serial.printf("VM %.2f V  nFAULT %s  %s  off centre %+6.1f deg  push %+.2f V\n", readVM(),
                    digitalRead(PIN_NFAULT) ? "ok" : "FAULT", names[mode],
                    degrees(motor.shaft_angle - holdAngle), motor.voltage.q);
    else if (mode != MODE_ENC)
      Serial.printf("VM %.2f V  nFAULT %s  %s\n", readVM(),
                    digitalRead(PIN_NFAULT) ? "ok" : "FAULT", names[mode]);
  }
}
