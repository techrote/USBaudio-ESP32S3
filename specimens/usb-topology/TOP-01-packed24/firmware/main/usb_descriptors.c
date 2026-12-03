#include <stdbool.h>
#include <string.h>

#include "tusb.h"
#include "uac_descriptors.h"
#include "usb_descriptors.h"

#define TOP01_USB_VID 0x303A
#define TOP01_USB_PID 0x80A1
#define TOP01_USB_BCD 0x0100

static const tusb_desc_device_t s_desc_device = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC,
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = TOP01_USB_VID,
    .idProduct = TOP01_USB_PID,
    .bcdDevice = TOP01_USB_BCD,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 0,
    .bNumConfigurations = 1,
};

uint8_t const *tud_descriptor_device_cb(void)
{
    return (uint8_t const *)&s_desc_device;
}

#define TOP01_CONFIG_TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_AUDIO_DEVICE_DESC_LEN)

static const uint8_t s_desc_configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, TOP01_ITF_TOTAL, 0, TOP01_CONFIG_TOTAL_LEN, 0x00, 100),
    TUD_AUDIO_DESCRIPTOR(TOP01_ITF_AUDIO_CONTROL, 4,
                         TOP01_EPNUM_AUDIO_OUT, TOP01_EPNUM_AUDIO_IN,
                         TOP01_EPNUM_AUDIO_FB),
};

uint8_t const *tud_descriptor_configuration_cb(uint8_t index)
{
    (void)index;
    return s_desc_configuration;
}

static const char *s_strings[] = {
    "",
    "techrote",
    "TOP-01 Packed 24 Audio",
    NULL,
    "Audio control",
    "Playback",
    "Recording",
};

static uint16_t s_string_descriptor[64];

uint16_t const *tud_descriptor_string_cb(uint8_t index, uint16_t langid)
{
    (void)langid;
    if (index == 0) {
        s_string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | 4);
        s_string_descriptor[1] = 0x0409;
        return s_string_descriptor;
    }
    if (index >= (sizeof(s_strings) / sizeof(s_strings[0])) || s_strings[index] == NULL) {
        return NULL;
    }
    const size_t chars = strlen(s_strings[index]) > 63 ? 63 : strlen(s_strings[index]);
    for (size_t i = 0; i < chars; ++i) {
        s_string_descriptor[i + 1] = (uint8_t)s_strings[index][i];
    }
    s_string_descriptor[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * chars + 2));
    return s_string_descriptor;
}

