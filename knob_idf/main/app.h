#pragma once
#include <stdbool.h>
#include "motor.h"
#include "settings.h"

#define KNOB_HOSTNAME "hapticknob"     // opens at http://hapticknob.local

typedef struct {
    motor_status_t motor;
    float angle;          // as reported to the outside: follows "Reverse direction"
    float velocity;
    int   detent;         // 1-based
    int   detents;
    float vm;
    int   loop_hz;        // motor loop rate over the last second
    int   loop_max_us;    // longest gap between two passes in that second
} knob_view_t;

knob_view_t knob_view(void);
const char *motor_state_name(motor_state_t state);

void net_start(void);
void net_poll(void);      // reconnects, and falls back to the knob's own access point
void web_start(void);
