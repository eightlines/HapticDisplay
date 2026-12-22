#pragma once
#include "settings.h"

// Spring torque towards the nearest detent, in motor volts. angle and velocity are in the
// motor's own positive direction (rad, rad/s).
float detent_torque(const settings_t *s, float angle, float velocity);

// Full knob torque at a position measured from detent 1, counting up in the knob's own
// direction. With the end stop on, the position is not wrapped: below 0 or above range_end()
// means the knob has been pushed past a stop.
float knob_torque(const settings_t *s, float pos, float velocity);
float range_end(const settings_t *s);                    // position of the last detent
float start_position(const settings_t *s, float angle);  // 0..2pi to a position, nearest end if in the gap
int   detent_index(int detents, float angle);   // 0-based
float wrap_2pi(float angle);
float fast_sin(float x);
