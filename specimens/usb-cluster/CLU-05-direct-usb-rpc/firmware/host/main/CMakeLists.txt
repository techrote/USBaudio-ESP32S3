set(PROTOCOL_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../protocol")
idf_component_register(SRCS "host_main.c" "${PROTOCOL_DIR}/clu05_protocol.c"
                       INCLUDE_DIRS "." "${PROTOCOL_DIR}"
                       REQUIRES usb esp_timer)
