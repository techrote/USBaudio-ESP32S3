#include "clu05_protocol.h"

#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_intr_alloc.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "usb/usb_helpers.h"
#include "usb/usb_host.h"

#define CLU05_HOST_EVENT_QUEUE_DEPTH 16u
#define CLU05_DEVICE_GONE_QUEUE_DEPTH 4u
#define CLU05_TRANSFER_EVENT_QUEUE_DEPTH 4u
#define CLU05_HOST_RX_BYTES (((CLU05_FRAME_MAX_BYTES + CLU05_BULK_PACKET_BYTES - 1u) / CLU05_BULK_PACKET_BYTES) * CLU05_BULK_PACKET_BYTES)
#define CLU05_HOST_TIMEOUT_MS 2000u
#define CLU05_TRANSFER_RETIRE_TIMEOUT_MS 2000u
#define CLU05_RUNS_PER_SIZE 25u
#define CLU05_HOST_TASK_STACK 8192u
#define CLU05_CLASS_TASK_STACK 6144u
#define CLU05_DAEMON_TASK_STACK 4096u

static const char *TAG = "clu05_host";

typedef enum {
    HOST_EVENT_NEW_DEVICE,
    HOST_EVENT_DEVICE_GONE,
    HOST_EVENT_TRANSFER_DONE,
} host_event_type_t;

typedef struct {
    host_event_type_t type;
    uint8_t address;
    usb_device_handle_t device;
    usb_transfer_t *transfer;
    usb_transfer_status_t transfer_status;
    int actual_bytes;
} host_event_t;

typedef struct {
    uint8_t interface_number;
    uint8_t alternate_setting;
    uint8_t endpoint_out;
    uint8_t endpoint_in;
    uint16_t packet_out;
    uint16_t packet_in;
} clu05_interface_t;

typedef struct {
    usb_host_client_handle_t client;
    usb_device_handle_t device;
    uint8_t address;
    uint8_t interface_number;
    uint8_t endpoint_out;
    uint8_t endpoint_in;
    bool claimed;
    bool gone;
    bool out_inflight;
    bool in_inflight;
    usb_transfer_t *out_transfer;
    usb_transfer_t *in_transfer;
} clu05_peer_t;

static QueueHandle_t s_host_events;
static QueueHandle_t s_device_gone_events;
static QueueHandle_t s_transfer_events;
static usb_host_client_handle_t s_client;
static volatile uint32_t s_host_event_overflow;
static volatile uint32_t s_transfer_failures;
static volatile uint32_t s_mismatches;
static volatile uint32_t s_jobs_complete;

static bool enqueue_event(QueueHandle_t queue, const host_event_t *event)
{
    if (xQueueSend(queue, event, 0) != pdPASS) {
        ++s_host_event_overflow;
        return false;
    }
    return true;
}

static void client_event_callback(const usb_host_client_event_msg_t *message, void *arg)
{
    (void)arg;
    host_event_t event = {0};
    if (message->event == USB_HOST_CLIENT_EVENT_NEW_DEV) {
        event.type = HOST_EVENT_NEW_DEVICE;
        event.address = message->new_dev.address;
        (void)enqueue_event(s_host_events, &event);
    } else if (message->event == USB_HOST_CLIENT_EVENT_DEV_GONE) {
        event.type = HOST_EVENT_DEVICE_GONE;
        event.device = message->dev_gone.dev_hdl;
        (void)enqueue_event(s_device_gone_events, &event);
    }
}

static void transfer_callback(usb_transfer_t *transfer)
{
    host_event_t event = {
        .type = HOST_EVENT_TRANSFER_DONE,
        .transfer = transfer,
        .transfer_status = transfer->status,
        .actual_bytes = transfer->actual_num_bytes,
    };
    (void)enqueue_event(s_transfer_events, &event);
}

static void usb_host_daemon_task(void *arg)
{
    (void)arg;
    for (;;) {
        uint32_t event_flags = 0u;
        const esp_err_t err = usb_host_lib_handle_events(pdMS_TO_TICKS(100), &event_flags);
        if (err != ESP_OK && err != ESP_ERR_TIMEOUT) {
            ESP_LOGE(TAG, "USB host daemon event failure: %s", esp_err_to_name(err));
            vTaskDelay(pdMS_TO_TICKS(50));
        }
        (void)event_flags;
    }
}

