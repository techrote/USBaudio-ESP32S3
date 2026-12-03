#include "clu05_protocol.h"

#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "tinyusb.h"
#include "tinyusb_default_config.h"
#include "tusb.h"

#define CLU05_RX_QUEUE_DEPTH 16u
#define CLU05_VENDOR_INTERFACE 0u
#define CLU05_USB_EVENT_ATTACHED BIT0
#define CLU05_USB_EVENT_DETACHED BIT1
#define CLU05_TX_TIMEOUT_MS 1000u
#define CLU05_PARTIAL_FRAME_TIMEOUT_US 2500000LL
#define CLU05_WORKER_TASK_STACK 6144u

static const char *TAG = "clu05_worker";

typedef struct {
    uint16_t length;
    int64_t received_us;
    uint8_t bytes[CLU05_BULK_PACKET_BYTES];
} clu05_rx_chunk_t;

static QueueHandle_t s_rx_queue;
static EventGroupHandle_t s_usb_events;
static volatile uint32_t s_rx_queue_overflow;
static volatile uint32_t s_tx_timeouts;
static volatile uint32_t s_requests;
static volatile uint32_t s_rejected;
static bool s_rx_loss_pending;
static portMUX_TYPE s_rx_loss_mux = portMUX_INITIALIZER_UNLOCKED;

static const char s_language[] = { 0x09, 0x04 };
static const char *s_strings[] = {
    s_language,
    "Techrote experimental",
    "CLU-05 S3 compute worker",
};

static const tusb_desc_device_t s_device_descriptor = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = 0x00,
    .bDeviceSubClass = 0x00,
    .bDeviceProtocol = 0x00,
    .bMaxPacketSize0 = 64,
    .idVendor = CLU05_USB_VID,
    .idProduct = CLU05_USB_PID,
    .bcdDevice = CLU05_USB_BCD_DEVICE,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 0,
    .bNumConfigurations = 1,
};

static const uint8_t s_full_speed_configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, 1, 0, TUD_CONFIG_DESC_LEN + TUD_VENDOR_DESC_LEN,
                          0x80, 50),
    TUD_VENDOR_DESCRIPTOR(CLU05_VENDOR_INTERFACE, 0, CLU05_USB_EP_OUT,
                          CLU05_USB_EP_IN, CLU05_BULK_PACKET_BYTES),
};

static bool worker_send_frame(const uint8_t *frame, size_t length)
{
    const int64_t started_us = esp_timer_get_time();
    size_t offset = 0u;
    while (offset < length && (esp_timer_get_time() - started_us) < ((int64_t)CLU05_TX_TIMEOUT_MS * 1000)) {
        if (!tud_vendor_n_mounted(CLU05_VENDOR_INTERFACE)) {
            return false;
        }
        const uint32_t available = tud_vendor_n_write_available(CLU05_VENDOR_INTERFACE);
        if (available == 0u) {
            vTaskDelay(pdMS_TO_TICKS(1));
            continue;
        }
        size_t chunk = length - offset;
        if (chunk > available) {
            chunk = available;
        }
        const uint32_t written = tud_vendor_n_write(CLU05_VENDOR_INTERFACE, &frame[offset], (uint32_t)chunk);
        if (written == 0u) {
            vTaskDelay(pdMS_TO_TICKS(1));
            continue;
        }
        offset += written;
        (void)tud_vendor_n_write_flush(CLU05_VENDOR_INTERFACE);
    }
    if (offset != length) {
        ++s_tx_timeouts;
        return false;
    }
    return true;
}

typedef struct {
    clu05_session_t session;
    int64_t current_chunk_received_us;
    int64_t parser_last_chunk_us;
    uint32_t parser_timeout_resets;
    uint32_t parser_loss_resets;
    clu05_stream_parser_t *parser;
    bool mounted;
} clu05_worker_state_t;

