# Compiles the shared radar model and LVGL UI straight from display/ (the same files the browser simulator uses).
# Nothing is copied; the sources are referenced by relative path. Device build: UI_SIM / RADAR_SIM are NOT defined,
# so radar.c starts with the simulator off and only reads real sensor bytes.
set(DISPLAY_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../display")
get_filename_component(DISPLAY_DIR "${DISPLAY_DIR}" ABSOLUTE)

file(GLOB MODEL_SRCS "${DISPLAY_DIR}/model/*.c")
file(GLOB UI_SRCS    "${DISPLAY_DIR}/ui/*.c")
file(GLOB FONT_SRCS  "${DISPLAY_DIR}/ui/fonts/*.c")
file(GLOB ASSET_SRCS "${DISPLAY_DIR}/ui/assets/*.c")
# ui_stubs.c only holds weak fallbacks for a half-built UI; scope.c and hud.c define the real functions.
list(FILTER UI_SRCS EXCLUDE REGEX "ui_stubs\\.c$")

idf_component_register(
    SRCS ${MODEL_SRCS} ${UI_SRCS} ${FONT_SRCS} ${ASSET_SRCS}
    INCLUDE_DIRS "${DISPLAY_DIR}/model" "${DISPLAY_DIR}/ui" "${DISPLAY_DIR}/ui/fonts" "${DISPLAY_DIR}/ui/assets"
    REQUIRES lvgl)

# Large generated font/image tables are fine; silence warnings that only come from generated code.
target_compile_options(${COMPONENT_LIB} PRIVATE -Wno-unused-const-variable)