static void usb_host_client_task(void *arg)
{
    (void)arg;
    const usb_host_client_config_t config = {
        .is_synchronous = false,
        .max_num_event_msg = CLU05_HOST_EVENT_QUEUE_DEPTH,
        .async = {
            .client_event_callback = client_event_callback,
            .callback_arg = NULL,
        },
    };
    ESP_ERROR_CHECK(usb_host_client_register(&config, &s_client));
    ESP_LOGI(TAG, "USB host client registered; waiting for matching worker %04X:%04X",
             CLU05_USB_VID, CLU05_USB_PID);
    for (;;) {
        const esp_err_t err = usb_host_client_handle_events(s_client, portMAX_DELAY);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "USB host client event failure: %s", esp_err_to_name(err));
            vTaskDelay(pdMS_TO_TICKS(10));
        }
    }
}

static bool find_vendor_bulk_interface(const usb_config_desc_t *config, clu05_interface_t *result)
{
    if (config == NULL || result == NULL) {
        return false;
    }
    for (uint8_t interface_number = 0u; interface_number < config->bNumInterfaces; ++interface_number) {
        const int alternate_count = usb_parse_interface_number_of_alternate(config, interface_number);
        if (alternate_count < 0) {
            continue;
        }
        for (int alternate = 0; alternate <= alternate_count; ++alternate) {
            int offset = 0;
            const usb_intf_desc_t *interface = usb_parse_interface_descriptor(config, interface_number,
                                                                                (uint8_t)alternate, &offset);
            if (interface == NULL || interface->bInterfaceClass != CLU05_USB_INTERFACE_CLASS) {
                continue;
            }
            uint8_t endpoint_out = 0u;
            uint8_t endpoint_in = 0u;
            uint16_t packet_out = 0u;
            uint16_t packet_in = 0u;
            for (uint8_t endpoint_index = 0u; endpoint_index < interface->bNumEndpoints; ++endpoint_index) {
                int endpoint_offset = offset;
                const usb_ep_desc_t *endpoint = usb_parse_endpoint_descriptor_by_index(interface,
                                                                                         endpoint_index,
                                                                                         config->wTotalLength,
                                                                                         &endpoint_offset);
                if (endpoint == NULL ||
                    (endpoint->bmAttributes & USB_BM_ATTRIBUTES_XFERTYPE_MASK) != USB_BM_ATTRIBUTES_XFER_BULK) {
                    continue;
                }
                const uint16_t mps = USB_EP_DESC_GET_MPS(endpoint);
                if ((endpoint->bEndpointAddress & USB_B_ENDPOINT_ADDRESS_EP_DIR_MASK) != 0u) {
                    endpoint_in = endpoint->bEndpointAddress;
                    packet_in = mps;
                } else {
                    endpoint_out = endpoint->bEndpointAddress;
                    packet_out = mps;
                }
            }
            if (endpoint_out != 0u && endpoint_in != 0u &&
                packet_out == CLU05_BULK_PACKET_BYTES && packet_in == CLU05_BULK_PACKET_BYTES) {
                *result = (clu05_interface_t) {
                    .interface_number = interface->bInterfaceNumber,
                    .alternate_setting = interface->bAlternateSetting,
                    .endpoint_out = endpoint_out,
                    .endpoint_in = endpoint_in,
                    .packet_out = packet_out,
                    .packet_in = packet_in,
                };
                return true;
            }
        }
    }
    return false;
}

