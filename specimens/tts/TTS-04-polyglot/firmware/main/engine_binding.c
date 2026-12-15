#include "polyglot.h"
#include "pg_default.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Keep shared TTS commands on their original inventory even when the
 * specimen-specific uploaded profile has a different phonology. */
static polyglot_t engine;
static polyglot_t shared_engine;
static bool shared_active;
static uint8_t staging[PG_BYTES];
static size_t expected;
static size_t used;
static bool open;

static void reset_upload(void) {
    expected = 0;
    used = 0;
    open = false;
}

static bool any_engine_active(void) {
    return engine.active || shared_engine.active;
}

static int hex(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

void tts_engine_binding_init(void) {
    pg_init(&engine);
    pg_init(&shared_engine);
    (void)pg_load(&engine, pg_default, sizeof pg_default);
    (void)pg_load(&shared_engine, pg_default, sizeof pg_default);
    shared_active = false;
    reset_upload();
}

bool tts_engine_binding_start(const tts_plan_t *plan,
                              const tts_control_settings_t *settings) {
    if (open) return false;
    if (!pg_shared(&shared_engine, plan, settings)) return false;
    pg_cancel(&engine);
    shared_active = true;
    return true;
}

size_t tts_engine_binding_render(float *mono, size_t frames) {
    polyglot_t *active = shared_active ? &shared_engine : &engine;
    size_t rendered = pg_render(active, mono, frames);
    if (shared_active && !shared_engine.active) shared_active = false;
    return rendered;
}

void tts_engine_binding_cancel(void) {
    pg_cancel(&engine);
    pg_cancel(&shared_engine);
    shared_active = false;
    reset_upload();
}

bool tts_engine_binding_active(void) {
    return any_engine_active();
}

size_t tts_engine_binding_state_bytes(void) {
    return sizeof engine + sizeof shared_engine + sizeof staging;
}

const char *tts_engine_binding_name(void) {
    return "POLYGLOT";
}

tts_engine_control_result_t tts_engine_binding_control(const char *cmd,
                                                       char *out,
                                                       size_t cap) {
    if (!cmd || !out || cap < 64) return TTS_CONTROL_UNHANDLED;

    if (!strncmp(cmd, "PGBEGIN ", 8)) {
        if (any_engine_active() || open) {
            snprintf(out, cap, "ERR BUSY");
            return TTS_CONTROL_REPLY;
        }
        char *end = NULL;
        unsigned long n = strtoul(cmd + 8, &end, 10);
        if (end == cmd + 8 || *end || n < 12 || n > PG_BYTES) {
            snprintf(out, cap, "ERR PROFILE_SIZE");
            return TTS_CONTROL_REPLY;
        }
        expected = (size_t)n;
        used = 0;
        open = true;
        snprintf(out, cap, "OK PGBEGIN bytes=%u", (unsigned)n);
        return TTS_CONTROL_REPLY;
    }

    if (!strncmp(cmd, "PGDATA ", 7)) {
        const char *data = cmd + 7;
        size_t chars = strlen(data);
        if (!open) {
            snprintf(out, cap, "ERR PROFILE_STATE");
            return TTS_CONTROL_REPLY;
        }
        if (!chars || (chars & 1u) || chars > 320 || used + chars / 2 > expected) {
            reset_upload();
            snprintf(out, cap, "ERR PROFILE_DATA");
            return TTS_CONTROL_REPLY;
        }
        for (size_t i = 0; i < chars; i += 2) {
            int hi = hex(data[i]);
            int lo = hex(data[i + 1]);
            if (hi < 0 || lo < 0) {
                reset_upload();
                snprintf(out, cap, "ERR PROFILE_HEX");
                return TTS_CONTROL_REPLY;
            }
            staging[used++] = (uint8_t)((hi << 4) | lo);
        }
        snprintf(out, cap, "OK PGDATA received=%u remaining=%u",
                 (unsigned)used, (unsigned)(expected - used));
        return TTS_CONTROL_REPLY;
    }

    if (!strcmp(cmd, "PGABORT")) {
        reset_upload();
        snprintf(out, cap, "OK PGABORT");
        return TTS_CONTROL_REPLY;
    }

    if (!strcmp(cmd, "PGCOMMIT")) {
        if (!open || used != expected) {
            reset_upload();
            snprintf(out, cap, "ERR PROFILE_INCOMPLETE");
            return TTS_CONTROL_REPLY;
        }
        if (any_engine_active()) {
            reset_upload();
            snprintf(out, cap, "ERR BUSY");
            return TTS_CONTROL_REPLY;
        }
        bool ok = pg_load(&engine, staging, used);
        reset_upload();
        if (!ok) {
            snprintf(out, cap, "ERR PROFILE_INVALID");
            return TTS_CONTROL_REPLY;
        }
        snprintf(out, cap, "OK PGCOMMIT phones=%u rules=%u",
                 (unsigned)engine.profile.count, (unsigned)engine.profile.nrules);
        return TTS_CONTROL_REPLY;
    }

    if (!strncmp(cmd, "PGSAY ", 6) || !strncmp(cmd, "PGPHON ", 7)) {
        if (any_engine_active() || open) {
            snprintf(out, cap, "ERR BUSY");
            return TTS_CONTROL_REPLY;
        }
        bool phon = cmd[2] == 'P';
        const char *text = cmd + (phon ? 7 : 6);
        tts_plan_t plan;
        if (!pg_plan(&engine, text, phon, &plan)) {
            snprintf(out, cap, "ERR PROFILE_PARSE");
            return TTS_CONTROL_REPLY;
        }
        if (!pg_start(&engine, &plan, &(tts_control_settings_t){100, 0, 100, 1})) {
            snprintf(out, cap, "ERR PROFILE_START");
            return TTS_CONTROL_REPLY;
        }
        shared_active = false;
        snprintf(out, cap, "OK %s units=%u", phon ? "PGPHON" : "PGSAY",
                 (unsigned)plan.count);
        return TTS_CONTROL_STARTED;
    }

    if (!strcmp(cmd, "PGSTATUS")) {
        snprintf(out, cap,
                 "OK PGSTATUS phones=%u rules=%u staging=%u received=%u expected=%u",
                 (unsigned)engine.profile.count, (unsigned)engine.profile.nrules,
                 open ? 1u : 0u, (unsigned)used, (unsigned)expected);
        return TTS_CONTROL_REPLY;
    }

    return TTS_CONTROL_UNHANDLED;
}
