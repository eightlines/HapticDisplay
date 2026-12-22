// Field-oriented control of the 2804 motor in voltage mode, plus alignment and safety checks.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define MOTOR_POLE_PAIRS  7
#define MOTOR_MAX_VOLTS   2.0f    // hard cap on push, sized for a 12 V supply limited to 0.3 A
#define MOTOR_ALIGN_VOLTS 1.0f
#define MOTOR_LOOP_HZ     2000
#define VM_START          10.0f
#define VM_STOP           9.0f

typedef enum { MOTOR_WAITING, MOTOR_CALIBRATING, MOTOR_ON, MOTOR_OFF, MOTOR_FAULT } motor_state_t;

typedef struct {
    motor_state_t state;
    const char *reason;    // why it stopped, for MOTOR_FAULT
    float angle;           // rad, 0..2pi from detent 1, held at the ends when the end stop is on
    float velocity;        // rad/s, same direction as angle
    float torque;          // volts
    int   direction;       // +1, or -1 when the encoder counts the other way
    float zero;            // electrical zero, rad
    float encoder;         // raw encoder angle, rad
    bool  encoder_ok;
} motor_status_t;

void motor_init(void);
void motor_request(bool on);                 // from any task
void motor_set_supply(float vm, bool good);  // from the supervisor
void motor_step(float dt);                   // one pass of the control loop
motor_status_t motor_status(void);
