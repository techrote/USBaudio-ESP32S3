if(NOT DEFINED TTS_REFERENCE_ROOT AND DEFINED ENV{TTS_REFERENCE_ROOT})
    set(TTS_REFERENCE_ROOT "$ENV{TTS_REFERENCE_ROOT}")
endif()
if(NOT DEFINED TTS_ENGINE AND DEFINED ENV{TTS_ENGINE})
    set(TTS_ENGINE "$ENV{TTS_ENGINE}")
endif()
if(NOT DEFINED TTS_USE_Q15_TANH AND DEFINED ENV{TTS_USE_Q15_TANH})
    set(TTS_USE_Q15_TANH "$ENV{TTS_USE_Q15_TANH}")
endif()

if(NOT DEFINED TTS_REFERENCE_ROOT OR NOT IS_DIRECTORY "${TTS_REFERENCE_ROOT}")
    message(FATAL_ERROR "TTS_REFERENCE_ROOT must point to the clean pinned PR #30 checkout")
endif()
if(NOT DEFINED TTS_ENGINE)
    message(FATAL_ERROR "TTS_ENGINE must be microvox or lpc-speak")
endif()
if(NOT DEFINED TTS_USE_Q15_TANH)
    set(TTS_USE_Q15_TANH OFF)
endif()

get_filename_component(TTS_REFERENCE_ROOT "${TTS_REFERENCE_ROOT}" REALPATH)
find_package(Git REQUIRED)
execute_process(
    COMMAND "${GIT_EXECUTABLE}" -C "${TTS_REFERENCE_ROOT}" rev-parse HEAD
    OUTPUT_VARIABLE TTS_REFERENCE_COMMIT
    OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE TTS_REFERENCE_GIT_RESULT
)
if(NOT TTS_REFERENCE_GIT_RESULT EQUAL 0 OR NOT TTS_REFERENCE_COMMIT STREQUAL "56f01b9a0a1a11b73469cc58bc196d736e70adf3")
    message(FATAL_ERROR "TTS_REFERENCE_ROOT must be PR #30 commit 56f01b9a0a1a11b73469cc58bc196d736e70adf3")
endif()
execute_process(
    COMMAND "${GIT_EXECUTABLE}" -C "${TTS_REFERENCE_ROOT}" status --porcelain
    OUTPUT_VARIABLE TTS_REFERENCE_STATUS
    OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE TTS_REFERENCE_STATUS_RESULT
)
if(NOT TTS_REFERENCE_STATUS_RESULT EQUAL 0 OR NOT TTS_REFERENCE_STATUS STREQUAL "")
    message(FATAL_ERROR "TTS_REFERENCE_ROOT must be a clean PR #30 checkout")
endif()

if(TTS_ENGINE STREQUAL "microvox")
    set(TTS_PRODUCT "TTS-01 MICROVOX")
    set(TTS_PID 0x80c1)
    set(TTS_ENGINE_SOURCE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-01-microvox/microvox.c")
    set(TTS_ENGINE_INCLUDE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-01-microvox")
    set(TTS_BINDING_SOURCE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-01-microvox/firmware/main/engine_binding.c")
elseif(TTS_ENGINE STREQUAL "lpc-speak")
    set(TTS_PRODUCT "TTS-02 LPC-SPEAK")
    set(TTS_PID 0x80c2)
    set(TTS_ENGINE_SOURCE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-02-lpc-speak/lpc_speak.c")
    set(TTS_ENGINE_INCLUDE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-02-lpc-speak")
    set(TTS_BINDING_SOURCE "${TTS_REFERENCE_ROOT}/specimens/tts/TTS-02-lpc-speak/firmware/main/engine_binding.c")
else()
    message(FATAL_ERROR "Unsupported TTS_ENGINE='${TTS_ENGINE}'")
endif()

foreach(required_file IN ITEMS "${TTS_ENGINE_SOURCE}" "${TTS_BINDING_SOURCE}")
    if(NOT EXISTS "${required_file}")
        message(FATAL_ERROR "Pinned TTS input is missing: ${required_file}")
    endif()
endforeach()

file(TO_CMAKE_PATH "${TTS_BINDING_SOURCE}" TTS_BINDING_SOURCE_CMAKE)
configure_file(
    "${CMAKE_CURRENT_LIST_DIR}/engine_binding_path.h.in"
    "${CMAKE_CURRENT_BINARY_DIR}/engine_binding_path.h"
    @ONLY
)

include("${TTS_REFERENCE_ROOT}/support/tts-uac-cdc/component.cmake")
if(NOT CMAKE_SCRIPT_MODE_FILE)
    target_include_directories(${COMPONENT_LIB} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")

    # The pinned reference checkout is outside the ESP-IDF project root, so
    # IDF's project/component prefix maps do not normalize its __FILE__ values.
    # Keep useful relative source identity while removing the checkout path.
    file(TO_CMAKE_PATH "${TTS_REFERENCE_ROOT}" TTS_REFERENCE_ROOT_CMAKE)
    target_compile_options(${COMPONENT_LIB} PRIVATE
        "-ffile-prefix-map=${TTS_REFERENCE_ROOT_CMAKE}=/PR30_REFERENCE"
    )

    if(TTS_USE_Q15_TANH)
        get_filename_component(TTS_RESEARCH_ROOT "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
        file(TO_CMAKE_PATH "${TTS_RESEARCH_ROOT}" TTS_RESEARCH_ROOT_CMAKE)
        target_compile_options(${COMPONENT_LIB} PRIVATE
            "-ffile-prefix-map=${TTS_RESEARCH_ROOT_CMAKE}=/TTS_RESEARCH"
        )
        set(TTS_Q15_SOURCE "${TTS_RESEARCH_ROOT}/tanh_q15.c")
        if(NOT EXISTS "${TTS_Q15_SOURCE}")
            message(FATAL_ERROR "Q15 tanh source is missing: ${TTS_Q15_SOURCE}")
        endif()
        target_sources(${COMPONENT_LIB} PRIVATE "${TTS_Q15_SOURCE}")
        target_compile_options(${COMPONENT_LIB} PRIVATE -fno-builtin-tanhf)
        target_link_options(${COMPONENT_LIB} INTERFACE "LINKER:--wrap=tanhf")
    endif()
endif()
