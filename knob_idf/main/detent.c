#include "detent.h"
#include <math.h>
#include "motor.h"

#define TWO_PI 6.28318531f

// Table lookup: the ESP32-C3 has no floating-point hardware, so sinf() is slow.
#define SIN_STEPS 512
static float s_sin[SIN_STEPS + 1];

__attribute__((constructor)) static void sin_table_init(void)
{
    for (int i = 0; i <= SIN_STEPS; i++) s_sin[i] = sinf(TWO_PI * i / SIN_STEPS);
}

float wrap_2pi(float a)
{
    a = fmodf(a, TWO_PI);
    if (a < 0) a += TWO_PI;
    return a >= TWO_PI ? 0 : a;
}

float fast_sin(float x)
{
    float pos = wrap_2pi(x) * (SIN_STEPS / TWO_PI);
    int i = (int)pos;
    if (i >= SIN_STEPS) i = SIN_STEPS - 1;
    return s_sin[i] + (s_sin[i + 1] - s_sin[i]) * (pos - i);
}

int detent_index(int detents, float angle)
{
    return (int)lroundf(wrap_2pi(angle) * detents / TWO_PI) % detents;
}

float detent_torque(const settings_t *s, float angle, float velocity)
{
    float spacing = TWO_PI / s->detents;
    float a = wrap_2pi(angle);
    float error = a - lroundf(a / spacing) * spacing;   // -spacing/2 .. spacing/2

    // Rest quietly close to a detent, which also keeps the motor cool
    if (fabsf(error) < s->dead_zone && fabsf(velocity) < 0.5f) return 0;

    float limit = s->strength * 1.5f;
    if (limit <= 0) return 0;
    float spring = -fast_sin(error / (spacing * 0.5f) * 3.14159265f * s->overshoot) * s->strength * s->stiffness;
    float torque = limit * tanhf((spring - velocity * s->damping) / limit);
    return torque > MOTOR_MAX_VOLTS ? MOTOR_MAX_VOLTS : torque < -MOTOR_MAX_VOLTS ? -MOTOR_MAX_VOLTS : torque;
}

// ---- End stop ----
#define STOP_STIFFNESS  15.0f   // volts per radian past the stop, up to MOTOR_MAX_VOLTS
#define STOP_DAMPING    0.06f   // volts per rad/s
#define RETURN_SPEED    6.0f    // rad/s, how fast the stop may bring the knob back

float range_end(const settings_t *s) { return TWO_PI - TWO_PI / s->detents; }

float start_position(const settings_t *s, float angle)
{
    if (!s->end_stop) return angle;
    return angle > (range_end(s) + TWO_PI) / 2 ? angle - TWO_PI : angle;
}

float knob_torque(const settings_t *s, float pos, float velocity)
{
    float detent = detent_torque(s, pos, velocity);
    if (!s->end_stop) return detent;
    float end = range_end(s);
    float side = pos > end ? 1 : pos < 0 ? -1 : 0;
    float over = side > 0 ? pos - end : -pos;       // how far past the stop
    if (side == 0 || over < s->dead_zone) return detent;

    float outward = velocity * side;
    float push = STOP_STIFFNESS * (over - s->dead_zone);   // eases in, no step
    if (push > MOTOR_MAX_VOLTS) push = MOTOR_MAX_VOLTS;
    push += STOP_DAMPING * outward;
    if (outward < -RETURN_SPEED) push += 0.3f * (outward + RETURN_SPEED);   // come back gently
    // Close to the last detent its own pull may be stronger than the stop's
    if (over < TWO_PI / s->detents / 2 && -detent * side > push) push = -detent * side;
    if (push > MOTOR_MAX_VOLTS) push = MOTOR_MAX_VOLTS;
    if (push < -MOTOR_MAX_VOLTS) push = -MOTOR_MAX_VOLTS;
    return -push * side;
}
