# Simulator-only glue for Espressif's QEMU (esp32s3 machine). Compiled only when the PlatformIO env "qemu"
# (-DQEMU_BUILD=1) is used; see firmware/CMakeLists.txt.
idf_component_register(SRCS "qemu_i2c_tunnel.c" "qemu_panel.c"
                       INCLUDE_DIRS "include"
                       REQUIRES driver esp_driver_i2c esp_driver_uart esp_lcd freertos log)
