set(TRN01_INSTRUMENT_SOURCES)
if(CONFIG_TRN01_RENDER_SYN_R1)
    list(APPEND TRN01_INSTRUMENT_SOURCES "trn01_instrument_r1.c")
elseif(CONFIG_TRN01_RENDER_SYN_R2)
    list(APPEND TRN01_INSTRUMENT_SOURCES "trn01_instrument_r2.c")
elseif(CONFIG_TRN01_RENDER_SYN_R3)
    list(APPEND TRN01_INSTRUMENT_SOURCES "trn01_instrument_r3.c")
endif()

set(TRN01_METRICS_SOURCES)
if(CONFIG_TRN01_CALLBACK_METRICS OR CONFIG_TRN01_CALLBACK_INTERVAL_METRICS OR
   CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS)
    list(APPEND TRN01_METRICS_SOURCES "trn01_callback_metrics.c")
endif()

idf_component_register(
    SRCS "main.c" "usb_descriptors.c" "trn01_audio_core.c" "trn01_dsp.c"
         ${TRN01_INSTRUMENT_SOURCES} ${TRN01_METRICS_SOURCES}
    INCLUDE_DIRS "."
    REQUIRES usb_device_uac espressif__tinyusb esp_timer esp_hw_support
)
idf_component_set_property(main WHOLE_ARCHIVE ON)

set(UAC_COMPONENT_ROOT "${CMAKE_CURRENT_LIST_DIR}/../managed_components/espressif__usb_device_uac")
target_include_directories(${COMPONENT_LIB} PRIVATE
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

# TinyUSB resolves tusb_config.h while compiling its own component.
idf_component_get_property(TINYUSB_COMPONENT_LIB espressif__tinyusb COMPONENT_LIB)
target_include_directories(${TINYUSB_COMPONENT_LIB} BEFORE PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}"
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

# The UAC component also includes TinyUSB headers while compiling its adapter.
idf_component_get_property(UAC_COMPONENT_LIB espressif__usb_device_uac COMPONENT_LIB)
target_include_directories(${UAC_COMPONENT_LIB} BEFORE PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}"
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

# The optional caller-boundary patch reads CCOUNT in the managed UAC task.
# Expose ESP-IDF's inline cycle-counter API to that component when compiling it.
idf_component_get_property(ESP_HW_SUPPORT_COMPONENT_LIB esp_hw_support COMPONENT_LIB)
target_link_libraries(${UAC_COMPONENT_LIB} PRIVATE ${ESP_HW_SUPPORT_COMPONENT_LIB})
