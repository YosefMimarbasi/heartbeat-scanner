idf_component_register(
    SRCS "sensors.c" "sc16is750.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_driver_i2c esp_driver_uart freertos log
)