static bool open_peer(uint8_t address, clu05_peer_t *peer)
{
    memset(peer, 0, sizeof(*peer));
    peer->client = s_client;
    peer->address = address;
    esp_err_t err = usb_host_device_open(peer->client, address, &peer->device);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "device address %u open failed: %s", address, esp_err_to_name(err));
        return false;
    }

    const usb_device_desc_t *device_descriptor = NULL;
    usb_device_info_t device_info = {0};
    err = usb_host_get_device_descriptor(peer->device, &device_descriptor);
    if (err == ESP_OK) {
        err = usb_host_device_info(peer->device, &device_info);
    }
    if (err != ESP_OK || device_descriptor == NULL || device_descriptor->idVendor != CLU05_USB_VID ||
        device_descriptor->idProduct != CLU05_USB_PID || device_info.speed != USB_SPEED_FULL) {
        ESP_LOGI(TAG, "ignoring device address %u (VID/PID/speed mismatch)", address);
        (void)usb_host_device_close(peer->client, peer->device);
        peer->device = NULL;
        return false;
    }

    const usb_config_desc_t *config = NULL;
    err = usb_host_get_active_config_descriptor(peer->device, &config);
    if (err != ESP_OK || config == NULL) {
        ESP_LOGW(TAG, "worker active configuration unavailable: %s", esp_err_to_name(err));
        (void)usb_host_device_close(peer->client, peer->device);
        peer->device = NULL;
        return false;
    }
    clu05_interface_t interface;
    if (!find_vendor_bulk_interface(config, &interface)) {
        ESP_LOGE(TAG, "matching VID/PID has no full-speed vendor bulk interface with 64-byte endpoints");
        (void)usb_host_device_close(peer->client, peer->device);
        peer->device = NULL;
        return false;
    }

    err = usb_host_interface_claim(peer->client, peer->device, interface.interface_number,
                                   interface.alternate_setting);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "interface claim failed: %s", esp_err_to_name(err));
        (void)usb_host_device_close(peer->client, peer->device);
        peer->device = NULL;
        return false;
    }
    peer->claimed = true;
    peer->interface_number = interface.interface_number;
    peer->endpoint_out = interface.endpoint_out;
    peer->endpoint_in = interface.endpoint_in;
    ESP_LOGI(TAG, "worker attached addr=%u interface=%u alt=%u OUT=0x%02X IN=0x%02X MPS=%u/%u",
             address, interface.interface_number, interface.alternate_setting,
             interface.endpoint_out, interface.endpoint_in, interface.packet_out, interface.packet_in);
    return true;
}

static bool allocate_transfers(clu05_peer_t *peer)
{
    esp_err_t err = usb_host_transfer_alloc(CLU05_FRAME_MAX_BYTES, 0, &peer->out_transfer);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "OUT transfer allocation failed: %s", esp_err_to_name(err));
        return false;
    }
    err = usb_host_transfer_alloc(CLU05_HOST_RX_BYTES, 0, &peer->in_transfer);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "IN transfer allocation failed: %s", esp_err_to_name(err));
        (void)usb_host_transfer_free(peer->out_transfer);
        peer->out_transfer = NULL;
        return false;
    }
    peer->out_transfer->device_handle = peer->device;
    peer->out_transfer->bEndpointAddress = peer->endpoint_out;
    peer->out_transfer->callback = transfer_callback;
    peer->out_transfer->timeout_ms = CLU05_HOST_TIMEOUT_MS;
    peer->in_transfer->device_handle = peer->device;
    peer->in_transfer->bEndpointAddress = peer->endpoint_in;
    peer->in_transfer->callback = transfer_callback;
    peer->in_transfer->timeout_ms = CLU05_HOST_TIMEOUT_MS;
    return true;
}

static void drain_peer_gone_events(clu05_peer_t *peer)
{
    host_event_t event;
    while (xQueueReceive(s_device_gone_events, &event, 0) == pdPASS) {
        if (event.device == peer->device) {
            peer->gone = true;
        }
    }
}

