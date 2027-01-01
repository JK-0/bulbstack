// Light state and colour mixing. No hardware access, so it also builds on a PC.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define LIGHT_MAX 8191  // full power: the sum of all channels never exceeds this

enum { CH_RED, CH_GREEN, CH_BLUE, CH_COOL, CH_WARM, CH_COUNT };

typedef struct {
    bool on;
    bool color_mode;  // true: color, false: kelvin
    uint8_t brightness;  // 1-100
    uint8_t color[3];
    uint16_t kelvin;  // 2700-6500
} light_t;

#define LIGHT_DEFAULT ((light_t){.on = true, .brightness = 100, .color = {255, 120, 40}, .kelvin = 3000})

bool light_valid(const light_t *light);
// power_percent lowers the output when the bulb is hot.
void light_mix(const light_t *light, int power_percent, uint16_t out[CH_COUNT]);
int light_power_for_temperature(float celsius);
