set(PROTOCOL_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../protocol")
idf_component_register(SRCS "worker_main.c" "${PROTOCOL_DIR}/clu05_protocol.c"
                       INCLUDE_DIRS "." "${PROTOCOL_DIR}"
                       REQUIRES esp_tinyusb esp_timer)