static bool worker_reply(clu05_worker_state_t *state, const clu05_frame_view_t *request)
{
    clu05_response_t response;
    const int64_t started_us = esp_timer_get_time();
    const int64_t queue_delta = started_us - state->current_chunk_received_us;
    const uint32_t last_chunk_queue_us = queue_delta > 0 ? (uint32_t)queue_delta : 0u;

    (void)clu05_execute_request(&state->session, request, last_chunk_queue_us, &response);
    const int64_t finished_us = esp_timer_get_time();
    const uint32_t compute_us = (uint32_t)(finished_us - started_us);
    clu05_response_set_timing(&response, last_chunk_queue_us, compute_us);
    ++s_requests;
    if (response.status != CLU05_STATUS_OK) {
        ++s_rejected;
    }

    const clu05_frame_view_t response_frame = {
        .opcode = response.opcode,
        .status = response.status,
        .session_id = response.session_id,
        .transaction_id = response.transaction_id,
        .payload_length = response.payload_length,
        .sample_count = response.sample_count,
        .payload = response.payload,
    };
    uint8_t frame_bytes[CLU05_FRAME_MAX_BYTES];
    const size_t frame_length = clu05_frame_encode(&response_frame, frame_bytes, sizeof(frame_bytes));
    if (frame_length == 0u) {
        ESP_LOGE(TAG, "failed to encode response");
        return false;
    }
    if (!state->mounted || !worker_send_frame(frame_bytes, frame_length)) {
        ESP_LOGW(TAG, "response dropped; mounted=%u tx-timeouts=%" PRIu32,
                 (unsigned)state->mounted, s_tx_timeouts);
        return false;
    }
    if ((s_requests % 100u) == 0u) {
        ESP_LOGI(TAG, "requests=%" PRIu32 " rejected=%" PRIu32 " rx-queue-overflow=%" PRIu32
                 " tx-timeout=%" PRIu32 " frames=%" PRIu32 " frame-errors=%" PRIu32
                 " crc-errors=%" PRIu32 " version-errors=%" PRIu32 " length-errors=%" PRIu32
                 " oversized=%" PRIu32 " partial-resets=%" PRIu32 " loss-resets=%" PRIu32,
                 s_requests, s_rejected, s_rx_queue_overflow, s_tx_timeouts,
                 state->parser->frames_ok, state->parser->framing_errors,
                 state->parser->checksum_errors, state->parser->version_errors,
                 state->parser->length_errors, state->parser->oversized_frames,
                 state->parser_timeout_resets, state->parser_loss_resets);
    }
    return true;
}

static void parser_frame_callback(const clu05_frame_view_t *frame, void *context)
{
    clu05_worker_state_t *state = (clu05_worker_state_t *)context;
    (void)worker_reply(state, frame);
}

static void worker_task(void *arg)
{
    (void)arg;
    clu05_stream_parser_t parser;
    clu05_parser_reset(&parser);
    clu05_worker_state_t state = {
        .parser = &parser,
    };
    clu05_rx_chunk_t chunk;

    for (;;) {
        bool rx_loss = false;
        portENTER_CRITICAL(&s_rx_loss_mux);
        rx_loss = s_rx_loss_pending;
        s_rx_loss_pending = false;
        portEXIT_CRITICAL(&s_rx_loss_mux);
        if (rx_loss) {
            clu05_parser_reset(&parser);
            memset(&state.session, 0, sizeof(state.session));
            state.parser_last_chunk_us = 0;
            ++state.parser_loss_resets;
            ESP_LOGW(TAG, "RX application queue overflow; parser and session reset");
        }
        if (parser.used != 0u && state.parser_last_chunk_us != 0 &&
            esp_timer_get_time() - state.parser_last_chunk_us > CLU05_PARTIAL_FRAME_TIMEOUT_US) {
            clu05_parser_reset(&parser);
            memset(&state.session, 0, sizeof(state.session));
            state.parser_last_chunk_us = 0;
            ++state.parser_timeout_resets;
            ESP_LOGW(TAG, "incomplete USB frame timed out; parser and session reset");
        }

        const EventBits_t events = xEventGroupWaitBits(s_usb_events,
                                                        CLU05_USB_EVENT_ATTACHED | CLU05_USB_EVENT_DETACHED,
                                                        pdTRUE, pdFALSE, 0);
        if ((events & CLU05_USB_EVENT_DETACHED) != 0u) {
            state.mounted = false;
            memset(&state.session, 0, sizeof(state.session));
            clu05_parser_reset(&parser);
            state.parser_last_chunk_us = 0;
            while (xQueueReceive(s_rx_queue, &chunk, 0) == pdPASS) {
            }
            ESP_LOGI(TAG, "USB detached; session and parser state reset");
        }
        if ((events & CLU05_USB_EVENT_ATTACHED) != 0u) {
            state.mounted = true;
            ESP_LOGI(TAG, "USB attached; waiting for host HELLO");
        }

        if (xQueueReceive(s_rx_queue, &chunk, pdMS_TO_TICKS(25)) == pdPASS) {
            state.current_chunk_received_us = chunk.received_us;
            clu05_parser_feed(&parser, chunk.bytes, chunk.length, parser_frame_callback, &state);
            state.parser_last_chunk_us = parser.used != 0u ? chunk.received_us : 0;
        }
    }
}

