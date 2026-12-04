idf_component_register(
  SRCS "app_main.cpp" "selected_graph.cpp" "../../../SYN-02A-phase-garden/synth.c"
  INCLUDE_DIRS "." "../../../SYN-02A-phase-garden"
  REQUIRES esp_timer freertos
)
target_compile_options(${COMPONENT_LIB} PRIVATE -ffp-contract=off -Wall -Wextra)
target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_17)
