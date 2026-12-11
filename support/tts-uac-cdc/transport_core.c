#include "transport_core.h"

#include <stdio.h>
#include <string.h>

_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "transport requires lock-free 32-bit atomics");

static uint32_t tx_count(const tts_transport_t *t) {
    return t->tx_head - t->tx_tail;
}

uint32_t tts_transport_tx_space(const tts_transport_t *t) {
    uint32_t count = tx_count(t);
    return count >= TTS_TRANSPORT_TX_CAPACITY ? 0u : TTS_TRANSPORT_TX_CAPACITY - count;
}

static uint32_t next_id(tts_transport_t *t) {
    uint32_t id = t->next_command_id++;
    if (id == 0u) id = t->next_command_id++;
    if (t->next_command_id == 0u) t->next_command_id = 1u;
    return id;
}

void tts_transport_init(tts_transport_t *t) {
    memset(t, 0, sizeof(*t));
    atomic_init(&t->session, 1u);
    atomic_init(&t->utterance_generation, 1u);
    atomic_init(&t->engine_cancel_generation, 0u);
    atomic_init(&t->command_head, 0u);
    atomic_init(&t->command_tail, 0u);
    atomic_init(&t->completion_head, 0u);
    atomic_init(&t->completion_tail, 0u);
    atomic_init(&t->busy_rejects, 0u);
    atomic_init(&t->line_rejects, 0u);
    atomic_init(&t->stale_commands, 0u);
    atomic_init(&t->stale_completions, 0u);
    atomic_init(&t->stale_tx, 0u);
    atomic_init(&t->partial_writes, 0u);
    atomic_init(&t->tx_blocks, 0u);
    t->next_command_id = 1u;
}

uint32_t tts_transport_session(const tts_transport_t *t) {
    return atomic_load_explicit(&t->session, memory_order_acquire);
}

uint32_t tts_transport_utterance(const tts_transport_t *t) {
    return atomic_load_explicit(&t->utterance_generation, memory_order_acquire);
}

uint32_t tts_transport_advance_utterance(tts_transport_t *t) {
    return atomic_fetch_add_explicit(&t->utterance_generation, 1u, memory_order_acq_rel) + 1u;
}

uint32_t tts_transport_request_engine_cancel(tts_transport_t *t) {
    uint32_t generation = tts_transport_advance_utterance(t);
    atomic_store_explicit(&t->engine_cancel_generation, generation, memory_order_release);
    return generation;
}

uint32_t tts_transport_take_engine_cancel(tts_transport_t *t) {
    return atomic_exchange_explicit(&t->engine_cancel_generation, 0u, memory_order_acq_rel);
}

uint32_t tts_transport_rotate_session(tts_transport_t *t) {
    uint32_t session = atomic_fetch_add_explicit(&t->session, 1u, memory_order_acq_rel) + 1u;
    (void)tts_transport_request_engine_cancel(t);
    t->line_used = 0u;
    t->line_overflow = false;
    return session;
}

bool tts_transport_tx_enqueue(tts_transport_t *t, uint32_t session, const char *text) {
    if (!text || !tts_transport_tx_space(t)) return false;
    tts_transport_tx_message_t *m = &t->tx[t->tx_head % TTS_TRANSPORT_TX_CAPACITY];
    m->session = session;
    int n = snprintf(m->text, sizeof(m->text), "%s", text);
    if (n < 0) return false;
    m->len = (size_t)n < sizeof(m->text) ? (size_t)n : sizeof(m->text) - 1u;
    ++t->tx_head;
    return true;
}

bool tts_transport_can_accept_rx(const tts_transport_t *t) {
    return tts_transport_tx_space(t) != 0u;
}

static bool command_push(tts_transport_t *t, uint32_t session, uint32_t id, const char *text) {
    uint32_t h = atomic_load_explicit(&t->command_head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&t->command_tail, memory_order_acquire);
    if (h - tail >= TTS_TRANSPORT_COMMAND_CAPACITY) return false;
    tts_transport_command_t *c = &t->command[h % TTS_TRANSPORT_COMMAND_CAPACITY];
    c->session = session;
    c->id = id;
    (void)snprintf(c->text, sizeof(c->text), "%s", text);
    atomic_store_explicit(&t->command_head, h + 1u, memory_order_release);
    return true;
}

bool tts_transport_rx_byte(tts_transport_t *t, uint8_t byte) {
    char c = (char)byte;
    if (c != '\r' && c != '\n') {
        if ((unsigned char)c < 32u || (unsigned char)c == 127u) return true;
        if (t->line_used + 1u < sizeof(t->line) && !t->line_overflow) {
            t->line[t->line_used++] = c;
        } else {
            t->line_overflow = true;
        }
        return true;
    }

    if (!t->line_used && !t->line_overflow) return true;
    if (!tts_transport_tx_space(t)) return false;

    uint32_t session = tts_transport_session(t);
    uint32_t id = next_id(t);
    char response[96];

    if (t->line_overflow) {
        (void)snprintf(response, sizeof(response), "ERR id=%u LINE_TOO_LONG\r\n", (unsigned)id);
        (void)tts_transport_tx_enqueue(t, session, response);
        atomic_fetch_add_explicit(&t->line_rejects, 1u, memory_order_relaxed);
    } else {
        t->line[t->line_used] = '\0';
        if (command_push(t, session, id, t->line)) {
            (void)snprintf(response, sizeof(response), "ACK id=%u ADMITTED\r\n", (unsigned)id);
            (void)tts_transport_tx_enqueue(t, session, response);
        } else {
            (void)snprintf(response, sizeof(response), "ERR id=%u BUSY\r\n", (unsigned)id);
            (void)tts_transport_tx_enqueue(t, session, response);
            atomic_fetch_add_explicit(&t->busy_rejects, 1u, memory_order_relaxed);
        }
    }
    t->line_used = 0u;
    t->line_overflow = false;
    return true;
}

