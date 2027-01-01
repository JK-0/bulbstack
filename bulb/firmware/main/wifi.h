#pragma once
#include <stdbool.h>

// Connects to the saved Wi-Fi network. If there is none, starts Bluetooth
// setup, protected by the setup code printed on the bulb's label.
// Returns true if setup is needed.
bool wifi_start(const char *name, const char *setup_code);
void wifi_forget(void);
