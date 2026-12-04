cmake_minimum_required(VERSION 3.16)
project(clu05_direct_usb_rpc C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

add_library(clu05_protocol protocol/clu05_protocol.c)
target_include_directories(clu05_protocol PUBLIC protocol)

add_executable(clu05_protocol_tests tests/test_protocol.c)
target_link_libraries(clu05_protocol_tests PRIVATE clu05_protocol)
configure_file(tests/fixtures/clu05-v1-session.hex
               "${CMAKE_CURRENT_BINARY_DIR}/clu05-v1-session.hex" COPYONLY)

enable_testing()
add_test(NAME clu05_protocol_tests COMMAND clu05_protocol_tests)
get_filename_component(CLU05_REPOSITORY_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
add_test(NAME clu05_protocol_tests_from_repository_root COMMAND clu05_protocol_tests)
set_tests_properties(clu05_protocol_tests_from_repository_root
                     PROPERTIES WORKING_DIRECTORY "${CLU05_REPOSITORY_ROOT}")
