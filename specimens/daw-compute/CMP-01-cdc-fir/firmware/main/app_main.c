#include "cmp01_protocol.h"

#include <inttypes.h>
#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tinyusb_default_config.h"

#define CMP01_RX_QUEUE_DEPTH 4u
#define CMP01_JOB_QUEUE_DEPTH 1u
#define CMP01_RESPONSE_QUEUE_DEPTH 2u
#define CMP01_FRAME_GAP_TIMEOUT_US 250000LL
#define CMP01_TX_FLUSH_TIMEOUT_MS 100u

static const char *TAG = "cmp01";

typedef struct {
    uint16_t length;
    uint8_t bytes[CONFIG_TINYUSB_CDC_RX_BUFSIZE];
} cmp01_rx_chunk_t;

typedef struct {
    uint16_t length;
    uint8_t bytes[CMP01_MAX_FRAME];
} cmp01_job_t;

static QueueHandle_t s_rx_queue;
static QueueHandle_t s_job_queue;
static QueueHandle_t s_response_queue;
static uint32_t s_rx_queue_overruns;
static uint8_t s_parser[CMP01_MAX_FRAME * 2u];
static size_t s_parser_used;
static int64_t s_last_rx_us;
static uint8_t s_callback_buffer[CONFIG_TINYUSB_CDC_RX_BUFSIZE];

static uint16_t read_u16_le(const uint8_t *p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void make_status_response(uint32_t txid, uint8_t opcode, uint8_t status)
{
    cmp01_response_t response = {
        .opcode = opcode,
        .status = status,
        .transaction_id = txid,
        .payload_length = 0u,
    };
    if (xQueueSend(s_response_queue, &response, pdMS_TO_TICKS(100)) != pdPASS) {
        ESP_LOGW(TAG, "response queue full; tx=%" PRIu32 " status=%u dropped", txid, status);
    }
}

static bool header_crc_valid(const uint8_t *header)
{
    return memcmp(header, CMP01_MAGIC, 4) == 0 &&
           read_u32_le(header + 20) == cmp01_crc32(header, 20);
}

static void parser_drop_prefix(size_t count)
{
    if (count >= s_parser_used) {
        s_parser_used = 0u;
        return;
    }
    memmove(s_parser, s_parser + count, s_parser_used - count);
    s_parser_used -= count;
}

static void parser_consume(void)
{
    for (;;) {
        if (s_parser_used < 4u) {
            return;
        }

        size_t sync = 0u;
        while (sync + 4u <= s_parser_used &&
               memcmp(s_parser + sync, CMP01_MAGIC, 4) != 0) {
            ++sync;
        }
        if (sync != 0u) {
            parser_drop_prefix(sync);
            if (s_parser_used < 4u) {
                return;
            }
        }
        if (s_parser_used < CMP01_HEADER_SIZE) {
            return;
        }

        if (!header_crc_valid(s_parser)) {
            make_status_response(read_u32_le(s_parser + 8), s_parser[6], CMP01_STATUS_BAD_FRAME);
            parser_drop_prefix(1u);
            continue;
        }
        const uint32_t txid = read_u32_le(s_parser + 8);
        const uint16_t payload_length = read_u16_le(s_parser + 12);
        const uint8_t opcode = s_parser[6];
        if (payload_length > CMP01_MAX_REQUEST_PAYLOAD) {
            make_status_response(txid, opcode, CMP01_STATUS_BAD_LENGTH);
            s_parser_used = 0u;
            return;
        }

        const size_t frame_length = CMP01_HEADER_SIZE + payload_length;
        if (s_parser_used < frame_length) {
            return;
        }

        cmp01_request_t request = {0};
        const cmp01_status_t status = cmp01_validate_request(s_parser, frame_length, &request);
        if (status != CMP01_STATUS_OK) {
            make_status_response(txid, opcode, status);
            parser_drop_prefix(frame_length);
            continue;
        }

        cmp01_job_t job = {.length = (uint16_t)frame_length};
        memcpy(job.bytes, s_parser, frame_length);
        if (xQueueSend(s_job_queue, &job, 0) != pdPASS) {
            make_status_response(txid, opcode, CMP01_STATUS_BUSY);
        }
        parser_drop_prefix(frame_length);
    }
}

static void parser_check_timeout(void)
{
    if (s_parser_used == 0u || s_last_rx_us == 0 ||
        esp_timer_get_time() - s_last_rx_us < CMP01_FRAME_GAP_TIMEOUT_US) {
        return;
    }
    if (s_parser_used >= CMP01_HEADER_SIZE && header_crc_valid(s_parser) &&
        s_parser[4] == 1u && s_parser[5] == 1u) {
        make_status_response(read_u32_le(s_parser + 8), s_parser[6], CMP01_STATUS_TIMEOUT);
    }
    ESP_LOGW(TAG, "incomplete CDC frame expired after 250 ms idle; discarded %u bytes",
             (unsigned)s_parser_used);
    s_parser_used = 0u;
}

static void parser_append(const uint8_t *bytes, size_t length)
{
    for (size_t i = 0; i < length; ++i) {
        if (s_parser_used == sizeof(s_parser)) {
            uint32_t txid = 0u;
            if (cmp01_header_transaction(s_parser, s_parser_used, &txid) &&
                header_crc_valid(s_parser)) {
                make_status_response(txid, s_parser[6], CMP01_STATUS_QUEUE_OVERFLOW);
            }
            s_parser_used = 0u;
        }
        s_parser[s_parser_used++] = bytes[i];
        s_last_rx_us = esp_timer_get_time();
        parser_consume();
    }
}

static void tinyusb_rx_callback(int interface, cdcacm_event_t *event)
{
    (void)event;
    if (interface != TINYUSB_CDC_ACM_0) {
        return;
    }

    size_t received = 0u;
    const esp_err_t err = tinyusb_cdcacm_read(interface, s_callback_buffer,
                                               sizeof(s_callback_buffer), &received);
    if (err != ESP_OK || received == 0u) {
        return;
    }

    cmp01_rx_chunk_t chunk = {.length = (uint16_t)received};
    memcpy(chunk.bytes, s_callback_buffer, received);
    if (xQueueSend(s_rx_queue, &chunk, 0) != pdPASS) {
        ++s_rx_queue_overruns;
        ESP_LOGW(TAG, "bounded CDC RX chunk queue full; overrun=%" PRIu32,
                 s_rx_queue_overruns);
    }
}

static void compute_worker(void *argument)
{
    (void)argument;
    cmp01_job_t job;
    for (;;) {
        if (xQueueReceive(s_job_queue, &job, portMAX_DELAY) != pdPASS) {
            continue;
        }
        cmp01_request_t request = {0};
        const cmp01_status_t status = cmp01_validate_request(job.bytes, job.length, &request);
        cmp01_response_t response = {0};
        if (status != CMP01_STATUS_OK) {
            response.opcode = job.bytes[6];
            response.status = status;
            cmp01_header_transaction(job.bytes, job.length, &response.transaction_id);
        } else {
            const int64_t start_us = esp_timer_get_time();
            cmp01_execute_request(&request, 0u, &response);
            const uint32_t compute_us = (uint32_t)(esp_timer_get_time() - start_us);
            if (request.opcode == 1u && response.payload_length >= 4u) {
                response.payload[0] = (uint8_t)compute_us;
                response.payload[1] = (uint8_t)(compute_us >> 8);
                response.payload[2] = (uint8_t)(compute_us >> 16);
                response.payload[3] = (uint8_t)(compute_us >> 24);
            }
        }
        if (xQueueSend(s_response_queue, &response, pdMS_TO_TICKS(100)) != pdPASS) {
            ESP_LOGW(TAG, "bounded response queue full; tx=%" PRIu32 " dropped",
                     response.transaction_id);
        }
    }
}

static void response_worker(void *argument)
{
    (void)argument;
    cmp01_response_t response;
    uint8_t frame[CMP01_MAX_FRAME];
    for (;;) {
        if (xQueueReceive(s_response_queue, &response, portMAX_DELAY) != pdPASS) {
            continue;
        }
        const size_t length = cmp01_encode_response(&response, frame, sizeof(frame));
        if (length == 0u) {
            ESP_LOGE(TAG, "cannot encode response for tx=%" PRIu32, response.transaction_id);
            continue;
        }
        esp_err_t err = tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, frame, length);
        if (err == ESP_OK) {
            err = tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0,
                                              CMP01_TX_FLUSH_TIMEOUT_MS);
        }
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "CDC response tx=%" PRIu32 " could not flush: %s",
                     response.transaction_id, esp_err_to_name(err));
        }
    }
}

