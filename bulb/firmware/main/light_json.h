#pragma once
#include <stddef.h>
#include "light.h"

// Applies a command such as {"on":true,"brightness":40}. On any error it
// returns false and leaves the light unchanged.
bool light_from_json(light_t *light, const char *json, size_t length);
// Returns false if the buffer is too small.
bool light_to_json(const light_t *light, const char *firmware, char *out, size_t size);
