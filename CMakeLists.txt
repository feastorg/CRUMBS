cmake_minimum_required(VERSION 3.13)

project(CRUMBS
    VERSION 0.18.0
    LANGUAGES C
)

# -----------------------------------------------------------------------------
# Options
# -----------------------------------------------------------------------------

option(CRUMBS_ENABLE_LINUX_HAL "Enable Linux I2C HAL (requires linux-wire)" OFF)
option(CRUMBS_BUILD_EXAMPLES   "Build Linux example programs"               ON)
option(CRUMBS_ENABLE_TESTS     "Build and run the lightweight C tests"       ON)

# -----------------------------------------------------------------------------
# Global C settings
# -----------------------------------------------------------------------------

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

# -----------------------------------------------------------------------------
# Sources
# -----------------------------------------------------------------------------

set(CRUMBS_CORE_SOURCES
    src/core/crumbs_core.c
    src/core/crumbs_i2c_helpers.c
    src/crc/crumbs_crc.c
    src/crc/crc8_nibble.c
)

set(CRUMBS_LINUX_HAL_SOURCES
    src/hal/linux/crumbs_i2c_linux.c
)

set(CRUMBS_SOURCES ${CRUMBS_CORE_SOURCES})
if(CRUMBS_ENABLE_LINUX_HAL)
    list(APPEND CRUMBS_SOURCES ${CRUMBS_LINUX_HAL_SOURCES})
endif()

# -----------------------------------------------------------------------------
# Library target
# -----------------------------------------------------------------------------

add_library(crumbs STATIC ${CRUMBS_SOURCES})
add_library(crumbs::crumbs ALIAS crumbs)

target_include_directories(crumbs
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/src>
        $<INSTALL_INTERFACE:include/crumbs>
)

# -----------------------------------------------------------------------------
# Linux HAL dependency
# -----------------------------------------------------------------------------

if(CRUMBS_ENABLE_LINUX_HAL)
    if(NOT TARGET linux_wire::linux_wire)
        if(TARGET linux_wire)
            add_library(linux_wire::linux_wire INTERFACE IMPORTED)
            set_target_properties(linux_wire::linux_wire PROPERTIES
                INTERFACE_LINK_LIBRARIES linux_wire
            )
        else()
            find_package(linux_wire 0.1.3 CONFIG REQUIRED) # lw_probe, lw_set_target
        endif()
    endif()

    target_link_libraries(crumbs PUBLIC linux_wire::linux_wire)
endif()

# -----------------------------------------------------------------------------
# Examples (Linux only)
# -----------------------------------------------------------------------------

if(CRUMBS_BUILD_EXAMPLES AND CRUMBS_ENABLE_LINUX_HAL)
    add_executable(crumbs_simple_linux_controller
        examples/core_usage/linux/simple_controller/simple_linux_controller.c
    )
    target_link_libraries(crumbs_simple_linux_controller PRIVATE crumbs)

    add_executable(crumbs_mixed_bus_probe
        examples/core_usage/linux/mixed_bus_probe/main.c
    )
    target_link_libraries(crumbs_mixed_bus_probe PRIVATE crumbs)

    add_executable(crumbs_mixed_bus_lab_validation
        examples/core_usage/linux/mixed_bus_lab_validation/main.c
    )
    target_link_libraries(crumbs_mixed_bus_lab_validation PRIVATE crumbs)

    add_executable(crumbs_mock_controller
        examples/handlers_usage/linux/mock_controller/mock_controller.c
    )
    target_link_libraries(crumbs_mock_controller PRIVATE crumbs)
    target_include_directories(crumbs_mock_controller PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/handlers_usage
    )

    add_executable(crumbs_controller_discovery
        examples/families_usage/controller_discovery/main.c
    )
    target_link_libraries(crumbs_controller_discovery PRIVATE crumbs)
    target_include_directories(crumbs_controller_discovery PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/families_usage
    )

    add_executable(crumbs_controller_manual
        examples/families_usage/controller_manual/main.c
    )
    target_link_libraries(crumbs_controller_manual PRIVATE crumbs)
    target_include_directories(crumbs_controller_manual PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/families_usage/controller_manual
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/families_usage
    )
endif()

# -----------------------------------------------------------------------------
# Tests (hardware-independent)
# -----------------------------------------------------------------------------

