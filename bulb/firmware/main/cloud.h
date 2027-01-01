#pragma once
#include <stdbool.h>
#include <stddef.h>

typedef struct {
    char id[24];
    char uri[128];
    char setup_code[16];
    char *ca, *cert, *key;
} identity_t;

typedef void (*cloud_command_t)(const char *json, size_t length);
typedef void (*cloud_connected_t)(void);

void cloud_start(const identity_t *identity, cloud_command_t on_command, cloud_connected_t on_connected);
void cloud_report(const char *json);
