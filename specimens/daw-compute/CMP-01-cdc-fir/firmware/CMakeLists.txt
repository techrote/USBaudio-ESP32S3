cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# Match the pinned ESP-IDF TinyUSB serial example and omit unused components.
idf_build_set_property(MINIMAL_BUILD ON)
project(cmp01_cdc_fir)
