/* Public entry point of the radar UI (same code on the ESP32-S3 and in the simulator). */
#pragma once
#include "lvgl.h"

void ui_init(void);   /* builds the full-screen radar; call after radar_init() */
