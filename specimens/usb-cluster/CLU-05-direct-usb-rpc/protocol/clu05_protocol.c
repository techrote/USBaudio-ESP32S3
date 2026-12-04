#include "clu05_protocol.h"

#include <string.h>

const uint8_t clu05_magic[CLU05_MAGIC_BYTES] = { 'C', 'L', 'U', '5' };

/* Symmetric 8-tap low-pass response; coefficient sum is 28672 / 32768. */
const int16_t clu05_fir_coefficients_q15[CLU05_FIR_TAP_COUNT] = {
    1024, 2048, 4096, 7168, 7168, 4096, 2048, 1024,
};

uint16_t clu05_read_u16_le(const uint8_t *bytes)
{
    return (uint16_t)((uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8));
}

uint32_t clu05_read_u32_le(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] |
           ((uint32_t)bytes[1] << 8) |
           ((uint32_t)bytes[2] << 16) |
           ((uint32_t)bytes[3] << 24);
}

void clu05_write_u16_le(uint8_t *bytes, uint16_t value)
{
    bytes[0] = (uint8_t)value;
    bytes[1] = (uint8_t)(value >> 8);
}

void clu05_write_u32_le(uint8_t *bytes, uint32_t value)
{
    bytes[0] = (uint8_t)value;
    bytes[1] = (uint8_t)(value >> 8);
    bytes[2] = (uint8_t)(value >> 16);
    bytes[3] = (uint8_t)(value >> 24);
}

