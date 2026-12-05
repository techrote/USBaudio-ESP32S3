#ifndef TTS_TRANSPORT_CORE_H
#define TTS_TRANSPORT_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdatomic.h>

#define TTS_TRANSPORT_COMMAND_CAPACITY 4u
#define TTS_TRANSPORT_COMMAND_BYTES 384u
#define TTS_TRANSPORT_COMPLETION_CAPACITY 4u
#define TTS_TRANSPORT_TX_CAPACITY 8u
/* STATUS v2 capacity adds 3,072 B static across completion/TX slots and
 * 256 B to synth-task response storage; target RAM headroom is NOT-RUN. */
#define TTS_TRANSPORT_RESPONSE_BYTES 1280u

typedef struct {
    uint32_t session;
    uint32_t id;
    char text[TTS_TRANSPORT_COMMAND_BYTES];
} tts_transport_command_t;

typedef struct {
    uint32_t session;
    uint32_t id;
    char text[TTS_TRANSPORT_RESPONSE_BYTES];
} tts_transport_completion_t;

typedef struct {
    uint32_t session;
    size_t len;
    char text[TTS_TRANSPORT_RESPONSE_BYTES];
} tts_transport_tx_message_t;

typedef struct {
    _Atomic uint32_t session;
    _Atomic uint32_t utterance_generation;
    _Atomic uint32_t engine_cancel_generation;

    _Atomic uint32_t command_head;
    _Atomic uint32_t command_tail;
    tts_transport_command_t command[TTS_TRANSPORT_COMMAND_CAPACITY];

    _Atomic uint32_t completion_head;
    _Atomic uint32_t completion_tail;
    tts_transport_completion_t completion[TTS_TRANSPORT_COMPLETION_CAPACITY];

    /* USB-task-owned parser and transmit state. */
    char line[TTS_TRANSPORT_COMMAND_BYTES];
    size_t line_used;
    bool line_overflow;
    uint32_t next_command_id;
    uint32_t tx_head;
    uint32_t tx_tail;
    size_t tx_offset;
    tts_transport_tx_message_t tx[TTS_TRANSPORT_TX_CAPACITY];

    _Atomic uint32_t busy_rejects;
    _Atomic uint32_t line_rejects;
    _Atomic uint32_t stale_commands;
    _Atomic uint32_t stale_completions;
    _Atomic uint32_t stale_tx;
    _Atomic uint32_t partial_writes;
    _Atomic uint32_t tx_blocks;
} tts_transport_t;

void tts_transport_init(tts_transport_t *t);
uint32_t tts_transport_session(const tts_transport_t *t);
uint32_t tts_transport_rotate_session(tts_transport_t *t);
uint32_t tts_transport_utterance(const tts_transport_t *t);
uint32_t tts_transport_advance_utterance(tts_transport_t *t);
uint32_t tts_transport_request_engine_cancel(tts_transport_t *t);
uint32_t tts_transport_take_engine_cancel(tts_transport_t *t);

bool tts_transport_can_accept_rx(const tts_transport_t *t);
bool tts_transport_rx_byte(tts_transport_t *t, uint8_t byte);
bool tts_transport_command_pop(tts_transport_t *t, tts_transport_command_t *out);
uint32_t tts_transport_completion_space(const tts_transport_t *t);
bool tts_transport_completion_push(tts_transport_t *t, uint32_t session, uint32_t id, const char *text);
bool tts_transport_completion_pop(tts_transport_t *t, tts_transport_completion_t *out);

uint32_t tts_transport_tx_space(const tts_transport_t *t);
bool tts_transport_tx_enqueue(tts_transport_t *t, uint32_t session, const char *text);
bool tts_transport_tx_peek(tts_transport_t *t, const uint8_t **data, size_t *len);
void tts_transport_tx_consume(tts_transport_t *t, size_t bytes);
void tts_transport_note_tx_blocked(tts_transport_t *t);

uint32_t tts_transport_busy_rejects(const tts_transport_t *t);
uint32_t tts_transport_line_rejects(const tts_transport_t *t);
uint32_t tts_transport_stale_commands(const tts_transport_t *t);
uint32_t tts_transport_stale_completions(const tts_transport_t *t);
uint32_t tts_transport_stale_tx(const tts_transport_t *t);
uint32_t tts_transport_partial_writes(const tts_transport_t *t);
uint32_t tts_transport_tx_blocks(const tts_transport_t *t);

#endif
