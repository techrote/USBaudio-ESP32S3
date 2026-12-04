idf_component_register(SRCS "main.cpp" INCLUDE_DIRS "../../src" REQUIRES esp_timer heap esp_system)
set_source_files_properties(main.cpp PROPERTIES COMPILE_OPTIONS "-ffp-contract=off;-Wall;-Wextra;-Wpedantic")
