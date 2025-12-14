import asyncio
from bleak import BleakScanner

def detection_callback(device, advertisement_data):
    print(
        f"Name={device.name} | "
        f"Address={device.address} | "
        f"RSSI={advertisement_data.rssi}"
        f"UUIDs={advertisement_data.service_uuids}"
         )

async def main():
    print("Scanning for BLE devices...\n")
    scanner = BleakScanner(detection_callback)
    await scanner.start()
    await asyncio.sleep(10)
    await scanner.stop()

asyncio.run(main())
