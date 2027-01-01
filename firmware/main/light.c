#include "light.h"
#include <string.h>

bool light_valid(const light_t *l)
{
    return l->brightness >= 1 && l->brightness <= 100 && l->kelvin >= 2700 && l->kelvin <= 6500;
}

void light_mix(const light_t *l, int power_percent, uint16_t out[CH_COUNT])
{
    memset(out, 0, CH_COUNT * sizeof(out[0]));
    if (!l->on || power_percent <= 0) {
        return;
    }
    // Eyes see brightness roughly as a square root, so square it. The offset
    // keeps 1% visible.
    uint32_t b = l->brightness;
    uint32_t level = LIGHT_MAX * (150 + 985 * b * b / 1000) / 10000;
    level = level * (uint32_t)power_percent / 100;

    if (!l->color_mode) {
        out[CH_COOL] = level * (l->kelvin - 2700) / (6500 - 2700);
        out[CH_WARM] = level - out[CH_COOL];
        return;
    }
    uint32_t squared[3], sum = 0;
    for (int i = 0; i < 3; i++) {
        squared[i] = (uint32_t)l->color[i] * l->color[i];
        sum += squared[i];
    }
    // Share the power out when channels together would exceed the limit.
    uint32_t divisor = sum > 255 * 255 ? sum : 255 * 255;
    for (int i = 0; i < 3; i++) {
        out[CH_RED + i] = (uint64_t)level * squared[i] / divisor;
    }
}

int light_power_for_temperature(float c)
{
    // Chip temperature. Full power up to 90, falling to 20% at 110, off at 115.
    if (c <= 90) {
        return 100;
    }
    if (c >= 115) {
        return 0;
    }
    return c >= 110 ? 20 : (int)(100 - (c - 90) * 4);
}
