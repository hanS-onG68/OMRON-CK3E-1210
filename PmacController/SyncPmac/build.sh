mkdir -p build && cd build && cmake .. && make
chown -R 1000:999 /app/build
export ASAN_OPTIONS="log_path=/app/build/asan_report.log"
./syncPmac_main