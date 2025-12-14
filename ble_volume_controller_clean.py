import asyncio
import time
import subprocess
from bleak import BleakScanner

# ---------- CONFIG ----------
TARGET_UUID = "00005432-0000-1000-8000-00805f9b34fb"

ALPHA = 0.3                  # EMA smoothing factor
CHECK_INTERVAL = 1           # seconds
SIGNAL_TIMEOUT = 5           # seconds → assume FAR

VOLUME_LEVELS = {
    "NEAR": 20,
    "MID": 50,
    "FAR": 80,
}

# Hysteresis thresholds
NEAR_EXIT = -58
NEAR_ENTER = -52

MID_EXIT = -68
MID_ENTER = -62
# ----------------------------

last_seen_time = None
smoothed_rssi = None
current_zone = None
current_volume = None


def set_volume(level):
    global current_volume
    if current_volume == level:
        return

    subprocess.run(
        ["osascript", "-e", f"set volume output volume {level}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    current_volume = level
    print(f"🔊 Volume set to {level}%")


def detection_callback(device, advertisement_data):
    global smoothed_rssi, last_seen_time

    if TARGET_UUID in (advertisement_data.service_uuids or []):
        rssi = advertisement_data.rssi
        if rssi is None:
            return

        last_seen_time = time.time()

        if smoothed_rssi is None:
            smoothed_rssi = rssi
        else:
            smoothed_rssi = ALPHA * rssi + (1 - ALPHA) * smoothed_rssi


def determine_zone():
    global current_zone

    if smoothed_rssi is None:
        return "FAR"

    if current_zone == "NEAR":
        if smoothed_rssi < NEAR_EXIT:
            return "MID"
        return "NEAR"

    if current_zone == "MID":
        if smoothed_rssi > NEAR_ENTER:
            return "NEAR"
        if smoothed_rssi < MID_EXIT:
            return "FAR"
        return "MID"

    if current_zone == "FAR":
        if smoothed_rssi > MID_ENTER:
            return "MID"
        return "FAR"

    return "FAR"


async def controller_loop():
    global current_zone

    while True:
        now = time.time()

        # Signal timeout → FAR
        if last_seen_time and (now - last_seen_time > SIGNAL_TIMEOUT):
            zone = "FAR"
        else:
            zone = determine_zone()

        if zone != current_zone:
            current_zone = zone
            print(f"📍 Zone → {zone}")
            set_volume(VOLUME_LEVELS[zone])

        await asyncio.sleep(CHECK_INTERVAL)


async def main():
    print("\n🎧 BLE Volume Controller (Clean)")
    print("Move your phone to control volume\n")

    scanner = BleakScanner(detection_callback)
    await scanner.start()

    try:
        await controller_loop()
    except KeyboardInterrupt:
        print("\nExiting… resetting volume.")
        set_volume(50)
    finally:
        await scanner.stop()


asyncio.run(main())
