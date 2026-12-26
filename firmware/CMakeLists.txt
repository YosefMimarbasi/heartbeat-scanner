# Heartbeat scanner firmware (ESP32-S3, ESP-IDF 5.3). Build: idf.py build   or   pio run
cmake_minimum_required(VERSION 3.16)

# QEMU simulator build (PlatformIO env "qemu" passes -DQEMU_BUILD=1). The hardware env never takes these branches.
if(QEMU_BUILD)
  set(SDKCONFIG_DEFAULTS "sdkconfig.defaults;sdkconfig.qemu.defaults")
  set(DEPENDENCIES_LOCK "dependencies.qemu.lock")
  list(APPEND EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/sim/components")
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)

if(QEMU_BUILD)
  idf_build_set_property(COMPILE_OPTIONS "-DBOARD_QEMU=1" APPEND)
  # QEMU's ESP32-S3 has no I2C controller: every i2c_master_* call goes through sim/components/qemu_shim.
  foreach(fn i2c_new_master_bus i2c_del_master_bus i2c_master_bus_add_device i2c_master_bus_rm_device
             i2c_master_transmit i2c_master_receive i2c_master_transmit_receive i2c_master_probe)
    idf_build_set_property(LINK_OPTIONS "-Wl,--wrap=${fn}" APPEND)
  endforeach()
endif()

project(heartbeat_scanner)

if(QEMU_BUILD)   # board.c includes qemu_shim.h under BOARD_QEMU; the board component itself stays unchanged
  idf_component_get_property(board_lib board COMPONENT_LIB)
  target_link_libraries(${board_lib} PRIVATE idf::qemu_shim)
endif()
