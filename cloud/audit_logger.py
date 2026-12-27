import argparse
import csv
import json
import os
import random
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
LOG_FILE = BASE_DIR / "zerospoil_audit_log.csv"
DB_FILE = BASE_DIR / "zerospoil_audit.db"

MIN_SAFE_C = 2.0
MAX_SAFE_C = 8.0
ALERT_COOLDOWN_SEC = 60  # Minimum seconds between repeated alerts

# Optional: set these environment variables to enable live Telegram alerts
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
last_alert_ts = 0.0


def send_alert(probe_c, ambient_c, humidity, status, ts):
    """Sends a Telegram alert on excursion (falls back to dry-run log if unconfigured)."""
    global last_alert_ts
    now = time.time()
    if now - last_alert_ts < ALERT_COOLDOWN_SEC:
        return  # Still inside cooldown window

    last_alert_ts = now
    message = (
        f"🚨 ZeroSpoil {status}!\n"
        f"Time: {ts}\n"
        f"Probe: {probe_c}°C (Safe: {MIN_SAFE_C}–{MAX_SAFE_C}°C)\n"
        f"Ambient: {ambient_c}°C | Humidity: {humidity}%"
    )

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"  [ALERT DRY-RUN] Would send Telegram alert: Probe {probe_c}°C at {ts}")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": message}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
      with urllib.request.urlopen(req, timeout=5):
            print("  [ALERT SENT] Telegram notification delivered.")
    except urllib.error.URLError as exc:
        print(f"  [ALERT FAILED] Could not send Telegram alert: {exc}")



# Starting state for smooth simulation drift
_sim_probe_c = 5.0
_sim_ambient_c = 6.2
_sim_humidity = 64.0
def read_simulated_packet():
    """Simulates a JSON line with smooth temperature/humidity drift."""
    global _sim_probe_c, _sim_ambient_c, _sim_humidity

    # Small step per reading so values drift realistically
    _sim_probe_c += random.uniform(-0.35, 0.35)
    _sim_probe_c = max(0.5, min(10.5, _sim_probe_c))

    # Occasional mild excursion nudge when hovering near the middle
    if random.random() < 0.08:
        _sim_probe_c += random.choice([-0.8, 0.8])
        _sim_probe_c = max(0.5, min(10.5, _sim_probe_c))

    # Ambient tracks slightly above probe with small independent jitter
    _sim_ambient_c = _sim_probe_c + random.uniform(0.9, 1.5)

    # Humidity drifts gradually within 50%–80%
    _sim_humidity += random.uniform(-1.0, 1.0)
    _sim_humidity = max(50.0, min(80.0, _sim_humidity))

    probe_c = round(_sim_probe_c, 2)
    ambient_c = round(_sim_ambient_c, 2)
    humidity = round(_sim_humidity, 1)
    status = "ALERT" if (probe_c < MIN_SAFE_C or probe_c > MAX_SAFE_C) else "OK"

    return json.dumps({
        "ambient_c": ambient_c,
        "humidity": humidity,
        "probe_c": probe_c,
        "status": status,
    })    


def ensure_csv_header():
    if not LOG_FILE.exists():
        with open(LOG_FILE, mode="w", newline="") as f:
            csv.writer(f).writerow([
                "timestamp",
                "probe_c",
                "ambient_c",
                "humidity",
                "status",
            ])


def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            probe_c REAL NOT NULL,
            ambient_c REAL NOT NULL,
            humidity REAL NOT NULL,
            status TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def print_audit_summary(conn):
    cursor = conn.execute("""
        SELECT
            COUNT(*),
            ROUND(AVG(probe_c), 2),
            MIN(probe_c),
            MAX(probe_c),
            SUM(CASE WHEN status IN ('ALERT', 'EXCURSION', 'WARNING') THEN 1 ELSE 0 END)
        FROM telemetry
    """)
    total, avg_t, min_t, max_t, excursions = cursor.fetchone()
    if not total:
        print("\nNo readings logged yet.")
        return
    print("\n--- ZeroSpoil Audit Summary ---")
    print(f"Total Readings : {total}")
    print(f"Avg Probe Temp : {avg_t}°C (Min: {min_t}°C | Max: {max_t}°C)")
    print(f"Excursions     : {excursions} ({round((excursions / total) * 100, 1)}%)")
    print(f"Database       : {DB_FILE.name}")
    print("-------------------------------")


def log_packet(conn, data):
    probe_c = data["probe_c"]
    ambient_c = data["ambient_c"]
    humidity = data["humidity"]
    status = data.get("status", "OK")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(LOG_FILE, mode="a", newline="") as f:
        csv.writer(f).writerow([ts, probe_c, ambient_c, humidity, status])

    conn.execute(
        "INSERT INTO telemetry (timestamp, probe_c, ambient_c, humidity, status) VALUES (?, ?, ?, ?, ?)",
        (ts, probe_c, ambient_c, humidity, status),
    )
    conn.commit()

    print(f"[{ts}] Probe: {probe_c}°C | Ambient: {ambient_c}°C | Humidity: {humidity}% -> {status}")

    if status in ("ALERT", "EXCURSION"):
        send_alert(probe_c, ambient_c, humidity, status, ts)


def parse_args():
    parser = argparse.ArgumentParser(description="ZeroSpoil Cold Chain Audit Logger")
    parser.add_argument(
        "--mode",
        choices=["sim", "serial"],
        default="sim",
        help="Data source: 'sim' for simulated readings, 'serial' for live ESP32 USB",
    )
    parser.add_argument(
        "--port",
        default="COM3",
        help="Serial port for ESP32 (e.g., COM3, COM4). Used only in serial mode.",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=115200,
        help="Serial baud rate (matches platformio.ini monitor_speed).",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    ensure_csv_header()
    conn = init_db()

    ser = None
    if args.mode == "serial":
        try:
            import serial  # pyserial
        except ImportError:
            print("Missing 'pyserial'. Install it later with: pip install pyserial")
            conn.close()
            return
        print(f"Connecting to ESP32 on {args.port} at {args.baud} baud...")
        ser = serial.Serial(args.port, args.baud, timeout=2)
        time.sleep(2)
        print("Connected! Logging live data (Ctrl+C to stop)")
    else:
        print(f"Running in SIMULATION mode -> {LOG_FILE.name} & {DB_FILE.name} (Ctrl+C to stop)")

    try:
        while True:
            if args.mode == "serial":
                raw = ser.readline().decode("utf-8", errors="ignore").strip()
                if not raw or not raw.startswith("{"):
                    continue
            else:
                raw = read_simulated_packet()

            try:
                data = json.loads(raw)
                log_packet(conn, data)
            except json.JSONDecodeError:
                continue

            if args.mode == "sim":
                time.sleep(2)
    except KeyboardInterrupt:
        print_audit_summary(conn)
    finally:
        if ser and ser.is_open:
            ser.close()
        conn.close()


if __name__ == "__main__":
    main()