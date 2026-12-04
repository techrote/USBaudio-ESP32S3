// Host-only adapter test doubles. No USB implementation or hardware access.
#pragma once
#include <cstdint>
#include <cstddef>
#include <cstdlib>
#define CONFIG_UAC_SAMPLE_RATE 48000
#define CONFIG_UAC_BIT_RESOLUTION 16
#define CONFIG_UAC_SPEAKER_CHANNEL_NUM 2
#define CONFIG_UAC_MIC_CHANNEL_NUM 2
using esp_err_t=int;
constexpr esp_err_t ESP_OK=0,ESP_FAIL=-1;
#define ESP_ERROR_CHECK(x) do{if((x)!=ESP_OK)std::abort();}while(0)
#define ESP_LOGI(...) ((void)0)
using portMUX_TYPE=int;
#define portMUX_INITIALIZER_UNLOCKED 0
inline void portENTER_CRITICAL(portMUX_TYPE*){}
inline void portEXIT_CRITICAL(portMUX_TYPE*){}
constexpr int pdPASS=1;
inline int xTaskCreate(void(*)(void*),const char*,unsigned,void*,unsigned,void*){return pdPASS;}
inline void vTaskDelay(unsigned){}
inline unsigned pdMS_TO_TICKS(unsigned v){return v;}
inline void (*fake_timer_hook)()=nullptr;
inline int64_t esp_timer_get_time(){static int64_t ticks=0;if(fake_timer_hook)fake_timer_hook();return ++ticks*10;}
struct tusb_control_request_t{uint16_t wIndex=0,wValue=0;};
inline uint8_t tu_u16_low(uint16_t x){return uint8_t(x);}
inline uint16_t tu_le16toh(uint16_t x){return x;}
enum hid_report_type_t{HID_REPORT_TYPE_INPUT=1,HID_REPORT_TYPE_OUTPUT=2,HID_REPORT_TYPE_FEATURE=3};
inline bool tud_hid_ready(){return false;}
inline bool tud_hid_report(uint8_t,const void*,size_t){return true;}
struct uac_device_config_t{
    esp_err_t(*output_cb)(uint8_t*,size_t,void*)=nullptr;
    esp_err_t(*input_cb)(uint8_t*,size_t,size_t*,void*)=nullptr;
    void(*set_mute_cb)(uint32_t,void*)=nullptr;
    void(*set_volume_cb)(uint32_t,void*)=nullptr;
    int spk_itf_num=0,mic_itf_num=0;
};
inline esp_err_t uac_device_init(uac_device_config_t*){return ESP_OK;}
