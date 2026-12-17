cmake_minimum_required(VERSION 3.16)
project(MyApp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets Charts)
qt_standard_project_setup()

qt_add_library(My_Gui STATIC
    displayer.cpp
    zoomchartview.cpp
    displayer.h
    zoomchartview.h
)
target_link_libraries(My_Gui PRIVATE 
    Qt6::Widgets
    Qt6::Charts
)