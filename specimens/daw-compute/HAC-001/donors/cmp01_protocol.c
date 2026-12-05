#include "cmp01_protocol.h"

#include <limits.h>
#include <string.h>

static const int16_t k_fir_coefficients[CMP01_TAP_COUNT] = {
    16384, 8192, 4096, -2048, 1024, -512, 256, -128
};

static uint16_t read_u16_le(const uint8_t *p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void write_u16_le(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static void write_u32_le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

uint32_t cmp01_crc32(const uint8_t *data, size_t length)
{
    uint32_t crc = UINT32_MAX;
    for (size_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (0xedb88320u & mask);
        }
    }
    return ~crc;
}

bool cmp01_header_transaction(const uint8_t *header, size_t length,
                              uint32_t *transaction_id)
{
    if (header == NULL || transaction_id == NULL || length < CMP01_HEADER_SIZE ||
        memcmp(header, CMP01_MAGIC, 4) != 0) {
        return false;
    }
    *transaction_id = read_u32_le(header + 8);
    return true;
}

cmp01_status_t cmp01_validate_request(const uint8_t *frame, size_t frame_length,
                                      cmp01_request_t *request)
{
    if (frame == NULL || request == NULL || frame_length < CMP01_HEADER_SIZE ||
        memcmp(frame, CMP01_MAGIC, 4) != 0) {
        return CMP01_STATUS_BAD_FRAME;
    }
    const uint32_t txid = read_u32_le(frame + 8);
    const uint16_t payload_length = read_u16_le(frame + 12);
    if (read_u32_le(frame + 20) != cmp01_crc32(frame, 20)) {
        return CMP01_STATUS_BAD_FRAME;
    }
    if (frame[4] != 1u) {
        return CMP01_STATUS_BAD_VERSION;
    }
    if (frame[5] != 1u || frame[7] != 0u || read_u16_le(frame + 14) != 0u) {
        return CMP01_STATUS_BAD_FRAME;
    }
    if (payload_length > CMP01_MAX_REQUEST_PAYLOAD ||
        frame_length != CMP01_HEADER_SIZE + payload_length) {
        return CMP01_STATUS_BAD_LENGTH;
    }
    if (read_u32_le(frame + 16) != cmp01_crc32(frame + CMP01_HEADER_SIZE, payload_length)) {
        return CMP01_STATUS_BAD_CRC;
    }

    request->opcode = frame[6];
    request->transaction_id = txid;
    request->payload_length = payload_length;
    request->payload = frame + CMP01_HEADER_SIZE;
    if (request->opcode == 0u) {
        return payload_length == 0u ? CMP01_STATUS_OK : CMP01_STATUS_BAD_LENGTH;
    }
    if (request->opcode != 1u) {
        return CMP01_STATUS_BAD_OPCODE;
    }
    if (payload_length < 2u) {
        return CMP01_STATUS_BAD_LENGTH;
    }
    const uint16_t sample_count = read_u16_le(request->payload);
    if (sample_count == 0u || sample_count > CMP01_MAX_SAMPLES ||
        payload_length != 2u + sample_count * 2u) {
        return CMP01_STATUS_BAD_PAYLOAD;
    }
    return CMP01_STATUS_OK;
}

static int16_t fir_sample(const uint8_t *input_payload, uint16_t index)
{
    int64_t acc = 0;
    for (uint16_t tap = 0; tap < CMP01_TAP_COUNT; ++tap) {
        if (index >= tap) {
            const uint16_t sample_bits = read_u16_le(input_payload + 2u + (index - tap) * 2u);
            const int16_t sample = (int16_t)sample_bits;
            acc += (int64_t)sample * k_fir_coefficients[tap];
        }
    }
    const int64_t rounded = acc >= 0 ? (acc + 16384) / 32768 : -((-acc + 16384) / 32768);
    if (rounded > INT16_MAX) {
        return INT16_MAX;
    }
    if (rounded < INT16_MIN) {
        return INT16_MIN;
    }
    return (int16_t)rounded;
}

void cmp01_execute_request(const cmp01_request_t *request, uint32_t compute_us,
                           cmp01_response_t *response)
{
    memset(response, 0, sizeof(*response));
    response->opcode = request->opcode;
    response->status = CMP01_STATUS_OK;
    response->transaction_id = request->transaction_id;

    if (request->opcode == 0u) {
        memcpy(response->payload, "CMP1", 4);
        response->payload[4] = 1u;
        response->payload[5] = CMP01_MAX_SAMPLES;
        response->payload[6] = CMP01_TAP_COUNT;
        response->payload[7] = 15u;
        static const uint8_t coeff_bytes[CMP01_TAP_COUNT * 2u] = {
            0x00, 0x40, 0x00, 0x20, 0x00, 0x10, 0x00, 0xf8,
            0x00, 0x04, 0x00, 0xfe, 0x00, 0x01, 0x80, 0xff
        };
        memcpy(response->payload + 8, coeff_bytes, sizeof(coeff_bytes));
        response->payload_length = 24u;
        return;
    }

    if (request->opcode != 1u || request->payload_length < 2u) {
        response->status = CMP01_STATUS_BAD_OPCODE;
        return;
    }
    const uint16_t count = read_u16_le(request->payload);
    write_u32_le(response->payload, compute_us);
    write_u16_le(response->payload + 4, count);
    for (uint16_t i = 0; i < count && i < CMP01_MAX_SAMPLES; ++i) {
        write_u16_le(response->payload + 6u + i * 2u,
                     (uint16_t)fir_sample(request->payload, i));
    }
    response->payload_length = (uint16_t)(6u + count * 2u);
}

size_t cmp01_encode_response(const cmp01_response_t *response, uint8_t *output,
                            size_t output_capacity)
{
    if (response == NULL || output == NULL ||
        response->payload_length > CMP01_MAX_RESPONSE_PAYLOAD ||
        output_capacity < CMP01_HEADER_SIZE + response->payload_length) {
        return 0u;
    }
    memcpy(output, CMP01_MAGIC, 4);
    output[4] = 1u;
    output[5] = 2u;
    output[6] = response->opcode;
    output[7] = response->status;
    write_u32_le(output + 8, response->transaction_id);
    write_u16_le(output + 12, response->payload_length);
    write_u16_le(output + 14, 0u);
    write_u32_le(output + 16, cmp01_crc32(response->payload, response->payload_length));
    write_u32_le(output + 20, cmp01_crc32(output, 20));
    memcpy(output + CMP01_HEADER_SIZE, response->payload, response->payload_length);
    return CMP01_HEADER_SIZE + response->payload_length;
}