static bool finish_transfer_pair(clu05_peer_t *peer, bool out_submitted, bool in_submitted,
                                 uint32_t timeout_ms)
{
    bool out_done = !out_submitted;
    bool in_done = !in_submitted;
    bool out_ok = !out_submitted;
    bool in_ok = !in_submitted;
    const int64_t deadline_us = esp_timer_get_time() + (int64_t)timeout_ms * 1000;

    while ((!out_done || !in_done) && !peer->gone) {
        drain_peer_gone_events(peer);
        if (peer->gone) {
            break;
        }
        const int64_t remaining_us = deadline_us - esp_timer_get_time();
        if (remaining_us <= 0) {
            break;
        }
        host_event_t event;
        TickType_t wait_ticks = pdMS_TO_TICKS((uint32_t)((remaining_us + 999) / 1000));
        if (wait_ticks == 0) {
            wait_ticks = 1;
        }
        if (xQueueReceive(s_transfer_events, &event, wait_ticks) != pdPASS) {
            drain_peer_gone_events(peer);
            break;
        }
        if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->out_transfer) {
            out_done = true;
            out_ok = event.transfer_status == USB_TRANSFER_STATUS_COMPLETED &&
                     event.actual_bytes == peer->out_transfer->num_bytes;
            peer->out_inflight = false;
        } else if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->in_transfer) {
            in_done = true;
            in_ok = event.transfer_status == USB_TRANSFER_STATUS_COMPLETED;
            peer->in_inflight = false;
        }
        drain_peer_gone_events(peer);
    }

    if (!out_done || !in_done) {
        /* ESP-IDF 5.5 exposes endpoint halt/flush rather than per-transfer cancellation. */
        if (!peer->gone) {
            ESP_LOGW(TAG, "RPC transfer deadline reached; flushing endpoints before reuse");
            const uint8_t endpoints[] = { peer->endpoint_out, peer->endpoint_in };
            for (size_t i = 0u; i < sizeof(endpoints); ++i) {
                if (usb_host_endpoint_halt(peer->device, endpoints[i]) == ESP_OK) {
                    (void)usb_host_endpoint_flush(peer->device, endpoints[i]);
                }
            }
        }
        const int64_t cancel_deadline_us = esp_timer_get_time() + 1000000;
        while ((!out_done || !in_done) && !peer->gone && esp_timer_get_time() < cancel_deadline_us) {
            host_event_t event;
            if (xQueueReceive(s_transfer_events, &event, pdMS_TO_TICKS(100)) != pdPASS) {
                drain_peer_gone_events(peer);
                continue;
            }
            if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->out_transfer) {
                out_done = true;
                out_ok = event.transfer_status == USB_TRANSFER_STATUS_COMPLETED &&
                         event.actual_bytes == peer->out_transfer->num_bytes;
                peer->out_inflight = false;
            } else if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->in_transfer) {
                in_done = true;
                in_ok = event.transfer_status == USB_TRANSFER_STATUS_COMPLETED;
                peer->in_inflight = false;
            }
            drain_peer_gone_events(peer);
        }
        if (!peer->gone) {
            (void)usb_host_endpoint_clear(peer->device, peer->endpoint_out);
            (void)usb_host_endpoint_clear(peer->device, peer->endpoint_in);
        }
    }

    if (!out_done || !in_done || peer->gone) {
        ++s_transfer_failures;
        ESP_LOGE(TAG, "transfer cleanup incomplete out_done=%u in_done=%u gone=%u",
                 (unsigned)out_done, (unsigned)in_done, (unsigned)peer->gone);
        return false;
    }
    if (!out_ok || !in_ok) {
        ++s_transfer_failures;
        ESP_LOGW(TAG, "USB transfer status not successful out=%u in=%u",
                 (unsigned)out_ok, (unsigned)in_ok);
        return false;
    }
    return true;
}

static bool exchange(clu05_peer_t *peer, const uint8_t *request, size_t request_length,
                     uint16_t sample_count, uint8_t *response, size_t response_expected_length,
                     uint32_t *roundtrip_us)
{
    if (request_length > peer->out_transfer->data_buffer_size ||
        response_expected_length > peer->in_transfer->data_buffer_size) {
        return false;
    }
    memcpy(peer->out_transfer->data_buffer, request, request_length);
    memset(peer->in_transfer->data_buffer, 0, peer->in_transfer->data_buffer_size);
    peer->out_transfer->num_bytes = (int)request_length;
    /* This planner adds one packet for exact multiples so TinyUSB's terminating ZLP
     * is consumed with this response instead of leaking into the next RPC. */
    const size_t in_request_length = clu05_bulk_receive_request_length(
        response_expected_length, CLU05_BULK_PACKET_BYTES,
        (size_t)peer->in_transfer->data_buffer_size);
    if (in_request_length == 0u) {
        return false;
    }
    peer->in_transfer->num_bytes = (int)in_request_length;
    peer->out_transfer->actual_num_bytes = 0;
    peer->in_transfer->actual_num_bytes = 0;

    const int64_t started_us = esp_timer_get_time();
    const esp_err_t in_err = usb_host_transfer_submit(peer->in_transfer);
    if (in_err != ESP_OK) {
        ESP_LOGW(TAG, "submit IN failed: %s", esp_err_to_name(in_err));
        ++s_transfer_failures;
        return false;
    }
    peer->in_inflight = true;
    const esp_err_t out_err = usb_host_transfer_submit(peer->out_transfer);
    if (out_err != ESP_OK) {
        ESP_LOGW(TAG, "submit OUT failed: %s", esp_err_to_name(out_err));
        (void)finish_transfer_pair(peer, false, true, CLU05_HOST_TIMEOUT_MS);
        ++s_transfer_failures;
        return false;
    }
    peer->out_inflight = true;
    if (!finish_transfer_pair(peer, true, true, CLU05_HOST_TIMEOUT_MS)) {
        return false;
    }
    const int64_t finished_us = esp_timer_get_time();
    *roundtrip_us = (uint32_t)(finished_us - started_us);
    if (peer->in_transfer->actual_num_bytes < (int)response_expected_length) {
        ++s_transfer_failures;
        ESP_LOGW(TAG, "short IN transfer: actual=%d expected-at-least=%u samples=%u",
                 peer->in_transfer->actual_num_bytes, (unsigned)response_expected_length, sample_count);
        return false;
    }
    memcpy(response, peer->in_transfer->data_buffer, response_expected_length);
    return true;
}

