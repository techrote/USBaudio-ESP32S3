#ifndef UTL01_MIC_PENDING_H
#define UTL01_MIC_PENDING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// UTL-01 extension to the pinned Espressif UAC component. The component owns
// this state under its existing portMUX; these helpers only define the bounded
// single-block lease and exact FIFO-commit semantics.
typedef struct {
    size_t size_bytes;
    size_t offset_bytes;
    bool faulted;
} utl01_mic_pending_t;

typedef enum {
    UTL01_MIC_WRITE_FAULT = -1,
    UTL01_MIC_WRITE_NO_PROGRESS = 0,
    UTL01_MIC_WRITE_PENDING = 1,
    UTL01_MIC_WRITE_COMPLETE = 2,
} utl01_mic_write_result_t;

static inline void utl01_mic_pending_clear(utl01_mic_pending_t *pending)
{
    pending->size_bytes = 0;
    pending->offset_bytes = 0;
    pending->faulted = false;
}

static inline bool utl01_mic_pending_can_produce(const utl01_mic_pending_t *pending, bool active)
{
    return active && !pending->faulted && pending->size_bytes == 0 && pending->offset_bytes == 0;
}

static inline size_t utl01_mic_pending_remaining(const utl01_mic_pending_t *pending)
{
    if (pending->faulted || pending->offset_bytes > pending->size_bytes) {
        return 0;
    }
    return pending->size_bytes - pending->offset_bytes;
}

static inline bool utl01_mic_pending_publish(utl01_mic_pending_t *pending,
                                             size_t size_bytes,
                                             size_t capacity_bytes,
                                             size_t frame_bytes)
{
    if (pending->faulted || pending->size_bytes != 0 || pending->offset_bytes != 0) {
        pending->faulted = true;
        return false;
    }
    if (size_bytes == 0) {
        return true;
    }
    if (frame_bytes == 0 || size_bytes > capacity_bytes || size_bytes > UINT16_MAX ||
        (size_bytes % frame_bytes) != 0) {
        pending->faulted = true;
        return false;
    }
    pending->size_bytes = size_bytes;
    pending->offset_bytes = 0;
    return true;
}

static inline utl01_mic_write_result_t utl01_mic_pending_commit(utl01_mic_pending_t *pending,
                                                                size_t written_bytes,
                                                                size_t frame_bytes)
{
    size_t remaining = utl01_mic_pending_remaining(pending);
    if (pending->faulted || remaining == 0 || frame_bytes == 0 || written_bytes > remaining ||
        (written_bytes % frame_bytes) != 0) {
        pending->faulted = true;
        return UTL01_MIC_WRITE_FAULT;
    }
    if (written_bytes == 0) {
        return UTL01_MIC_WRITE_NO_PROGRESS;
    }
    pending->offset_bytes += written_bytes;
    if (pending->offset_bytes == pending->size_bytes) {
        pending->size_bytes = 0;
        pending->offset_bytes = 0;
        return UTL01_MIC_WRITE_COMPLETE;
    }
    return UTL01_MIC_WRITE_PENDING;
}

#endif
