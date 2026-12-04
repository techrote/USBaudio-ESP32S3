#include "clu05_protocol.h"

#include <assert.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CLU05_TRACE_RECORDS 6u
#define CLU05_TRACE_FRAGMENT_BYTES 13u

typedef struct {
    uint32_t count;
    uint8_t last_opcode;
    uint32_t last_session;
    uint32_t last_transaction;
    uint16_t last_status;
    uint16_t last_sample_count;
    uint16_t last_payload_length;
    uint8_t last_payload[CLU05_PAYLOAD_MAX_BYTES];
} callback_capture_t;

static void capture_frame(const clu05_frame_view_t *frame, void *context)
{
    callback_capture_t *capture = (callback_capture_t *)context;
    ++capture->count;
    capture->last_opcode = frame->opcode;
    capture->last_status = frame->status;
    capture->last_session = frame->session_id;
    capture->last_transaction = frame->transaction_id;
    capture->last_sample_count = frame->sample_count;
    capture->last_payload_length = frame->payload_length;
    if (frame->payload_length != 0u) {
        memcpy(capture->last_payload, frame->payload, frame->payload_length);
    }
}

typedef struct {
    char direction;
    uint8_t bytes[CLU05_FRAME_MAX_BYTES];
    size_t length;
} wire_trace_record_t;

typedef struct {
    clu05_session_t session;
    uint8_t response[CLU05_FRAME_MAX_BYTES];
    size_t response_length;
    uint32_t calls;
    clu05_status_t status;
} worker_oracle_t;

typedef struct {
    uint32_t session_id;
    uint32_t transaction_id;
    uint8_t opcode;
    uint16_t sample_count;
    uint16_t payload_length;
    uint32_t accepted;
    uint32_t rejected;
    clu05_status_t last_status;
} response_probe_t;

typedef struct {
    response_probe_t response;
    bool timed_out;
} response_wait_t;

static void feed_fragmented(clu05_stream_parser_t *parser,
                            const uint8_t *bytes,
                            size_t length,
                            clu05_frame_callback_t callback,
                            void *context)
{
    size_t offset = 0u;
    while (offset < length) {
        size_t chunk = 1u + ((offset * 7u + 3u) % CLU05_TRACE_FRAGMENT_BYTES);
        if (chunk > length - offset) {
            chunk = length - offset;
        }
        clu05_parser_feed(parser, &bytes[offset], chunk, callback, context);
        offset += chunk;
    }
}

static size_t load_wire_trace(wire_trace_record_t *records, size_t capacity)
{
    FILE *stream = fopen("clu05-v1-session.hex", "r");
    if (stream == NULL) {
        stream = fopen("tests/fixtures/clu05-v1-session.hex", "r");
    }
    if (stream == NULL) {
        stream = fopen("specimens/usb-cluster/CLU-05-direct-usb-rpc/tests/fixtures/clu05-v1-session.hex", "r");
    }
    assert(stream != NULL);

    char line[CLU05_FRAME_MAX_BYTES * 3u + 64u];
    size_t record_count = 0u;
    while (fgets(line, sizeof(line), stream) != NULL) {
        char *cursor = line;
        while (isspace((unsigned char)*cursor)) {
            ++cursor;
        }
        if (*cursor == '\0' || *cursor == '#') {
            continue;
        }
        assert(record_count < capacity);
        assert((cursor[0] == 'H' && cursor[1] == '>') ||
               (cursor[0] == 'W' && cursor[1] == '<'));
        records[record_count].direction = cursor[0];
        cursor += 2;

        while (*cursor != '\0') {
            while (isspace((unsigned char)*cursor)) {
                ++cursor;
            }
            if (*cursor == '\0') {
                break;
            }
            char *end = NULL;
            const unsigned long value = strtoul(cursor, &end, 16);
            assert(end != cursor);
            assert(value <= 0xFFul);
            assert(records[record_count].length < CLU05_FRAME_MAX_BYTES);
            records[record_count].bytes[records[record_count].length++] = (uint8_t)value;
            cursor = end;
        }
        assert(records[record_count].length >= CLU05_HEADER_BYTES + CLU05_CRC_BYTES);
        ++record_count;
    }
    assert(ferror(stream) == 0);
    assert(fclose(stream) == 0);
    return record_count;
}