static void local_reference_fir(const int16_t *input, size_t count, int16_t *output)
{
    static const int32_t reference_coefficients[CLU05_FIR_TAP_COUNT] = {
        1024, 2048, 4096, 7168, 7168, 4096, 2048, 1024,
    };
    for (size_t n = 0u; n < count; ++n) {
        int64_t sum = 0;
        for (size_t tap = 0u; tap < CLU05_FIR_TAP_COUNT && tap <= n; ++tap) {
            sum += (int64_t)input[n - tap] * reference_coefficients[tap];
        }
        int64_t quotient = sum / 32768;
        const int64_t remainder = sum % 32768;
        if (remainder >= 16384) {
            ++quotient;
        } else if (remainder <= -16384) {
            --quotient;
        }
        if (quotient > INT16_MAX) {
            quotient = INT16_MAX;
        } else if (quotient < INT16_MIN) {
            quotient = INT16_MIN;
        }
        output[n] = (int16_t)quotient;
    }
}

static uint32_t next_random(uint32_t *state)
{
    uint32_t value = *state;
    value ^= value << 13;
    value ^= value >> 17;
    value ^= value << 5;
    *state = value;
    return value;
}

static void sort_u32(uint32_t *values, size_t count)
{
    for (size_t i = 1u; i < count; ++i) {
        const uint32_t value = values[i];
        size_t j = i;
        while (j > 0u && values[j - 1u] > value) {
            values[j] = values[j - 1u];
            --j;
        }
        values[j] = value;
    }
}

static size_t nearest_rank_index(size_t count, uint32_t percentile)
{
    size_t rank = (count * percentile + 99u) / 100u;
    if (rank == 0u) {
        rank = 1u;
    }
    return rank - 1u;
}

static bool run_job(clu05_peer_t *peer, uint32_t session_id, uint32_t transaction_id,
                    const int16_t *input, uint16_t sample_count, uint32_t *rtt_us,
                    uint32_t *remote_final_chunk_wait_us, uint32_t *remote_compute_us)
{
    uint8_t input_payload[CLU05_REQUEST_PAYLOAD_MAX_BYTES];
    for (size_t i = 0u; i < sample_count; ++i) {
        clu05_write_u16_le(&input_payload[i * 2u], (uint16_t)input[i]);
    }
    const clu05_frame_view_t request_frame = {
        .opcode = CLU05_OPCODE_FIR_Q15,
        .status = CLU05_STATUS_OK,
        .session_id = session_id,
        .transaction_id = transaction_id,
        .payload_length = (uint16_t)(sample_count * 2u),
        .sample_count = sample_count,
        .payload = input_payload,
    };
    uint8_t encoded_request[CLU05_FRAME_MAX_BYTES];
    const size_t request_length = clu05_frame_encode(&request_frame, encoded_request, sizeof(encoded_request));
    const size_t response_length = CLU05_HEADER_BYTES + CLU05_RESPONSE_PREFIX_BYTES +
                                   (size_t)sample_count * 2u + CLU05_CRC_BYTES;
    uint8_t response[CLU05_FRAME_MAX_BYTES];
    if (request_length == 0u || !exchange(peer, encoded_request, request_length, sample_count,
                                           response, response_length, rtt_us)) {
        return false;
    }

    clu05_frame_view_t decoded;
    if (clu05_frame_decode(response, response_length, &decoded) != CLU05_STATUS_OK ||
        decoded.opcode != CLU05_OPCODE_FIR_Q15 || decoded.status != CLU05_STATUS_OK ||
        decoded.session_id != session_id || decoded.transaction_id != transaction_id ||
        decoded.sample_count != sample_count || decoded.payload_length != CLU05_RESPONSE_PREFIX_BYTES + sample_count * 2u) {
        ++s_transfer_failures;
        ESP_LOGE(TAG, "response framing/session/transaction/length check failed tx=%" PRIu32, transaction_id);
        return false;
    }

    *remote_final_chunk_wait_us = clu05_read_u32_le(decoded.payload);
    *remote_compute_us = clu05_read_u32_le(&decoded.payload[4]);
    int16_t expected[CLU05_MAX_SAMPLES];
    local_reference_fir(input, sample_count, expected);
    for (size_t i = 0u; i < sample_count; ++i) {
        const int16_t actual = (int16_t)clu05_read_u16_le(&decoded.payload[CLU05_RESPONSE_PREFIX_BYTES + i * 2u]);
        if (actual != expected[i]) {
            ++s_mismatches;
            ESP_LOGE(TAG, "FIR mismatch tx=%" PRIu32 " sample=%u expected=%d actual=%d",
                     transaction_id, (unsigned)i, expected[i], actual);
            return false;
        }
    }
    ++s_jobs_complete;
    return true;
}

