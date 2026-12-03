#ifndef TTS_ADAPTER_MOCKS_H
#define TTS_ADAPTER_MOCKS_H
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define ESP_OK 0
#define ESP_FAIL 1
#define ESP_ERR_NO_MEM 2
#define ESP_ERROR_CHECK(x) assert((x)==ESP_OK)
#define ESP_LOGI(...) ((void)0)
#define MALLOC_CAP_8BIT 1
#define USB_PHY_CTRL_OTG 1
#define USB_OTG_MODE_DEVICE 1
#define USB_PHY_TARGET_INT 1
#define TUSB_ROLE_DEVICE 1
#define TUSB_SPEED_FULL 1
#define AUDIO_CS_REQ_CUR 1
#define AUDIO_CS_REQ_RANGE 2
#define pdPASS 1
#define pdMS_TO_TICKS(x) (x)
typedef void *TaskHandle_t;
typedef void *usb_phy_handle_t;
typedef struct { int controller, otg_mode, target; } usb_phy_config_t;
typedef struct { int role, speed; } tusb_rhport_init_t;
typedef struct { uint16_t wIndex,wValue,wLength; uint8_t bRequest; } tusb_control_request_t;
static inline uint16_t tu_le16toh(uint16_t v){return v;}
static inline int usb_new_phy(const usb_phy_config_t *c, usb_phy_handle_t *p){(void)c;*p=NULL;return ESP_OK;}
static inline bool tusb_init(int port,const tusb_rhport_init_t *i){(void)port;(void)i;return true;}
static inline int xTaskCreatePinnedToCore(void (*f)(void*),const char*n,unsigned st,void*a,unsigned pr,TaskHandle_t*h,int core){(void)f;(void)n;(void)st;(void)a;(void)pr;(void)core;*h=NULL;return pdPASS;}
static inline void vTaskDelay(unsigned ticks){(void)ticks;}
static inline unsigned uxTaskGetStackHighWaterMark(TaskHandle_t h){(void)h;return 1024u;}
static inline size_t heap_caps_get_free_size(unsigned c){(void)c;return 100000u;}
static inline size_t heap_caps_get_largest_free_block(unsigned c){(void)c;return 50000u;}
static int64_t tts_test_timer_us;
static void (*tts_test_timer_hook)(void);
static unsigned tts_test_timer_hook_countdown;
static inline int64_t esp_timer_get_time(void){int64_t now=++tts_test_timer_us;if(tts_test_timer_hook&&tts_test_timer_hook_countdown&&!--tts_test_timer_hook_countdown){void(*hook)(void)=tts_test_timer_hook;tts_test_timer_hook=NULL;hook();}return now;}
static inline bool tud_audio_buffer_and_schedule_control_xfer(uint8_t p,const tusb_control_request_t*r,const void*d,uint16_t n){(void)p;(void)r;(void)d;(void)n;return true;}
uint16_t tud_audio_write(const void *data,uint16_t size);
void tud_cdc_read_flush(void);
bool tud_cdc_write_clear(void);
bool tud_cdc_connected(void);
uint32_t tud_cdc_write_available(void);
uint32_t tud_cdc_write(const void *data,uint32_t size);
uint32_t tud_cdc_write_flush(void);
uint32_t tud_cdc_available(void);
int32_t tud_cdc_read_char(void);
static inline void tud_task(void){}
#endif
