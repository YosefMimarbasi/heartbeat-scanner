# Heartbeat scanner firmware (ESP32-S3, ESP-IDF 5.3). Build: idf.py build   or   pio run
cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(heartbeat_scanner)