static bool run_benchmark(clu05_peer_t *peer)
{
    const uint32_t run_jobs_start = s_jobs_complete;
    const uint32_t run_mismatches_start = s_mismatches;
    const uint32_t run_failures_start = s_transfer_failures;
    if (!allocate_transfers(peer)) {
        return false;
    }

    uint32_t session_id = esp_random();
    if (session_id == 0u) {
        session_id = 1u;
    }
    const clu05_frame_view_t hello = {
        .opcode = CLU05_OPCODE_HELLO,
        .status = CLU05_STATUS_OK,
        .session_id = session_id,
        .transaction_id = 0u,
        .payload_length = 0u,
        .sample_count = 0u,
        .payload = NULL,
    };
    uint8_t hello_request[CLU05_FRAME_MAX_BYTES];
    const size_t hello_length = clu05_frame_encode(&hello, hello_request, sizeof(hello_request));
    uint8_t hello_response[CLU05_FRAME_MAX_BYTES];
    uint32_t hello_rtt_us = 0u;
    const size_t hello_expected_length = CLU05_HEADER_BYTES + CLU05_HELLO_CAPS_BYTES + CLU05_CRC_BYTES;
    if (!exchange(peer, hello_request, hello_length, 0u, hello_response, hello_expected_length, &hello_rtt_us)) {
        return false;
    }
    clu05_frame_view_t hello_decoded;
    if (clu05_frame_decode(hello_response, hello_expected_length, &hello_decoded) != CLU05_STATUS_OK ||
        hello_decoded.opcode != CLU05_OPCODE_HELLO || hello_decoded.status != CLU05_STATUS_OK ||
        hello_decoded.session_id != session_id || hello_decoded.payload_length != CLU05_HELLO_CAPS_BYTES ||
        clu05_read_u16_le(&hello_decoded.payload[0]) != CLU05_MAX_SAMPLES ||
        clu05_read_u16_le(&hello_decoded.payload[2]) != CLU05_FIR_TAP_COUNT ||
        clu05_read_u16_le(&hello_decoded.payload[4]) != 1u ||
        clu05_read_u16_le(&hello_decoded.payload[6]) != CLU05_CAP_FLAG_FIR_Q15) {
        ESP_LOGE(TAG, "HELLO capability check failed");
        return false;
    }
    ESP_LOGI(TAG, "HELLO established session=%08" PRIX32 " RTT=%" PRIu32 " us", session_id, hello_rtt_us);

    static const uint16_t sample_sizes[] = { 1u, 16u, 64u, CLU05_MAX_SAMPLES };
    uint32_t random_state = 0xC105A55Au;
    uint32_t transaction = 0u;
    uint64_t total_samples = 0u;
    uint64_t total_wire_bytes = 0u;
    const int64_t benchmark_started_us = esp_timer_get_time();
    for (size_t size_index = 0u; size_index < sizeof(sample_sizes) / sizeof(sample_sizes[0]); ++size_index) {
        const uint16_t sample_count = sample_sizes[size_index];
        uint32_t latencies[CLU05_RUNS_PER_SIZE];
        uint32_t final_chunk_wait_times[CLU05_RUNS_PER_SIZE];
        uint32_t compute_times[CLU05_RUNS_PER_SIZE];
        int16_t input[CLU05_MAX_SAMPLES];
        for (uint32_t run = 0u; run < CLU05_RUNS_PER_SIZE; ++run) {
            for (size_t i = 0u; i < sample_count; ++i) {
                input[i] = (int16_t)(next_random(&random_state) >> 16);
            }
            ++transaction;
            if (!run_job(peer, session_id, transaction, input, sample_count,
                         &latencies[run], &final_chunk_wait_times[run], &compute_times[run])) {
                ESP_LOGE(TAG, "FIR job failed sample_count=%u transaction=%" PRIu32, sample_count, transaction);
                return false;
            }
            total_samples += sample_count;
            total_wire_bytes += CLU05_HEADER_BYTES + (uint64_t)sample_count * 2u + CLU05_CRC_BYTES +
                                CLU05_HEADER_BYTES + CLU05_RESPONSE_PREFIX_BYTES + (uint64_t)sample_count * 2u +
                                CLU05_CRC_BYTES;
        }
        sort_u32(latencies, CLU05_RUNS_PER_SIZE);
        sort_u32(final_chunk_wait_times, CLU05_RUNS_PER_SIZE);
        sort_u32(compute_times, CLU05_RUNS_PER_SIZE);
        const size_t p50 = nearest_rank_index(CLU05_RUNS_PER_SIZE, 50u);
        const size_t p95 = nearest_rank_index(CLU05_RUNS_PER_SIZE, 95u);
        const size_t p99 = nearest_rank_index(CLU05_RUNS_PER_SIZE, 99u);
        ESP_LOGI(TAG, "N=%u jobs=%u USB-RPC-RTT us nearest-rank p50=%" PRIu32 " p95=%" PRIu32 " p99=%" PRIu32 " max=%" PRIu32
                 " remote final-chunk wait p95=%" PRIu32 " compute p95=%" PRIu32,
                 sample_count, CLU05_RUNS_PER_SIZE, latencies[p50], latencies[p95], latencies[p99],
                 latencies[CLU05_RUNS_PER_SIZE - 1u], final_chunk_wait_times[p95], compute_times[p95]);
    }

    const int64_t elapsed_us = esp_timer_get_time() - benchmark_started_us;
    const uint32_t validated_harness_samples_per_second = elapsed_us > 0 ?
        (uint32_t)(total_samples * 1000000u / (uint64_t)elapsed_us) : 0u;
    ESP_LOGI(TAG, "RESULT run-jobs=%" PRIu32 " samples=%" PRIu64 " protocol-bytes=%" PRIu64
             " validated-harness-elapsed-us=%" PRId64 " validated-harness-samples/s=%" PRIu32
             " run-mismatches=%" PRIu32 " run-transfer-failures=%" PRIu32,
             s_jobs_complete - run_jobs_start, total_samples, total_wire_bytes, elapsed_us,
             validated_harness_samples_per_second, s_mismatches - run_mismatches_start,
             s_transfer_failures - run_failures_start);
    return true;
}

