idf_component_register(
    SRCS "main.cpp" "usb_descriptors.c"
    INCLUDE_DIRS "."
    REQUIRES usb_device_uac espressif__tinyusb esp_timer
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

target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_17)
# Observe lifecycle in this specimen without patching the pinned UAC component.
target_link_options(${COMPONENT_LIB} INTERFACE
    "-Wl,--wrap=tud_audio_set_itf_cb"
    "-Wl,--wrap=tud_audio_set_itf_close_EP_cb")
if(DEFINED FX_DEFAULT_PRESET)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE FX_DEFAULT_PRESET=${FX_DEFAULT_PRESET})
endif()