uint32_t clu05_crc32(const void *data, size_t length)
{
    const uint8_t *bytes = (const uint8_t *)data;
    uint32_t crc = 0xFFFFFFFFu;

    if (bytes == NULL && length != 0u) {
        return 0u;
    }

    for (size_t i = 0u; i < length; ++i) {
        crc ^= bytes[i];
        for (unsigned bit = 0u; bit < 8u; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

size_t clu05_frame_encode(const clu05_frame_view_t *frame, uint8_t *output, size_t capacity)
{
    if (frame == NULL || output == NULL || frame->payload_length > CLU05_PAYLOAD_MAX_BYTES ||
        (frame->payload_length != 0u && frame->payload == NULL)) {
        return 0u;
    }

    const size_t total = CLU05_HEADER_BYTES + (size_t)frame->payload_length + CLU05_CRC_BYTES;
    if (capacity < total) {
        return 0u;
    }

    memcpy(output, clu05_magic, CLU05_MAGIC_BYTES);
    output[4] = (uint8_t)CLU05_PROTOCOL_VERSION;
    output[5] = frame->opcode;
    clu05_write_u16_le(&output[6], frame->status);
    clu05_write_u32_le(&output[8], frame->session_id);
    clu05_write_u32_le(&output[12], frame->transaction_id);
    clu05_write_u16_le(&output[16], frame->payload_length);
    clu05_write_u16_le(&output[18], frame->sample_count);
    if (frame->payload_length != 0u) {
        memcpy(&output[CLU05_HEADER_BYTES], frame->payload, frame->payload_length);
    }
    clu05_write_u32_le(&output[total - CLU05_CRC_BYTES], clu05_crc32(output, total - CLU05_CRC_BYTES));
    return total;
}

clu05_status_t clu05_frame_decode(const uint8_t *bytes, size_t length, clu05_frame_view_t *frame)
{
    if (bytes == NULL || frame == NULL || length < CLU05_HEADER_BYTES + CLU05_CRC_BYTES) {
        return CLU05_STATUS_BAD_LENGTH;
    }
    if (memcmp(bytes, clu05_magic, CLU05_MAGIC_BYTES) != 0) {
        return CLU05_STATUS_BAD_STATE;
    }
    if (bytes[4] != (uint8_t)CLU05_PROTOCOL_VERSION) {
        return CLU05_STATUS_BAD_VERSION;
    }

    const uint16_t payload_length = clu05_read_u16_le(&bytes[16]);
    if (payload_length > CLU05_PAYLOAD_MAX_BYTES) {
        return CLU05_STATUS_BAD_LENGTH;
    }
    const size_t expected = CLU05_HEADER_BYTES + (size_t)payload_length + CLU05_CRC_BYTES;
    if (length != expected) {
        return CLU05_STATUS_BAD_LENGTH;
    }

    const uint32_t actual_crc = clu05_crc32(bytes, length - CLU05_CRC_BYTES);
    const uint32_t expected_crc = clu05_read_u32_le(&bytes[length - CLU05_CRC_BYTES]);
    if (actual_crc != expected_crc) {
        return CLU05_STATUS_BAD_CRC;
    }

    frame->opcode = bytes[5];
    frame->status = clu05_read_u16_le(&bytes[6]);
    frame->session_id = clu05_read_u32_le(&bytes[8]);
    frame->transaction_id = clu05_read_u32_le(&bytes[12]);
    frame->payload_length = payload_length;
    frame->sample_count = clu05_read_u16_le(&bytes[18]);
    frame->payload = &bytes[CLU05_HEADER_BYTES];
    return CLU05_STATUS_OK;
}

clu05_status_t clu05_validate_response(const clu05_frame_view_t *response,
                                       uint8_t expected_opcode,
                                       uint32_t expected_session_id,
                                       uint32_t expected_transaction_id,
                                       uint16_t expected_sample_count,
                                       uint16_t expected_payload_length)
{
    if (response == NULL) {
        return CLU05_STATUS_BAD_STATE;
    }
    if (response->status != CLU05_STATUS_OK) {
        return response->status <= CLU05_STATUS_OVERFLOW ?
               (clu05_status_t)response->status : CLU05_STATUS_BAD_STATE;
    }
    if (response->session_id != expected_session_id) {
        return CLU05_STATUS_STALE_SESSION;
    }
    if (response->transaction_id != expected_transaction_id) {
        return CLU05_STATUS_STALE_TRANSACTION;
    }
    if (response->opcode != expected_opcode || response->sample_count != expected_sample_count ||
        response->payload_length != expected_payload_length ||
        (expected_payload_length != 0u && response->payload == NULL)) {
        return CLU05_STATUS_BAD_LENGTH;
    }
    return CLU05_STATUS_OK;
}

size_t clu05_bulk_receive_request_length(size_t message_length,
                                         size_t max_packet_bytes,
                                         size_t buffer_capacity)
{
    if (message_length == 0u || max_packet_bytes == 0u ||
        message_length > SIZE_MAX - (max_packet_bytes - 1u)) {
        return 0u;
    }
    const size_t rounded_length = ((message_length + max_packet_bytes - 1u) / max_packet_bytes) *
                                  max_packet_bytes;
    size_t request_length = rounded_length;
    if ((message_length % max_packet_bytes) == 0u) {
        if (request_length > SIZE_MAX - max_packet_bytes) {
            return 0u;
        }
        request_length += max_packet_bytes;
    }
    return request_length <= buffer_capacity ? request_length : 0u;
}

void clu05_parser_reset(clu05_stream_parser_t *parser)
{
    if (parser != NULL) {
        memset(parser, 0, sizeof(*parser));
    }
}

static void parser_drop_prefix(clu05_stream_parser_t *parser, size_t count)
{
    if (count >= parser->used) {
        parser->used = 0u;
        return;
    }
    parser->used -= count;
    memmove(parser->bytes, &parser->bytes[count], parser->used);
}

static void parser_process(clu05_stream_parser_t *parser,
                           clu05_frame_callback_t callback,
                           void *context)
{
    while (parser->used >= CLU05_MAGIC_BYTES) {
        if (memcmp(parser->bytes, clu05_magic, CLU05_MAGIC_BYTES) != 0) {
            ++parser->framing_errors;
            parser_drop_prefix(parser, 1u);
            continue;
        }
        if (parser->used < CLU05_HEADER_BYTES) {
            return;
        }

        const uint16_t payload_length = clu05_read_u16_le(&parser->bytes[16]);
        if (payload_length > CLU05_PAYLOAD_MAX_BYTES) {
            ++parser->oversized_frames;
            parser_drop_prefix(parser, 1u);
            continue;
        }
        const size_t frame_length = CLU05_HEADER_BYTES + (size_t)payload_length + CLU05_CRC_BYTES;
        if (parser->used < frame_length) {
            return;
        }

        clu05_frame_view_t frame;
        const clu05_status_t status = clu05_frame_decode(parser->bytes, frame_length, &frame);
        if (status == CLU05_STATUS_OK) {
            ++parser->frames_ok;
            if (callback != NULL) {
                callback(&frame, context);
            }
            parser_drop_prefix(parser, frame_length);
            continue;
        }
        if (status == CLU05_STATUS_BAD_CRC) {
            ++parser->checksum_errors;
        } else if (status == CLU05_STATUS_BAD_VERSION) {
            ++parser->version_errors;
        } else {
            ++parser->length_errors;
        }
        /* Drop one byte and search again, allowing recovery at the next magic sequence. */
        parser_drop_prefix(parser, 1u);
    }
}

void clu05_parser_feed(clu05_stream_parser_t *parser,
                       const uint8_t *bytes,
                       size_t length,
                       clu05_frame_callback_t callback,
                       void *context)
{
    if (parser == NULL || (bytes == NULL && length != 0u)) {
        return;
    }

    for (size_t i = 0u; i < length; ++i) {
        if (parser->used >= sizeof(parser->bytes)) {
            ++parser->oversized_frames;
            parser_drop_prefix(parser, 1u);
        }
        parser->bytes[parser->used++] = bytes[i];
        parser_process(parser, callback, context);
    }
}

static void response_init(const clu05_frame_view_t *request, clu05_response_t *response)
{
    memset(response, 0, sizeof(*response));
    response->opcode = request->opcode;
    response->session_id = request->session_id;
    response->transaction_id = request->transaction_id;
}

clu05_status_t clu05_execute_request(clu05_session_t *session,
                                     const clu05_frame_view_t *request,
                                     uint32_t last_chunk_queue_us,
                                     clu05_response_t *response)
{
    if (session == NULL || request == NULL || response == NULL) {
        return CLU05_STATUS_BAD_STATE;
    }
    response_init(request, response);

    if (request->status != CLU05_STATUS_OK) {
        response->status = CLU05_STATUS_BAD_STATE;
        return CLU05_STATUS_BAD_STATE;
    }

    if (request->opcode == CLU05_OPCODE_HELLO) {
        if (request->session_id == 0u || request->transaction_id != 0u ||
            request->payload_length != 0u || request->sample_count != 0u) {
            response->status = CLU05_STATUS_BAD_LENGTH;
            return CLU05_STATUS_BAD_LENGTH;
        }
        session->established = true;
        session->session_id = request->session_id;
        session->last_transaction_id = 0u;
        response->status = CLU05_STATUS_OK;
        response->payload_length = CLU05_HELLO_CAPS_BYTES;
        clu05_write_u16_le(&response->payload[0], CLU05_MAX_SAMPLES);
        clu05_write_u16_le(&response->payload[2], CLU05_FIR_TAP_COUNT);
        clu05_write_u16_le(&response->payload[4], 1u); /* One serialized worker job. */
        clu05_write_u16_le(&response->payload[6], CLU05_CAP_FLAG_FIR_Q15);
        return CLU05_STATUS_OK;
    }

    if (!session->established || request->session_id != session->session_id) {
        response->status = CLU05_STATUS_STALE_SESSION;
        return CLU05_STATUS_STALE_SESSION;
    }
    if (request->transaction_id == 0u || request->transaction_id <= session->last_transaction_id) {
        response->status = CLU05_STATUS_STALE_TRANSACTION;
        return CLU05_STATUS_STALE_TRANSACTION;
    }
    /* Consume the ID before dispatch so an error response cannot make an old job replayable. */
    session->last_transaction_id = request->transaction_id;

    if (request->opcode != CLU05_OPCODE_FIR_Q15) {
        response->status = CLU05_STATUS_UNSUPPORTED;
        return CLU05_STATUS_UNSUPPORTED;
    }
    if (request->sample_count == 0u || request->sample_count > CLU05_MAX_SAMPLES ||
        request->payload_length != (uint16_t)(request->sample_count * 2u) ||
        request->payload == NULL) {
        response->status = CLU05_STATUS_BAD_LENGTH;
        return CLU05_STATUS_BAD_LENGTH;
    }

    int16_t input[CLU05_MAX_SAMPLES];
    int16_t output[CLU05_MAX_SAMPLES];
    for (size_t i = 0u; i < request->sample_count; ++i) {
        input[i] = (int16_t)clu05_read_u16_le(&request->payload[i * 2u]);
    }
    clu05_fir_q15(input, request->sample_count, output);

    response->status = CLU05_STATUS_OK;
    response->sample_count = request->sample_count;
    response->payload_length = (uint16_t)(CLU05_RESPONSE_PREFIX_BYTES + request->sample_count * 2u);
    clu05_write_u32_le(&response->payload[0], last_chunk_queue_us);
    clu05_write_u32_le(&response->payload[4], 0u);
    for (size_t i = 0u; i < request->sample_count; ++i) {
        clu05_write_u16_le(&response->payload[CLU05_RESPONSE_PREFIX_BYTES + i * 2u], (uint16_t)output[i]);
    }
    return CLU05_STATUS_OK;
}

void clu05_response_set_timing(clu05_response_t *response,
                               uint32_t last_chunk_queue_us,
                               uint32_t compute_us)
{
    if (response == NULL || response->opcode != CLU05_OPCODE_FIR_Q15 ||
        response->status != CLU05_STATUS_OK || response->payload_length < CLU05_RESPONSE_PREFIX_BYTES) {
        return;
    }
    clu05_write_u32_le(&response->payload[0], last_chunk_queue_us);
    clu05_write_u32_le(&response->payload[4], compute_us);
}

void clu05_fir_q15(const int16_t *input, size_t sample_count, int16_t *output)
{
    if (input == NULL || output == NULL) {
        return;
    }

    for (size_t n = 0u; n < sample_count; ++n) {
        int64_t accumulator = 0;
        for (size_t tap = 0u; tap < CLU05_FIR_TAP_COUNT; ++tap) {
            if (n >= tap) {
                accumulator += (int64_t)clu05_fir_coefficients_q15[tap] * input[n - tap];
            }
        }

        int64_t rounded;
        if (accumulator >= 0) {
            rounded = (accumulator + 16384) / 32768;
        } else {
            rounded = -(((-accumulator) + 16384) / 32768);
        }
        if (rounded > INT16_MAX) {
            rounded = INT16_MAX;
        } else if (rounded < INT16_MIN) {
            rounded = INT16_MIN;
        }
        output[n] = (int16_t)rounded;
    }
}