static bool close_peer(clu05_peer_t *peer)
{
    if (peer->out_inflight || peer->in_inflight) {
        /* finish_transfer_pair already halted/flushed these endpoints. Retain the
         * transfer objects until the host stack posts their completion callbacks. */
        ESP_LOGW(TAG, "waiting for flushed USB transfer callbacks before releasing buffers");
        const int64_t deadline_us = esp_timer_get_time() +
                                    (int64_t)CLU05_TRANSFER_RETIRE_TIMEOUT_MS * 1000;
        while (peer->out_inflight || peer->in_inflight) {
            drain_peer_gone_events(peer);
            if (!peer->out_inflight && !peer->in_inflight) {
                break;
            }
            const int64_t remaining_us = deadline_us - esp_timer_get_time();
            if (remaining_us <= 0) {
                break;
            }
            host_event_t event;
            TickType_t wait_ticks = pdMS_TO_TICKS((uint32_t)((remaining_us + 999) / 1000));
            if (wait_ticks == 0) {
                wait_ticks = 1;
            }
            if (xQueueReceive(s_transfer_events, &event, wait_ticks) != pdPASS) {
                continue;
            }
            if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->out_transfer) {
                peer->out_inflight = false;
            } else if (event.type == HOST_EVENT_TRANSFER_DONE && event.transfer == peer->in_transfer) {
                peer->in_inflight = false;
            }
            drain_peer_gone_events(peer);
        }
        if (peer->out_inflight || peer->in_inflight) {
            /* A submitted usb_transfer_t and its data buffer remain owned by the host
             * stack until its completion callback runs. Never free them on timeout. */
            ESP_LOGE(TAG, "transfer retirement timed out after %u ms; retaining peer resources and stopping host application",
                     CLU05_TRANSFER_RETIRE_TIMEOUT_MS);
            return false;
        }
    }
    if (peer->out_transfer != NULL) {
        (void)usb_host_transfer_free(peer->out_transfer);
        peer->out_transfer = NULL;
    }
    if (peer->in_transfer != NULL) {
        (void)usb_host_transfer_free(peer->in_transfer);
        peer->in_transfer = NULL;
    }
    if (peer->device != NULL) {
        if (peer->claimed && !peer->gone) {
            (void)usb_host_interface_release(peer->client, peer->device, peer->interface_number);
        }
        (void)usb_host_device_close(peer->client, peer->device);
        peer->device = NULL;
    }
    return true;
}

