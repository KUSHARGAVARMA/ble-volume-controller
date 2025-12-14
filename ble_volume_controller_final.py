import asyncio
import time
import subprocess
from datetime import datetime
from bleak import BleakScanner

# ---------- CONFIG ----------
TARGET_UUID = "00005432-0000-1000-8000-00805f9b34fb"

ALPHA = 0.3
CHECK_INTERVAL = 1
SIGNAL_TIMEOUT = 5
ZONE_CONFIRM_TIME = 3

VOLUME_LEVELS = {
    "NEAR": 50,
    "MID": 80,
    "FAR": 96,
}

# UX-tuned RSSI thresholds
NEAR_ENTER = -54
NEAR_EXIT  = -58

MID_ENTER  = -61
MID_EXIT   = -66
# ----------------------------

last_seen_time = None
smoothed_rssi = None

current_zone = None
current_volume = None

pending_zone = None
pending_since = None
signal_lost = False


def now():
    return datetime.now().strftime("%H:%M:%S")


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
    print(f"🔊 {now()} | Volume set to {level}%")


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


def raw_zone_from_rssi(rssi):
    """
    Stateless zone suggestion based purely on RSSI
    """
    if rssi > NEAR_ENTER:
        return "NEAR"
    if rssi > MID_EXIT:
        return "MID"
    return "FAR"


def determine_zone():
    """
    Stateful zone decision with hysteresis
    """
    if smoothed_rssi is None:
        return "FAR"

    if current_zone is None:
        return raw_zone_from_rssi(smoothed_rssi)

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
    global current_zone, pending_zone, pending_since, signal_lost

    while True:
        now_ts = time.time()# ---- Signal silence handling (do nothing, hold state) ----
        if last_seen_time and (now_ts - last_seen_time > SIGNAL_TIMEOUT):
            if not signal_lost:
                print(
                    f"⚠️  {now()} | Signal lost (bursty BLE) — "
                    f"holding zone → {current_zone}"
                )
                signal_lost = True

            await asyncio.sleep(CHECK_INTERVAL)
            continue
        else:
            signal_lost = False
            candidate_zone = determine_zone()
        # ---------------------------------------------------------

        if smoothed_rssi is not None:
            print(
                f"{now()} | RSSI={smoothed_rssi:.1f} | "
                f"Candidate={candidate_zone} | Current={current_zone}"
            )

        if candidate_zone != current_zone:
            if pending_zone != candidate_zone:
                pending_zone = candidate_zone
                pending_since = now_ts
            elif now_ts - pending_since >= ZONE_CONFIRM_TIME:
                current_zone = candidate_zone
                pending_zone = None
                pending_since = None

                print(f"📍 {now()} | Zone → {current_zone}")
                set_volume(VOLUME_LEVELS[current_zone])
        else:
            pending_zone = None
            pending_since = None

        await asyncio.sleep(CHECK_INTERVAL)


async def main():
    print("\n🎧 BLE Volume Controller (UX-Tuned)")
    print("50% → Near | 80% → Mid | 96% → Far\n")

    scanner = BleakScanner(detection_callback)
    await scanner.start()

    try:
        await controller_loop()
    except KeyboardInterrupt:
        print("\n👋 Exiting… resetting volume.")
        set_volume(50)
    finally:
        await scanner.stop()


asyncio.run(main())
