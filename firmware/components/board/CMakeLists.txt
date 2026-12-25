idf_component_register(SRCS "board.c" "ch422g.c"
                       INCLUDE_DIRS "."
                       REQUIRES driver esp_lcd esp_timer esp_driver_i2c
                       PRIV_REQUIRES esp_lcd_touch_gt911 lvgl)