static void host_application_task(void *arg)
{
    (void)arg;
    for (;;) {
        host_event_t event;
        if (xQueueReceive(s_host_events, &event, portMAX_DELAY) != pdPASS || event.type != HOST_EVENT_NEW_DEVICE) {
            continue;
        }
        clu05_peer_t peer;
        if (!open_peer(event.address, &peer)) {
            continue;
        }
        const uint32_t heap_before = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
        const uint32_t largest_before = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
        const uint32_t jobs_before = s_jobs_complete;
        const uint32_t mismatches_before = s_mismatches;
        const uint32_t failures_before = s_transfer_failures;
        const bool benchmark_ok = run_benchmark(&peer);
        const uint32_t heap_after = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
        const uint32_t largest_after = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
        ESP_LOGI(TAG, "benchmark=%s run_jobs=%" PRIu32 " run_mismatches=%" PRIu32
                 " run_transfer_failures=%" PRIu32 " free_internal_heap=%" PRIu32 "->%" PRIu32
                 " largest_internal=%" PRIu32 "->%" PRIu32 " stack_high_water_words=%u event_overflow=%" PRIu32,
                 benchmark_ok ? "PASS" : "FAIL", s_jobs_complete - jobs_before,
                 s_mismatches - mismatches_before, s_transfer_failures - failures_before,
                 heap_before, heap_after, largest_before, largest_after,
                 (unsigned)uxTaskGetStackHighWaterMark(NULL), s_host_event_overflow);
        if (!close_peer(&peer)) {
            ESP_LOGE(TAG, "USB host entered safe fail-stop; reset the host board to recover without freeing active transfers");
            vTaskDelete(NULL);
            return;
        }
        if (!benchmark_ok) {
            ESP_LOGW(TAG, "peer session ended; reconnect worker to restart qualification run");
        }
    }
}

void app_main(void)
{
    s_host_events = xQueueCreate(CLU05_HOST_EVENT_QUEUE_DEPTH, sizeof(host_event_t));
    s_device_gone_events = xQueueCreate(CLU05_DEVICE_GONE_QUEUE_DEPTH, sizeof(host_event_t));
    s_transfer_events = xQueueCreate(CLU05_TRANSFER_EVENT_QUEUE_DEPTH, sizeof(host_event_t));
    if (s_host_events == NULL || s_device_gone_events == NULL || s_transfer_events == NULL) {
        ESP_LOGE(TAG, "host event queue allocation failed");
        abort();
    }

    const usb_host_config_t host_config = {
        .skip_phy_setup = false,
        .root_port_unpowered = false,
        .intr_flags = ESP_INTR_FLAG_LEVEL1,
        .peripheral_map = 0u,
    };
    ESP_ERROR_CHECK(usb_host_install(&host_config));
    BaseType_t ok = xTaskCreatePinnedToCore(usb_host_daemon_task, "clu05_usb_daemon",
                                             CLU05_DAEMON_TASK_STACK, NULL, 5, NULL, 0);
    if (ok != pdPASS) {
        ESP_LOGE(TAG, "USB host daemon task creation failed");
        abort();
    }
    ok = xTaskCreatePinnedToCore(usb_host_client_task, "clu05_usb_client",
                                  CLU05_CLASS_TASK_STACK, NULL, 6, NULL, 0);
    if (ok != pdPASS) {
        ESP_LOGE(TAG, "USB host client task creation failed");
        abort();
    }
    ok = xTaskCreatePinnedToCore(host_application_task, "clu05_app",
                                  CLU05_HOST_TASK_STACK, NULL, 4, NULL, 1);
    if (ok != pdPASS) {
        ESP_LOGE(TAG, "host application task creation failed");
        abort();
    }
    ESP_LOGI(TAG, "USB Host installed on native OTG PHY; awaiting one full-speed worker (physical link NOT qualified)");
}
