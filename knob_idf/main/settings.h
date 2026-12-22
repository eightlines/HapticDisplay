#pragma once
#include <stdbool.h>
#include <stdint.h>

#define DETENTS_MIN 2
#define DETENTS_MAX 36

typedef struct {
    int   detents;      // per rotation
    float strength;     // 0-5, overall force
    float dead_zone;    // 0-0.2 rad, no torque this close to a detent
    float stiffness;    // 0.1-3, higher = snappier
    float damping;      // 0-0.2, higher = less bouncy
    float overshoot;    // 0.1-1, higher = more elastic
    bool  reversed;     // which way counts up: tick if the display turns opposite to the knob
    bool  end_stop;     // block turning between the last detent and detent 1
    float north;        // encoder angle of detent 1, rad. Set by hand from the web page
} settings_t;

extern const settings_t SETTINGS_DEFAULT;

void       settings_load(void);
settings_t settings_get(void);
void       settings_set(settings_t s);   // limits each value to its range, saves a second later
bool       settings_saved(void);
void       settings_poll(void);          // call regularly; writes one value at a time
