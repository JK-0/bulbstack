#include "cloud.h"
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "cJSON.h"
#include "esp_app_desc.h"
#include "esp_check.h"
#include "esp_crt_bundle.h"
#include "esp_https_ota.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mqtt_client.h"

static const char *TAG = "cloud";
static esp_mqtt_client_handle_t client;
static cloud_command_t command_cb;
static cloud_connected_t connected_cb;
static char topic_cmd[48], topic_ota[48], topic_state[48], topic_online[48];
static atomic_bool updating;

static void update_task(void *arg)
{
    char *url = arg;
    esp_http_client_config_t http = {
        .url = url,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .timeout_ms = 15000,
        .keep_alive_enable = true,
    };
    esp_https_ota_config_t config = {.http_config = &http};
    ESP_LOGI(TAG, "Updating firmware");
    esp_err_t err = esp_https_ota(&config);
    free(url);
    if (err == ESP_OK) {
        esp_restart();
    }
    ESP_LOGE(TAG, "Update failed: %s", esp_err_to_name(err));
    updating = false;
    vTaskDelete(NULL);
}

// Only accepts newer versions, so an old offer can't downgrade the bulb.
static bool is_newer(const char *offered, const char *running)
{
    unsigned a[3], b[3];
    if (sscanf(offered, "%u.%u.%u", &a[0], &a[1], &a[2]) != 3 ||
        sscanf(running, "%u.%u.%u", &b[0], &b[1], &b[2]) != 3) {
        return false;
    }
    for (int i = 0; i < 3; i++) {
        if (a[i] != b[i]) {
            return a[i] > b[i];
        }
    }
    return false;
}

static void handle_offer(const char *json, int length)
{
    cJSON *root = cJSON_ParseWithLength(json, length);
    const char *version = cJSON_GetStringValue(cJSON_GetObjectItem(root, "version"));
    const char *url = cJSON_GetStringValue(cJSON_GetObjectItem(root, "url"));
    if (version && url && !strncmp(url, "https://", 8) &&
        is_newer(version, esp_app_get_description()->version) && !atomic_exchange(&updating, true)) {
        char *copy = strdup(url);
        if (!copy || xTaskCreate(update_task, "update", 8192, copy, 3, NULL) != pdPASS) {
            free(copy);
            updating = false;
        }
    }
    cJSON_Delete(root);
}

static bool topic_is(const esp_mqtt_event_t *e, const char *topic)
{
    return e->topic_len == (int)strlen(topic) && !memcmp(e->topic, topic, e->topic_len);
}

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_t *e = data;
    if (id == MQTT_EVENT_CONNECTED) {
        ESP_LOGI(TAG, "Connected");
        // Reaching the cloud proves that new firmware works, so keep it.
        esp_ota_mark_app_valid_cancel_rollback();
        esp_mqtt_client_subscribe(client, topic_cmd, 1);
        esp_mqtt_client_subscribe(client, topic_ota, 1);
        esp_mqtt_client_publish(client, topic_online, "1", 1, 1, 1);
        connected_cb();
    } else if (id == MQTT_EVENT_DATA) {
        if (e->data_len != e->total_data_len) {
            return;  // too large for one of our messages
        }
        if (topic_is(e, topic_cmd)) {
            command_cb(e->data, e->data_len);
        } else if (topic_is(e, topic_ota)) {
            handle_offer(e->data, e->data_len);
        }
    }
}

void cloud_start(const identity_t *me, cloud_command_t on_command, cloud_connected_t on_connected)
{
    command_cb = on_command;
    connected_cb = on_connected;
    snprintf(topic_cmd, sizeof(topic_cmd), "bulbs/%s/cmd", me->id);
    snprintf(topic_ota, sizeof(topic_ota), "bulbs/%s/ota", me->id);
    snprintf(topic_state, sizeof(topic_state), "bulbs/%s/state", me->id);
    snprintf(topic_online, sizeof(topic_online), "bulbs/%s/online", me->id);

    esp_mqtt_client_config_t config = {
        .broker.address.uri = me->uri,
        .broker.verification.certificate = me->ca,
        .credentials.client_id = me->id,
        .credentials.authentication.certificate = me->cert,
        .credentials.authentication.key = me->key,
        .session.keepalive = 30,
        .session.last_will = {.topic = topic_online, .msg = "0", .qos = 1, .retain = 1},
    };
    client = esp_mqtt_client_init(&config);
    ESP_ERROR_CHECK(client ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(client, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_mqtt_client_start(client));
}

void cloud_report(const char *json)
{
    esp_mqtt_client_enqueue(client, topic_state, json, 0, 1, 1, true);
}