static void worker_oracle_request(const clu05_frame_view_t *request, void *context)
{
    worker_oracle_t *worker = (worker_oracle_t *)context;
    clu05_response_t response;
    worker->status = clu05_execute_request(&worker->session, request, 0u, &response);
    if (worker->status != CLU05_STATUS_OK) {
        return;
    }
    /* The fixture normalizes timing telemetry; it does not claim measured time. */
    clu05_response_set_timing(&response, 0u, 0u);
    const clu05_frame_view_t response_frame = {
        .opcode = response.opcode,
        .status = response.status,
        .session_id = response.session_id,
        .transaction_id = response.transaction_id,
        .payload_length = response.payload_length,
        .sample_count = response.sample_count,
        .payload = response.payload,
    };
    worker->response_length = clu05_frame_encode(&response_frame, worker->response,
                                                  sizeof(worker->response));
    ++worker->calls;
}

static clu05_frame_view_t view_from_capture(const callback_capture_t *capture)
{
    const clu05_frame_view_t frame = {
        .opcode = capture->last_opcode,
        .status = capture->last_status,
        .session_id = capture->last_session,
        .transaction_id = capture->last_transaction,
        .payload_length = capture->last_payload_length,
        .sample_count = capture->last_sample_count,
        .payload = capture->last_payload,
    };
    return frame;
}

static void probe_response(const clu05_frame_view_t *frame, void *context)
{
    response_probe_t *probe = (response_probe_t *)context;
    probe->last_status = clu05_validate_response(frame, probe->opcode, probe->session_id,
                                                 probe->transaction_id, probe->sample_count,
                                                 probe->payload_length);
    if (probe->last_status == CLU05_STATUS_OK) {
        ++probe->accepted;
    } else {
        ++probe->rejected;
    }
}

static void wait_until_deadline(response_wait_t *wait, uint32_t elapsed_ms)
{
    if (wait->response.accepted == 0u && elapsed_ms >= CLU05_RPC_TIMEOUT_MS) {
        wait->timed_out = true;
    }
}

static size_t encode_frame(uint8_t *output,
                           uint8_t opcode,
                           uint32_t session,
                           uint32_t transaction,
                           uint16_t sample_count,
                           const uint8_t *payload,
                           uint16_t payload_length)
{
    const clu05_frame_view_t frame = {
        .opcode = opcode,
        .status = CLU05_STATUS_OK,
        .session_id = session,
        .transaction_id = transaction,
        .payload_length = payload_length,
        .sample_count = sample_count,
        .payload = payload,
    };
    return clu05_frame_encode(&frame, output, CLU05_FRAME_MAX_BYTES);
}

