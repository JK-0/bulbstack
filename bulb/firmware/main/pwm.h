#pragma once
#include "light.h"

void pwm_init(void);
void pwm_write(const uint16_t level[CH_COUNT]);
