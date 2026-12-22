#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app.h"
#include "cJSON.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"

#if !CONFIG_HTTPD_WS_SUPPORT
#error "WebSocket support is off: delete the sdkconfig file in knob_idf and build again"
#endif

#define STREAM_HZ 50
#define MAX_SOCKETS 7

extern const char page_start[] asm("_binary_page_html_start");

static esp_err_t send_json(httpd_req_t *req, const char *json)
{
    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, json);
}

static esp_err_t send_error(httpd_req_t *req, const char *text)
{
    httpd_resp_set_status(req, "400 Bad Request");
    char json[96];
    snprintf(json, sizeof json, "{\"error\":\"%s\"}", text);
    return send_json(req, json);
}

static esp_err_t get_page(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, page_start);
}

static esp_err_t get_data(httpd_req_t *req)
{
    knob_view_t v = knob_view();
    char json[384];
    snprintf(json, sizeof json,
             "{\"angle\":%.4f,\"velocity\":%.3f,\"detent\":%d,\"numDetents\":%d,\"state\":\"%s\",\"reason\":\"%s\","
             "\"vm\":%.2f,\"saved\":%s,\"loopHz\":%d,\"loopMaxUs\":%d}",
             v.angle, v.velocity, v.detent, v.detents, motor_state_name(v.motor.state), v.motor.reason, v.vm,
             settings_saved() ? "true" : "false", v.loop_hz, v.loop_max_us);
    return send_json(req, json);
}

static esp_err_t get_params(httpd_req_t *req)
{
    settings_t s = settings_get();
    char json[256];
    snprintf(json, sizeof json,
             "{\"numDetents\":%d,\"detentStrength\":%.4g,\"deadZone\":%.4g,\"springStiffness\":%.4g,"
             "\"damping\":%.4g,\"overshootAllow\":%.4g,\"reversed\":%s,\"endStop\":%s,\"maxVolts\":%.4g}",
             s.detents, s.strength, s.dead_zone, s.stiffness, s.damping, s.overshoot, s.reversed ? "true" : "false",
             s.end_stop ? "true" : "false", MOTOR_MAX_VOLTS);
    return send_json(req, json);
}

static void update(const cJSON *doc, const char *key, float *value, float lo, float hi)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(doc, key);
    if (cJSON_IsNumber(item) && item->valuedouble >= lo - 1e-6 && item->valuedouble <= hi + 1e-6) *value = item->valuedouble;
}

static esp_err_t post_params(httpd_req_t *req)
{
    char body[512];
    if (req->content_len == 0 || req->content_len >= sizeof body) return send_error(req, "Send up to 511 bytes of JSON");
    int got = 0, tries = 0;
    while (got < req->content_len) {
        int n = httpd_req_recv(req, body + got, req->content_len - got);
        if (n == HTTPD_SOCK_ERR_TIMEOUT && ++tries < 3) continue;
        if (n <= 0) return ESP_FAIL;
        got += n;
    }
    cJSON *doc = cJSON_ParseWithLength(body, got);
    if (!cJSON_IsObject(doc)) { cJSON_Delete(doc); return send_error(req, "Invalid JSON"); }

    settings_t s = settings_get();
    float detents = s.detents;
    update(doc, "numDetents", &detents, DETENTS_MIN, DETENTS_MAX);
    s.detents = (int)(detents + 0.5f);
    update(doc, "detentStrength", &s.strength, 0, 5);
    update(doc, "deadZone", &s.dead_zone, 0, 0.2f);
    update(doc, "springStiffness", &s.stiffness, 0.1f, 3);
    update(doc, "damping", &s.damping, 0, 0.2f);
    update(doc, "overshootAllow", &s.overshoot, 0.1f, 1);
    const cJSON *reversed = cJSON_GetObjectItemCaseSensitive(doc, "reversed");
    if (cJSON_IsBool(reversed)) s.reversed = cJSON_IsTrue(reversed);
    const cJSON *stop = cJSON_GetObjectItemCaseSensitive(doc, "endStop");
    if (cJSON_IsBool(stop)) s.end_stop = cJSON_IsTrue(stop);
    cJSON_Delete(doc);
    settings_set(s);
    return get_params(req);
}

