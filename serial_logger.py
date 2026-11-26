"""Read the ESP32's DS18B20 serial output into cold_chain_log.csv."""

import argparse
import csv
import os
import re
import sys
from datetime import datetime

import serial
import serial.tools.list_ports


BAUD_RATE = 115200
CSV_COLUMNS = [
    "Timestamp", "Time_Elapsed", "Temp_Top_C", "Temp_Core_C", "Temp_Pack_C",
    "Arrhenius_Factor", "Equiv_Hours", "Stability_Pct", "Status",
]
READING_RE = re.compile(
    r"Sensor\s+(\d+)\s*\|\s*Address:\s*([0-9A-Fa-f]+).*?"
    r"Temperature:\s*(-?\d+(?:\.\d+)?)\s*°?C"
)


def find_port():
    ports = list(serial.tools.list_ports.comports())
    for port in ports:
        if "com3" in port.device.lower():
            return port.device
    if len(ports) == 1:
        return ports[0].device
    return None


def ensure_csv(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        with open(path, "w", newline="", encoding="utf-8") as output:
            csv.writer(output).writerow(CSV_COLUMNS)
        return CSV_COLUMNS
    # Older logs may contain degree symbols written with the Windows code page.
    # Header names are ASCII, so safely replace any undecodable text in old rows.
    with open(path, "r", newline="", encoding="utf-8-sig", errors="replace") as source:
        header = next(csv.reader(source), None)
    if not header:
        header = CSV_COLUMNS
    return header


def save_cycle(path, readings, fieldnames, started_at):
    # Sensor 1, 2, and 3 map to Top, Payload Core, and Ice Pack / Base.
    if not all(sensor_id in readings for sensor_id in (1, 2, 3)):
        missing = [str(i) for i in (1, 2, 3) if i not in readings]
        print(f"Incomplete sensor cycle; missing sensor(s): {', '.join(missing)}")
        return False

    top, core, pack = (readings[i] for i in (1, 2, 3))
    if core < 0:
        status = "CRITICAL: FREEZING HAZARD (< 0°C)"
    elif core <= 8:
        status = "NORMAL (2°C - 8°C)"
    elif core <= 20:
        status = "WARNING: HIGH TEMP EXCURSION (8°C - 20°C)"
    else:
        status = "ALERT: SEVERE THERMAL EXCURSION (> 20°C)"
    elapsed = int((datetime.now().astimezone() - started_at).total_seconds())
    row = {
        "Timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "Time_Elapsed": f"{elapsed // 60:02d}m {elapsed % 60:02d}s",
        "Temp_Top_C": top,
        "Temp_Core_C": core,
        "Temp_Pack_C": pack,
        "Arrhenius_Factor": "",
        "Equiv_Hours": "",
        "Stability_Pct": "",
        "Status": status,
        "Sample_Quality": "VALID",
    }
    with open(path, "a", newline="", encoding="utf-8") as output:
        csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore").writerow(row)
    print(
        f"Logged Top {top:.2f}°C | Core {core:.2f}°C | Pack {pack:.2f}°C"
    )
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="ESP32 serial port, for example COM3")
    parser.add_argument(
        "--output",
        default=os.path.join(os.path.dirname(__file__), "cold_chain_log.csv"),
        help="CSV file used by the dashboard's Playback Live Log scenario",
    )
    args = parser.parse_args()

    port = args.port or find_port()
    if not port:
        print("Could not identify the ESP32 port. Run with --port COM3.")
        return 1

    fieldnames = ensure_csv(args.output)
    started_at = datetime.now().astimezone()
    readings = {}
    print(f"Listening on {port} at {BAUD_RATE} baud. Press Ctrl+C to stop.")
    print("Close Arduino Serial Monitor first; only one program can use COM3.")

    try:
        with serial.Serial(port, BAUD_RATE, timeout=1) as connection:
            connection.reset_input_buffer()
            while True:
                line = connection.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    continue

                match = READING_RE.search(line)
                if match:
                    sensor_id = int(match.group(1))
                    if sensor_id == 1 and readings:
                        save_cycle(args.output, readings, fieldnames, started_at)
                        readings = {}
                    if sensor_id in (1, 2, 3):
                        readings[sensor_id] = float(match.group(3))
                    continue

                if line.startswith("---") and readings:
                    save_cycle(args.output, readings, fieldnames, started_at)
                    readings = {}
    except serial.SerialException as exc:
        print(f"Could not open/read {port}: {exc}")
        print("Close Arduino Serial Monitor and check the selected port.")
        return 1
    except KeyboardInterrupt:
        if readings:
            save_cycle(args.output, readings, fieldnames, started_at)
        print("\nLogger stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
