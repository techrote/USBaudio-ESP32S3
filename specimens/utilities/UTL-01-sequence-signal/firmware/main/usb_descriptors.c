/*
 * UTL-01 diagnostic UAC2 descriptors.
 * Descriptor layout follows the pinned Espressif usb_device_uac/TinyUSB profile.
 * VID/PID 303A:80FD is reserved inside this repository for lab specimens only.
 */
#include <string.h>
#include <stdio.h>

#include "sdkconfig.h"
#include "esp_mac.h"
#include "esp_err.h"
#include "tusb.h"
#include "uac_descriptors.h"

enum {
    ITF_NUM_AUDIO_CONTROL = 0,
    ITF_NUM_AUDIO_STREAMING_SPK,
    ITF_NUM_AUDIO_STREAMING_MIC,
    ITF_NUM_HID,
    ITF_NUM_TOTAL,
};

#define UTL_USB_VID          0x303A
#define UTL_USB_PID          0x80FD
#define UTL_USB_BCD          0x0001
#define EPNUM_AUDIO_OUT      0x01
#define EPNUM_AUDIO_FB       0x81
#define EPNUM_AUDIO_IN       0x82
#define EPNUM_HID_IN         0x83
#define HID_REPORT_STATUS_LEN 63

static tusb_desc_device_t const desc_device = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC,
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = UTL_USB_VID,
    .idProduct = UTL_USB_PID,
    .bcdDevice = UTL_USB_BCD,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

uint8_t const *tud_descriptor_device_cb(void) {
    return (uint8_t const *)&desc_device;
}

static uint8_t const hid_report_desc[] = {
    0x06, 0x00, 0xFF,             // Usage Page (Vendor Defined 0xFF00)
    0x09, 0x01,                   // Usage (UTL-01 diagnostics)
    0xA1, 0x01,                   // Collection (Application)
    0x85, 0x02,                   // Report ID 2: device-to-host playback status
    0x09, 0x11,                   // Usage (status payload)
    0x15, 0x00,                   // Logical Minimum (0)
    0x26, 0xFF, 0x00,             // Logical Maximum (255)
    0x75, 0x08,                   // Report Size (8 bits)
    0x95, HID_REPORT_STATUS_LEN,  // Report Count (63 bytes)
    0x81, 0x02,                   // Input (Data, Variable, Absolute)
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
    0x85, 0x03,                   // Report ID 3: on-demand queue diagnostics
    0x09, 0x12,                   // Usage (queue diagnostics payload)
    0x15, 0x00,                   // Logical Minimum (0)
    0x26, 0xFF, 0x00,             // Logical Maximum (255)
    0x75, 0x08,                   // Report Size (8 bits)
    0x95, HID_REPORT_STATUS_LEN,  // Report Count (63 bytes)
    0xB1, 0x02,                   // Feature (Data, Variable, Absolute)
#endif
    0xC0,                         // End Collection
};

#define CONFIG_TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_AUDIO_DEVICE_DESC_LEN + TUD_HID_DESC_LEN)

static uint8_t const desc_configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_NUM_TOTAL, 0, CONFIG_TOTAL_LEN, 0x00, 100),
    TUD_AUDIO_DESCRIPTOR(ITF_NUM_AUDIO_CONTROL, 4,
                         EPNUM_AUDIO_OUT, EPNUM_AUDIO_IN, EPNUM_AUDIO_FB),
    TUD_HID_DESCRIPTOR(ITF_NUM_HID, 7, HID_ITF_PROTOCOL_NONE, sizeof(hid_report_desc),
                       EPNUM_HID_IN, CFG_TUD_HID_EP_BUFSIZE, 10),
};

uint8_t const *tud_descriptor_configuration_cb(uint8_t index) {
    (void)index;
    return desc_configuration;
}

static uint16_t string_descriptor[64];
static char serial_string[19];
static char product_string[64];
static char audio_interface_string[64];
static char hid_interface_string[64];
static char const *string_text[] = {
    "",
    "USBaudio-ESP32S3",
    NULL,
    NULL,
    NULL,
    "Playback",
    "Recording",
    NULL,
};

esp_err_t utl01_identity_init(void) {
    uint8_t mac[6] = {0};
    esp_err_t result = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (result != ESP_OK) return result;
    (void)snprintf(serial_string, sizeof(serial_string), "UTL01-%02X%02X%02X%02X%02X%02X",
                   mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    (void)snprintf(product_string, sizeof(product_string), "UTL-01 Indexed Sequence %s",
                   serial_string);
    (void)snprintf(audio_interface_string, sizeof(audio_interface_string),
                   "Audio control %s", serial_string);
    (void)snprintf(hid_interface_string, sizeof(hid_interface_string),
                   "UTL-01 diagnostics %s", serial_string);
    string_text[3] = serial_string;
    string_text[2] = product_string;
    string_text[4] = audio_interface_string;
    string_text[7] = hid_interface_string;
    return ESP_OK;
}

uint8_t const *tud_hid_descriptor_report_cb(uint8_t instance) {
    (void)instance;
    return hid_report_desc;
}

uint16_t const *tud_descriptor_string_cb(uint8_t index, uint16_t langid) {
    (void)langid;
    if (index == 0) {
        string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | 4);
        string_descriptor[1] = 0x0409;
        return string_descriptor;
    }
    if (index >= sizeof(string_text) / sizeof(string_text[0])) return NULL;
    const char *text = string_text[index];
    if (!text) return NULL;
    size_t count = strlen(text);
    if (count > 63) count = 63;
    for (size_t i = 0; i < count; ++i) string_descriptor[1 + i] = (uint8_t)text[i];
    string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * count + 2));
    return string_descriptor;
}

__attribute__((used)) const uint32_t utl01_usb_budget[8] = {
    CFG_TUD_AUDIO_FUNC_1_N_AS_INT,
    CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ,
    CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ,
    CFG_TUD_AUDIO_FUNC_1_EP_IN_SZ_MAX,
    CFG_TUD_AUDIO_FUNC_1_EP_OUT_SZ_MAX,
    CFG_TUD_HID_EP_BUFSIZE,
    CONFIG_UAC_SAMPLE_RATE,
    CONFIG_UAC_BIT_RESOLUTION,
};
