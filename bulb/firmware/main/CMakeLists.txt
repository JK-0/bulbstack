idf_component_register(
    SRCS "main.c" "light.c" "light_json.c" "pwm.c" "cloud.c" "wifi.c"
    INCLUDE_DIRS "."
    REQUIRES nvs_flash esp_wifi esp_event mqtt json app_update esp_https_ota
             esp_http_client esp_driver_ledc esp_driver_tsens wifi_provisioning
             bt mbedtls esp_timer)
