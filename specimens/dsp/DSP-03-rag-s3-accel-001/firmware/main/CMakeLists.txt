idf_component_register(SRCS "../../qualify.cpp" INCLUDE_DIRS "../.." REQUIRES esp-dsp esp_timer esp_system heap esp_hw_support)
target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_17)
target_compile_options(${COMPONENT_LIB} PRIVATE -O3 -ffp-contract=off -Wall -Wextra)
