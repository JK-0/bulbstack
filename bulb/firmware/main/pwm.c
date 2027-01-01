#include "pwm.h"
#include "driver/ledc.h"
#include "esp_check.h"
#include "sdkconfig.h"

static const int pins[CH_COUNT] = {
    [CH_RED] = CONFIG_BULB_PIN_RED,   [CH_GREEN] = CONFIG_BULB_PIN_GREEN, [CH_BLUE] = CONFIG_BULB_PIN_BLUE,
    [CH_COOL] = CONFIG_BULB_PIN_COOL, [CH_WARM] = CONFIG_BULB_PIN_WARM,
};

void pwm_init(void)
{
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_13_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = 4000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    for (int i = 0; i < CH_COUNT; i++) {
        ledc_channel_config_t channel = {
            .gpio_num = pins[i],
            .speed_mode = LEDC_LOW_SPEED_MODE,
            .channel = LEDC_CHANNEL_0 + i,
            .timer_sel = LEDC_TIMER_0,
        };
        ESP_ERROR_CHECK(ledc_channel_config(&channel));
    }
}

void pwm_write(const uint16_t level[CH_COUNT])
{
    for (int i = 0; i < CH_COUNT; i++) {
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0 + i, level[i]);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0 + i);
    }
}
