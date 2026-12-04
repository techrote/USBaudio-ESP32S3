cmake_minimum_required(VERSION 3.16)

if(DEFINED TTS_USE_Q15_TANH)
    set(TTS_TARGET_Q15_SELECTION "${TTS_USE_Q15_TANH}")
elseif(DEFINED ENV{TTS_USE_Q15_TANH})
    set(TTS_TARGET_Q15_SELECTION "$ENV{TTS_USE_Q15_TANH}")
else()
    set(TTS_TARGET_Q15_SELECTION OFF)
endif()

if(TTS_TARGET_Q15_SELECTION)
    set(TTS_TARGET_PROJECT_NAME tts_target_optimization_q15)
else()
    set(TTS_TARGET_PROJECT_NAME tts_target_optimization_float)
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(${TTS_TARGET_PROJECT_NAME})
