idf_component_register(
    SRCS "app_main.c" "motor.c" "detent.c" "board.c" "settings.c" "net.c" "web.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES driver esp_driver_gpio esp_driver_i2c esp_driver_ledc esp_driver_gptimer esp_driver_usb_serial_jtag
                  esp_adc esp_timer esp_wifi esp_netif esp_event esp_http_server nvs_flash json
    EMBED_TXTFILES "page.html")

# WiFi details come from the .env file in the repo root. The header is generated in the build
# folder, and again whenever .env changes, so credentials never live in source files.
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    set(env_file "${CMAKE_CURRENT_LIST_DIR}/../../.env")
    if(NOT EXISTS "${env_file}")
        message(FATAL_ERROR "No .env in the repo root. Copy .env.example to .env and fill it in.")
    endif()
    idf_build_get_property(python PYTHON)
    set(secrets "${CMAKE_CURRENT_BINARY_DIR}/wifi_secrets.h")
    add_custom_command(OUTPUT "${secrets}"
        COMMAND ${python} "${CMAKE_CURRENT_LIST_DIR}/gen_secrets.py" "${env_file}" "${secrets}"
        DEPENDS "${env_file}" "${CMAKE_CURRENT_LIST_DIR}/gen_secrets.py" VERBATIM)
    add_custom_target(wifi_secrets DEPENDS "${secrets}")
    add_dependencies(${COMPONENT_LIB} wifi_secrets)
    target_include_directories(${COMPONENT_LIB} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
endif()
