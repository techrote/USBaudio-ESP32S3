if(NOT DEFINED TTS_ENGINE_SOURCE)
  message(FATAL_ERROR "TTS_ENGINE_SOURCE must identify the specimen synthesis core")
endif()
if(NOT DEFINED TTS_PRODUCT OR NOT DEFINED TTS_PID)
  message(FATAL_ERROR "TTS_PRODUCT and TTS_PID must be set by the specimen")
endif()
set(ADAPTER_ROOT "${CMAKE_CURRENT_LIST_DIR}")
set(FRONTEND_ROOT "${ADAPTER_ROOT}/../tts-frontend")
idf_component_register(
  SRCS "${ADAPTER_ROOT}/adapter.c" "${ADAPTER_ROOT}/audio_queue.c" "${ADAPTER_ROOT}/transport_core.c"
       "${ADAPTER_ROOT}/usb_descriptors.c" "${FRONTEND_ROOT}/tts_frontend.c" "${TTS_ENGINE_SOURCE}"
       "${CMAKE_CURRENT_SOURCE_DIR}/engine_binding.c"
  INCLUDE_DIRS "${ADAPTER_ROOT}" "${FRONTEND_ROOT}" "${TTS_ENGINE_INCLUDE}" "${CMAKE_CURRENT_SOURCE_DIR}"
  REQUIRES espressif__tinyusb usb esp_timer esp_hw_support heap
)
idf_component_set_property(main WHOLE_ARCHIVE ON)
target_compile_definitions(${COMPONENT_LIB} PRIVATE TTS_PRODUCT="${TTS_PRODUCT}" TTS_USB_PID=${TTS_PID})
if(TTS_ENGINE_CONTROL)
  target_compile_definitions(${COMPONENT_LIB} PRIVATE TTS_ENGINE_CONTROL=1)
endif()
target_compile_options(${COMPONENT_LIB} PRIVATE -ffp-contract=off -Wall -Wextra)
idf_component_get_property(TUSB_LIB espressif__tinyusb COMPONENT_LIB)
target_include_directories(${TUSB_LIB} BEFORE PUBLIC "${ADAPTER_ROOT}")
