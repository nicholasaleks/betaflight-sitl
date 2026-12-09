# Betaflight SITL: real Betaflight flight code built as a Linux program. UART1 = TCP 5761.
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential git ca-certificates python3 \
 && rm -rf /var/lib/apt/lists/*

ARG BF_VERSION=2026.6.2
COPY patches /patches
# patches: SITL fixes (see each file).
# ARCHFAMILY=x86_64 only selects the (unused) ARM toolchain URL; without it the Makefile refuses arm64 Linux hosts.
RUN git clone --depth 1 --branch ${BF_VERSION} --recurse-submodules --shallow-submodules \
        https://github.com/betaflight/betaflight.git /betaflight \
 && git -C /betaflight apply /patches/*.patch \
 && make -C /betaflight TARGET=SITL ARCHFAMILY=x86_64 -j"$(nproc)" \
 && cp /betaflight/obj/main/betaflight_SITL.elf /usr/local/bin/betaflight_SITL

COPY bf.py /usr/local/bin/bf
RUN chmod +x /usr/local/bin/bf

# eeprom.bin (saved settings) is written to the working directory
WORKDIR /data
EXPOSE 5761
CMD ["betaflight_SITL"]