bool tts_transport_command_pop(tts_transport_t *t, tts_transport_command_t *out) {
    if (!out) return false;
    for (;;) {
        uint32_t tail = atomic_load_explicit(&t->command_tail, memory_order_relaxed);
        uint32_t h = atomic_load_explicit(&t->command_head, memory_order_acquire);
        if (tail == h) return false;
        *out = t->command[tail % TTS_TRANSPORT_COMMAND_CAPACITY];
        atomic_store_explicit(&t->command_tail, tail + 1u, memory_order_release);
        if (out->session == tts_transport_session(t)) return true;
        atomic_fetch_add_explicit(&t->stale_commands, 1u, memory_order_relaxed);
    }
}

uint32_t tts_transport_completion_space(const tts_transport_t *t) {
    uint32_t h = atomic_load_explicit(&t->completion_head, memory_order_acquire);
    uint32_t tail = atomic_load_explicit(&t->completion_tail, memory_order_acquire);
    uint32_t count = h - tail;
    return count >= TTS_TRANSPORT_COMPLETION_CAPACITY ? 0u : TTS_TRANSPORT_COMPLETION_CAPACITY - count;
}

bool tts_transport_completion_push(tts_transport_t *t, uint32_t session, uint32_t id, const char *text) {
    if (!text) return false;
    uint32_t h = atomic_load_explicit(&t->completion_head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&t->completion_tail, memory_order_acquire);
    if (h - tail >= TTS_TRANSPORT_COMPLETION_CAPACITY) return false;
    tts_transport_completion_t *c = &t->completion[h % TTS_TRANSPORT_COMPLETION_CAPACITY];
    c->session = session;
    c->id = id;
    (void)snprintf(c->text, sizeof(c->text), "%s", text);
    atomic_store_explicit(&t->completion_head, h + 1u, memory_order_release);
    return true;
}

bool tts_transport_completion_pop(tts_transport_t *t, tts_transport_completion_t *out) {
    if (!out) return false;
    for (;;) {
        uint32_t tail = atomic_load_explicit(&t->completion_tail, memory_order_relaxed);
        uint32_t h = atomic_load_explicit(&t->completion_head, memory_order_acquire);
        if (tail == h) return false;
        *out = t->completion[tail % TTS_TRANSPORT_COMPLETION_CAPACITY];
        atomic_store_explicit(&t->completion_tail, tail + 1u, memory_order_release);
        if (out->session == tts_transport_session(t)) return true;
        atomic_fetch_add_explicit(&t->stale_completions, 1u, memory_order_relaxed);
    }
}

bool tts_transport_tx_peek(tts_transport_t *t, const uint8_t **data, size_t *len) {
    if (!data || !len) return false;
    while (t->tx_tail != t->tx_head) {
        tts_transport_tx_message_t *m = &t->tx[t->tx_tail % TTS_TRANSPORT_TX_CAPACITY];
        if (m->session != tts_transport_session(t)) {
            ++t->tx_tail;
            t->tx_offset = 0u;
            atomic_fetch_add_explicit(&t->stale_tx, 1u, memory_order_relaxed);
            continue;
        }
        if (t->tx_offset >= m->len) {
            ++t->tx_tail;
            t->tx_offset = 0u;
            continue;
        }
        *data = (const uint8_t *)m->text + t->tx_offset;
        *len = m->len - t->tx_offset;
        return true;
    }
    return false;
}

void tts_transport_tx_consume(tts_transport_t *t, size_t bytes) {
    if (t->tx_tail == t->tx_head || !bytes) return;
    tts_transport_tx_message_t *m = &t->tx[t->tx_tail % TTS_TRANSPORT_TX_CAPACITY];
    size_t remain = m->len - t->tx_offset;
    if (bytes >= remain) {
        ++t->tx_tail;
        t->tx_offset = 0u;
    } else {
        t->tx_offset += bytes;
        atomic_fetch_add_explicit(&t->partial_writes, 1u, memory_order_relaxed);
    }
}

void tts_transport_note_tx_blocked(tts_transport_t *t) {
    atomic_fetch_add_explicit(&t->tx_blocks, 1u, memory_order_relaxed);
}

#define COUNTER_GETTER(name, field) \
uint32_t name(const tts_transport_t *t) { return atomic_load_explicit(&t->field, memory_order_relaxed); }
COUNTER_GETTER(tts_transport_busy_rejects, busy_rejects)
COUNTER_GETTER(tts_transport_line_rejects, line_rejects)
COUNTER_GETTER(tts_transport_stale_commands, stale_commands)
COUNTER_GETTER(tts_transport_stale_completions, stale_completions)
COUNTER_GETTER(tts_transport_stale_tx, stale_tx)
COUNTER_GETTER(tts_transport_partial_writes, partial_writes)
COUNTER_GETTER(tts_transport_tx_blocks, tx_blocks)
#undef COUNTER_GETTER
