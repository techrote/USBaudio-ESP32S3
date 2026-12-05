/*
 * UTL-01 diagnostic UAC2 descriptors.
 * Descriptor layout follows the pinned Espressif usb_device_uac/TinyUSB profile.
 * VID/PID 303A:80FD is reserved inside this repository for lab specimens only.
 */
#include <string.h>

#include "esp_err.h"
#include "tusb.h"
#include "uac_descriptors.h"

enum {
    ITF_NUM_AUDIO_CONTROL = 0,
    ITF_NUM_AUDIO_STREAMING_SPK,
    ITF_NUM_AUDIO_STREAMING_MIC,
    ITF_NUM_TOTAL,
};

#define UTL_USB_VID          0x303A
#define UTL_USB_PID          0x80FD
#define UTL_USB_BCD          0x0001
#define EPNUM_AUDIO_OUT      0x01
#define EPNUM_AUDIO_FB       0x81
#define EPNUM_AUDIO_IN       0x82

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
    .iSerialNumber = 0,
    .bNumConfigurations = 1,
};

uint8_t const *tud_descriptor_device_cb(void) {
    return (uint8_t const *)&desc_device;
}

#define CONFIG_TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_AUDIO_DEVICE_DESC_LEN)

static uint8_t const desc_configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_NUM_TOTAL, 0, CONFIG_TOTAL_LEN, 0x00, 100),
    TUD_AUDIO_DESCRIPTOR(ITF_NUM_AUDIO_CONTROL, 4,
                         EPNUM_AUDIO_OUT, EPNUM_AUDIO_IN, EPNUM_AUDIO_FB),
};

uint8_t const *tud_descriptor_configuration_cb(uint8_t index) {
    (void)index;
    return desc_configuration;
}

static uint16_t string_descriptor[64];
static char const *string_text[] = {
    "",
    "USBaudio-ESP32S3",
    "UTL-01 Indexed Sequence",
    "", /* Keep following interface string indices stable; no device serial is advertised. */
    "Audio control",
    "Playback",
    "Recording",
};

esp_err_t utl01_identity_init(void) {
    return ESP_OK;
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

__attribute__((used)) const uint32_t utl01_usb_budget[7] = {
    CFG_TUD_AUDIO_FUNC_1_N_AS_INT,
    CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ,
    CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ,
    CFG_TUD_AUDIO_FUNC_1_EP_IN_SZ_MAX,
    CFG_TUD_AUDIO_FUNC_1_EP_OUT_SZ_MAX,
    CONFIG_UAC_SAMPLE_RATE,
    CONFIG_UAC_BIT_RESOLUTION,
};