static void test_crc_and_frame_codec(void)
{
    static const char crc_vector[] = "123456789";
    assert(clu05_crc32(crc_vector, 9u) == 0xCBF43926u);

    const uint8_t payload[] = { 0x00u, 0x80u, 0xFFu, 0x7Fu };
    uint8_t encoded[CLU05_FRAME_MAX_BYTES];
    const size_t encoded_length = encode_frame(encoded, CLU05_OPCODE_FIR_Q15, 0x12345678u,
                                                17u, 2u, payload, sizeof(payload));
    assert(encoded_length == CLU05_HEADER_BYTES + sizeof(payload) + CLU05_CRC_BYTES);
    assert(memcmp(encoded, "CLU5", 4u) == 0);
    assert(encoded[4] == CLU05_PROTOCOL_VERSION);
    assert(clu05_read_u32_le(&encoded[8]) == 0x12345678u);
    assert(clu05_read_u32_le(&encoded[12]) == 17u);

    clu05_frame_view_t decoded;
    assert(clu05_frame_decode(encoded, encoded_length, &decoded) == CLU05_STATUS_OK);
    assert(decoded.opcode == CLU05_OPCODE_FIR_Q15);
    assert(decoded.status == CLU05_STATUS_OK);
    assert(decoded.session_id == 0x12345678u);
    assert(decoded.transaction_id == 17u);
    assert(decoded.sample_count == 2u);
    assert(decoded.payload_length == sizeof(payload));
    assert(memcmp(decoded.payload, payload, sizeof(payload)) == 0);
    assert(clu05_frame_decode(encoded, encoded_length - 1u, &decoded) == CLU05_STATUS_BAD_LENGTH);
    assert(clu05_frame_decode(encoded, encoded_length + 1u, &decoded) == CLU05_STATUS_BAD_LENGTH);

    encoded[encoded_length - 1u] ^= 0x01u;
    assert(clu05_frame_decode(encoded, encoded_length, &decoded) == CLU05_STATUS_BAD_CRC);

    assert(clu05_frame_encode(NULL, encoded, sizeof(encoded)) == 0u);
    assert(encode_frame(encoded, CLU05_OPCODE_HELLO, 1u, 0u, 0u, NULL, 0u) != 0u);
}

static void test_bulk_read_request_length(void)
{
    assert(clu05_bulk_receive_request_length(63u, 64u, 576u) == 64u);
    assert(clu05_bulk_receive_request_length(64u, 64u, 576u) == 128u);
    assert(clu05_bulk_receive_request_length(512u, 64u, 576u) == 576u);
    assert(clu05_bulk_receive_request_length(544u, 64u, 576u) == 576u);
    assert(clu05_bulk_receive_request_length(64u, 64u, 64u) == 0u);
    assert(clu05_bulk_receive_request_length(64u, 0u, 576u) == 0u);
}

static void test_fragmented_and_concatenated_parser(void)
{
    uint8_t first[CLU05_FRAME_MAX_BYTES];
    uint8_t second[CLU05_FRAME_MAX_BYTES];
    const uint8_t first_payload[] = { 1u, 2u, 3u };
    const uint8_t second_payload[] = { 9u, 8u };
    const size_t first_length = encode_frame(first, CLU05_OPCODE_HELLO, 0xAABBCCDDu,
                                              0u, 0u, first_payload, sizeof(first_payload));
    const size_t second_length = encode_frame(second, CLU05_OPCODE_FIR_Q15, 0xAABBCCDDu,
                                               4u, 1u, second_payload, sizeof(second_payload));

    uint8_t stream[CLU05_FRAME_MAX_BYTES * 2u + 3u];
    stream[0] = 0xAAu;
    stream[1] = 0x55u;
    stream[2] = 0x00u;
    memcpy(&stream[3], first, first_length);
    memcpy(&stream[3 + first_length], second, second_length);

    clu05_stream_parser_t parser;
    callback_capture_t capture = {0};
    clu05_parser_reset(&parser);
    size_t offset = 0u;
    uint32_t random = 0x9E3779B9u;
    while (offset < 3u + first_length + second_length) {
        random = random * 1664525u + 1013904223u;
        size_t chunk = 1u + ((random >> 24) % 23u);
        const size_t remaining = 3u + first_length + second_length - offset;
        if (chunk > remaining) {
            chunk = remaining;
        }
        clu05_parser_feed(&parser, &stream[offset], chunk, capture_frame, &capture);
        offset += chunk;
    }
    assert(capture.count == 2u);
    assert(parser.frames_ok == 2u);
    assert(parser.framing_errors >= 3u);
    assert(capture.last_opcode == CLU05_OPCODE_FIR_Q15);
    assert(capture.last_transaction == 4u);
    assert(capture.last_sample_count == 1u);
    assert(capture.last_payload_length == sizeof(second_payload));
    assert(memcmp(capture.last_payload, second_payload, sizeof(second_payload)) == 0);
    assert(parser.used == 0u);
}

