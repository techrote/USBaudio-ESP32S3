/* Native fixtures replace external APIs only. Production adapter code, queues,
 * parser, transition logic and DSP-task locals execute unchanged. NOT hardware. */
#ifndef SYNTH_ADAPTER_NATIVE_STUBS_H
#define SYNTH_ADAPTER_NATIVE_STUBS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define CFG_TUD_MIDI 1
#define CONFIG_SYNTH_DEFAULT_PRESET 0
#define CONFIG_SYNTH_DEMO_SEED 20261128
#define pdMS_TO_TICKS(ms) (ms)
#define pdPASS 1
#define ESP_OK 0
#define ESP_FAIL -1
#define ESP_ERR_NO_MEM -2
#define ESP_ERROR_CHECK(x) ((void)(x))
#define ESP_LOGI(...) ((void)0)
#define USB_PHY_CTRL_OTG 1
#define USB_OTG_MODE_DEVICE 1
#define USB_PHY_TARGET_INT 1
#define TUSB_ROLE_DEVICE 1
#define TUSB_SPEED_FULL 1
typedef void *usb_phy_handle_t;
typedef struct {int controller,otg_mode,target;} usb_phy_config_t;
typedef struct {int role,speed;} tusb_rhport_init_t;
typedef struct {uint8_t bmRequestType,bRequest;uint16_t wValue,wIndex,wLength;} tusb_control_request_t;
static inline uint16_t tu_le16toh(uint16_t n) {return n;}
bool synth_adapter_test_tick(void);
bool synth_adapter_test_midi_tick(void);
void synth_adapter_test_before_events(uint32_t generation);
int64_t esp_timer_get_time(void);
void vTaskDelay(uint32_t ticks);
bool tud_midi_packet_read(uint8_t packet[4]);
uint16_t tud_audio_write(const void *data,uint16_t len);
bool tud_audio_buffer_and_schedule_control_xfer(uint8_t rhport,const tusb_control_request_t *r,const void *p,uint16_t n);
void tud_task(void);
int usb_new_phy(const usb_phy_config_t *config,usb_phy_handle_t *phy);
bool tusb_init(unsigned rhport,const tusb_rhport_init_t *config);
int xTaskCreatePinnedToCore(void (*entry)(void *),const char *name,unsigned stack,void *arg,unsigned priority,void *handle,unsigned core);
void synth_init(uint32_t seed);
unsigned synth_preset_count(void);
void synth_set_preset(unsigned preset);
void synth_demo_reset(uint32_t seed);
void synth_panic(void);
void synth_note_on(uint8_t note,uint8_t velocity);
void synth_note_off(uint8_t note);
void synth_control(uint8_t cc,uint8_t value);
void synth_render(float *output,size_t frames);
void synth_demo_render(float *output,size_t frames);
size_t synth_state_bytes(void);
#endif
