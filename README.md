# ZeroSpoil — IoT Cold Chain Asset Management

An ESP32-based cold chain monitoring prototype aligned with **UN SDG 12** (Responsible Consumption and Production). It tracks ambient and probe temperatures, detects sustained excursions outside the safe **2°C–8°C** range, logs telemetry to CSV and SQLite, and triggers instant alerts.

## Features
- **ESP32 Firmware (`src/main.cpp`):** Reads DHT22 (ambient temp/humidity) and DS18B20 (probe temp) sensors, applies a sustained excursion timer to avoid false alarms from brief door openings, and outputs JSON over Serial.
- **Dual Logging (`cloud/audit_logger.py`):** Logs every reading to both `zerospoil_audit_log.csv` and `zerospoil_audit.db` (SQLite), printing a compliance summary on exit.
- **Hardware-Optional Mode:** Supports `--mode sim` for testing without hardware and `--mode serial` for live ESP32 USB streaming.
- **Telegram Alerts:** Built-in excursion alerting with a 60-second cooldown and automatic dry-run fallback.
- **Web Dashboard (`cloud/dashboard.py`):** Interactive Streamlit dashboard for viewing temperature trends and excursion metrics.

## Hardware Pin Mapping (DOIT ESP32 DEVKIT V1)
| Component | Pin | GPIO |
| :--- | :--- | :--- |
| DHT22 Sensor | DATA | GPIO 4 |
| DS18B20 Probe | DATA | GPIO 5 |
| Active Buzzer | + | GPIO 18 |
| Alert LED | + | GPIO 19 |

## Quick Start

### 1. Simulation Mode (No Hardware Needed)
```powershell
python cloud/audit_logger.py --mode sim