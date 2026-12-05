#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define CMP01_MAGIC "CMP1"
#define CMP01_HEADER_SIZE 24u
#define CMP01_MAX_SAMPLES 128u
#define CMP01_TAP_COUNT 8u
#define CMP01_MAX_REQUEST_PAYLOAD (2u + CMP01_MAX_SAMPLES * 2u)
#define CMP01_MAX_RESPONSE_PAYLOAD (6u + CMP01_MAX_SAMPLES * 2u)
#define CMP01_MAX_PAYLOAD CMP01_MAX_RESPONSE_PAYLOAD
#define CMP01_MAX_FRAME (CMP01_HEADER_SIZE + CMP01_MAX_PAYLOAD)

typedef enum {
    CMP01_STATUS_OK = 0,
    CMP01_STATUS_BAD_FRAME = 1,
    CMP01_STATUS_BAD_VERSION = 2,
    CMP01_STATUS_BAD_OPCODE = 3,
    CMP01_STATUS_BAD_LENGTH = 4,
    CMP01_STATUS_BAD_PAYLOAD = 5,
    CMP01_STATUS_BAD_CRC = 6,
    CMP01_STATUS_BUSY = 7,
    CMP01_STATUS_TIMEOUT = 8,
    CMP01_STATUS_QUEUE_OVERFLOW = 9,
    CMP01_STATUS_INTERNAL = 10
} cmp01_status_t;

typedef struct {
    uint8_t opcode;
    uint32_t transaction_id;
    uint16_t payload_length;
    const uint8_t *payload;
} cmp01_request_t;

typedef struct {
    uint8_t opcode;
    uint8_t status;
    uint32_t transaction_id;
    uint16_t payload_length;
    uint8_t payload[CMP01_MAX_RESPONSE_PAYLOAD];
} cmp01_response_t;

uint32_t cmp01_crc32(const uint8_t *data, size_t length);
cmp01_status_t cmp01_validate_request(const uint8_t *frame, size_t frame_length,
                                     cmp01_request_t *request);
void cmp01_execute_request(const cmp01_request_t *request, uint32_t compute_us,
                           cmp01_response_t *response);
size_t cmp01_encode_response(const cmp01_response_t *response, uint8_t *output,
                             size_t output_capacity);
bool cmp01_header_transaction(const uint8_t *header, size_t length,
                              uint32_t *transaction_id);
