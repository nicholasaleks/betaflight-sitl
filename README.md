# Betaflight SITL lab

Betaflight 2026.6.2 flight code running as a program in Docker, with its CLI (`tasks`, `status`, `get`, ...) on the command line.

Needs only Docker (Docker Desktop on macOS/Windows, Docker Engine on Linux; x86_64 or arm64).

## 1. Build (once, ~1 min)

```sh
docker build -t bf-sitl .
```

## 2. Start

```sh
docker run -d --name bf-sitl --restart unless-stopped -p 127.0.0.1:5761:5761 bf-sitl
```

## 3. Use

```sh
docker exec bf-sitl bf tasks       # scheduler task list: rate, max/avg time, load
docker exec bf-sitl bf status      # CPU load, sensors, config
docker exec bf-sitl bf get gyro    # any CLI command
docker exec -it bf-sitl bf         # interactive CLI (Ctrl-] quits)
docker exec bf-sitl bf msp 101     # raw MSP request (here MSP_STATUS), reply as hex
```

The flight controller's UART1 is a TCP socket at `localhost:5761`. It carries MSP, and sending `#` switches it to the
CLI, as on a real board. Any tool can use it, for example `nc localhost 5761`, then type `#`. It accepts one client
at a time.

## 4. Stop

```sh
docker rm -f bf-sitl
```

## Notes

- `save` and `exit` reboot Betaflight; Docker restarts it within a few seconds. Saved settings last until `docker rm`.
- Other Betaflight version: `docker build --build-arg BF_VERSION=<tag> -t bf-sitl .`
- Timings in `tasks` are the host's, not an STM32's.
- `patches/` fixes a SITL bug: a client disconnecting in CLI mode froze the firmware.
- If it stops answering: `docker restart bf-sitl`.
