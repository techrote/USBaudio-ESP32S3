#ifndef CLU05_PROTOCOL_H
#define CLU05_PROTOCOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CLU05_PROTOCOL_VERSION 1u
#define CLU05_MAGIC_BYTES 4u
#define CLU05_HEADER_BYTES 20u
#define CLU05_CRC_BYTES 4u
#define CLU05_MAX_SAMPLES 256u
#define CLU05_REQUEST_PAYLOAD_MAX_BYTES (CLU05_MAX_SAMPLES * 2u)
#define CLU05_HELLO_CAPS_BYTES 8u
#define CLU05_RESPONSE_PREFIX_BYTES 8u
#define CLU05_PAYLOAD_MAX_BYTES (CLU05_RESPONSE_PREFIX_BYTES + CLU05_REQUEST_PAYLOAD_MAX_BYTES)
#define CLU05_FRAME_MAX_BYTES (CLU05_HEADER_BYTES + CLU05_PAYLOAD_MAX_BYTES + CLU05_CRC_BYTES)
#define CLU05_FIR_TAP_COUNT 8u
#define CLU05_BULK_PACKET_BYTES 64u
#define CLU05_RPC_TIMEOUT_MS 2000u

/* Local development identity only. It is not an allocated USB-IF VID/PID. */
#define CLU05_USB_VID 0x303Au
#define CLU05_USB_PID 0x80D1u
#define CLU05_USB_BCD_DEVICE 0x0100u
#define CLU05_USB_INTERFACE_CLASS 0xFFu
#define CLU05_USB_EP_OUT 0x01u
#define CLU05_USB_EP_IN 0x81u

#define CLU05_CAP_FLAG_FIR_Q15 0x0001u

extern const uint8_t clu05_magic[CLU05_MAGIC_BYTES];
extern const int16_t clu05_fir_coefficients_q15[CLU05_FIR_TAP_COUNT];

typedef enum {
    CLU05_OPCODE_HELLO = 1,
    CLU05_OPCODE_FIR_Q15 = 2,
} clu05_opcode_t;

typedef enum {
    CLU05_STATUS_OK = 0,
    CLU05_STATUS_BAD_VERSION = 1,
    CLU05_STATUS_BAD_LENGTH = 2,
    CLU05_STATUS_BAD_CRC = 3,
    CLU05_STATUS_UNSUPPORTED = 4,
    CLU05_STATUS_STALE_SESSION = 5,
    CLU05_STATUS_STALE_TRANSACTION = 6,
    CLU05_STATUS_BUSY = 7,
    CLU05_STATUS_BAD_STATE = 8,
    CLU05_STATUS_OVERFLOW = 9,
} clu05_status_t;

/* Wire header: magic[4], version:u8, opcode:u8, status:u16,
 * session:u32, transaction:u32, payload_bytes:u16, sample_count:u16.
 * All multibyte fields are little-endian. CRC-32/ISO-HDLC follows payload. */
typedef struct {
    uint8_t opcode;
    uint16_t status;
    uint32_t session_id;
    uint32_t transaction_id;
    uint16_t payload_length;
    uint16_t sample_count;
    const uint8_t *payload;
} clu05_frame_view_t;

typedef struct {
    uint8_t bytes[CLU05_FRAME_MAX_BYTES];
    size_t used;
    uint32_t frames_ok;
    uint32_t framing_errors;
    uint32_t checksum_errors;
    uint32_t version_errors;
    uint32_t oversized_frames;
    uint32_t length_errors;
} clu05_stream_parser_t;

typedef void (*clu05_frame_callback_t)(const clu05_frame_view_t *frame, void *context);

typedef struct {
    bool established;
    uint32_t session_id;
    uint32_t last_transaction_id;
} clu05_session_t;

typedef struct {
    uint8_t opcode;
    uint16_t status;
    uint32_t session_id;
    uint32_t transaction_id;
    uint16_t payload_length;
    uint16_t sample_count;
    uint8_t payload[CLU05_PAYLOAD_MAX_BYTES];
} clu05_response_t;

uint32_t clu05_crc32(const void *data, size_t length);
size_t clu05_frame_encode(const clu05_frame_view_t *frame, uint8_t *output, size_t capacity);
clu05_status_t clu05_frame_decode(const uint8_t *bytes, size_t length, clu05_frame_view_t *frame);
/* Validate a decoded response against the request that is currently outstanding. */
clu05_status_t clu05_validate_response(const clu05_frame_view_t *response,
                                       uint8_t expected_opcode,
                                       uint32_t expected_session_id,
                                       uint32_t expected_transaction_id,
                                       uint16_t expected_sample_count,
                                       uint16_t expected_payload_length);
size_t clu05_bulk_receive_request_length(size_t message_length,
                                         size_t max_packet_bytes,
                                         size_t buffer_capacity);

void clu05_parser_reset(clu05_stream_parser_t *parser);
void clu05_parser_feed(clu05_stream_parser_t *parser,
                       const uint8_t *bytes,
                       size_t length,
                       clu05_frame_callback_t callback,
                       void *context);

/* HELLO uses a nonzero host-selected session ID, transaction 0, and an empty payload.
 * Other requests require an established session and strictly increasing nonzero transaction IDs.
 * FIR input history resets at every job. last_chunk_queue_us measures how long the final
 * USB OUT chunk waited after being copied into the application queue; it excludes assembly
 * time for earlier chunks of a multi-packet frame. Compute time is filled after execution. */
clu05_status_t clu05_execute_request(clu05_session_t *session,
                                     const clu05_frame_view_t *request,
                                     uint32_t last_chunk_queue_us,
                                     clu05_response_t *response);
void clu05_response_set_timing(clu05_response_t *response,
                               uint32_t last_chunk_queue_us,
                               uint32_t compute_us);

void clu05_fir_q15(const int16_t *input, size_t sample_count, int16_t *output);

uint16_t clu05_read_u16_le(const uint8_t *bytes);
uint32_t clu05_read_u32_le(const uint8_t *bytes);
void clu05_write_u16_le(uint8_t *bytes, uint16_t value);
void clu05_write_u32_le(uint8_t *bytes, uint32_t value);

#ifdef __cplusplus
}
#endif

#endif
