#pragma once

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

void trn01_r1_reset(void);
esp_err_t trn01_r1_render(uint8_t *buffer, size_t bytes, size_t *bytes_written, void *ctx);

void trn01_r2_reset(void);
esp_err_t trn01_r2_render(uint8_t *buffer, size_t bytes, size_t *bytes_written, void *ctx);

void trn01_r3_reset(void);
esp_err_t trn01_r3_render(uint8_t *buffer, size_t bytes, size_t *bytes_written, void *ctx);