static esp_err_t post_reset(httpd_req_t *req)
{
    // North and direction describe how the knob is mounted, not how it feels, so keep them
    settings_t now = settings_get(), s = SETTINGS_DEFAULT;
    s.north = now.north;
    s.reversed = now.reversed;
    settings_set(s);
    return get_params(req);
}

// Makes the knob's present position detent 1
static esp_err_t post_north(httpd_req_t *req)
{
    motor_status_t m = motor_status();
    if (!m.encoder_ok) return send_error(req, "The encoder is not replying");
    if (m.state == MOTOR_CALIBRATING) return send_error(req, "Wait for calibration to finish");
    settings_t s = settings_get();
    s.north = m.encoder;
    settings_set(s);
    return get_params(req);
}

static esp_err_t post_motor(httpd_req_t *req)
{
    char query[32], on[4];
    if (httpd_req_get_url_query_str(req, query, sizeof query) != ESP_OK ||
        httpd_query_key_value(query, "on", on, sizeof on) != ESP_OK || (strcmp(on, "0") && strcmp(on, "1")))
        return send_error(req, "Use ?on=1 or ?on=0");
    motor_request(on[0] == '1');
    return send_json(req, "{\"status\":\"ok\"}");
}

// ---- Live position stream: ws://.../ws sends {"t":ms,"a":angle,"v":velocity,"d":detent} ----
static httpd_handle_t s_server;

static esp_err_t on_stream(httpd_req_t *req)
{
    if (req->method == HTTP_GET) {      // a client has just connected
        int fd = httpd_req_to_sockfd(req), on = 1;
        // Send each small message at once; otherwise TCP bunches them up and the motion stutters
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on);
        struct timeval wait = {.tv_usec = 200000};
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &wait, sizeof wait);
        return ESP_OK;
    }
    uint8_t buf[64];                    // nothing is expected from the client: read and ignore
    httpd_ws_frame_t frame = {.payload = buf};
    return httpd_ws_recv_frame(req, &frame, sizeof buf);
}

static void stream_task(void *arg)
{
    TickType_t wake = xTaskGetTickCount();
    while (true) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(1000 / STREAM_HZ));
        int fds[MAX_SOCKETS];
        size_t count = MAX_SOCKETS;
        if (httpd_get_client_list(s_server, &count, fds) != ESP_OK) continue;
        char text[96];
        int len = 0;
        for (size_t i = 0; i < count; i++) {
            if (httpd_ws_get_fd_info(s_server, fds[i]) != HTTPD_WS_CLIENT_WEBSOCKET) continue;
            if (!len) {
                knob_view_t v = knob_view();
                len = snprintf(text, sizeof text, "{\"t\":%lld,\"a\":%.4f,\"v\":%.2f,\"d\":%d}",
                               (long long)(esp_timer_get_time() / 1000), v.angle, v.velocity, v.detent);
            }
            httpd_ws_frame_t frame = {.type = HTTPD_WS_TYPE_TEXT, .payload = (uint8_t *)text, .len = len};
            if (httpd_ws_send_frame_async(s_server, fds[i], &frame) != ESP_OK) httpd_sess_trigger_close(s_server, fds[i]);
        }
    }
}

void web_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.stack_size = 6144;
    cfg.lru_purge_enable = true;
    cfg.max_open_sockets = MAX_SOCKETS;
    ESP_ERROR_CHECK(httpd_start(&s_server, &cfg));
    const httpd_uri_t routes[] = {
        {.uri = "/", .method = HTTP_GET, .handler = get_page},
        {.uri = "/api/data", .method = HTTP_GET, .handler = get_data},
        {.uri = "/api/params", .method = HTTP_GET, .handler = get_params},
        {.uri = "/api/params", .method = HTTP_POST, .handler = post_params},
        {.uri = "/api/reset", .method = HTTP_POST, .handler = post_reset},
        {.uri = "/ws", .method = HTTP_GET, .handler = on_stream, .is_websocket = true},
        {.uri = "/api/north", .method = HTTP_POST, .handler = post_north},
        {.uri = "/api/motor", .method = HTTP_POST, .handler = post_motor},
    };
    for (int i = 0; i < sizeof routes / sizeof routes[0]; i++) ESP_ERROR_CHECK(httpd_register_uri_handler(s_server, &routes[i]));
    xTaskCreate(stream_task, "stream", 4096, NULL, 4, NULL);
}
