/* UAC2 capture descriptor structure follows the repository's separately qualified
 * USB synth population adapter; this TTS lane adds a bounded CDC control function.
 * TinyUSB descriptor macros are MIT licensed by their upstream authors. */
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "tusb.h"
#include "esp_mac.h"
#ifndef TTS_PRODUCT
#define TTS_PRODUCT "ESP32-S3 TTS"
#endif
#ifndef TTS_USB_PID
#error "TTS_USB_PID must be supplied by the specimen"
#endif
static const tusb_desc_device_t desc_device={
 .bLength=18,.bDescriptorType=TUSB_DESC_DEVICE,.bcdUSB=0x0200,.bDeviceClass=TUSB_CLASS_MISC,
 .bDeviceSubClass=MISC_SUBCLASS_COMMON,.bDeviceProtocol=MISC_PROTOCOL_IAD,.bMaxPacketSize0=64,
 .idVendor=0x303A,.idProduct=TTS_USB_PID,.bcdDevice=0x0100,.iManufacturer=1,.iProduct=2,.iSerialNumber=3,.bNumConfigurations=1};
#define UAC_LEN CFG_TUD_AUDIO_FUNC_1_DESC_LEN
#define TOTAL_LEN (TUD_CONFIG_DESC_LEN+UAC_LEN+TUD_CDC_DESC_LEN)
static const uint8_t desc_configuration[]={
 TUD_CONFIG_DESCRIPTOR(1,4,0,TOTAL_LEN,0,100),
 TUD_AUDIO_DESC_IAD(0,2,4),
 TUD_AUDIO_DESC_STD_AC(0,0,4),
 TUD_AUDIO_DESC_CS_AC(0x0200,AUDIO_FUNC_OTHER,8+17+18+12,0),
 TUD_AUDIO_DESC_CLK_SRC(4,0x05,0x05,0,0),
 TUD_AUDIO_DESC_INPUT_TERM(1,AUDIO_TERM_TYPE_IN_GENERIC_MIC,0,4,2,0x00000003,0,0,0),
 TUD_AUDIO_DESC_FEATURE_UNIT_TWO_CHANNEL(2,1,0x0000000F,0,0,0),
 TUD_AUDIO_DESC_OUTPUT_TERM(3,AUDIO_TERM_TYPE_USB_STREAMING,0,2,4,0,0),
 TUD_AUDIO_DESC_STD_AS_INT(1,0,0,5),
 TUD_AUDIO_DESC_STD_AS_INT(1,1,1,5),
 TUD_AUDIO_DESC_CS_AS_INT(3,0,AUDIO_FORMAT_TYPE_I,AUDIO_DATA_FORMAT_TYPE_I_PCM,2,0x00000003,0),
 TUD_AUDIO_DESC_TYPE_I_FORMAT(2,16),
 TUD_AUDIO_DESC_STD_AS_ISO_EP(0x81,TUSB_XFER_ISOCHRONOUS|TUSB_ISO_EP_ATT_SYNCHRONOUS|TUSB_ISO_EP_ATT_DATA,192,1),
 TUD_AUDIO_DESC_CS_AS_ISO_EP(AUDIO_CS_AS_ISO_DATA_EP_ATT_NON_MAX_PACKETS_OK,0,0,0),
 TUD_CDC_DESCRIPTOR(2,7,0x82,8,0x03,0x83,64)
};
_Static_assert(sizeof(desc_configuration)==TOTAL_LEN,"configuration length");
uint8_t const*tud_descriptor_device_cb(void){return (const uint8_t*)&desc_device;}
uint8_t const*tud_descriptor_configuration_cb(uint8_t index){return index==0?desc_configuration:NULL;}
static char serial[13];static uint16_t string_buffer[64];
uint16_t const*tud_descriptor_string_cb(uint8_t index,uint16_t langid){(void)langid;if(index==0){string_buffer[0]=(TUSB_DESC_STRING<<8)|4;string_buffer[1]=0x0409;return string_buffer;}if(!serial[0]){uint8_t mac[6];if(esp_read_mac(mac,ESP_MAC_WIFI_STA)!=ESP_OK)return NULL;(void)snprintf(serial,sizeof(serial),"%02X%02X%02X%02X%02X%02X",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);}const char*strings[]={NULL,"USBaudio-ESP32S3",TTS_PRODUCT,serial,"Speech audio","Stereo speech capture","Reserved","Speech control"};if(index>=sizeof(strings)/sizeof(strings[0]))return NULL;size_t n=strlen(strings[index]);if(n>63)n=63;for(size_t i=0;i<n;++i)string_buffer[i+1]=(uint8_t)strings[index][i];string_buffer[0]=(uint16_t)((TUSB_DESC_STRING<<8)|(2*n+2));return string_buffer;}
