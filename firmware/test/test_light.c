// Runs on a PC. See firmware/README.md.
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "light_json.h"

static bool apply(light_t *l, const char *json) { return light_from_json(l, json, strlen(json)); }

int main(void)
{
    light_t l = LIGHT_DEFAULT;
    uint16_t out[CH_COUNT];
    assert(light_valid(&l));

    // Total power never exceeds the limit, and brighter never means dimmer
    for (int k = 2700; k <= 6500; k += 100) {
        int last = 0;
        for (int b = 1; b <= 100; b++) {
            l.kelvin = k; l.brightness = b;
            light_mix(&l, 100, out);
            int sum = out[CH_COOL] + out[CH_WARM];
            assert(sum > 0 && sum <= LIGHT_MAX && sum >= last);
            assert(!out[CH_RED] && !out[CH_GREEN] && !out[CH_BLUE]);
            last = sum;
        }
        assert(last == LIGHT_MAX);
    }
    l.color_mode = true;
    for (int r = 0; r < 256; r += 15) for (int g = 0; g < 256; g += 15) for (int b = 0; b < 256; b += 15) {
        l.color[0] = r; l.color[1] = g; l.color[2] = b;
        light_mix(&l, 100, out);
        assert(out[0] + out[1] + out[2] <= LIGHT_MAX && !out[CH_COOL] && !out[CH_WARM]);
    }
    l.on = false;
    light_mix(&l, 100, out);
    for (int i = 0; i < CH_COUNT; i++) assert(out[i] == 0);

    assert(light_power_for_temperature(25) == 100);
    assert(light_power_for_temperature(100) == 60);
    assert(light_power_for_temperature(112) == 20);
    assert(light_power_for_temperature(120) == 0);

    l = LIGHT_DEFAULT;
    assert(apply(&l, "{\"on\":false,\"brightness\":40,\"mode\":\"color\",\"color\":[1,2,3],\"kelvin\":4000}"));
    assert(!l.on && l.brightness == 40 && l.color_mode && l.color[2] == 3 && l.kelvin == 4000);
    light_t before = l;
    const char *bad[] = {"", "[]", "5", "{", "{\"on\":1}", "{\"brightness\":0}", "{\"brightness\":101}",
        "{\"brightness\":1.5}", "{\"brightness\":1e99}", "{\"kelvin\":100}", "{\"mode\":\"x\"}", "{\"mode\":1}",
        "{\"color\":[1,2]}", "{\"color\":[1,2,256]}", "{\"color\":[1,2,\"3\"]}", "{\"nope\":1}",
        "{\"brightness\":10,\"nope\":1}"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
        assert(!apply(&l, bad[i]));
        assert(!memcmp(&l, &before, sizeof(l)));
    }
    char text[192];
    assert(light_to_json(&l, "1.0.0", text, sizeof(text)));
    assert(strstr(text, "\"brightness\":40") && !light_to_json(&l, "1.0.0", text, 20));
    puts("All firmware logic tests passed");
}
