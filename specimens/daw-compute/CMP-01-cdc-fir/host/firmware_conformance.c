#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cmp01_protocol.h"

static void put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static void make_request(uint8_t *frame, uint32_t txid, uint8_t opcode,
                         const uint8_t *payload, uint16_t payload_length)
{
    memcpy(frame, CMP01_MAGIC, 4);
    frame[4] = 1;
    frame[5] = 1;
    frame[6] = opcode;
    frame[7] = 0;
    put_u32(frame + 8, txid);
    put_u16(frame + 12, payload_length);
    put_u16(frame + 14, 0);
    put_u32(frame + 16, cmp01_crc32(payload, payload_length));
    put_u32(frame + 20, cmp01_crc32(frame, 20));
    if (payload_length != 0) {
        memcpy(frame + CMP01_HEADER_SIZE, payload, payload_length);
    }
}

static void require(bool condition, const char *message)
{
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", message);
        exit(1);
    }
}

int main(void)
{
    static const uint8_t check[] = "123456789";
    require(cmp01_crc32(check, sizeof(check) - 1) == 0xcbf43926u, "IEEE CRC-32 check value");

    uint8_t payload[18] = {0};
    put_u16(payload, 8);
    put_u16(payload + 2, 16384);
    uint8_t request_frame[CMP01_MAX_FRAME] = {0};
    make_request(request_frame, 0x78563412u, 1, payload, sizeof(payload));

    cmp01_request_t request = {0};
    require(cmp01_validate_request(request_frame, CMP01_HEADER_SIZE + sizeof(payload), &request) ==
                CMP01_STATUS_OK, "valid FIR request accepted");
    require(request.transaction_id == 0x78563412u, "transaction ID preserved");

    cmp01_response_t response = {0};
    cmp01_execute_request(&request, 17, &response);
    require(response.status == CMP01_STATUS_OK && response.transaction_id == request.transaction_id,
            "response status and transaction ID");
    require(response.payload_length == 22, "FIR response payload length");
    static const int16_t expected[8] = {8192, 4096, 2048, -1024, 512, -256, 128, -64};
    for (unsigned i = 0; i < 8; ++i) {
        const uint16_t value = (uint16_t)response.payload[6 + 2 * i] |
                               ((uint16_t)response.payload[7 + 2 * i] << 8);
        require((int16_t)value == expected[i], "Q15 FIR impulse known-answer output");
    }

    uint8_t encoded[CMP01_MAX_FRAME] = {0};
    const size_t encoded_length = cmp01_encode_response(&response, encoded, sizeof(encoded));
    require(encoded_length == CMP01_HEADER_SIZE + response.payload_length, "response encoder size");
    require(cmp01_crc32(encoded, 20) == ((uint32_t)encoded[20] |
            ((uint32_t)encoded[21] << 8) | ((uint32_t)encoded[22] << 16) |
            ((uint32_t)encoded[23] << 24)), "response header CRC");

    request_frame[CMP01_HEADER_SIZE + 2] ^= 1;
    require(cmp01_validate_request(request_frame, CMP01_HEADER_SIZE + sizeof(payload), &request) ==
                CMP01_STATUS_BAD_CRC, "payload corruption rejected");

    make_request(request_frame, 3, 99, NULL, 0);
    require(cmp01_validate_request(request_frame, CMP01_HEADER_SIZE, &request) ==
                CMP01_STATUS_BAD_OPCODE, "unsupported operation rejected");

    make_request(request_frame, 4, 1, NULL, 0);
    put_u16(request_frame + 12, CMP01_MAX_REQUEST_PAYLOAD + 1);
    put_u32(request_frame + 20, cmp01_crc32(request_frame, 20));
    require(cmp01_validate_request(request_frame, CMP01_HEADER_SIZE, &request) ==
                CMP01_STATUS_BAD_LENGTH, "over-limit declared request rejected");

    puts("PASS: firmware C protocol, CRC faults, bounds, transaction echo, and Q15 FIR vector");
    return 0;
}
