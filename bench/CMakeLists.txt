# Build of the bench harness, separate from the CRUMBS build: it consumes the
# installed package exactly as any third-party consumer would, so building it
# is itself a small check that the install/export surface works.
#
#   cmake -S . -B build -DCMAKE_PREFIX_PATH=/path/to/crumbs/install
#   cmake --build build

cmake_minimum_required(VERSION 3.16)
project(crumbs_bench C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

find_package(crumbs REQUIRED)

add_executable(crumbs_bench crumbs_bench.c)
target_link_libraries(crumbs_bench PRIVATE crumbs::crumbs m)

if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(crumbs_bench PRIVATE -Wall -Wextra -Wpedantic)
endif()