static void test_parser_recovery_after_corruption(void)
{
    uint8_t corrupt[CLU05_FRAME_MAX_BYTES];
    uint8_t valid[CLU05_FRAME_MAX_BYTES];
    const uint8_t payload[] = { 0x34u, 0x12u };
    const size_t corrupt_length = encode_frame(corrupt, CLU05_OPCODE_FIR_Q15, 7u, 1u,
                                                1u, payload, sizeof(payload));
    const size_t valid_length = encode_frame(valid, CLU05_OPCODE_FIR_Q15, 7u, 2u,
                                               1u, payload, sizeof(payload));
    corrupt[corrupt_length - 1u] ^= 0x80u;

    uint8_t stream[CLU05_FRAME_MAX_BYTES * 2u];
    memcpy(stream, corrupt, corrupt_length);
    memcpy(&stream[corrupt_length], valid, valid_length);
    clu05_stream_parser_t parser;
    callback_capture_t capture = {0};
    clu05_parser_reset(&parser);
    clu05_parser_feed(&parser, stream, corrupt_length + valid_length, capture_frame, &capture);
    assert(capture.count == 1u);
    assert(capture.last_transaction == 2u);
    assert(parser.checksum_errors == 1u);
    assert(parser.frames_ok == 1u);
    assert(parser.used == 0u);

    uint8_t wrong_version[CLU05_FRAME_MAX_BYTES];
    memcpy(wrong_version, valid, valid_length);
    wrong_version[4] = (uint8_t)(CLU05_PROTOCOL_VERSION + 1u);
    clu05_write_u32_le(&wrong_version[valid_length - CLU05_CRC_BYTES],
                       clu05_crc32(wrong_version, valid_length - CLU05_CRC_BYTES));
    assert(clu05_frame_decode(wrong_version, valid_length, &(clu05_frame_view_t){0}) == CLU05_STATUS_BAD_VERSION);
    memcpy(stream, wrong_version, valid_length);
    memcpy(&stream[valid_length], valid, valid_length);
    clu05_parser_reset(&parser);
    memset(&capture, 0, sizeof(capture));
    clu05_parser_feed(&parser, stream, valid_length * 2u, capture_frame, &capture);
    assert(capture.count == 1u);
    assert(parser.version_errors == 1u);
}

static void test_oversized_frame_recovery(void)
{
    uint8_t stream[CLU05_HEADER_BYTES + CLU05_FRAME_MAX_BYTES];
    memset(stream, 0, sizeof(stream));
    memcpy(stream, "CLU5", 4u);
    stream[4] = CLU05_PROTOCOL_VERSION;
    clu05_write_u16_le(&stream[16], 0xFFFFu);
    const size_t valid_length = encode_frame(&stream[CLU05_HEADER_BYTES], CLU05_OPCODE_HELLO,
                                              88u, 0u, 0u, NULL, 0u);

    clu05_stream_parser_t parser;
    callback_capture_t capture = {0};
    clu05_parser_reset(&parser);
    clu05_parser_feed(&parser, stream, CLU05_HEADER_BYTES + valid_length, capture_frame, &capture);
    assert(parser.oversized_frames >= 1u);
    assert(capture.count == 1u);
    assert(capture.last_session == 88u);
}

static void test_fir_reference_vectors(void)
{
    static const int16_t expected_positive[12] = {
        1024, 2048, 4096, 7168, 7168, 4096, 2048, 1024, 0, 0, 0, 0,
    };
    static const int16_t expected_negative[12] = {
        -1024, -2048, -4096, -7168, -7168, -4096, -2048, -1024, 0, 0, 0, 0,
    };
    int16_t positive[12] = { INT16_MAX };
    int16_t negative[12] = { INT16_MIN };
    int16_t output[12];

    clu05_fir_q15(positive, 12u, output);
    assert(memcmp(output, expected_positive, sizeof(output)) == 0);
    clu05_fir_q15(negative, 12u, output);
    assert(memcmp(output, expected_negative, sizeof(output)) == 0);

    const int16_t half[] = { 1, -1, 2, -2, INT16_MAX, INT16_MIN };
    clu05_fir_q15(half, sizeof(half) / sizeof(half[0]), output);
    assert(output[0] == 0);
    assert(output[1] == 0);
    assert(output[2] == 0);
    assert(output[3] == 0);
}

