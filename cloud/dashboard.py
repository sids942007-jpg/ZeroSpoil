import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

DB_FILE = Path(__file__).parent / "zerospoil_audit.db"
MIN_SAFE_C = 2.0
MAX_SAFE_C = 8.0

st.set_page_config(page_title="ZeroSpoil Cold Chain Dashboard", layout="wide")
st.title("ZeroSpoil — Cold Chain Audit Dashboard")

if not DB_FILE.exists():
    st.warning("No database found yet. Run `python cloud/audit_logger.py --mode sim` first.")
    st.stop()

@st.cache_data(ttl=5)
def load_data():
    conn = sqlite3.connect(DB_FILE)
    df = pd.read_sql_query("SELECT * FROM telemetry ORDER BY id DESC LIMIT 200", conn)
    conn.close()
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.sort_values("timestamp")
    return df

df = load_data()

if df.empty:
    st.info("Database exists, but no readings are logged yet.")
    st.stop()

total = len(df)
excursions = int(df["status"].isin(["ALERT", "EXCURSION", "WARNING"]).sum())
excursion_pct = round((excursions / total) * 100, 1)
latest = df.iloc[-1]

col1, col2, col3, col4 = st.columns(4)
col1.metric("Latest Probe Temp", f"{latest['probe_c']} °C")
col2.metric("Latest Humidity", f"{latest['humidity']} %")
col3.metric("Total Readings", total)
col4.metric("Excursions", f"{excursions} ({excursion_pct}%)")

st.subheader("Temperature Trend (Probe vs Ambient)")
st.line_chart(df.set_index("timestamp")[["probe_c", "ambient_c"]])

st.subheader("Humidity Trend (%)")
st.area_chart(df.set_index("timestamp")[["humidity"]])

st.subheader("Recent Audit Log")
st.dataframe(df.sort_values("id", ascending=False), use_container_width=True)

if st.button("Refresh Data"):
    st.cache_data.clear()
    st.rerun()