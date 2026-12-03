idf_component_register(
    SRCS "main.c" "usb_descriptors.c" "top01_audio_core.c"
    INCLUDE_DIRS "."
    REQUIRES usb_device_uac espressif__tinyusb esp_timer
)
idf_component_set_property(main WHOLE_ARCHIVE ON)

set(UAC_COMPONENT_ROOT "${CMAKE_CURRENT_LIST_DIR}/../managed_components/espressif__usb_device_uac")
target_include_directories(${COMPONENT_LIB} PRIVATE
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

# TinyUSB and the UAC adapter must use this specimen's descriptor/configuration
# headers. The component is in AS_PART mode, so it does not install defaults.
idf_component_get_property(TINYUSB_COMPONENT_LIB espressif__tinyusb COMPONENT_LIB)
target_include_directories(${TINYUSB_COMPONENT_LIB} BEFORE PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}"
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)
idf_component_get_property(UAC_COMPONENT_LIB espressif__usb_device_uac COMPONENT_LIB)
target_include_directories(${UAC_COMPONENT_LIB} BEFORE PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}"
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)