void app_main(void)
{
    s_rx_queue = xQueueCreate(CMP01_RX_QUEUE_DEPTH, sizeof(cmp01_rx_chunk_t));
    s_job_queue = xQueueCreate(CMP01_JOB_QUEUE_DEPTH, sizeof(cmp01_job_t));
    s_response_queue = xQueueCreate(CMP01_RESPONSE_QUEUE_DEPTH, sizeof(cmp01_response_t));
    ESP_ERROR_CHECK(s_rx_queue != NULL && s_job_queue != NULL && s_response_queue != NULL
                        ? ESP_OK : ESP_ERR_NO_MEM);

    const tinyusb_config_t tusb_config = TINYUSB_DEFAULT_CONFIG();
    ESP_ERROR_CHECK(tinyusb_driver_install(&tusb_config));

    const tinyusb_config_cdcacm_t cdc_config = {
        .cdc_port = TINYUSB_CDC_ACM_0,
        .callback_rx = tinyusb_rx_callback,
        .callback_rx_wanted_char = NULL,
        .callback_line_state_changed = NULL,
        .callback_line_coding_changed = NULL,
    };
    ESP_ERROR_CHECK(tinyusb_cdcacm_init(&cdc_config));
    ESP_ERROR_CHECK(xTaskCreate(compute_worker, "cmp01_compute", 3072, NULL, 5, NULL) == pdPASS
                        ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(response_worker, "cmp01_response", 3072, NULL, 5, NULL) == pdPASS
                        ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_LOGI(TAG, "CDC-ACM bulk compute ready; one queued job, four RX chunks, max %u samples",
             CMP01_MAX_SAMPLES);

    cmp01_rx_chunk_t chunk;
    for (;;) {
        if (xQueueReceive(s_rx_queue, &chunk, pdMS_TO_TICKS(10)) == pdPASS) {
            parser_append(chunk.bytes, chunk.length);
        }
        parser_check_timeout();
    }
}
