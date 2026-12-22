#include "settings.h"
#include <math.h>
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "nvs.h"

const settings_t SETTINGS_DEFAULT = {.detents = 12, .strength = 1.5f, .dead_zone = 0.03f, .stiffness = 0.2f,
                                     .damping = 0.02f, .overshoot = 0.8f, .reversed = false, .end_stop = false, .north = 0};

static settings_t s_cfg;
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static nvs_handle_t s_nvs;
static uint32_t s_version, s_saved_version;
static int64_t s_changed_us;

static float limit(float v, float lo, float hi, float fallback)
{
    return isnan(v) ? fallback : v < lo ? lo : v > hi ? hi : v;
}

static settings_t checked(settings_t s)
{
    s.detents   = s.detents < DETENTS_MIN ? DETENTS_MIN : s.detents > DETENTS_MAX ? DETENTS_MAX : s.detents;
    s.strength  = limit(s.strength, 0, 5, SETTINGS_DEFAULT.strength);
    s.dead_zone = limit(s.dead_zone, 0, 0.2f, SETTINGS_DEFAULT.dead_zone);
    s.stiffness = limit(s.stiffness, 0.1f, 3, SETTINGS_DEFAULT.stiffness);
    s.damping   = limit(s.damping, 0, 0.2f, SETTINGS_DEFAULT.damping);
    s.overshoot = limit(s.overshoot, 0.1f, 1, SETTINGS_DEFAULT.overshoot);
    s.north     = limit(s.north, 0, 6.2831854f, 0);
    return s;
}

// The key names and formats match the PlatformIO version's, so saved settings carry over.
static void load_float(const char *key, float *value)
{
    float v;
    size_t len = sizeof v;
    if (nvs_get_blob(s_nvs, key, &v, &len) == ESP_OK && len == sizeof v) *value = v;
}

void settings_load(void)
{
    settings_t s = SETTINGS_DEFAULT;
    ESP_ERROR_CHECK(nvs_open("knob", NVS_READWRITE, &s_nvs));
    int32_t n;
    uint8_t b;
    if (nvs_get_i32(s_nvs, "detents", &n) == ESP_OK) s.detents = n;
    if (nvs_get_u8(s_nvs, "reversed", &b) == ESP_OK) s.reversed = b;
    if (nvs_get_u8(s_nvs, "endstop", &b) == ESP_OK) s.end_stop = b;
    load_float("north", &s.north);
    load_float("strength", &s.strength);
    load_float("deadzone", &s.dead_zone);
    load_float("stiffness", &s.stiffness);
    load_float("damping", &s.damping);
    load_float("overshoot", &s.overshoot);
    s_cfg = checked(s);
}

settings_t settings_get(void)
{
    portENTER_CRITICAL(&s_lock);
    settings_t s = s_cfg;
    portEXIT_CRITICAL(&s_lock);
    return s;
}

void settings_set(settings_t s)
{
    s = checked(s);
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_lock);
    s_cfg = s;
    s_version++;
    s_changed_us = now;
    portEXIT_CRITICAL(&s_lock);
}

bool settings_saved(void) { return s_version == s_saved_version; }

// A flash write pauses the whole chip, motor loop included, so spread the writes out.
void settings_poll(void)
{
    static int step;
    static uint32_t writing;
    static int64_t last;
    static settings_t s;
    static bool ok;
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_lock);
    bool due = s_version != s_saved_version && now - s_changed_us > 1000000 && now - last > 30000;
    portEXIT_CRITICAL(&s_lock);
    if (!due) return;
    last = now;
    if (step == 0) {
        portENTER_CRITICAL(&s_lock);
        writing = s_version;
        s = s_cfg;
        portEXIT_CRITICAL(&s_lock);
        ok = true;
    }
    esp_err_t err = ESP_OK;
    switch (step++) {
    case 0: err = nvs_set_i32(s_nvs, "detents", s.detents); break;
    case 1: err = nvs_set_blob(s_nvs, "strength", &s.strength, sizeof(float)); break;
    case 2: err = nvs_set_blob(s_nvs, "deadzone", &s.dead_zone, sizeof(float)); break;
    case 3: err = nvs_set_blob(s_nvs, "stiffness", &s.stiffness, sizeof(float)); break;
    case 4: err = nvs_set_blob(s_nvs, "damping", &s.damping, sizeof(float)); break;
    case 5: err = nvs_set_blob(s_nvs, "overshoot", &s.overshoot, sizeof(float)); break;
    case 6: err = nvs_set_u8(s_nvs, "reversed", s.reversed); break;
    case 7: err = nvs_set_u8(s_nvs, "endstop", s.end_stop); break;
    case 8: err = nvs_set_blob(s_nvs, "north", &s.north, sizeof(float)); break;
    default:
        err = nvs_commit(s_nvs);
        step = 0;
        if (ok && err == ESP_OK) {
            s_saved_version = writing;   // still unsaved if something changed meanwhile
            ESP_LOGI("settings", "saved");
        }
    }
    if (err != ESP_OK) { ok = false; ESP_LOGW("settings", "save failed: %s", esp_err_to_name(err)); }
}