if(CRUMBS_ENABLE_TESTS)
    enable_testing()

    # Writes tests/golden_vectors/vectors.json for the Python binding's
    # tests; CI regenerates it and fails on any difference.
    add_executable(crumbs_gen_vectors tests/golden_vectors/gen_vectors.c)
    target_link_libraries(crumbs_gen_vectors PRIVATE crumbs)

    add_executable(test_encode_decode tests/test_encode_decode.c)
    target_link_libraries(test_encode_decode PRIVATE crumbs)
    add_test(NAME encode_decode_test COMMAND test_encode_decode)

    add_executable(test_scan_fake tests/test_scan_fake.c)
    target_link_libraries(test_scan_fake PRIVATE crumbs)
    add_test(NAME scan_fake_test COMMAND test_scan_fake)

    add_executable(test_i2c_helpers tests/test_i2c_helpers.c)
    target_link_libraries(test_i2c_helpers PRIVATE crumbs)
    add_test(NAME i2c_helpers_test COMMAND test_i2c_helpers)

    add_executable(test_crc_failure tests/test_crc_failure.c)
    target_link_libraries(test_crc_failure PRIVATE crumbs)
    add_test(NAME crc_failure_test COMMAND test_crc_failure)

    add_executable(test_crc_kat tests/test_crc_kat.c)
    target_link_libraries(test_crc_kat PRIVATE crumbs)
    add_test(NAME crc_kat_test COMMAND test_crc_kat)

    add_executable(test_type_id tests/test_type_id.c)
    target_link_libraries(test_type_id PRIVATE crumbs)
    add_test(NAME type_id_test COMMAND test_type_id)

    add_executable(test_read_expect tests/test_read_expect.c)
    target_link_libraries(test_read_expect PRIVATE crumbs)
    add_test(NAME read_expect_test COMMAND test_read_expect)

    add_executable(test_handlers tests/test_handlers.c)
    target_link_libraries(test_handlers PRIVATE crumbs)
    add_test(NAME handlers_test COMMAND test_handlers)
    set_tests_properties(handlers_test PROPERTIES SKIP_RETURN_CODE 77)

    add_executable(test_msg_helpers tests/test_msg_helpers.c)
    target_link_libraries(test_msg_helpers PRIVATE crumbs)
    # Link math library on non-MSVC platforms (MSVC has it built-in)
    if(NOT MSVC)
        target_link_libraries(test_msg_helpers PRIVATE m)
    endif()
    add_test(NAME msg_helpers_test COMMAND test_msg_helpers)

    add_executable(test_context tests/test_context.c)
    target_link_libraries(test_context PRIVATE crumbs)
    add_test(NAME context_test COMMAND test_context)

    add_executable(test_peripheral_flow tests/test_peripheral_flow.c)
    target_link_libraries(test_peripheral_flow PRIVATE crumbs)
    add_test(NAME peripheral_flow_test COMMAND test_peripheral_flow)

    add_executable(test_version tests/test_version.c)
    target_link_libraries(test_version PRIVATE crumbs)
    add_test(NAME version_test COMMAND test_version)

    add_executable(test_set_reply tests/test_set_reply.c)
    target_link_libraries(test_set_reply PRIVATE crumbs)
    add_test(NAME set_reply_test COMMAND test_set_reply)

    add_executable(test_ack tests/test_ack.c)
    target_link_libraries(test_ack PRIVATE crumbs)
    add_test(NAME ack_test COMMAND test_ack)

    add_executable(test_reply_flow tests/test_reply_flow.c)
    target_link_libraries(test_reply_flow PRIVATE crumbs)
    add_test(NAME reply_flow_test COMMAND test_reply_flow)

    add_executable(test_reply_handler tests/test_reply_handler.c)
    target_link_libraries(test_reply_handler PRIVATE crumbs)
    add_test(NAME reply_handler_test COMMAND test_reply_handler)
    set_tests_properties(reply_handler_test PROPERTIES SKIP_RETURN_CODE 77)

    add_executable(test_ops_validation tests/test_ops_validation.c)
    target_link_libraries(test_ops_validation PRIVATE crumbs)
    target_include_directories(test_ops_validation PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/handlers_usage
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/families_usage/lhwit_family
    )
    add_test(NAME ops_validation_test COMMAND test_ops_validation)

    add_executable(test_padded_read tests/test_padded_read.c)
    target_link_libraries(test_padded_read PRIVATE crumbs)
    add_test(NAME padded_read_test COMMAND test_padded_read)

    add_executable(test_lhwit_roundtrip tests/test_lhwit_roundtrip.c)
    target_link_libraries(test_lhwit_roundtrip PRIVATE crumbs)
    target_include_directories(test_lhwit_roundtrip PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/examples/families_usage/lhwit_family
    )
    add_test(NAME lhwit_roundtrip_test COMMAND test_lhwit_roundtrip)

    add_executable(test_payload tests/test_payload.c)
    target_link_libraries(test_payload PRIVATE crumbs)
    add_test(NAME payload_test COMMAND test_payload)

    add_executable(test_common_macros tests/test_common_macros.c)
    target_link_libraries(test_common_macros PRIVATE crumbs)
    add_test(NAME common_macros_test COMMAND test_common_macros)

    # The compile-time checks in crumbs_ops.h: each source must fail to
    # compile with its own message. The targets are built only by their
    # tests, and a build that fails for any other reason fails the test.
    foreach(case size_mismatch too_large type_zero opcode_set_reply opcode_get_ack opcode_get_version opcode_too_large opcode_duplicate)
        add_library(compile_fail_${case} OBJECT EXCLUDE_FROM_ALL tests/compile_fail/${case}.c)
        target_include_directories(compile_fail_${case} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS tests/compile_fail/${case}.c)
        file(STRINGS tests/compile_fail/${case}.c compile_fail_${case}_line LIMIT_COUNT 1)
        if(NOT compile_fail_${case}_line MATCHES "^/\\* Must fail to compile with: (.+) \\*/$")
            message(FATAL_ERROR "tests/compile_fail/${case}.c: first line must name the expected message")
        endif()
        add_test(NAME compile_fail_${case}
                 COMMAND ${CMAKE_COMMAND} --build ${CMAKE_BINARY_DIR} --target compile_fail_${case})
        set_tests_properties(compile_fail_${case} PROPERTIES
            PASS_REGULAR_EXPRESSION "${CMAKE_MATCH_1}"
            ENVIRONMENT "LC_ALL=C")
    endforeach()

    # The Arduino HAL on the host, against the scripted core and Wire in
    # tests/fake_arduino/. The HAL is C++, so this one test needs a C++
    # compiler; without one it is skipped, not failed.
    include(CheckLanguage)
    check_language(CXX)
    if(CMAKE_CXX_COMPILER)
        enable_language(CXX)
        add_executable(test_arduino_hal
            tests/test_arduino_hal.cpp
            tests/fake_arduino/fake_arduino.cpp
            src/hal/arduino/crumbs_i2c_arduino.cpp
            ${CRUMBS_CORE_SOURCES}
        )
        target_include_directories(test_arduino_hal PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/src
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/fake_arduino
        )
        set_target_properties(test_arduino_hal PROPERTIES CXX_STANDARD 11 CXX_STANDARD_REQUIRED ON)
        add_test(NAME arduino_hal_test COMMAND test_arduino_hal)

        # The family and payload macros are used from sketches, so the same
        # test also compiles as C++.
        add_executable(test_payload_cxx tests/test_payload_cxx.cpp)
        target_link_libraries(test_payload_cxx PRIVATE crumbs)
        set_target_properties(test_payload_cxx PROPERTIES CXX_STANDARD 11 CXX_STANDARD_REQUIRED ON)
        add_test(NAME payload_cxx_test COMMAND test_payload_cxx)
    else()
        message(STATUS "No C++ compiler: test_arduino_hal skipped")
    endif()

    if(CRUMBS_ENABLE_LINUX_HAL)
        add_executable(test_linux_close tests/test_linux_close.c)
        target_link_libraries(test_linux_close PRIVATE crumbs)
        add_test(NAME linux_close_test COMMAND test_linux_close)

        # The HAL compiled against a scripted linux-wire. The fake defines
        # every lw_* function the HAL calls, so nothing is pulled from the
        # real archive (linked for its header); an lw_* call the fake lacks
        # pulls it in and fails the link with duplicate symbols.
        add_executable(test_linux_hal
            tests/test_linux_hal.c
            tests/fake_linux_wire.c
            ${CRUMBS_CORE_SOURCES}
            ${CRUMBS_LINUX_HAL_SOURCES}
        )
        target_include_directories(test_linux_hal PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
        target_link_libraries(test_linux_hal PRIVATE linux_wire::linux_wire)
        add_test(NAME linux_hal_test COMMAND test_linux_hal)
    endif()
endif()

# -----------------------------------------------------------------------------
# Installation
# -----------------------------------------------------------------------------

install(TARGETS crumbs
    EXPORT crumbsTargets
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    INCLUDES DESTINATION include/crumbs
)

set(CRUMBS_PUBLIC_HEADERS
    src/crumbs.h
    src/crumbs_arduino.h
    src/crumbs_crc.h
    src/crumbs_i2c.h
    src/crumbs_message.h
    src/crumbs_message_helpers.h
    src/crumbs_ops.h
    src/crumbs_version.h
)

if(CRUMBS_ENABLE_LINUX_HAL)
    list(APPEND CRUMBS_PUBLIC_HEADERS
        src/crumbs_linux.h
    )
endif()

install(FILES
    ${CRUMBS_PUBLIC_HEADERS}
    DESTINATION include/crumbs
)

# -----------------------------------------------------------------------------
# Package Config Export
# -----------------------------------------------------------------------------

set(config_install_dir "${CMAKE_INSTALL_LIBDIR}/cmake/crumbs")

if(CRUMBS_ENABLE_LINUX_HAL)
    set(CRUMBS_PACKAGE_DEPENDENCIES "find_dependency(linux_wire 0.1.3 CONFIG REQUIRED)")
else()
    set(CRUMBS_PACKAGE_DEPENDENCIES "# no extra dependencies")
endif()

configure_package_config_file(
    cmake/crumbsConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/crumbsConfig.cmake"
    INSTALL_DESTINATION ${config_install_dir}
)

write_basic_package_version_file(
    "${CMAKE_CURRENT_BINARY_DIR}/crumbsConfigVersion.cmake"
    VERSION ${PROJECT_VERSION}
    COMPATIBILITY SameMajorVersion
)

install(EXPORT crumbsTargets
    FILE crumbsTargets.cmake
    NAMESPACE crumbs::
    DESTINATION ${config_install_dir}
)

install(FILES
    "${CMAKE_CURRENT_BINARY_DIR}/crumbsConfig.cmake"
    "${CMAKE_CURRENT_BINARY_DIR}/crumbsConfigVersion.cmake"
    DESTINATION ${config_install_dir}
)