static void tinyusb_event_callback(tinyusb_event_t *event, void *arg)
{
    (void)arg;
    if (event->id == TINYUSB_EVENT_ATTACHED) {
        xEventGroupSetBits(s_usb_events, CLU05_USB_EVENT_ATTACHED);
    } else if (event->id == TINYUSB_EVENT_DETACHED) {
        xEventGroupSetBits(s_usb_events, CLU05_USB_EVENT_DETACHED);
    }
}

static void worker_queue_rx_bytes(const uint8_t *bytes, uint32_t length)
{
    uint32_t offset = 0u;
    while (offset < length) {
        uint32_t chunk_length = length - offset;
        if (chunk_length > CLU05_BULK_PACKET_BYTES) {
            chunk_length = CLU05_BULK_PACKET_BYTES;
        }
        clu05_rx_chunk_t chunk = {
            .length = (uint16_t)chunk_length,
            .received_us = esp_timer_get_time(),
        };
        memcpy(chunk.bytes, &bytes[offset], chunk_length);
        if (xQueueSend(s_rx_queue, &chunk, 0) != pdPASS) {
            portENTER_CRITICAL(&s_rx_loss_mux);
            ++s_rx_queue_overflow;
            s_rx_loss_pending = true;
            portEXIT_CRITICAL(&s_rx_loss_mux);
        }
        offset += chunk_length;
    }
}

#if CFG_TUD_API_V0_19_COMPAT
void tud_vendor_rx_cb(uint8_t interface_number, const uint8_t *buffer, uint16_t buffer_size)
#else
void tud_vendor_rx_cb(uint8_t interface_number, const uint8_t *buffer, uint32_t buffer_size)
#endif
{
    if (interface_number != CLU05_VENDOR_INTERFACE) {
        return;
    }

#if CFG_TUD_VENDOR_TXRX_BUFFERED
    if (buffer != NULL && buffer_size != 0u) {
        /* Defensive direct-data path; the pinned buffered configuration normally passes NULL/0. */
        worker_queue_rx_bytes(buffer, buffer_size);
        return;
    }

    /* Buffered mode (the pinned ESP-IDF configuration): TinyUSB invokes this callback
     * with NULL/0 after placing OUT bytes in its RX FIFO. Drain it promptly, copying each
     * bounded piece into the application queue before TinyUSB re-arms the endpoint. */
    uint8_t fifo_chunk[CLU05_BULK_PACKET_BYTES];
    uint32_t available = tud_vendor_n_available(interface_number);
    while (available != 0u) {
        uint32_t to_read = available;
        if (to_read > sizeof(fifo_chunk)) {
            to_read = sizeof(fifo_chunk);
        }
        const uint32_t received = tud_vendor_n_read(interface_number, fifo_chunk, to_read);
        if (received == 0u) {
            break;
        }
        worker_queue_rx_bytes(fifo_chunk, received);
        available -= received;
    }
#else
    if (buffer != NULL && buffer_size != 0u) {
        /* Direct mode: TinyUSB passes the completed endpoint buffer to the callback. */
        worker_queue_rx_bytes(buffer, buffer_size);
    }
#endif
}

void app_main(void)
{
    s_rx_queue = xQueueCreate(CLU05_RX_QUEUE_DEPTH, sizeof(clu05_rx_chunk_t));
    s_usb_events = xEventGroupCreate();
    if (s_rx_queue == NULL || s_usb_events == NULL) {
        ESP_LOGE(TAG, "failed to allocate bounded USB worker queues");
        abort();
    }

    tinyusb_config_t config = TINYUSB_DEFAULT_CONFIG(tinyusb_event_callback);
    config.descriptor.device = &s_device_descriptor;
    config.descriptor.string = s_strings;
    config.descriptor.string_count = sizeof(s_strings) / sizeof(s_strings[0]);
    config.descriptor.full_speed_config = s_full_speed_configuration;

    ESP_ERROR_CHECK(tinyusb_driver_install(&config));
    ESP_LOGI(TAG, "vendor bulk worker ready VID=%04X PID=%04X FS MPS=%u queue-depth=%u",
             CLU05_USB_VID, CLU05_USB_PID, CLU05_BULK_PACKET_BYTES, CLU05_RX_QUEUE_DEPTH);
    BaseType_t task_ok = xTaskCreatePinnedToCore(worker_task, "clu05_worker", CLU05_WORKER_TASK_STACK,
                                                  NULL, 6, NULL, tskNO_AFFINITY);
    if (task_ok != pdPASS) {
        ESP_LOGE(TAG, "failed to start worker task");
        abort();
    }
}
