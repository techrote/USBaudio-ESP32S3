#include <stdio.h>
#include <string.h>

#include "esp_mac.h"
#include "tusb.h"
#include "uac_config.h"

enum {
    ITF_AUDIO_CONTROL = 0,
    ITF_AUDIO_CAPTURE = 1,
    ITF_COUNT = 2,
};

#define SYN_VID 0x303A
#define SYN_PID 0x8051
#define SYN_BCD 0x0300
#define EP_AUDIO_CAPTURE 0x81
#define UAC_CLOCK_ID 0x04
#define UAC_MIC_INPUT_ID 0x01
#define UAC_USB_OUTPUT_ID 0x03

static const tusb_desc_device_t device_descriptor = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC,
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = SYN_VID,
    .idProduct = SYN_PID,
    .bcdDevice = SYN_BCD,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

uint8_t const *tud_descriptor_device_cb(void)
{
    return (uint8_t const *)&device_descriptor;
}

#define CAPTURE_DESC_LEN (TUD_AUDIO_DESC_IAD_LEN + TUD_AUDIO_DESC_STD_AC_LEN + \
    TUD_AUDIO_DESC_CS_AC_LEN + TUD_AUDIO_DESC_CLK_SRC_LEN + \
    TUD_AUDIO_DESC_INPUT_TERM_LEN + TUD_AUDIO_DESC_OUTPUT_TERM_LEN + \
    2 * TUD_AUDIO_DESC_STD_AS_INT_LEN + TUD_AUDIO_DESC_CS_AS_INT_LEN + \
    TUD_AUDIO_DESC_TYPE_I_FORMAT_LEN + TUD_AUDIO_DESC_STD_AS_ISO_EP_LEN + \
    TUD_AUDIO_DESC_CS_AS_ISO_EP_LEN)

static const uint8_t configuration_descriptor[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_COUNT, 0,
        TUD_CONFIG_DESC_LEN + CAPTURE_DESC_LEN, 0x00, 100),
    TUD_AUDIO_DESC_IAD(ITF_AUDIO_CONTROL, 2, 0),
    TUD_AUDIO_DESC_STD_AC(ITF_AUDIO_CONTROL, 0, 4),
    TUD_AUDIO_DESC_CS_AC(0x0200, AUDIO_FUNC_MICROPHONE,
        TUD_AUDIO_DESC_CLK_SRC_LEN + TUD_AUDIO_DESC_INPUT_TERM_LEN + TUD_AUDIO_DESC_OUTPUT_TERM_LEN, 0),
    TUD_AUDIO_DESC_CLK_SRC(UAC_CLOCK_ID, AUDIO_CLOCK_SOURCE_ATT_INT_FIX_CLK,
        (AUDIO_CTRL_R << AUDIO_CLOCK_SOURCE_CTRL_CLK_FRQ_POS) |
        (AUDIO_CTRL_R << AUDIO_CLOCK_SOURCE_CTRL_CLK_VAL_POS), 0, 0),
    TUD_AUDIO_DESC_INPUT_TERM(UAC_MIC_INPUT_ID, AUDIO_TERM_TYPE_IN_GENERIC_MIC,
        0, UAC_CLOCK_ID, 2, AUDIO_CHANNEL_CONFIG_FRONT_LEFT | AUDIO_CHANNEL_CONFIG_FRONT_RIGHT,
        0, AUDIO_CTRL_NONE, 0),
    TUD_AUDIO_DESC_OUTPUT_TERM(UAC_USB_OUTPUT_ID, AUDIO_TERM_TYPE_USB_STREAMING,
        0, UAC_MIC_INPUT_ID, UAC_CLOCK_ID, 0, 0),
    TUD_AUDIO_DESC_STD_AS_INT(ITF_AUDIO_CAPTURE, 0, 0, 5),
    TUD_AUDIO_DESC_STD_AS_INT(ITF_AUDIO_CAPTURE, 1, 1, 5),
    TUD_AUDIO_DESC_CS_AS_INT(UAC_USB_OUTPUT_ID, AUDIO_CTRL_NONE, AUDIO_FORMAT_TYPE_I,
        AUDIO_DATA_FORMAT_TYPE_I_PCM, 2,
        AUDIO_CHANNEL_CONFIG_FRONT_LEFT | AUDIO_CHANNEL_CONFIG_FRONT_RIGHT, 0),
    TUD_AUDIO_DESC_TYPE_I_FORMAT(2, 16),
    TUD_AUDIO_DESC_STD_AS_ISO_EP(EP_AUDIO_CAPTURE,
        (TUSB_XFER_ISOCHRONOUS | TUSB_ISO_EP_ATT_ASYNCHRONOUS | TUSB_ISO_EP_ATT_DATA),
        CFG_TUD_AUDIO_FUNC_1_FORMAT_1_EP_SZ_IN, 1),
    TUD_AUDIO_DESC_CS_AS_ISO_EP(AUDIO_CS_AS_ISO_DATA_EP_ATT_NON_MAX_PACKETS_OK,
        AUDIO_CTRL_NONE, AUDIO_CS_AS_ISO_DATA_EP_LOCK_DELAY_UNIT_UNDEFINED, 0),
};

_Static_assert(sizeof(configuration_descriptor) == TUD_CONFIG_DESC_LEN + CAPTURE_DESC_LEN,
    "capture-only descriptor length mismatch");

uint8_t const *tud_descriptor_configuration_cb(uint8_t index)
{
    (void)index;
    return configuration_descriptor;
}

static char serial_number[13];
static bool serial_ready;
static uint16_t string_descriptor[64];
static const char *string_table[] = {
    "", "USBaudio-ESP32S3", "SYN-PHY-001 Arcing Toaster r3", NULL,
    "Audio control", "Stereo capture",
};

static void ensure_serial(void)
{
    if (serial_ready) {
        return;
    }
    uint8_t mac[6] = {0};
    if (esp_read_mac(mac, ESP_MAC_WIFI_STA) == ESP_OK) {
        (void)snprintf(serial_number, sizeof(serial_number), "%02X%02X%02X%02X%02X%02X",
            mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    } else {
        memcpy(serial_number, "SYNPHY000001", 13);
    }
    string_table[3] = serial_number;
    serial_ready = true;
}

uint16_t const *tud_descriptor_string_cb(uint8_t index, uint16_t langid)
{
    (void)langid;
    if (index == 0) {
        string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | 4);
        string_descriptor[1] = 0x0409;
        return string_descriptor;
    }
    if (index >= (sizeof(string_table) / sizeof(string_table[0]))) {
        return NULL;
    }
    if (index == 3) {
        ensure_serial();
    }
    const char *text = string_table[index];
    if (text == NULL) {
        return NULL;
    }
    size_t n = strlen(text);
    if (n > 63) {
        n = 63;
    }
    for (size_t i = 0; i < n; ++i) {
        string_descriptor[1 + i] = (uint8_t)text[i];
    }
    string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * n + 2));
    return string_descriptor;
}
