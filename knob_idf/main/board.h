// HapticKnob rev 0.1 hardware: pins and the low-level functions the motor code uses.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ENC_COUNTS 4096          // AS5600 counts per turn

void  board_init(void);          // driver off, outputs at 0 V
bool  enc_read(int *raw);        // 0..4095, false if the encoder does not reply
void  pwm_write(float a, float b, float c);  // duty per phase, 0..1
void  drv_enable(bool on);
bool  drv_fault(void);           // nFAULT is low
void  board_delay_ms(int ms);
float board_read_vm(void);       // motor supply in volts
void  board_led(bool on);