static void test_session_and_job_execution(void)
{
    clu05_session_t session = {0};
    clu05_response_t response;
    const clu05_frame_view_t hello = {
        .opcode = CLU05_OPCODE_HELLO,
        .status = CLU05_STATUS_OK,
        .session_id = 0xCAFEBABEu,
        .transaction_id = 0u,
        .payload_length = 0u,
        .sample_count = 0u,
        .payload = NULL,
    };
    assert(clu05_execute_request(&session, &hello, 0u, &response) == CLU05_STATUS_OK);
    assert(session.established);
    assert(session.session_id == 0xCAFEBABEu);
    assert(response.payload_length == CLU05_HELLO_CAPS_BYTES);
    assert(clu05_read_u16_le(&response.payload[0]) == CLU05_MAX_SAMPLES);
    assert(clu05_read_u16_le(&response.payload[2]) == CLU05_FIR_TAP_COUNT);
    assert(clu05_read_u16_le(&response.payload[4]) == 1u);
    assert(clu05_read_u16_le(&response.payload[6]) == CLU05_CAP_FLAG_FIR_Q15);

    const uint8_t impulse_payload[] = { 0xFFu, 0x7Fu, 0u, 0u, 0u, 0u, 0u, 0u };
    const clu05_frame_view_t request = {
        .opcode = CLU05_OPCODE_FIR_Q15,
        .status = CLU05_STATUS_OK,
        .session_id = 0xCAFEBABEu,
        .transaction_id = 1u,
        .payload_length = sizeof(impulse_payload),
        .sample_count = 4u,
        .payload = impulse_payload,
    };
    assert(clu05_execute_request(&session, &request, 37u, &response) == CLU05_STATUS_OK);
    assert(response.payload_length == CLU05_RESPONSE_PREFIX_BYTES + 8u);
    assert(response.sample_count == 4u);
    assert(clu05_read_u32_le(&response.payload[0]) == 37u);
    assert(clu05_read_u32_le(&response.payload[4]) == 0u);
    clu05_response_set_timing(&response, 42u, 19u);
    assert(clu05_read_u32_le(&response.payload[0]) == 42u);
    assert(clu05_read_u32_le(&response.payload[4]) == 19u);
    static const int16_t expected[] = { 1024, 2048, 4096, 7168 };
    for (size_t i = 0u; i < 4u; ++i) {
        assert((int16_t)clu05_read_u16_le(&response.payload[CLU05_RESPONSE_PREFIX_BYTES + i * 2u]) == expected[i]);
    }
    assert(session.last_transaction_id == 1u);

    assert(clu05_execute_request(&session, &request, 0u, &response) == CLU05_STATUS_STALE_TRANSACTION);
    clu05_frame_view_t stale_session = request;
    stale_session.session_id++;
    stale_session.transaction_id = 2u;
    assert(clu05_execute_request(&session, &stale_session, 0u, &response) == CLU05_STATUS_STALE_SESSION);

    clu05_frame_view_t unsupported = request;
    unsupported.opcode = 77u;
    unsupported.transaction_id = 2u;
    assert(clu05_execute_request(&session, &unsupported, 0u, &response) == CLU05_STATUS_UNSUPPORTED);
    assert(session.last_transaction_id == 2u);
    assert(clu05_execute_request(&session, &request, 0u, &response) == CLU05_STATUS_STALE_TRANSACTION);

    clu05_frame_view_t invalid_length = request;
    invalid_length.transaction_id = 3u;
    invalid_length.payload_length = 1u;
    assert(clu05_execute_request(&session, &invalid_length, 0u, &response) == CLU05_STATUS_BAD_LENGTH);
    assert(session.last_transaction_id == 3u);
}

