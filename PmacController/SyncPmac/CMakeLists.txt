cmake_minimum_required(VERSION 3.10)
project(TEST LANGUAGES CXX)

# 设置 C++17 标准
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# 默认 Debug
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Debug)
endif()

# 查找 libssh：兼容不同系统的查找结果
find_package(libssh QUIET)

add_executable(syncPmac_main
    ${CMAKE_CURRENT_SOURCE_DIR}/SyncPmacController.cpp
)

target_include_directories(syncPmac_main PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_libraries(syncPmac_main PRIVATE
    ssh
    pthread
    rt          # usleep / time 相关，部分环境需要
)

option(ENABLE_ASAN "Enable ASan" ON)

if (ENABLE_ASAN)
    target_compile_options(syncPmac_main PRIVATE
        -fsanitize=address
        -fno-omit-frame-pointer
        -g
        -O0
    )
    target_link_options(syncPmac_main PRIVATE
        -fsanitize=address
    )
endif()