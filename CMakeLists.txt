cmake_minimum_required(VERSION 3.10)
project(TEST)

find_package(Qt6 REQUIRED COMPONENTS Widgets)
qt_standard_project_setup()
add_subdirectory(GUI)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Debug)
endif()

# 所有目标都启用：
# 强制加上 -g 和 -O0（不管环境变量怎么设置，绝对关闭优化，保留符号）
# set(CMAKE_CXX_FLAGS_DEBUG "${CMAKE_CXX_FLAGS_DEBUG} -g -O0")

add_executable(main 
    ${CMAKE_CURRENT_SOURCE_DIR}/main.cpp
    
)

target_include_directories(main PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/GUI
)

target_link_libraries(main
    My_Gui
    Qt6::Widgets
)

option(ENABLE_ASAN "Enable ASan" ON)

if (ENABLE_ASAN)
    target_compile_options(main PRIVATE
        -fsanitize=address
        -fno-omit-frame-pointer
        -g
        -O0
    )
    target_link_options(main PRIVATE
        -fsanitize=address
    )
endif()