static void test_golden_wire_transcript_replay(void)
{
    wire_trace_record_t records[CLU05_TRACE_RECORDS] = {0};
    const size_t record_count = load_wire_trace(records, CLU05_TRACE_RECORDS);
    assert(record_count == CLU05_TRACE_RECORDS);

    worker_oracle_t worker = {0};
    clu05_stream_parser_t worker_parser;
    clu05_parser_reset(&worker_parser);
    uint32_t expected_transaction = 0u;
    for (size_t index = 0u; index < record_count; index += 2u) {
        assert(records[index].direction == 'H');
        assert(records[index + 1u].direction == 'W');

        clu05_frame_view_t request;
        assert(clu05_frame_decode(records[index].bytes, records[index].length, &request) == CLU05_STATUS_OK);
        if (request.opcode == CLU05_OPCODE_HELLO) {
            assert(request.transaction_id == 0u);
            assert(request.session_id == 0xA1B2C3D4u);
        } else {
            assert(request.opcode == CLU05_OPCODE_FIR_Q15);
            assert(request.transaction_id == expected_transaction + 1u);
            expected_transaction = request.transaction_id;
        }

        feed_fragmented(&worker_parser, records[index].bytes, records[index].length,
                        worker_oracle_request, &worker);
        assert(worker.status == CLU05_STATUS_OK);
        assert(worker.calls == (uint32_t)(index / 2u + 1u));
        assert(worker.response_length == records[index + 1u].length);
        assert(memcmp(worker.response, records[index + 1u].bytes, worker.response_length) == 0);

        clu05_stream_parser_t host_parser;
        callback_capture_t host_capture = {0};
        clu05_parser_reset(&host_parser);
        feed_fragmented(&host_parser, records[index + 1u].bytes, records[index + 1u].length,
                        capture_frame, &host_capture);
        assert(host_parser.frames_ok == 1u);
        assert(host_capture.count == 1u);

        const clu05_frame_view_t response = view_from_capture(&host_capture);
        const uint16_t expected_payload_length = request.opcode == CLU05_OPCODE_HELLO ?
            CLU05_HELLO_CAPS_BYTES :
            (uint16_t)(CLU05_RESPONSE_PREFIX_BYTES + request.sample_count * 2u);
        assert(clu05_validate_response(&response, request.opcode, request.session_id,
                                       request.transaction_id, request.sample_count,
                                       expected_payload_length) == CLU05_STATUS_OK);
    }
    assert(worker.session.established);
    assert(worker.session.last_transaction_id == 2u);
}

