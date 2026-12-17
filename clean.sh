#!/bin/bash
# 安全的 clean.sh
if [ -d "build" ]; then
    echo "Cleaning build directory..."
    rm -rf build
else
    echo "No build directory found."
fi