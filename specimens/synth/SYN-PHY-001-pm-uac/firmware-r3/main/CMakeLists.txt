idf_component_register(
    SRCS "app_main.c" "usb_descriptors.c"
    INCLUDE_DIRS "."
    REQUIRES usb_device_uac espressif__tinyusb esp_timer
)
if(CONFIG_SYN_R3_DIAGNOSTIC_SEQUENCE)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE SYN_R3_DIAGNOSTIC_SEQUENCE=1)
endif()
idf_component_set_property(main WHOLE_ARCHIVE ON)

set(UAC_COMPONENT_ROOT "${CMAKE_CURRENT_LIST_DIR}/../managed_components/espressif__usb_device_uac")
set(TINYUSB_COMPONENT_ROOT "${CMAKE_CURRENT_LIST_DIR}/../managed_components/espressif__tinyusb")
target_include_directories(${COMPONENT_LIB} PRIVATE
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

# TinyUSB and the Espressif UAC adapter both resolve their config from this specimen.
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
