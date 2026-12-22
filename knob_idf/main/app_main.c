// HapticKnob rev 0.1 firmware for ESP-IDF: spring detents with a web page.
//
// Serial over USB:  +  more detents    -  fewer    s  motor off    r  start or retry the motor
// The motor calibrates itself once 12 V is present: keep hands off the knob for about 5 s.
//
// Tasks: the motor loop runs 2000 times a second at high priority. Everything else (supply checks,
// saving, serial, WiFi upkeep) runs in app_main at low priority, so it cannot hold up the motor.
#include "app.h"
#include <stdio.h>
#include "board.h"
#include "detent.h"
#include "driver/gptimer.h"
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

static const char *TAG = "knob";
static TaskHandle_t s_motor_task;
static volatile float s_vm;
static volatile int s_loop_hz, s_loop_max_us;

static bool on_tick(gptimer_handle_t timer, const gptimer_alarm_event_data_t *event, void *arg)
{
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(s_motor_task, &woken);
    return woken == pdTRUE;
}

static void motor_task(void *arg)
{
    motor_init();
    gptimer_handle_t timer;
    gptimer_config_t cfg = {.clk_src = GPTIMER_CLK_SRC_DEFAULT, .direction = GPTIMER_COUNT_UP, .resolution_hz = 1000000};
    ESP_ERROR_CHECK(gptimer_new_timer(&cfg, &timer));
    gptimer_event_callbacks_t callbacks = {.on_alarm = on_tick};
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer, &callbacks, NULL));
    gptimer_alarm_config_t alarm = {.alarm_count = 1000000 / MOTOR_LOOP_HZ, .flags.auto_reload_on_alarm = true};
    ESP_ERROR_CHECK(gptimer_set_alarm_action(timer, &alarm));
    ESP_ERROR_CHECK(gptimer_enable(timer));
    ESP_ERROR_CHECK(gptimer_start(timer));

    int64_t last = esp_timer_get_time(), window = last;
    int passes = 0, longest = 0;
    while (true) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        int64_t now = esp_timer_get_time();
        int gap = now - last;
        last = now;
        if (gap > longest) longest = gap;
        passes++;
        if (now - window >= 1000000) {
            s_loop_hz = passes * 1000000LL / (now - window);
            s_loop_max_us = longest;
            window = now;
            passes = longest = 0;
        }
        motor_step(gap < 100 ? 1e-4f : gap > 10000 ? 1e-2f : gap * 1e-6f);
    }
}

const char *motor_state_name(motor_state_t state)
{
    static const char *const names[] = {"waiting", "calibrating", "on", "off", "fault"};
    return names[state];
}

knob_view_t knob_view(void)
{
    settings_t cfg = settings_get();
    motor_status_t m = motor_status();
    float sign = cfg.reversed ? -1 : 1;
    float angle = wrap_2pi(sign * m.angle);
    return (knob_view_t){.motor = m, .angle = angle, .velocity = sign * m.velocity,
                         .detent = detent_index(cfg.detents, angle) + 1, .detents = cfg.detents, .vm = s_vm,
                         .loop_hz = s_loop_hz, .loop_max_us = s_loop_max_us};
}

static void check_supply(void)
{
    static int64_t good_since;
    int64_t now = esp_timer_get_time();
    s_vm = board_read_vm();
    if (s_vm < VM_START) good_since = now;
    motor_set_supply(s_vm, now - good_since > 500000);
}

static void change_detents(int by)
{
    settings_t cfg = settings_get();
    cfg.detents += by;
    settings_set(cfg);
    printf("Detents: %d\n", settings_get().detents);
}

static void check_serial(void)
{
    char c;
    while (usb_serial_jtag_read_bytes(&c, 1, 0) == 1) {
        if (c == '+') change_detents(+1);
        else if (c == '-') change_detents(-1);
        else if (c == 's') motor_request(false);
        else if (c == 'r') motor_request(true);
    }
}

static void report(void)
{
    static motor_state_t last_state = MOTOR_FAULT + 1;
    static int64_t last_status;
    knob_view_t v = knob_view();
    if (v.motor.state != last_state) {
        last_state = v.motor.state;
        if (last_state == MOTOR_ON)
            ESP_LOGI(TAG, "motor on, %d detents (direction %s, zero angle %.3f rad)", v.detents,
                     v.motor.direction > 0 ? "CW" : "CCW", v.motor.zero);
        else if (last_state == MOTOR_CALIBRATING) ESP_LOGI(TAG, "calibrating, hands off the knob...");
        else if (last_state == MOTOR_FAULT) ESP_LOGE(TAG, "motor stopped: %s. Send r to retry.", v.motor.reason);
        else ESP_LOGI(TAG, "motor %s", last_state == MOTOR_WAITING ? "waiting for 12 V" : "off");
    }
    int64_t now = esp_timer_get_time();
    if (now - last_status > 2000000) {
        last_status = now;
        printf("VM %.2f V | motor %s | detent %d/%d | loop %d Hz, longest gap %d us\n", v.vm,
               motor_state_name(v.motor.state), v.detent, v.detents, v.loop_hz, v.loop_max_us);
    }
}

void app_main(void)
{
    board_init();      // first: makes sure the driver is off

    usb_serial_jtag_driver_config_t usb = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    usb_serial_jtag_vfs_use_driver();

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "resetting saved settings");
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    settings_load();
    check_supply();

    // Above the network stack (18), below the WiFi driver (23) and esp_timer (22)
    xTaskCreate(motor_task, "motor", 4096, NULL, 20, &s_motor_task);
    net_start();
    web_start();

    for (int tick = 0;; tick++) {
        check_supply();
        check_serial();
        settings_poll();
        report();
        if (tick % 50 == 0) net_poll();
        if (tick % 100 == 0) board_led(tick / 100 % 2);
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
