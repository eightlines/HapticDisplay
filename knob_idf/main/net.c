#include <string.h>
#include "app.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "mdns.h"
#include "wifi_secrets.h"   // generated from the repo's .env

// true: join an existing 2.4 GHz network, or fall back to the knob's own access point.
// false: always create the access point, at http://192.168.4.1
#define USE_STATION_MODE   true
#define FALLBACK_AFTER_US  15000000
#define RETRY_EVERY_US     3000000

static const char *TAG = "wifi";
static volatile bool s_connected, s_ever_connected;
static bool s_access_point;
static int64_t s_started, s_last_try;

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_connected) ESP_LOGW(TAG, "connection lost, reconnecting");
        s_connected = false;
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *e = data;
        s_connected = s_ever_connected = true;
        ESP_LOGI(TAG, "connected. Open http://" KNOB_HOSTNAME ".local or http://" IPSTR, IP2STR(&e->ip_info.ip));
    }
}

static void start_access_point(void)
{
    s_access_point = true;
    if (strlen(WIFI_AP_PASSWORD) < 8) {
        ESP_LOGE(TAG, "WIFI_AP_PASSWORD needs 8 or more characters, so the access point stays off");
        return;
    }
    wifi_config_t cfg = {.ap = {.max_connection = 4, .authmode = WIFI_AUTH_WPA2_PSK, .channel = 1}};
    strlcpy((char *)cfg.ap.ssid, WIFI_AP_SSID, sizeof cfg.ap.ssid);
    strlcpy((char *)cfg.ap.password, WIFI_AP_PASSWORD, sizeof cfg.ap.password);
    esp_wifi_stop();
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_LOGI(TAG, "join the network \"%s\", then open http://192.168.4.1", WIFI_AP_SSID);
}

void net_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *sta = esp_netif_create_default_wifi_sta();
    esp_netif_create_default_wifi_ap();
    esp_netif_set_hostname(sta, KNOB_HOSTNAME);

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));

    if (mdns_init() == ESP_OK) {
        mdns_hostname_set(KNOB_HOSTNAME);
        mdns_instance_name_set("Haptic Knob");
        mdns_service_add(NULL, "_http", "_tcp", 80, NULL, 0);
    } else {
        ESP_LOGW(TAG, "the name " KNOB_HOSTNAME ".local is not available, use the number address");
    }

    if (!USE_STATION_MODE) { start_access_point(); return; }
    wifi_config_t cfg = {0};
    strlcpy((char *)cfg.sta.ssid, WIFI_STA_SSID, sizeof cfg.sta.ssid);
    strlcpy((char *)cfg.sta.password, WIFI_STA_PASSWORD, sizeof cfg.sta.password);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    s_started = s_last_try = esp_timer_get_time();
    esp_wifi_connect();
    ESP_LOGI(TAG, "connecting to %s", WIFI_STA_SSID);
}

void net_poll(void)
{
    if (s_access_point || s_connected) return;
    int64_t now = esp_timer_get_time();
    if (!s_ever_connected && now - s_started > FALLBACK_AFTER_US) {
        ESP_LOGW(TAG, "could not connect, starting the knob's own access point");
        start_access_point();
    } else if (now - s_last_try > RETRY_EVERY_US) {
        s_last_try = now;
        esp_wifi_connect();
    }
}
