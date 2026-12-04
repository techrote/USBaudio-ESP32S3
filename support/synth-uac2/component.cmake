# Opt-in transport adapter. No synthesis internals live here.
set(ADAPTER_ROOT "${CMAKE_CURRENT_LIST_DIR}")
idf_component_register(
    SRCS "${ADAPTER_ROOT}/main.c" "${ADAPTER_ROOT}/usb_descriptors.c"
         "${ADAPTER_ROOT}/audio_queue.c" "${ADAPTER_ROOT}/control.c"
         "${CMAKE_CURRENT_SOURCE_DIR}/../../synth.c"
    INCLUDE_DIRS "${ADAPTER_ROOT}" "${CMAKE_CURRENT_SOURCE_DIR}/../.."
    REQUIRES espressif__tinyusb usb esp_timer esp_hw_support
)
idf_component_set_property(main WHOLE_ARCHIVE ON)
target_compile_definitions(${COMPONENT_LIB} PRIVATE SYNTH_PRODUCT="${SYNTH_PRODUCT}" SYNTH_USB_PID=${SYNTH_PID})
target_compile_options(${COMPONENT_LIB} PRIVATE -ffp-contract=off -Wall -Wextra)
idf_component_get_property(TUSB_LIB espressif__tinyusb COMPONENT_LIB)
target_include_directories(${TUSB_LIB} BEFORE PUBLIC "${ADAPTER_ROOT}")
