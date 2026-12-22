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
