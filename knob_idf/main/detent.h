#pragma once
#include "settings.h"

// Spring torque towards the nearest detent, in motor volts. angle and velocity are in the
// motor's own positive direction (rad, rad/s).
float detent_torque(const settings_t *s, float angle, float velocity);
int   detent_index(int detents, float angle);   // 0-based
float wrap_2pi(float angle);
float fast_sin(float x);
