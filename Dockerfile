FROM ubuntu:latest
ENV DEBIAN_FRONTEND=noninteractive

ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

RUN sed -i 's@archive.ubuntu.com@mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list && \
    sed -i 's@security.ubuntu.com@mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list && \
    apt-get update && apt-get install -y \
    g++ \
    cmake \
    git \
    gdb \
    libssh-dev       \
    qt6-base-dev     \
    qt6-tools-dev    \
    qt6-charts-dev   \
    libspdlog-dev    \
    libboost-all-dev \
    libgtest-dev     \
    libxcb-cursor0   \
    libxcb-xinerama0 \
    libxcb-icccm4    \
    libxcb-image0    \
    libxcb-keysyms1  \
    libxcb-render-util0 \
    libx11-xcb1 \
    xvfb \
    nano \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app    
COPY . /app
# RUN mkdir -p build && cd build && cmake .. && make