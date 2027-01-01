#include <stdlib.h>
#include <string.h>
#include "cloud.h"
#include "driver/temperature_sensor.h"
#include "esp_app_desc.h"
#include "esp_check.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_partition.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "light_json.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "pwm.h"
#include "wifi.h"

#define RESET_CYCLES 5          // quick off/on switches that start Wi-Fi setup again
#define CYCLE_WINDOW_MS 5000    // staying on this long clears the count
#define SAVE_DELAY_MS 3000
#define MAX_COMMAND 256

static const char *TAG = "bulb";

// The main loop owns the light. Other tasks only send it messages.
// An empty message asks for a state report.
typedef struct {
    uint16_t length;
    char json[MAX_COMMAND];
} message_t;
static QueueHandle_t messages;

static void on_command(const char *json, size_t length)
{
    message_t m = {.length = length};
    if (length == 0 || length > sizeof(m.json)) {
        return;
    }
    memcpy(m.json, json, length);
    xQueueSend(messages, &m, 0);
}

static void on_connected(void)
{
    message_t m = {0};
    xQueueSend(messages, &m, pdMS_TO_TICKS(100));
}

static char *read_text(nvs_handle_t nvs, const char *key)
{
    size_t size = 0;
    ESP_ERROR_CHECK(nvs_get_str(nvs, key, NULL, &size));
    char *text = malloc(size);
    ESP_ERROR_CHECK(text ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(nvs_get_str(nvs, key, text, &size));
    return text;
}

static esp_err_t open_factory(void)
{
#ifdef CONFIG_NVS_ENCRYPTION
    // ESP-IDF decrypts only its own "nvs" partition by itself. A plain identity is refused here.
    nvs_sec_cfg_t keys;
    const esp_partition_t *partition =
        esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_NVS_KEYS, NULL);
    if (!partition) {
        return ESP_ERR_NOT_FOUND;
    }
    esp_err_t err = nvs_flash_read_security_cfg(partition, &keys);
    if (err == ESP_OK) {
        err = nvs_flash_secure_init_partition("factory", &keys);
    }
    memset(&keys, 0, sizeof(keys));
    return err;
#else
    return nvs_flash_init_partition("factory");
#endif
}

static bool load_identity(identity_t *me)
{
    nvs_handle_t nvs;
    if (open_factory() != ESP_OK ||
        nvs_open_from_partition("factory", "factory", NVS_READONLY, &nvs) != ESP_OK) {
        return false;
    }
    size_t a = sizeof(me->id), b = sizeof(me->uri), c = sizeof(me->setup_code);
    ESP_ERROR_CHECK(nvs_get_str(nvs, "id", me->id, &a));
    ESP_ERROR_CHECK(nvs_get_str(nvs, "uri", me->uri, &b));
    ESP_ERROR_CHECK(nvs_get_str(nvs, "pop", me->setup_code, &c));
    me->ca = read_text(nvs, "ca");
    me->cert = read_text(nvs, "cert");
    me->key = read_text(nvs, "key");
    nvs_close(nvs);
    return true;
}

static void save_light(nvs_handle_t nvs, const light_t *light)
{
    nvs_set_blob(nvs, "light", light, sizeof(*light));
    nvs_commit(nvs);
}

void app_main(void)
{
    messages = xQueueCreate(8, sizeof(message_t));
    ESP_ERROR_CHECK(messages ? ESP_OK : ESP_ERR_NO_MEM);

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    nvs_handle_t nvs;
    ESP_ERROR_CHECK(nvs_open("bulb", NVS_READWRITE, &nvs));

    // Light first: the wall switch must work even without Wi-Fi or a cloud.
    light_t light = LIGHT_DEFAULT;
    light_t saved;
    size_t size = sizeof(saved);
    if (nvs_get_blob(nvs, "light", &saved, &size) == ESP_OK && size == sizeof(saved) && light_valid(&saved)) {
        light = saved;
    }
    light.on = true;  // switching on at the wall always gives light
    uint16_t now[CH_COUNT] = {0}, target[CH_COUNT];
    pwm_init();
    light_mix(&light, 100, now);
    pwm_write(now);

    temperature_sensor_handle_t sensor;
    temperature_sensor_config_t range = TEMPERATURE_SENSOR_CONFIG_DEFAULT(50, 125);
    ESP_ERROR_CHECK(temperature_sensor_install(&range, &sensor));
    ESP_ERROR_CHECK(temperature_sensor_enable(sensor));

    uint8_t cycles = 0;
    if (esp_reset_reason() == ESP_RST_POWERON) {
        nvs_get_u8(nvs, "cycles", &cycles);
        nvs_set_u8(nvs, "cycles", ++cycles);
        nvs_commit(nvs);
    }

    ESP_ERROR_CHECK(esp_event_loop_create_default());
    static identity_t me;
    bool setup = false;
    if (load_identity(&me)) {
        // A warning, so that production builds print it too: factory-upload/ waits for this line.
        ESP_LOGW(TAG, "I am %s, firmware %s", me.id, esp_app_get_description()->version);
        setup = wifi_start(me.id, me.setup_code);
        if (!setup && cycles >= RESET_CYCLES) {
            ESP_LOGW(TAG, "Wi-Fi reset requested");
            nvs_set_u8(nvs, "cycles", 0);
            nvs_commit(nvs);
            wifi_forget();
            esp_restart();
        }
        cloud_start(&me, on_command, on_connected);
    } else {
        ESP_LOGE(TAG, "No factory identity. Working as a plain bulb.");
    }

    int power = 100;
    int64_t save_at = 0, check_heat_at = 0;
    bool clear_cycles = cycles > 0;
    while (true) {
        int64_t ms = esp_timer_get_time() / 1000;
        message_t m;
        if (xQueueReceive(messages, &m, pdMS_TO_TICKS(10)) == pdTRUE) {
            if (m.length && light_from_json(&light, m.json, m.length)) {
                save_at = ms + SAVE_DELAY_MS;
            }
            char report[192];
            if (light_to_json(&light, esp_app_get_description()->version, report, sizeof(report))) {
                cloud_report(report);
            }
        }
        if (ms >= check_heat_at) {
            float celsius;
            check_heat_at = ms + 1000;
            // Without a reading, assume the bulb is hot.
            power = temperature_sensor_get_celsius(sensor, &celsius) == ESP_OK
                        ? light_power_for_temperature(celsius) : 20;
        }
        if (save_at && ms >= save_at) {
            save_at = 0;
            save_light(nvs, &light);
        }
        if (clear_cycles && ms > CYCLE_WINDOW_MS) {
            clear_cycles = false;
            nvs_set_u8(nvs, "cycles", 0);
            nvs_commit(nvs);
        }

        light_mix(&light, power, target);
        bool changed = false;
        for (int i = 0; i < CH_COUNT; i++) {  // short fade
            int step = ((int)target[i] - now[i]) / 8;
            uint16_t next = step ? now[i] + step : target[i];
            changed |= next != now[i];
            now[i] = next;
        }
        if (changed) {
            pwm_write(now);
        }
    }
}
