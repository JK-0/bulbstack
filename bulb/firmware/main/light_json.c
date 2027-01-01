#include "light_json.h"
#include <stdio.h>
#include <string.h>
#include "cJSON.h"

static bool read_int(const cJSON *item, int low, int high, int *out)
{
    // Written so that NaN fails too.
    if (!cJSON_IsNumber(item) || !(item->valuedouble >= low && item->valuedouble <= high)) {
        return false;
    }
    *out = (int)item->valuedouble;
    return *out == item->valuedouble;
}

static bool apply(light_t *l, const cJSON *item)
{
    const char *key = item->string;
    int value;
    if (!strcmp(key, "on")) {
        l->on = cJSON_IsTrue(item);
        return cJSON_IsBool(item);
    }
    if (!strcmp(key, "brightness")) {
        if (!read_int(item, 1, 100, &value)) return false;
        l->brightness = value;
        return true;
    }
    if (!strcmp(key, "kelvin")) {
        if (!read_int(item, 2700, 6500, &value)) return false;
        l->kelvin = value;
        return true;
    }
    if (!strcmp(key, "mode")) {
        const char *mode = cJSON_GetStringValue(item);
        if (!mode || (strcmp(mode, "white") && strcmp(mode, "color"))) return false;
        l->color_mode = mode[0] == 'c';
        return true;
    }
    if (!strcmp(key, "color")) {
        if (!cJSON_IsArray(item) || cJSON_GetArraySize(item) != 3) return false;
        for (int i = 0; i < 3; i++) {
            if (!read_int(cJSON_GetArrayItem(item, i), 0, 255, &value)) return false;
            l->color[i] = value;
        }
        return true;
    }
    return false;
}

bool light_from_json(light_t *light, const char *json, size_t length)
{
    cJSON *root = cJSON_ParseWithLength(json, length);
    light_t next = *light;
    bool ok = cJSON_IsObject(root);
    const cJSON *item;
    cJSON_ArrayForEach(item, root) {
        ok = ok && apply(&next, item);
    }
    cJSON_Delete(root);
    if (ok) {
        *light = next;
    }
    return ok;
}

bool light_to_json(const light_t *l, const char *firmware, char *out, size_t size)
{
    int n = snprintf(out, size,
        "{\"on\":%s,\"brightness\":%d,\"mode\":\"%s\",\"kelvin\":%d,\"color\":[%d,%d,%d],\"firmware\":\"%s\"}",
        l->on ? "true" : "false", l->brightness, l->color_mode ? "color" : "white", l->kelvin,
        l->color[0], l->color[1], l->color[2], firmware);
    return n > 0 && (size_t)n < size;
}
