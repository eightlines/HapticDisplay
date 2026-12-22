#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app.h"
#include "cJSON.h"
#include "esp_http_server.h"
#include "esp_log.h"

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

void web_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.stack_size = 6144;
    cfg.lru_purge_enable = true;
    httpd_handle_t server;
    ESP_ERROR_CHECK(httpd_start(&server, &cfg));
    const httpd_uri_t routes[] = {
        {.uri = "/", .method = HTTP_GET, .handler = get_page},
        {.uri = "/api/data", .method = HTTP_GET, .handler = get_data},
        {.uri = "/api/params", .method = HTTP_GET, .handler = get_params},
        {.uri = "/api/params", .method = HTTP_POST, .handler = post_params},
        {.uri = "/api/reset", .method = HTTP_POST, .handler = post_reset},
        {.uri = "/api/north", .method = HTTP_POST, .handler = post_north},
        {.uri = "/api/motor", .method = HTTP_POST, .handler = post_motor},
    };
    for (int i = 0; i < sizeof routes / sizeof routes[0]; i++) ESP_ERROR_CHECK(httpd_register_uri_handler(server, &routes[i]));
}