static void test_protocol_fault_injection(void)
{
    wire_trace_record_t records[CLU05_TRACE_RECORDS] = {0};
    assert(load_wire_trace(records, CLU05_TRACE_RECORDS) == CLU05_TRACE_RECORDS);
    const wire_trace_record_t *tx1_response = &records[3];
    const wire_trace_record_t *tx2_response = &records[5];

    /* Corrupt CRC: the parser rejects the frame, then recovers at the next valid frame. */
    uint8_t corrupt[CLU05_FRAME_MAX_BYTES];
    memcpy(corrupt, tx1_response->bytes, tx1_response->length);
    corrupt[tx1_response->length - 1u] ^= 0x01u;
    clu05_stream_parser_t parser;
    response_probe_t tx1_probe = {
        .session_id = 0xA1B2C3D4u,
        .transaction_id = 1u,
        .opcode = CLU05_OPCODE_FIR_Q15,
        .sample_count = 4u,
        .payload_length = CLU05_RESPONSE_PREFIX_BYTES + 8u,
    };
    clu05_parser_reset(&parser);
    feed_fragmented(&parser, corrupt, tx1_response->length, probe_response, &tx1_probe);
    assert(parser.checksum_errors == 1u);
    assert(tx1_probe.accepted == 0u);
    feed_fragmented(&parser, tx1_response->bytes, tx1_response->length, probe_response, &tx1_probe);
    assert(tx1_probe.accepted == 1u);

    /* Missing response: no bytes arrive; the deterministic deadline expires at 2 seconds. */
    response_wait_t missing = {
        .response = {
            .session_id = 0xA1B2C3D4u,
            .transaction_id = 1u,
            .opcode = CLU05_OPCODE_FIR_Q15,
            .sample_count = 4u,
            .payload_length = CLU05_RESPONSE_PREFIX_BYTES + 8u,
        },
    };
    clu05_parser_reset(&parser);
    clu05_parser_feed(&parser, NULL, 0u, probe_response, &missing.response);
    wait_until_deadline(&missing, CLU05_RPC_TIMEOUT_MS - 1u);
    assert(!missing.timed_out);
    wait_until_deadline(&missing, CLU05_RPC_TIMEOUT_MS);
    assert(missing.timed_out);
    assert(missing.response.accepted == 0u);

    /* Duplicate: tx1 arrives while the host is waiting for tx2; it cannot satisfy tx2. */
    response_probe_t waiting_for_tx2 = {
        .session_id = 0xA1B2C3D4u,
        .transaction_id = 2u,
        .opcode = CLU05_OPCODE_FIR_Q15,
        .sample_count = 4u,
        .payload_length = CLU05_RESPONSE_PREFIX_BYTES + 8u,
    };
    clu05_parser_reset(&parser);
    feed_fragmented(&parser, tx1_response->bytes, tx1_response->length,
                    probe_response, &waiting_for_tx2);
    assert(waiting_for_tx2.last_status == CLU05_STATUS_STALE_TRANSACTION);
    assert(waiting_for_tx2.accepted == 0u && waiting_for_tx2.rejected == 1u);
    feed_fragmented(&parser, tx2_response->bytes, tx2_response->length,
                    probe_response, &waiting_for_tx2);
    assert(waiting_for_tx2.accepted == 1u);

    /* Reordered: tx2 arrives before tx1; tx2 is rejected, then the expected tx1 is accepted. */
    response_probe_t waiting_for_tx1 = tx1_probe;
    waiting_for_tx1.accepted = 0u;
    waiting_for_tx1.rejected = 0u;
    waiting_for_tx1.last_status = CLU05_STATUS_OK;
    clu05_parser_reset(&parser);
    feed_fragmented(&parser, tx2_response->bytes, tx2_response->length,
                    probe_response, &waiting_for_tx1);
    assert(waiting_for_tx1.last_status == CLU05_STATUS_STALE_TRANSACTION);
    assert(waiting_for_tx1.accepted == 0u && waiting_for_tx1.rejected == 1u);
    feed_fragmented(&parser, tx1_response->bytes, tx1_response->length,
                    probe_response, &waiting_for_tx1);
    assert(waiting_for_tx1.accepted == 1u);

    /* Responder loss mid-frame leaves no complete reply; the same fixed deadline expires. */
    response_wait_t responder_lost = {
        .response = {
            .session_id = 0xA1B2C3D4u,
            .transaction_id = 1u,
            .opcode = CLU05_OPCODE_FIR_Q15,
            .sample_count = 4u,
            .payload_length = CLU05_RESPONSE_PREFIX_BYTES + 8u,
        },
    };
    clu05_parser_reset(&parser);
    const size_t partial_length = tx1_response->length - 1u;
    feed_fragmented(&parser, tx1_response->bytes, partial_length,
                    probe_response, &responder_lost.response);
    assert(parser.used == partial_length);
    assert(responder_lost.response.accepted == 0u);
    wait_until_deadline(&responder_lost, CLU05_RPC_TIMEOUT_MS);
    assert(responder_lost.timed_out);
    assert(responder_lost.response.accepted == 0u);
}

int main(void)
{
    test_crc_and_frame_codec();
    test_bulk_read_request_length();
    test_fragmented_and_concatenated_parser();
    test_parser_recovery_after_corruption();
    test_oversized_frame_recovery();
    test_fir_reference_vectors();
    test_session_and_job_execution();
    test_golden_wire_transcript_replay();
    test_protocol_fault_injection();
    puts("CLU-05 protocol tests: PASS");
    return 0;
}
