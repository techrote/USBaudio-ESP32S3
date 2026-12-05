idf_component_register(
    SRCS "main.cpp" "usb_descriptors.c"
    INCLUDE_DIRS "." "../../"
    REQUIRES usb_device_uac espressif__tinyusb esp_timer
)

set(UAC_COMPONENT_ROOT "${CMAKE_CURRENT_LIST_DIR}/../managed_components/espressif__usb_device_uac")
target_include_directories(${COMPONENT_LIB} PRIVATE
    "${UAC_COMPONENT_ROOT}/tusb"
    "${UAC_COMPONENT_ROOT}/tusb_uac"
)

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

target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_17)
target_compile_options(${COMPONENT_LIB} PRIVATE -ffp-contract=off)

if(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE CONFIG_UTL01_QUEUE_DIAGNOSTICS=1)
endif()
