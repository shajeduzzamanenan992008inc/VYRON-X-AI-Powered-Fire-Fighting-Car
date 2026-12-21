cmake_minimum_required(VERSION 3.16)

# VYRON-X ESP-IDF voice/MCP application.
# Build with ESP-IDF 5.x:  idf.py set-target esp32s3 && idf.py build
# This build path is isolated from the Arduino sketch in VYRON_X_Fire_Fighting_Car.
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(vyron_x_voice_mcp)
