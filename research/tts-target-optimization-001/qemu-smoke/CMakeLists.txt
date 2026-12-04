cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(tts_qemu_render_smoke)

find_package(Git REQUIRED)
execute_process(
    COMMAND "${GIT_EXECUTABLE}" -C "$ENV{IDF_PATH}" rev-parse HEAD
    OUTPUT_VARIABLE TTS_IDF_COMMIT
    OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE TTS_IDF_GIT_RESULT
)
if(NOT TTS_IDF_GIT_RESULT EQUAL 0 OR NOT TTS_IDF_COMMIT STREQUAL "880a203ae603d08a94d06aa01e0d6761958e5e9e")
    message(FATAL_ERROR "IDF_PATH must be the pinned ESP-IDF v5.5.6 commit 880a203ae603d08a94d06aa01e0d6761958e5e9e")
endif()
