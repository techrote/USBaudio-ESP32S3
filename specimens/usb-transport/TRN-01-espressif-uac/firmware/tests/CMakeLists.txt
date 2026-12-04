cmake_minimum_required(VERSION 3.16)
project(trn01_audio_core_tests C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

get_filename_component(FIRMWARE_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
find_package(Threads REQUIRED)

add_executable(trn01_audio_core_test
    audio_core_test.c
    "${FIRMWARE_ROOT}/main/trn01_audio_core.c"
    "${FIRMWARE_ROOT}/main/trn01_dsp.c")
target_include_directories(trn01_audio_core_test PRIVATE "${FIRMWARE_ROOT}/main")
target_link_libraries(trn01_audio_core_test PRIVATE Threads::Threads)
add_executable(trn01_instrument_render_test
    instrument_render_test.c
    "${FIRMWARE_ROOT}/main/trn01_instrument_r1.c"
    "${FIRMWARE_ROOT}/main/trn01_instrument_r2.c"
    "${FIRMWARE_ROOT}/main/trn01_instrument_r3.c")
target_include_directories(trn01_instrument_render_test PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}/include"
    "${FIRMWARE_ROOT}/main")
add_executable(trn01_callback_metrics_test
    callback_metrics_test.c
    "${FIRMWARE_ROOT}/main/trn01_callback_metrics.c")
target_include_directories(trn01_callback_metrics_test PRIVATE "${FIRMWARE_ROOT}/main")
target_compile_definitions(trn01_callback_metrics_test PRIVATE
    CONFIG_TRN01_CALLBACK_METRICS=1
    CONFIG_TRN01_CALLBACK_INTERVAL_METRICS=1
    CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS=1)
if(NOT MSVC)
    target_compile_options(trn01_audio_core_test PRIVATE -Wall -Wextra -Werror)
    target_link_libraries(trn01_audio_core_test PRIVATE m)
    target_compile_options(trn01_instrument_render_test PRIVATE -Wall -Wextra -Werror)
    target_link_libraries(trn01_instrument_render_test PRIVATE m)
    target_compile_options(trn01_callback_metrics_test PRIVATE -Wall -Wextra -Werror)
endif()

# The callback-metrics regression suite uses assert() for its checks. Keep them
# enabled even when a caller configures CMake with a Release build type.
if(MSVC)
    target_compile_options(trn01_callback_metrics_test PRIVATE /UNDEBUG)
else()
    target_compile_options(trn01_callback_metrics_test PRIVATE -UNDEBUG)
endif()

enable_testing()
add_test(NAME audio_core COMMAND trn01_audio_core_test)
add_test(NAME instrument_renderers COMMAND trn01_instrument_render_test)
add_test(NAME callback_metrics COMMAND trn01_callback_metrics_test)
set_tests_properties(callback_metrics PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
