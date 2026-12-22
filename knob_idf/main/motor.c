#include "motor.h"
#include <math.h>
#include <stddef.h>
#include "board.h"
#include "detent.h"
#include "settings.h"

#define TWO_PI     6.28318531f
#define COUNT_RAD  (TWO_PI / ENC_COUNTS)
#define SQRT3_2    0.86602540f
#define CENTER_V   2.5f       // phases swing around this, well below the supply
#define VEL_TF     0.01f      // velocity filter, s
#define ENC_MISSES 5          // failed reads in a row before stopping

static volatile motor_state_t s_state;
static const char *volatile s_reason = "";
static volatile float s_vm = 12, s_angle, s_velocity, s_torque;
static volatile bool s_supply_good;
static volatile int s_request = -1;     // -1 none, 0 off, 1 on
static int s_dir = -1;                  // rev 0.1 reports -1; measured during calibration
static float s_zero;
static bool s_calibrated;
static int s_raw, s_misses;
static float s_vel;

void motor_init(void)
{
    s_state = MOTOR_WAITING;
    s_reason = "";
    s_supply_good = s_calibrated = false;
    s_request = -1;
    s_misses = 0;
    s_vel = s_torque = 0;
    drv_enable(false);
    pwm_write(0, 0, 0);
    enc_read(&s_raw);
}

void motor_request(bool on) { s_request = on; }

void motor_set_supply(float vm, bool good)
{
    s_vm = vm;
    s_supply_good = good;
}

motor_status_t motor_status(void)
{
    return (motor_status_t){.state = s_state, .reason = s_reason, .angle = s_angle, .velocity = s_velocity,
                            .torque = s_torque, .direction = s_dir, .zero = s_zero};
}

static void stop(motor_state_t next, const char *reason)
{
    drv_enable(false);
    pwm_write(0, 0, 0);
    s_torque = 0;
    s_reason = reason;
    s_state = next;
}

// Applies uq volts, 90 electrical degrees ahead of the rotor angle el
static void apply(float uq, float el)
{
    float alpha = -fast_sin(el) * uq;
    float beta = fast_sin(el + TWO_PI / 4) * uq;
    float vm = s_vm < 8 ? 8 : s_vm;
    pwm_write((CENTER_V + alpha) / vm, (CENTER_V - 0.5f * alpha + SQRT3_2 * beta) / vm,
              (CENTER_V - 0.5f * alpha - SQRT3_2 * beta) / vm);
}

static int count_diff(int now, int before)
{
    int d = now - before;
    if (d > ENC_COUNTS / 2) d -= ENC_COUNTS;
    if (d < -ENC_COUNTS / 2) d += ENC_COUNTS;
    return d;
}

static bool read_encoder(void)
{
    int raw;
    if (!enc_read(&raw)) return ++s_misses <= ENC_MISSES;
    s_misses = 0;
    s_raw = raw;
    return true;
}

static const char *cal_problem(void)
{
    if (drv_fault()) return "Driver fault during calibration, check the supply";
    if (s_misses > ENC_MISSES) return "No reply from the encoder";
    if (s_request == 0) return "Calibration cancelled";
    return NULL;
}

// Turns the field one electrical turn and returns how far the rotor followed, in counts
static const char *sweep(int sign, int *moved)
{
    *moved = 0;
    int last = s_raw;
    for (int i = 1; i <= 500; i++) {
        apply(MOTOR_ALIGN_VOLTS, TWO_PI * 0.75f + sign * TWO_PI * i / 500);
        board_delay_ms(2);
        read_encoder();
        *moved += count_diff(s_raw, last);
        last = s_raw;
        const char *problem = cal_problem();
        if (problem) return problem;
    }
    return NULL;
}

static const char *calibrate(void)
{
    // Ease the rotor onto the starting angle, where the field points at electrical zero
    for (int i = 1; i <= 100; i++) {
        apply(MOTOR_ALIGN_VOLTS * i / 100, TWO_PI * 0.75f);
        board_delay_ms(4);
    }
    board_delay_ms(300);
    if (!read_encoder() || s_misses) return "No reply from the encoder";

    int forward, back;
    const char *problem = sweep(+1, &forward);
    if (!problem) problem = sweep(-1, &back);
    if (problem) return problem;

    const float expected = (float)ENC_COUNTS / MOTOR_POLE_PAIRS;
    if (forward * (float)back >= 0 || fabsf(fabsf((float)forward) - expected) > expected * 0.1f ||
        fabsf(fabsf((float)back) - expected) > expected * 0.1f)
        return "Calibration failed, keep the knob free to turn";
    s_dir = forward > 0 ? 1 : -1;

    board_delay_ms(500);
    if (!read_encoder() || s_misses) return "No reply from the encoder";
    int base = s_raw, sum = 0;
    for (int i = 0; i < 32; i++) {
        board_delay_ms(1);
        read_encoder();
        sum += count_diff(s_raw, base);
    }
    problem = cal_problem();
    if (problem) return problem;
    s_zero = wrap_2pi(s_dir * MOTOR_POLE_PAIRS * (base + sum / 32.0f) * COUNT_RAD);
    return NULL;
}

static void start(void)
{
    if (drv_fault()) { stop(MOTOR_FAULT, "Driver fault, turn the 12 V supply off and on"); return; }
    s_reason = "";
    if (!s_calibrated) {
        s_state = MOTOR_CALIBRATING;
        apply(0, 0);
        drv_enable(true);
        const char *problem = calibrate();
        if (problem) {
            bool cancelled = s_request == 0;
            stop(cancelled ? MOTOR_OFF : MOTOR_FAULT, cancelled ? "" : problem);
            return;
        }
        s_calibrated = true;
    } else {
        apply(0, 0);
        drv_enable(true);
    }
    s_vel = 0;
    s_state = MOTOR_ON;
}

void motor_step(float dt)
{
    int before = s_raw;
    bool enc_ok = read_encoder();
    float v = s_dir * count_diff(s_raw, before) * COUNT_RAD / dt;
    s_vel += (v - s_vel) * dt / (VEL_TF + dt);
    s_velocity = s_vel;
    float mech = s_raw * COUNT_RAD;
    s_angle = wrap_2pi(s_dir * mech);

    int request = s_request;
    if (request >= 0) {
        s_request = -1;
        if (request == 0) stop(MOTOR_OFF, "");
        else if (s_state == MOTOR_OFF || s_state == MOTOR_FAULT) { s_reason = ""; s_state = MOTOR_WAITING; }
    }

    if (s_state == MOTOR_WAITING && s_supply_good) { start(); return; }
    if (s_state != MOTOR_ON) return;

    if (!enc_ok) { stop(MOTOR_FAULT, "Lost contact with the encoder"); return; }
    if (s_vm < VM_STOP) { stop(MOTOR_WAITING, ""); return; }
    if (drv_fault()) {
        stop(MOTOR_FAULT, "Driver fault, check the supply's current limit");
        board_delay_ms(50);     // let the supply reading catch up: unplugging 12 V also trips nFAULT
        if (s_vm < VM_STOP) { s_reason = ""; s_state = MOTOR_WAITING; }
        return;
    }
    settings_t cfg = settings_get();
    s_torque = detent_torque(&cfg, s_angle, s_vel);
    apply(s_torque, s_dir * MOTOR_POLE_PAIRS * mech - s_zero);
}
