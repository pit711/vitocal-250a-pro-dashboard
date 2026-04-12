"""
Vitocal 250-A Pro Dashboard
---------------------------
Reads Modbus/TCP input registers from the heat pump and serves a live HTML
dashboard on http://0.0.0.0:8088.

Start:
    python vitocal_dashboard.py
    python vitocal_dashboard.py --host 192.168.1.100
    python vitocal_dashboard.py --host 192.168.1.100 --listen 0.0.0.0:8088

Read-only. Slave ID 1. Port 502.
Register labels are derived empirically from a live scan — some fields are
marked "?" where meaning is not yet verified.
"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from pymodbus.client import ModbusTcpClient

import history_db

# When frozen (PyInstaller), resolve paths relative to the .exe, not the temp dir
_BASE_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
CONFIG_PATH = os.path.join(_BASE_DIR, "config.json")

PORT = 502
SLAVE = 1
LISTEN = ("0.0.0.0", 8088)

# ----------------------------------------------------------------------------
# Register map (input registers, FC04).
# Source: Official "Vitocontrol 250-A Pro Modbus DE 07/2025" parameter list.
# Each entry: (addr, key, label, unit, scale, signed, group)
#   Optional 8th element: width (2 = DWORD/32-bit across addr+addr+1)
# scale=10  -> raw/10  (e.g. 557 -> 55.7)
# scale=1   -> raw as-is
# DWORD registers (width=2): value = (raw[addr] << 16) | raw[addr+1]
# ----------------------------------------------------------------------------
REGS = [
    # --- System / Betriebszustand ---
    (0,  "plant_mode",   "Betriebsprogramm",             "",   1, False, "system"),  # 1=Aus,2=Frostschutz,3=Automatik
    (1,  "system_mode",  "Betriebsart",                  "",   1, False, "system"),  # 1=Standby..9=Aus
    (2,  "sg_ready",     "SG Ready",                     "",   1, False, "system"),  # 1=EVU-Sperre,2=Normal,3=Erhoet,4=Max

    # --- Temperaturen Allgemein ---
    (3,  "t_outdoor",    "Aussentemperatur",              "°C", 10, True,  "hydraulik"),
    (11, "t_flow_main",  "Anlagenvorlauf",               "°C", 10, True,  "hydraulik"),
    (12, "t_return_main","Anlagenruecklauf",             "°C", 10, True,  "hydraulik"),
    # Sollwerte kommen als ganzzahlige Grad (Faktor 1), obwohl Doku Faktor 10 sagt
    (13, "t_flow_soll",  "Anlagenvorlauf-Soll",          "°C", 1,  False, "hydraulik"),

    # --- Uhrzeit ---
    (4,  "clk_h",     "Stunde",        "",   1, False, "device"),
    (5,  "clk_m",     "Minute",        "",   1, False, "device"),
    (6,  "clk_s",     "Sekunde",       "",   1, False, "device"),
    (7,  "clk_y",     "Jahr",          "",   1, False, "device"),
    (8,  "clk_mo",    "Monat",         "",   1, False, "device"),
    (9,  "clk_d",     "Tag",           "",   1, False, "device"),
    (10, "clk_dow",   "Wochentag",     "",   1, False, "device"),

    # --- Warmwasser (TWW) ---
    (19, "dhw_time_prog",   "TWW Zeitprogramm",          "",   1, False, "ww"),
    (20, "dhw_fill",        "TWW Fuellstand",            "%",  1, False, "ww"),
    (21, "dhw_temp_soll",   "TWW Temperatur-Soll",       "°C", 1,  False, "ww"),
    (22, "dhw_flow_temp",   "TWW Vorlauftemperatur",      "°C", 10, True,  "ww"),
    (23, "dhw_temp_top",    "TWW Speicher oben",          "°C", 10, True,  "ww"),
    (24, "dhw_temp_bottom", "TWW Speicher unten",         "°C", 10, True,  "ww"),
    (25, "dhw_pump_soll",   "TWW Ladepumpe Soll",        "%",  1, False, "ww"),
    (26, "dhw_eheater_h",   "TWW E-Heizstab Std.",       "h",  1, False, "ww"),
    (28, "dhw_op_mode",     "TWW Betriebsart",            "",  1, False, "ww"),  # 1=Standby,2=Heizen

    # --- Pufferspeicher ---
    (29, "buf_op_mode",    "Puffer Betriebszustand",      "",  1, False, "puffer"),
    (30, "buf_temp_soll",  "Puffer Temperatur-Soll",     "°C", 1,  False, "puffer"),
    (31, "buf_top",        "Puffer oben",                "°C", 10, True,  "puffer"),
    (32, "buf_top_mid",    "Puffer oben-Mitte",          "°C", 10, True,  "puffer"),
    (33, "buf_low_mid",    "Puffer unten-Mitte",         "°C", 10, True,  "puffer"),
    (34, "buf_bottom",     "Puffer unten",               "°C", 10, True,  "puffer"),
    (35, "buf_fill",       "Puffer Fuellstand",          "%",  1, False, "puffer"),
    (36, "buf_eheater_h",  "Puffer E-Heizstab Std.",     "h",  1, False, "puffer"),

    # --- Heizkreis 1 ---
    (49, "hk1_op_mode",  "HK1 Betriebsart",              "",  1, False, "hk1"),
    (50, "hk1_time_prog","HK1 Zeitprogramm",              "",  1, False, "hk1"),
    (51, "hk1_ist",      "HK1 VL-Ist",                  "°C", 10, True,  "hk1"),
    (52, "hk1_soll",     "HK1 VL-Soll",                 "°C", 1,  False, "hk1"),
    (53, "hk1_mix",      "HK1 Mischer",                 "%",  1, False, "hk1"),

    # --- Heizkreis 2 ---
    (54, "hk2_op_mode",  "HK2 Betriebsart",              "",  1, False, "hk2"),
    (55, "hk2_time_prog","HK2 Zeitprogramm",              "",  1, False, "hk2"),
    (56, "hk2_ist",      "HK2 VL-Ist",                  "°C", 10, True,  "hk2"),
    (57, "hk2_soll",     "HK2 VL-Soll",                 "°C", 1,  False, "hk2"),
    (58, "hk2_mix",      "HK2 Mischer",                 "%",  1, False, "hk2"),

    # --- Heizkreis 3 ---
    (59, "hk3_op_mode",  "HK3 Betriebsart",              "",  1, False, "hk3"),
    (60, "hk3_time_prog","HK3 Zeitprogramm",              "",  1, False, "hk3"),
    (61, "hk3_ist",      "HK3 VL-Ist",                  "°C", 10, True,  "hk3"),
    (62, "hk3_soll",     "HK3 VL-Soll",                 "°C", 1,  False, "hk3"),
    (63, "hk3_mix",      "HK3 Mischer",                 "%",  1, False, "hk3"),

    # --- Externer Waermeerzeuger ---
    (69, "ext_wez_mix",       "Ext.WEZ Bivalenzmischer",    "%",  1, False, "ext_wez"),
    (70, "ext_wez_flow_temp", "Ext.WEZ Vorlauftemp.",       "°C", 10, True,  "ext_wez"),
    (71, "ext_wez_temp_soll", "Ext.WEZ Temperatur-Soll",    "°C", 1,  False, "ext_wez"),
    (72, "ext_wez_hours",     "Ext.WEZ Betriebsstd.",       "h",  1, False, "ext_wez"),
    (74, "ext_wez_op_mode",   "Ext.WEZ Betriebsart",        "",  1, False, "ext_wez"),

    # --- Waermepumpe 1 ---
    (79, "wp1_op_mode",      "WP1 Betriebszustand",        "",   1, False, "wp1"),
    (80, "wp1_power_soll",   "WP1 Leistungs-Soll",         "%",  1, False, "wp1"),
    (81, "wp1_hours",        "WP1 Betriebsstunden",         "h",  1, False, "wp1"),
    (82, "wp1_cycles",       "WP1 Starts",                  "",   1, False, "wp1"),
    (83, "wp1_noise_red",    "WP1 Geraeuschreduzierung",    "",   1, False, "wp1"),  # 0=Keine,1=Leicht,2=Stark
    (84, "wp1_flow_temp",    "WP1 Vorlauf Sek.",            "°C", 10, True,  "wp1"),
    (85, "wp1_return_temp",  "WP1 Ruecklauf Sek.",          "°C", 10, True,  "wp1"),
    (86, "wp1_hyd_return",   "WP1 RL Hydraulikmodul",       "°C", 10, True,  "wp1"),
    (87, "wp1_pressure",     "WP1 Wasserdruck",             "bar",10, True,  "wp1"),
    (88, "wp1_pump_soll",    "WP1 Sek.pumpe Soll",          "%",  1, False, "wp1"),
    (89, "wp1_mixer",        "WP1 Mischer RL-Anhebung",     "%",  1, False, "wp1"),
    # IR[90] Volumenstrom und IR[92] Verdichterfrequenz sind in der offiziellen
    # Parameterliste dokumentiert, werden aber von der aktuellen Firmware NICHT
    # ueber Modbus geliefert (immer 0). Diese Werte sind nur ueber die Climatix
    # Cloud API verfuegbar. Register bleiben definiert fuer zukuenftige Firmware.
    (90, "wp1_volume_flow",  "WP1 Volumenstrom*",           "m³/h",10,True, "wp1"),
    (91, "wp1_manual_mode",  "WP1 Manueller Betrieb",       "",   1, False, "wp1"),
    (92, "wp1_comp_freq",    "WP1 Verdichter Frequenz*",    "Hz", 1, False, "wp1"),

    # --- Waermepumpe 1 Erweitert ---
    (135,"wp1_defrost_lvl",  "WP1 Abtau Bedarf",            "%",  1, False, "wp1"),
    (139,"wp1_power_limit",  "WP1 Leistungsbegrenzung",     "%",  1, False, "wp1"),
    (140,"wp1_temp_soll",    "WP1 Temperatur-Soll",         "°C", 1,  False,"wp1"),
    (141,"wp1_ctrl_method",  "WP1 Regelungsmethode",        "",   1, False, "wp1"),
    (142,"wp1_ready",        "WP1 Betriebsbereitschaft",    "",   1, False, "wp1"),

    # --- Energiezaehler (DWORD, kWh) ---
    (237,"nrg_dhw_eheat_yr",  "TWW E-Heizstab Strom aktuell",   "kWh", 1, False, "energie", 2),
    (239,"nrg_dhw_eheat_ly",  "TWW E-Heizstab Strom Vorjahr",   "kWh", 1, False, "energie", 2),
    (241,"nrg_wp1_heat_el_yr","WP1 Strom Heizen aktuell",       "kWh", 1, False, "energie", 2),
    (243,"nrg_wp1_heat_el_ly","WP1 Strom Heizen Vorjahr",       "kWh", 1, False, "energie", 2),
    (245,"nrg_wp1_heat_th_yr","WP1 Waerme Heizen aktuell",      "kWh", 1, False, "energie", 2),
    (247,"nrg_wp1_heat_th_ly","WP1 Waerme Heizen Vorjahr",      "kWh", 1, False, "energie", 2),
    (249,"nrg_wp1_dhw_el_yr", "WP1 Strom WW aktuell",           "kWh", 1, False, "energie", 2),
    (251,"nrg_wp1_dhw_el_ly", "WP1 Strom WW Vorjahr",           "kWh", 1, False, "energie", 2),
    (253,"nrg_wp1_dhw_th_yr", "WP1 Waerme WW aktuell",          "kWh", 1, False, "energie", 2),
    (255,"nrg_wp1_dhw_th_ly", "WP1 Waerme WW Vorjahr",          "kWh", 1, False, "energie", 2),
]

# ----------------------------------------------------------------------------
# Holding registers (FC03/FC06) — writable setpoints and external requests.
# Each entry: (addr, key, label, unit, scale, min_val, max_val, enum_map, group)
#   enum_map: dict {raw_value: "Label"} or None for numeric values
# Requires "Freigabe externe Anforderung" to be active on the heat pump.
# ----------------------------------------------------------------------------
HOLDING_REGS = [
    # --- System / Anlage ---
    (1,  "ext_heating_req",   "Ext. Anforderung Heizen",    "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "system"),
    (2,  "ext_cooling_req",   "Ext. Anforderung Kuehlen",   "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "system"),
    (4,  "ext_heating_temp",  "Ext. VL-Soll Heizen",        "°C", 1, 0, 100, None,                                           "system"),
    (5,  "ext_cooling_temp",  "Ext. VL-Soll Kuehlen",       "°C", 1, 0, 100, None,                                           "system"),
    (7,  "sg_ready_req",      "SG Ready Vorgabe",           "",   1, 0, 3,   {0:"EVU-Sperre",1:"Normal",2:"Erhoet",3:"Max"}, "system"),
    (8,  "ext_outside_temp",  "Ext. Aussentemperatur",       "°C", 1,-100,100,None,                                           "system"),
    # --- TWW ---
    (0,  "dhw_ext_request",   "TWW Ext. Anforderung",       "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "tww"),
    (3,  "dhw_ext_temp_soll", "Ext. TWW-Soll",              "°C", 1, 0, 100, None,                                           "tww"),
    # --- WP1 Fremdsteuerung ---
    (10, "wp1_ext_mode",      "WP1 Ext. Betriebsart",       "",   1, 0, 2,   {0:"Standby",1:"Heizen",2:"Kuehlen"},           "wp1"),
    (11, "wp1_ext_ctrl",      "WP1 Regelungsmethode",        "",   1, 0, 1,   {0:"Leistung",1:"Temperatur"},                  "wp1"),
    (12, "wp1_ext_power",     "WP1 Ext. Leistungs-Soll",    "%",  1, 0, 100, None,                                           "wp1"),
    (13, "wp1_ext_temp",      "WP1 Ext. VL-Soll",           "°C", 1, 0, 100, None,                                           "wp1"),
    (14, "wp1_block_defrost", "WP1 Abtau Sperre",           "",   1, 0, 1,   {0:"Freigegeben",1:"Gesperrt"},                 "wp1"),
    # --- HK1 ---
    (36, "hk1_ext_heat_req",  "HK1 Ext. Heizen",            "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "hk1"),
    (37, "hk1_ext_heat_temp", "HK1 Ext. Soll Heizen",       "°C", 1, 0, 100, None,                                           "hk1"),
    (38, "hk1_ext_cool_req",  "HK1 Ext. Kuehlen",           "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "hk1"),
    (39, "hk1_ext_cool_temp", "HK1 Ext. Soll Kuehlen",      "°C", 1, 0, 100, None,                                           "hk1"),
    # --- HK2 ---
    (40, "hk2_ext_heat_req",  "HK2 Ext. Heizen",            "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "hk2"),
    (41, "hk2_ext_heat_temp", "HK2 Ext. Soll Heizen",       "°C", 1, 0, 100, None,                                           "hk2"),
    (42, "hk2_ext_cool_req",  "HK2 Ext. Kuehlen",           "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "hk2"),
    (43, "hk2_ext_cool_temp", "HK2 Ext. Soll Kuehlen",      "°C", 1, 0, 100, None,                                           "hk2"),
    # --- HK3 ---
    (44, "hk3_ext_heat_req",  "HK3 Ext. Heizen",            "",   1, 0, 1,   {0:"AUS",1:"EIN"},                              "hk3"),
    (45, "hk3_ext_heat_temp", "HK3 Ext. Soll Heizen",       "°C", 1, 0, 100, None,                                           "hk3"),
]

# Lookup by addr and key for quick access
_HR_BY_ADDR = {r[0]: r for r in HOLDING_REGS}
_HR_BY_KEY = {r[1]: r for r in HOLDING_REGS}

# Build lookup for DWORD registers (width=2): addr -> True
_DWORD_ADDRS = {r[0] for r in REGS if len(r) > 7 and r[7] == 2}

# Scan ranges — Modbus FC04 allows max 125 words per request.
# We split into blocks to cover the full register space.
_ADDRS = [r[0] for r in REGS]
# For DWORD regs we also need addr+1
_MAX_ADDR = max(a + (1 if a in _DWORD_ADDRS else 0) for a in _ADDRS)
_MIN_ADDR = min(_ADDRS)

_SCAN_BLOCKS = []
_blk_start = _MIN_ADDR
while _blk_start <= _MAX_ADDR:
    _blk_count = min(125, _MAX_ADDR - _blk_start + 1)
    _SCAN_BLOCKS.append((_blk_start, _blk_count))
    _blk_start += _blk_count

# Keep legacy names for backward compat in logging
SCAN_START = _MIN_ADDR
SCAN_COUNT = _MAX_ADDR - _MIN_ADDR + 1


# ----------------------------------------------------------------------------
# Configuration management
# ----------------------------------------------------------------------------
_config_lock = threading.Lock()
_config = {"host": ""}


def load_config():
    global _config
    try:
        with open(CONFIG_PATH, "r") as f:
            _config = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        _config = {"host": ""}


def save_config(cfg):
    global _config
    with _config_lock:
        _config = cfg
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)


def get_host():
    with _config_lock:
        return _config.get("host", "")


# ----------------------------------------------------------------------------
# Modbus polling (background thread, cached snapshot)
# ----------------------------------------------------------------------------
_lock = threading.Lock()
_snapshot = {"ts": 0, "ok": False, "error": None, "values": {}, "raw": {}}
_hr_snapshot = {"ts": 0, "ok": False, "values": {}}


def _decode(raw_by_addr):
    out = {}
    for reg in REGS:
        addr, key, label, unit, scale, signed, group = reg[:7]
        width = reg[7] if len(reg) > 7 else 1
        w = raw_by_addr.get(addr)
        if w is None:
            continue
        if width == 2:
            # DWORD: Middle-Endian — addr=HIGH word, addr+1=LOW word
            w_lo = raw_by_addr.get(addr + 1, 0)
            v = (w << 16) | w_lo
        else:
            v = w
            if signed and v >= 32768:
                v -= 65536
        val = v / scale if scale != 1 else v
        out[key] = {
            "addr": addr,
            "label": label,
            "unit": unit,
            "value": val,
            "group": group,
        }
    return out


def _read_holdings(client):
    """Read all defined Holding Registers and update _hr_snapshot."""
    hr_addrs = sorted(_HR_BY_ADDR.keys())
    if not hr_addrs:
        return
    start = min(hr_addrs)
    count = max(hr_addrs) - start + 1
    try:
        r = client.read_holding_registers(address=start, count=count, device_id=SLAVE)
        if r and not r.isError():
            vals = {}
            for addr, reg in _HR_BY_ADDR.items():
                idx = addr - start
                if idx < 0 or idx >= len(r.registers):
                    continue
                raw = r.registers[idx]
                _, key, label, unit, scale, mn, mx, enum_map, group = reg
                val = raw / scale if scale != 1 else raw
                vals[key] = {
                    "addr": addr, "label": label, "unit": unit, "value": val,
                    "raw": raw, "scale": scale, "min": mn, "max": mx,
                    "enum": enum_map, "group": group,
                }
            with _lock:
                _hr_snapshot.update(ts=time.time(), ok=True, values=vals)
    except Exception:
        pass


def _write_holding(addr, value):
    """Write a single Holding Register, read back to verify, log change.
    Returns dict with result info."""
    reg = _HR_BY_ADDR.get(addr)
    if not reg:
        return {"ok": False, "error": f"Unknown HR address {addr}"}
    _, key, label, unit, scale, mn, mx, enum_map, group = reg

    # Convert display value to raw
    raw_value = int(round(value * scale))
    raw_min = int(mn * scale)
    raw_max = int(mx * scale)
    if raw_value < raw_min or raw_value > raw_max:
        return {"ok": False, "error": f"Wert {value} ausserhalb {mn}..{mx}"}

    # Get old value
    with _lock:
        old_info = _hr_snapshot.get("values", {}).get(key, {})
    old_val = old_info.get("value")

    host = get_host()
    if not host:
        return {"ok": False, "error": "Keine IP konfiguriert"}

    try:
        client = ModbusTcpClient(host, port=PORT, timeout=3)
        client.connect()
        # Write
        w = client.write_register(address=addr, value=raw_value, device_id=SLAVE)
        if w.isError():
            client.close()
            return {"ok": False, "error": f"Schreibfehler: {w}"}
        # Read back to verify
        time.sleep(0.3)
        r = client.read_holding_registers(address=addr, count=1, device_id=SLAVE)
        client.close()

        if r and not r.isError():
            read_back_raw = r.registers[0]
            read_back = read_back_raw / scale if scale != 1 else read_back_raw
            verified = (read_back_raw == raw_value)
        else:
            read_back = None
            verified = False

        # Log to changelog
        try:
            history_db.log_change(addr, key, label, old_val, value, verified, read_back)
        except Exception:
            pass

        return {
            "ok": True, "verified": verified,
            "addr": addr, "key": key, "label": label,
            "old_val": old_val, "new_val": value, "read_back": read_back,
        }
    except Exception as e:
        return {"ok": False, "error": repr(e)}


def _poll_loop():
    client = None
    while True:
        host = get_host()
        if not host:
            with _lock:
                _snapshot.update(ts=time.time(), ok=False,
                                 error="Keine IP konfiguriert")
            time.sleep(3)
            continue
        try:
            if client is None or not client.connected:
                if client:
                    try:
                        client.close()
                    except Exception:
                        pass
                client = ModbusTcpClient(host, port=PORT, timeout=3)
                client.connect()
            # Read all scan blocks (max 125 regs per Modbus request)
            raw_by_addr = {}
            read_ok = True
            for blk_start, blk_count in _SCAN_BLOCKS:
                r = client.read_input_registers(
                    address=blk_start, count=blk_count, device_id=SLAVE
                )
                if r and not r.isError():
                    for i, w in enumerate(r.registers):
                        raw_by_addr[blk_start + i] = w
                else:
                    read_ok = False
                    break
            if read_ok:
                values = _decode(raw_by_addr)
                with _lock:
                    _snapshot.update(
                        ts=time.time(), ok=True, error=None,
                        values=values, raw=raw_by_addr,
                    )
                try:
                    history_db.log_snapshot(values)
                except Exception:
                    pass
                # Also read Holding Registers (FC03) for control panel
                _read_holdings(client)
            else:
                with _lock:
                    _snapshot.update(ts=time.time(), ok=False, error=str(r))
        except Exception as e:
            with _lock:
                _snapshot.update(ts=time.time(), ok=False, error=repr(e))
            try:
                client.close()
            except Exception:
                pass
            client = None
        time.sleep(3)


# ----------------------------------------------------------------------------
# HTML (embedded)
# ----------------------------------------------------------------------------
INDEX_HTML = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Vitocal 250-A Pro</title>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0a0e14">
<style>
/* ========== CSS Reset & Variables ========== */
:root{
  --bg:#0a0e14; --panel:#111820; --panel2:#161d26; --border:#222d3a;
  --text:#e6edf3; --muted:#7d8590; --accent:#58a6ff;
  --ok:#3fb950; --warn:#d29922; --err:#f85149;
  --flow:#f85149; --ret:#58a6ff;
  --radius:12px;
  --t-cold:#58a6ff; --t-cool:#79b8ff; --t-warm:#ffc277;
  --t-hot:#ff8a85; --t-vhot:#f85149;
}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-text-size-adjust:100%;height:100%}
body{background:var(--bg);color:var(--text);
     font:14px/1.5 'Inter',-apple-system,'Segoe UI',Roboto,sans-serif;
     min-height:100%;overflow-x:hidden}

/* ========== Setup Screen ========== */
#setup-screen{
  display:flex;align-items:center;justify-content:center;
  min-height:100vh;padding:20px;
}
#setup-screen .setup-card{
  background:var(--panel);border:1px solid var(--border);border-radius:16px;
  padding:40px;max-width:440px;width:100%;text-align:center;
  box-shadow:0 8px 32px rgba(0,0,0,.4);
}
#setup-screen h1{font-size:24px;margin-bottom:6px;font-weight:700}
#setup-screen .sub{color:var(--muted);font-size:14px;margin-bottom:28px}
#setup-screen input[type=text]{
  width:100%;padding:14px 16px;border:1px solid var(--border);
  border-radius:10px;background:var(--bg);color:var(--text);
  font-size:16px;text-align:center;outline:none;transition:.2s;
  font-family:ui-monospace,monospace;
}
#setup-screen input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(88,166,255,.15)}
#setup-screen .hint{color:var(--muted);font-size:12px;margin-top:8px}
#setup-screen button{
  margin-top:20px;width:100%;padding:14px;border:none;border-radius:10px;
  background:var(--accent);color:#fff;font-size:15px;font-weight:600;
  cursor:pointer;transition:.15s;
}
#setup-screen button:hover{background:#4090ef}
#setup-screen .err{color:var(--err);font-size:13px;margin-top:12px;min-height:20px}

/* ========== Header ========== */
header{
  display:flex;align-items:center;justify-content:space-between;
  gap:12px;padding:10px 16px;border-bottom:1px solid var(--border);
  background:linear-gradient(180deg,#131a24,#0d1219);
  position:sticky;top:0;z-index:100;backdrop-filter:blur(10px);
}
header h1{font-size:16px;font-weight:700;white-space:nowrap}
header .sub{color:var(--muted);font-weight:400;font-size:13px}
.meta{display:flex;gap:12px;align-items:center;font-size:12px;color:var(--muted);flex-wrap:wrap;justify-content:flex-end}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;
     background:var(--muted);margin-right:4px;vertical-align:middle}
.dot.ok{background:var(--ok)} .dot.err{background:var(--err)}
.btn-icon{background:none;border:1px solid var(--border);border-radius:8px;
          color:var(--muted);padding:6px 10px;cursor:pointer;font-size:13px;transition:.15s}
.btn-icon:hover{border-color:var(--accent);color:var(--text)}
.toggle{display:inline-flex;align-items:center;gap:6px;cursor:pointer;
        padding:5px 10px;border:1px solid var(--border);border-radius:999px;
        background:#0f141c;user-select:none;font-size:12px;color:var(--muted)}
.toggle input{appearance:none;width:26px;height:14px;border-radius:999px;
              background:#2a3140;position:relative;cursor:pointer;transition:.15s;margin:0;flex-shrink:0}
.toggle input::after{content:"";position:absolute;top:2px;left:2px;width:10px;height:10px;
                     background:#8b949e;border-radius:50%;transition:.15s}
.toggle input:checked{background:#1f6feb}
.toggle input:checked::after{left:14px;background:#fff}
.toggle.on{color:var(--text);border-color:#1f6feb}

/* ========== Main Layout ========== */
main{padding:16px;max-width:1360px;margin:0 auto}

/* ========== Schematic ========== */
.scheme-wrap{background:var(--panel);border:1px solid var(--border);
             border-radius:var(--radius);padding:8px;overflow-x:auto;
             -webkit-overflow-scrolling:touch}
svg.schem{display:block;min-width:900px;width:100%;height:auto;font-family:inherit}

.pipe{fill:none;stroke-width:6;stroke-linecap:round;stroke-linejoin:round;
      stroke-dasharray:14 6;animation:dash 1.6s linear infinite}
.pipe.flow{stroke:var(--flow)} .pipe.ret{stroke:var(--ret)} .pipe.dhw{stroke:#ff9e64}
@keyframes dash{to{stroke-dashoffset:-40}}
.box{fill:#141a24;stroke:var(--border);stroke-width:2}
.box-hdr{fill:#e6edf3;font-size:13px;font-weight:600}
.box-sub{fill:var(--muted);font-size:11px}
.val{fill:#e6edf3;font-weight:700}
.u{fill:var(--muted);font-weight:400}
.lbl{fill:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.pipe-lbl{font-size:12px;font-weight:700;paint-order:stroke;
          stroke:#0a0e14;stroke-width:4;stroke-linejoin:round}
.pipe-lbl.flow-t{fill:#ff8a85} .pipe-lbl.ret-t{fill:#79b8ff}

.hp-body{fill:#141a24;stroke:#3b4252;stroke-width:2}
.hp-grill{stroke:#3b4252;stroke-width:1.2}
.fan-ring{fill:#0b1019;stroke:#3b4252;stroke-width:2}
.fan-hub{fill:#3b4252}
.fan-blades{fill:#58a6ff;opacity:.85;transform-origin:0 0;animation:spin 4s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}

.tank-body{stroke:var(--border);stroke-width:2}
.tank-strat{fill:none;stroke:#2a3140;stroke-width:1;stroke-dasharray:3 4}
.tank-tag{fill:var(--muted);font-size:11px}
.tank-tag .val{font-size:13px}
.tank-label{fill:#e6edf3;font-size:13px;font-weight:600}
.tank-sub{fill:var(--muted);font-size:11px}

.pump-ring{fill:#0f141c;stroke:var(--ok);stroke-width:2.5;animation:pulse 2.4s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.55}}
.mix-ring{fill:#0f141c;stroke:var(--warn);stroke-width:2.5}
.sym{fill:#e6edf3;font-size:12px;font-weight:700;text-anchor:middle}
.mix-val{fill:#d29922;font-size:11px;font-weight:700;text-anchor:middle;
         paint-order:stroke;stroke:#0a0e14;stroke-width:3}

.hk-panel{fill:#0f141c;stroke:var(--border);stroke-width:1.5}
.hk-title{fill:#e6edf3;font-size:12px;font-weight:700}
.hk-vals{fill:var(--muted);font-size:11px}

.stats-bg{fill:#0f141c;stroke:var(--border)}
.stat-lbl{fill:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.06em}
.stat-v{fill:#e6edf3;font-size:20px;font-weight:700}
.stat-v .u{fill:var(--muted);font-size:13px;font-weight:400}

/* ========== Data Cards Grid ========== */
.section{margin-top:16px}
.section-title{font-size:12px;font-weight:700;text-transform:uppercase;
               letter-spacing:.08em;color:var(--muted);margin-bottom:10px;
               padding:0 2px;display:flex;align-items:center;gap:8px}
.section-title::after{content:"";flex:1;height:1px;background:var(--border)}
.grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(160px,1fr))}
.card{background:var(--panel);border:1px solid var(--border);
      border-radius:10px;padding:12px 14px;position:relative;
      transition:border-color .2s,box-shadow .2s}
.card:hover{border-color:#3a4555;box-shadow:0 2px 12px rgba(0,0,0,.3)}
.card .label{font-size:11px;color:var(--muted);
             text-transform:uppercase;letter-spacing:.03em;line-height:1.3}
.card .value{font-size:22px;font-weight:700;margin-top:4px;
             font-variant-numeric:tabular-nums;transition:color .4s}
.card .unit{font-size:13px;color:var(--muted);margin-left:2px;font-weight:400}
.card .addr{position:absolute;top:6px;right:10px;
            font-size:10px;color:#343b44;font-family:ui-monospace,monospace}
.card .bar{position:absolute;bottom:0;left:0;right:0;height:3px;
           border-radius:0 0 10px 10px;transition:background .6s}


/* ========== Chart Section ========== */
.chart-section{margin-top:16px;background:var(--panel);border:1px solid var(--border);
               border-radius:var(--radius);padding:16px}
.chart-header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:12px}
.chart-header h2{font-size:16px;font-weight:700;margin:0}
.chart-nav{display:flex;align-items:center;gap:6px}
.day-picker{background:var(--bg);color:var(--text);border:1px solid var(--border);
            border-radius:8px;padding:6px 10px;font-size:13px;font-family:inherit;
            outline:none;cursor:pointer;color-scheme:dark}
.day-picker:focus{border-color:var(--accent)}
.chart-presets{display:flex;gap:6px;margin-bottom:14px;flex-wrap:wrap}
.preset{background:var(--bg);color:var(--muted);border:1px solid var(--border);
        border-radius:999px;padding:5px 14px;font-size:12px;cursor:pointer;
        transition:.15s;font-family:inherit}
.preset:hover{border-color:var(--accent);color:var(--text)}
.preset.active{background:#1f3a5f;border-color:#1f6feb;color:var(--accent)}
.chart-container{position:relative;height:350px;width:100%}
.chart-container canvas{width:100%!important;height:100%!important}
@media(max-width:768px){
  .chart-container{height:260px}
  .chart-header{flex-direction:column;align-items:flex-start}
  .chart-presets{gap:4px}
  .preset{padding:4px 10px;font-size:11px}
}

/* ========== Tabs ========== */
.tab-bar{display:flex;gap:0;border-bottom:2px solid var(--border);margin-bottom:0;
         padding:0 16px;background:var(--panel)}
.tab-btn{padding:10px 20px;border:none;background:none;color:var(--muted);
         font-size:13px;font-weight:600;cursor:pointer;border-bottom:2px solid transparent;
         margin-bottom:-2px;transition:.15s;font-family:inherit}
.tab-btn:hover{color:var(--text)}
.tab-btn.active{color:var(--accent);border-bottom-color:var(--accent)}
.tab-pane{display:none}
.tab-pane.active{display:block}

/* ========== Alle Daten Tabelle ========== */
.data-table-wrap{padding:16px;max-width:1360px;margin:0 auto}
.data-table{width:100%;border-collapse:collapse;font-size:13px}
.data-table th{text-align:left;padding:8px 12px;color:var(--muted);font-size:11px;
               text-transform:uppercase;letter-spacing:.05em;border-bottom:2px solid var(--border);
               position:sticky;top:0;background:var(--bg);z-index:1}
.data-table td{padding:6px 12px;border-bottom:1px solid var(--border)}
.data-table tr:hover{background:var(--panel2)}
.data-table .grp{color:var(--accent);font-weight:600;text-transform:uppercase;font-size:11px;letter-spacing:.04em}
.data-table .addr{color:#343b44;font-family:ui-monospace,monospace;font-size:12px}
.data-table .val{font-weight:700;font-variant-numeric:tabular-nums}
.data-table .unit-col{color:var(--muted)}
.data-filter{padding:16px 16px 0;max-width:1360px;margin:0 auto;display:flex;gap:10px;align-items:center}
.data-filter input{flex:1;max-width:300px;padding:8px 12px;border:1px solid var(--border);
                   border-radius:8px;background:var(--bg);color:var(--text);font-size:13px;
                   font-family:inherit;outline:none}
.data-filter input:focus{border-color:var(--accent)}
.data-filter .count{color:var(--muted);font-size:12px}

/* ========== Beta Dashboard ========== */
.beta-wrap{padding:16px;max-width:1360px;margin:0 auto}
.beta-toolbar{display:flex;align-items:center;gap:12px;margin-bottom:16px}
.beta-lock{padding:10px 20px;border:2px solid var(--border);border-radius:10px;background:var(--panel);
           color:var(--muted);font-size:14px;font-weight:600;cursor:pointer;transition:.2s;font-family:inherit}
.beta-lock:hover{border-color:var(--accent);color:var(--text)}
.beta-lock.unlocked{border-color:var(--warn);color:var(--warn);background:#2a1c1c}
.beta-lock-hint{font-size:12px;color:var(--muted)}
.beta-grid{display:grid;gap:14px;grid-template-columns:1fr 1fr 1fr;grid-template-rows:auto}
@media(max-width:900px){.beta-grid{grid-template-columns:1fr 1fr}}
@media(max-width:600px){.beta-grid{grid-template-columns:1fr}}
.bp{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:16px;position:relative}
.bp-title{font-size:13px;font-weight:700;margin-bottom:10px;display:flex;align-items:center;gap:8px}
.bp-title .bp-icon{font-size:18px}
.bp-rows{display:flex;flex-direction:column;gap:6px}
.bp-row{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:32px}
.bp-label{font-size:12px;color:var(--muted);flex:1;min-width:0}
.bp-val{font-size:15px;font-weight:700;font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
.bp-unit{font-size:11px;color:var(--muted);margin-left:2px;font-weight:400}
.bp-edit{display:none;align-items:center;gap:4px}
.bp-edit.active{display:flex}
.bp-edit .bp-arr{width:28px;height:28px;border:1px solid var(--border);border-radius:6px;background:var(--bg);
                color:var(--text);font-size:16px;cursor:pointer;display:flex;align-items:center;justify-content:center;
                transition:.15s;font-family:inherit;padding:0}
.bp-edit .bp-arr:hover{border-color:var(--accent);background:#1a2233}
.bp-edit .bp-arr:active{background:var(--accent);color:#fff}
.bp-edit input{width:60px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;background:var(--bg);
              color:var(--text);font-size:14px;text-align:center;font-family:ui-monospace,monospace;outline:none}
.bp-edit input:focus{border-color:var(--accent)}
.bp-edit .bp-send{padding:4px 10px;border:none;border-radius:6px;background:var(--accent);color:#fff;
                  font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap}
.bp-edit .bp-send:hover{background:#4090ef}
.bp-status{font-size:10px;position:absolute;bottom:4px;right:10px}
.bp-separator{height:1px;background:var(--border);margin:4px 0}
.bp .bp-mode{font-size:12px;color:var(--accent);font-weight:600}
.bp-wide{grid-column:1/-1}
.bp-pipe{display:flex;align-items:center;gap:12px;padding:8px 14px;background:var(--panel);
         border:1px solid var(--border);border-radius:10px}
.bp-pipe .bp-pipe-dot{width:10px;height:10px;border-radius:50%;flex-shrink:0}
.bp-pipe .bp-pipe-label{font-size:12px;color:var(--muted);flex:1}
.bp-pipe .bp-pipe-val{font-size:15px;font-weight:700}

/* ========== Steuerung Tab ========== */
.ctrl-wrap{padding:16px;max-width:1360px;margin:0 auto}
.ctrl-warn{background:#2a1c1c;border:1px solid #5a3030;border-radius:8px;padding:12px 16px;
           margin-bottom:16px;font-size:13px;color:#ff9e64}
.ctrl-warn b{color:#f85149}
.ctrl-group{margin-bottom:20px}
.ctrl-group-title{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;
                  color:var(--muted);margin-bottom:10px;display:flex;align-items:center;gap:8px}
.ctrl-group-title::after{content:"";flex:1;height:1px;background:var(--border)}
.ctrl-grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(280px,1fr))}
.ctrl-card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px;
           position:relative;transition:.2s}
.ctrl-card:hover{border-color:#3a4555}
.ctrl-card .c-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}
.ctrl-card .c-addr{position:absolute;top:8px;right:12px;font-size:10px;color:#343b44;font-family:ui-monospace,monospace}
.ctrl-card .c-current{font-size:12px;color:var(--muted);margin:6px 0 8px}
.ctrl-card .c-current b{color:var(--text);font-size:14px}
.ctrl-card .c-row{display:flex;gap:8px;align-items:center}
.ctrl-card select,.ctrl-card input[type=number]{
  flex:1;padding:8px 10px;border:1px solid var(--border);border-radius:6px;
  background:var(--bg);color:var(--text);font-size:14px;font-family:inherit;outline:none}
.ctrl-card select:focus,.ctrl-card input:focus{border-color:var(--accent)}
.ctrl-card .c-unit{color:var(--muted);font-size:13px;min-width:30px}
.ctrl-card .c-btn{padding:8px 16px;border:none;border-radius:6px;background:var(--accent);
                  color:#fff;font-size:13px;font-weight:600;cursor:pointer;transition:.15s;white-space:nowrap}
.ctrl-card .c-btn:hover{background:#4090ef}
.ctrl-card .c-btn:disabled{opacity:.4;cursor:not-allowed}
.ctrl-card .c-status{font-size:12px;margin-top:6px;min-height:18px}
.c-ok{color:var(--ok)} .c-err{color:var(--err)} .c-pending{color:var(--warn)}

/* Changelog */
.changelog-section{margin-top:24px}
.changelog-table{width:100%;border-collapse:collapse;font-size:12px}
.changelog-table th{text-align:left;padding:6px 10px;color:var(--muted);font-size:11px;
                    text-transform:uppercase;border-bottom:2px solid var(--border);
                    position:sticky;top:0;background:var(--bg)}
.changelog-table td{padding:5px 10px;border-bottom:1px solid var(--border)}
.changelog-table tr:hover{background:var(--panel2)}
.changelog-wrap{max-height:400px;overflow-y:auto;border:1px solid var(--border);border-radius:8px}

details{margin-top:14px}
details summary{cursor:pointer;color:var(--accent);font-size:12px}
#raw{font:12px/1.5 ui-monospace,monospace;color:var(--muted);
     background:var(--bg);border:1px solid var(--border);
     border-radius:8px;padding:12px;overflow:auto;margin-top:8px;max-height:400px}
footer{padding:14px 16px;color:var(--muted);font-size:11px;text-align:center;
       border-top:1px solid var(--border);margin-top:20px}

/* ========== Settings Modal ========== */
.modal-overlay{position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:200;
               display:flex;align-items:center;justify-content:center;padding:20px;
               backdrop-filter:blur(4px)}
.modal-overlay[hidden]{display:none}
.modal{background:var(--panel);border:1px solid var(--border);border-radius:16px;
       padding:28px;max-width:420px;width:100%;box-shadow:0 12px 40px rgba(0,0,0,.5)}
.modal h2{font-size:18px;margin-bottom:16px}
.modal label{display:block;font-size:12px;color:var(--muted);margin-bottom:6px;text-transform:uppercase;letter-spacing:.05em}
.modal input[type=text]{
  width:100%;padding:10px 12px;border:1px solid var(--border);
  border-radius:8px;background:var(--bg);color:var(--text);
  font-size:14px;font-family:ui-monospace,monospace;outline:none;transition:.2s;
}
.modal input:focus{border-color:var(--accent)}
.modal .actions{display:flex;gap:10px;margin-top:20px}
.modal .actions button{flex:1;padding:10px;border:none;border-radius:8px;
                       font-size:14px;font-weight:600;cursor:pointer;transition:.15s}
.modal .btn-primary{background:var(--accent);color:#fff}
.modal .btn-primary:hover{background:#4090ef}
.modal .btn-secondary{background:var(--panel2);color:var(--text);border:1px solid var(--border)}
.modal .btn-secondary:hover{border-color:var(--accent)}

/* ========== Responsive ========== */
@media(max-width:768px){
  header{flex-direction:column;align-items:flex-start;gap:8px;padding:10px 12px}
  header h1{font-size:15px}
  .meta{width:100%;justify-content:flex-start;gap:8px}
  main{padding:10px}
  .grid{grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}
  .card .value{font-size:18px}
  .stat-v{font-size:16px!important}
  .stat-lbl{font-size:9px!important}
  .scheme-wrap{border-radius:8px;padding:4px}
  .hk-panel{display:none}
  footer{font-size:10px}
}
@media(max-width:480px){
  .grid{grid-template-columns:repeat(2,1fr);gap:6px}
  .card{padding:10px}
  .card .value{font-size:16px}
  .card .label{font-size:10px}
}
</style>
</head>
<body>

<!-- ====== Setup Screen ====== -->
<div id="setup-screen" style="display:none">
  <div class="setup-card">
    <h1>Vitocal Dashboard</h1>
    <p class="sub">Gib die IP-Adresse deiner Waermepumpe ein</p>
    <input type="text" id="setup-ip" placeholder="z.B. 192.168.1.100" autocomplete="off" spellcheck="false">
    <p class="hint">Die IP findest du in deinem Router (z.B. FritzBox) unter den Netzwerkgeraeten.</p>
    <button id="setup-btn">Verbinden</button>
    <p class="err" id="setup-err"></p>
  </div>
</div>

<!-- ====== Dashboard ====== -->
<div id="dashboard" style="display:none">
<header>
  <h1>Vitocal 250-A Pro <span class="sub" id="header-host"></span></h1>
  <div class="meta">
    <span id="status"><span class="dot"></span>verbinde...</span>
    <span id="updated"></span>
    <span id="clock"></span>
    <button class="btn-icon" id="settings-btn" title="Einstellungen">&#9881;</button>
  </div>
</header>

<div class="tab-bar">
  <button class="tab-btn active" data-tab="dashboard">Dashboard</button>
  <button class="tab-btn" data-tab="beta">Beta-Dashboard</button>
  <button class="tab-btn" data-tab="alle-daten">Alle Daten</button>
  <button class="tab-btn" data-tab="steuerung">Steuerung</button>
</div>

<div id="tab-dashboard" class="tab-pane active">
<main>
<div class="scheme-wrap">
<svg class="schem" viewBox="0 0 1280 1000" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="tank-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2a1c1c"/>
      <stop offset="0.35" stop-color="#22202a"/>
      <stop offset="1" stop-color="#0f1520"/>
    </linearGradient>
  </defs>

  <!-- =============================================================== -->
  <!--  ROW 1: System-Status + Aussentemperatur  (y: 20..90)           -->
  <!-- =============================================================== -->
  <g transform="translate(40 20)">
    <rect class="box" width="190" height="70" rx="8"/>
    <text class="lbl" x="14" y="18">Aussentemperatur</text>
    <text class="stat-v" x="14" y="48"><tspan class="val" id="v-outdoor">--</tspan><tspan class="u"> deg C</tspan></text>
  </g>
  <!-- System-Betriebsart oben rechts -->
  <g transform="translate(1000 20)">
    <rect class="box" width="240" height="70" rx="8"/>
    <text class="lbl" x="14" y="18">Anlage</text>
    <text fill="#e6edf3" font-size="14" font-weight="700" x="14" y="38" id="v-sys-mode-txt">--</text>
    <text fill="var(--muted)" font-size="11" x="14" y="56">VL-Soll <tspan class="val" id="v-flow-soll">--</tspan> deg C</text>
  </g>

  <!-- =============================================================== -->
  <!--  ROW 2: WP | Pipes+Pumpe | Puffer | Pipes | HK1-3              -->
  <!-- =============================================================== -->

  <!-- === Waermepumpe (x:40..240, y:120..420) === -->
  <g>
    <rect class="hp-body" x="40" y="120" width="200" height="300" rx="10"/>
    <!-- Lueftungsgitter unten -->
    <line class="hp-grill" x1="52" y1="380" x2="228" y2="380"/>
    <line class="hp-grill" x1="52" y1="388" x2="228" y2="388"/>
    <line class="hp-grill" x1="52" y1="396" x2="228" y2="396"/>
    <!-- Ventilator -->
    <g transform="translate(140 310)">
      <circle class="fan-ring" r="50"/>
      <g class="fan-blades">
        <path d="M0,-40 C11,-25 11,-11 0,0 C-11,-11 -11,-25 0,-40 Z"/>
        <path d="M40,0 C25,11 11,11 0,0 C11,-11 25,-11 40,0 Z"/>
        <path d="M0,40 C-11,25 -11,11 0,0 C11,11 11,25 0,40 Z"/>
        <path d="M-40,0 C-25,-11 -11,-11 0,0 C-11,11 -25,11 -40,0 Z"/>
      </g>
      <circle class="fan-hub" r="5"/>
    </g>
    <!-- Titel -->
    <text class="box-hdr" x="140" y="142" text-anchor="middle">Waermepumpe 1</text>
    <!-- Leistungs-Soll (Hauptwert) -->
    <text fill="#e6edf3" font-size="28" font-weight="700" x="140" y="185" text-anchor="middle">
      <tspan class="val" id="v-wp1-pwr">--</tspan><tspan fill="var(--muted)" font-size="14"> %</tspan>
    </text>
    <!-- Betriebszustand -->
    <text fill="var(--muted)" font-size="11" x="140" y="205" text-anchor="middle" id="v-wp1-mode-txt">--</text>
    <!-- Druck + Pumpe -->
    <text fill="var(--muted)" font-size="11" x="140" y="245" text-anchor="middle">
      Druck <tspan fill="#e6edf3" font-weight="700" id="v-psys">--</tspan> bar
      &#160;&#160;Pumpe <tspan fill="#e6edf3" font-weight="700" id="v-wp1-pump2">--</tspan>%
    </text>
    <text class="box-sub" x="140" y="370" text-anchor="middle">Vitocal 250-A Pro</text>
  </g>

  <!-- === Pipes WP -> Puffer (Vorlauf rot, oben) === -->
  <path class="pipe flow" d="M 240 200 H 360 V 155 H 490"/>
  <!-- WP1 VL Sek. Temp auf der Pipe nahe WP -->
  <text class="pipe-lbl flow-t" x="260" y="190" font-size="11">
    WP1 <tspan class="val" id="v-wp1-flow">--</tspan>
  </text>
  <!-- Anlagen-VL Temp auf der Pipe nahe Puffer -->
  <text class="pipe-lbl flow-t" x="360" y="143">VL <tspan class="val" id="v-flow-main">--</tspan> deg C</text>

  <!-- Sekundaerpumpe auf dem Vorlauf -->
  <g transform="translate(300 200)">
    <circle class="pump-ring" r="16"/>
    <text class="sym" x="0" y="5">P</text>
  </g>
  <text fill="var(--ok)" font-size="10" font-weight="600" x="300" y="230" text-anchor="middle"><tspan id="v-wp1-pump">--</tspan>%</text>

  <!-- === Pipes Puffer -> WP (Ruecklauf blau, unten) === -->
  <path class="pipe ret" d="M 490 480 H 360 V 340 H 240"/>
  <!-- WP1 RL Sek. Temp nahe WP -->
  <text class="pipe-lbl ret-t" x="260" y="353" font-size="11">
    WP1 <tspan class="val" id="v-wp1-ret">--</tspan>
  </text>
  <!-- Anlagen-RL Temp nahe Puffer -->
  <text class="pipe-lbl ret-t" x="360" y="498">RL <tspan class="val" id="v-return-main">--</tspan> deg C</text>

  <!-- Mischer RL-Anhebung zwischen Pipes -->
  <g transform="translate(290 270)">
    <text fill="var(--muted)" font-size="10" text-anchor="middle">
      Mischer <tspan fill="#d29922" font-weight="600" id="v-wp1-mixval">--</tspan>%
    </text>
  </g>

  <!-- === Pufferspeicher (x:490..650, y:120..520) === -->
  <g>
    <path class="tank-body" d="M 490 145 Q 490 117 570 117 Q 650 117 650 145
          L 650 500 Q 650 528 570 528 Q 490 528 490 500 Z" fill="url(#tank-grad)"/>
    <!-- Schichtungsgrenzen -->
    <line class="tank-strat" x1="500" y1="210" x2="640" y2="210"/>
    <line class="tank-strat" x1="500" y1="290" x2="640" y2="290"/>
    <line class="tank-strat" x1="500" y1="370" x2="640" y2="370"/>
    <line class="tank-strat" x1="500" y1="440" x2="640" y2="440"/>
    <!-- 4 Sensor-Tags links -->
    <g class="tank-tag" text-anchor="end">
      <circle id="buf-dot-top" cx="490" cy="175" r="3" fill="#ff8a85"/>
      <text x="482" y="179">T1 oben <tspan class="val" id="v-buf-top">--</tspan></text>
      <circle id="buf-dot-topmid" cx="490" cy="250" r="3" fill="#ffc277"/>
      <text x="482" y="254">T2 mitte-o. <tspan class="val" id="v-buf-topmid">--</tspan></text>
      <circle id="buf-dot-lowmid" cx="490" cy="330" r="3" fill="#ffe479"/>
      <text x="482" y="334">T3 mitte-u. <tspan class="val" id="v-buf-lowmid">--</tspan></text>
      <circle id="buf-dot-bottom" cx="490" cy="465" r="3" fill="#79b8ff"/>
      <text x="482" y="469">T4 unten <tspan class="val" id="v-buf-bottom">--</tspan></text>
    </g>
    <!-- Puffer-Soll rechts im Tank -->
    <text fill="var(--muted)" font-size="10" x="570" y="160" text-anchor="middle">
      Soll <tspan fill="#d2a8ff" font-weight="700" id="v-buf-soll">--</tspan> deg C
    </text>
    <text class="tank-label" x="570" y="548" text-anchor="middle">Pufferspeicher</text>
    <text class="tank-sub" x="570" y="565" text-anchor="middle">
      Fuellstand <tspan class="val" id="v-buf-fill">--</tspan>%
      &#160;&#160;<tspan id="v-buf-mode-txt">--</tspan>
    </text>
  </g>

  <!-- === Pipes Puffer -> HK Verteiler === -->
  <path class="pipe flow" d="M 650 190 H 720 V 220 H 780"/>
  <path class="pipe flow" d="M 650 310 H 780"/>
  <path class="pipe flow" d="M 650 410 H 720 V 400 H 780"/>

  <!-- === HK1 (y-Mitte: 220) === -->
  <g id="hk-row-1">
    <path class="pipe flow" d="M 780 220 H 840"/>
    <circle class="mix-ring" cx="862" cy="220" r="18"/>
    <text class="sym" x="862" y="225">M</text>
    <text class="mix-val" x="862" y="255"><tspan id="v-hk1-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 880 220 H 920"/>
    <circle class="pump-ring" cx="942" cy="220" r="16"/>
    <text class="sym" x="942" y="225">P</text>
    <path class="pipe flow" d="M 958 220 H 990"/>
    <g transform="translate(995 196)">
      <rect class="hk-panel" width="245" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK1 -- Heizkreis 1</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk1-ist">--</tspan> / Soll <tspan class="val" id="v-hk1-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- === HK2 (y-Mitte: 310) === -->
  <g id="hk-row-2">
    <path class="pipe flow" d="M 780 310 H 840"/>
    <circle class="mix-ring" cx="862" cy="310" r="18"/>
    <text class="sym" x="862" y="315">M</text>
    <text class="mix-val" x="862" y="345"><tspan id="v-hk2-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 880 310 H 920"/>
    <circle class="pump-ring" cx="942" cy="310" r="16"/>
    <text class="sym" x="942" y="315">P</text>
    <path class="pipe flow" d="M 958 310 H 990"/>
    <g transform="translate(995 286)">
      <rect class="hk-panel" width="245" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK2 -- Heizkreis 2</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk2-ist">--</tspan> / Soll <tspan class="val" id="v-hk2-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- === HK3 (y-Mitte: 400) === -->
  <g id="hk-row-3">
    <path class="pipe flow" d="M 780 400 H 840"/>
    <circle class="mix-ring" cx="862" cy="400" r="18"/>
    <text class="sym" x="862" y="405">M</text>
    <text class="mix-val" x="862" y="435"><tspan id="v-hk3-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 880 400 H 920"/>
    <circle class="pump-ring" cx="942" cy="400" r="16"/>
    <text class="sym" x="942" y="405">P</text>
    <path class="pipe flow" d="M 958 400 H 990"/>
    <g transform="translate(995 376)">
      <rect class="hk-panel" width="245" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK3 -- Heizkreis 3</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk3-ist">--</tspan> / Soll <tspan class="val" id="v-hk3-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- =============================================================== -->
  <!--  ROW 3: Frischwasserstation am Puffer  (y: 580..750)            -->
  <!--  Heizseite vom Puffer, Trinkseite Kaltwasser/Warmwasser         -->
  <!-- =============================================================== -->

  <!-- Heizseite: Puffer rechts -> runter zur FWS (Vorlauf, rot) -->
  <path class="pipe flow" d="M 650 210 H 680 V 630 H 650"/>
  <!-- Heizseite: FWS Ruecklauf -> hoch -> Puffer rechts (blau) -->
  <path class="pipe ret" d="M 650 690 H 680 V 465 H 650"/>
  <text fill="#ff8a85" font-size="10" font-weight="600" x="685" y="600">heiss</text>
  <text fill="#79b8ff" font-size="10" font-weight="600" x="685" y="710">kalt</text>

  <!-- FWS Gehaeuse -->
  <g transform="translate(430 610)">
    <rect fill="#141a24" stroke="#3b4252" stroke-width="2" x="0" y="0" width="220" height="100" rx="8"/>
    <text fill="#e6edf3" font-size="12" font-weight="700" x="110" y="18" text-anchor="middle">Frischwasserstation</text>
    <!-- Waermetauscher-Symbol -->
    <path d="M 20 34 Q 50 22 80 34 Q 110 46 140 34 Q 170 22 200 34" fill="none" stroke="#ff9e64" stroke-width="2" opacity="0.7"/>
    <path d="M 20 50 Q 50 38 80 50 Q 110 62 140 50 Q 170 38 200 50" fill="none" stroke="#58a6ff" stroke-width="2" opacity="0.7"/>
    <path d="M 20 64 Q 50 52 80 64 Q 110 76 140 64 Q 170 52 200 64" fill="none" stroke="#ff9e64" stroke-width="1.5" opacity="0.4"/>
    <text fill="var(--muted)" font-size="9" x="110" y="82" text-anchor="middle">Plattenwaermetauscher</text>
    <!-- TWW Vorlauf-Temp im FWS-Kasten -->
    <text fill="#ff9e64" font-size="11" font-weight="600" x="110" y="96" text-anchor="middle">
      VL <tspan class="val" id="v-dhw-vl">--</tspan> deg C
    </text>
  </g>

  <!-- TWW-Infopanel (Soll, Fuellstand, Speichertemps) rechts neben FWS -->
  <g transform="translate(670 610)">
    <rect class="box" width="200" height="100" rx="8"/>
    <text class="lbl" x="14" y="18">Trinkwarmwasser (TWW)</text>
    <text fill="var(--muted)" font-size="11" x="14" y="38">
      Speicher oben <tspan fill="#ff8a85" font-weight="700" id="v-dhw-top">--</tspan>
      &#160;unten <tspan fill="#79b8ff" font-weight="700" id="v-dhw-bot">--</tspan> deg C
    </text>
    <text fill="var(--muted)" font-size="11" x="14" y="58">
      Soll <tspan fill="#d2a8ff" font-weight="700" id="v-dhw-soll">--</tspan> deg C
      &#160;&#160;Fuellstand <tspan fill="#e6edf3" font-weight="700" id="v-dhw-fill">--</tspan>%
    </text>
    <text fill="var(--muted)" font-size="11" x="14" y="78">
      Ladepumpe <tspan fill="#e6edf3" font-weight="700" id="v-dhw-pump">--</tspan>%
      &#160;&#160;E-Heizstab <tspan fill="#e6edf3" font-weight="700" id="v-dhw-eh">--</tspan> h
    </text>
  </g>

  <!-- Kaltwasser rein von links -->
  <path class="pipe" style="stroke:#58a6ff" d="M 100 690 H 430"/>
  <text fill="#58a6ff" font-size="11" font-weight="600" x="100" y="683">Kaltwasser</text>
  <polygon fill="#58a6ff" points="420,684 430,690 420,696" opacity="0.7"/>

  <!-- Warmwasser raus nach links -->
  <path class="pipe dhw" d="M 430 630 H 100"/>
  <text fill="#ff9e64" font-size="11" font-weight="600" x="100" y="623">Warmwasser</text>
  <polygon fill="#ff9e64" points="110,624 100,630 110,636" opacity="0.7"/>

  <!-- =============================================================== -->
  <!--  ROW 4: Statusleiste  (y: 790..960)                             -->
  <!-- =============================================================== -->
  <g transform="translate(40 800)">
    <rect class="stats-bg" width="1200" height="170" rx="8"/>
    <!-- Zeile 1: WP1 Details -->
    <g transform="translate(24 28)">
      <text class="stat-lbl">WP1 Betriebsstunden</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-cmp-h">--</tspan><tspan class="u"> h</tspan></text>
    </g>
    <g transform="translate(240 28)">
      <text class="stat-lbl">WP1 Starts</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-cmp-c">--</tspan></text>
    </g>
    <g transform="translate(430 28)">
      <text class="stat-lbl">WP1 RL Hydraulikmodul</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-wp1-hyd">--</tspan><tspan class="u"> deg C</tspan></text>
    </g>
    <g transform="translate(680 28)">
      <text class="stat-lbl">WP1 Mischer RL-Anhebung</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-wp1-mix">--</tspan><tspan class="u"> %</tspan></text>
    </g>
    <g transform="translate(940 28)">
      <text class="stat-lbl">WP1 Geraeuschreduzierung</text>
      <text class="stat-v" y="32"><tspan id="v-wp1-noise">--</tspan></text>
    </g>
    <!-- Zeile 2: Ext.WEZ + E-Heizstab + Erweitert -->
    <g transform="translate(24 100)">
      <text class="stat-lbl">Ext. Waermeerzeuger VL</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-ext-wez">--</tspan><tspan class="u"> deg C</tspan></text>
    </g>
    <g transform="translate(280 100)">
      <text class="stat-lbl">Puffer E-Heizstab</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-buf-eh">--</tspan><tspan class="u"> h</tspan></text>
    </g>
    <g transform="translate(480 100)">
      <text class="stat-lbl">WP1 Leistungsbegrenzung</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-wp1-plim">--</tspan><tspan class="u"> %</tspan></text>
    </g>
    <g transform="translate(720 100)">
      <text class="stat-lbl">WP1 Abtau-Bedarf</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-wp1-defr">--</tspan><tspan class="u"> %</tspan></text>
    </g>
    <g transform="translate(940 100)">
      <text class="stat-lbl">WP1 Sek.pumpe</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-wp1-pump3">--</tspan><tspan class="u"> %</tspan></text>
    </g>
  </g>
</svg>
</div>


<!-- ====== Charts Section ====== -->
<section class="chart-section" id="chart-section">
  <div class="chart-header">
    <h2>Tagesverlauf</h2>
    <div class="chart-nav">
      <button class="btn-icon" id="day-prev" title="Vorheriger Tag">&#9664;</button>
      <input type="date" id="day-picker" class="day-picker">
      <button class="btn-icon" id="day-next" title="Naechster Tag">&#9654;</button>
      <button class="btn-icon" id="day-today" title="Heute">Heute</button>
    </div>
  </div>
  <div class="chart-presets">
    <button class="preset active" data-preset="temps">Temperaturen</button>
    <button class="preset" data-preset="puffer">Puffer</button>
    <button class="preset" data-preset="hk">Heizkreise</button>
    <button class="preset" data-preset="ww">Warmwasser</button>
    <button class="preset" data-preset="wp1_temp">WP1 Temp.</button>
    <button class="preset" data-preset="druck">Druck</button>
    <button class="preset" data-preset="mischer">Mischer</button>
    <button class="preset" data-preset="pumpen">Pumpen/Leistung</button>
    <button class="preset" data-preset="fuellstand">Fuellstand</button>
  </div>
  <div class="chart-container">
    <canvas id="main-chart"></canvas>
  </div>
  <div id="chart-loading" style="text-align:center;color:var(--muted);padding:20px;display:none">Lade Daten...</div>
  <div id="chart-empty" style="text-align:center;color:var(--muted);padding:20px;display:none">Keine Daten fuer diesen Tag</div>
</section>

<details>
  <summary>Rohwerte (alle gelesenen Modbus-Register)</summary>
  <pre id="raw"></pre>
</details>
</main>
</div><!-- /tab-dashboard -->

<div id="tab-beta" class="tab-pane">
<div class="beta-wrap">
  <div class="beta-toolbar">
    <button class="beta-lock" id="beta-lock-btn">Steuerung freigeben</button>
    <span class="beta-lock-hint" id="beta-lock-hint">Klicken um Sollwerte editierbar zu machen</span>
  </div>

  <!-- System Status -->
  <div style="display:flex;gap:14px;margin-bottom:14px;flex-wrap:wrap">
    <div class="bp" style="flex:1;min-width:200px">
      <div class="bp-title"><span class="bp-icon">&#127777;</span> Aussen</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">Temperatur</span><span class="bp-val" id="b-outdoor">--<span class="bp-unit"> deg C</span></span></div>
      </div>
    </div>
    <div class="bp" style="flex:2;min-width:300px">
      <div class="bp-title"><span class="bp-icon">&#9881;</span> System</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">Betriebsart</span><span class="bp-val bp-mode" id="b-sys-mode">--</span></div>
        <div class="bp-row"><span class="bp-label">Anlagen-VL / RL</span><span class="bp-val"><span id="b-vl">--</span> / <span id="b-rl">--</span><span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row">
          <span class="bp-label">VL-Soll</span>
          <span class="bp-val" id="b-vl-soll-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="4" data-step="1" id="be-vl-soll"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">SG Ready</span>
          <span class="bp-val" id="b-sg-ro">--</span>
          <span class="bp-edit" data-hr="7" data-enum="0:EVU-Sperre,1:Normal,2:Erhoet,3:Max" id="be-sg"></span>
        </div>
      </div>
    </div>
  </div>

  <div class="beta-grid">
    <!-- WP1 -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#10052;</span> Waermepumpe 1</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">Betriebszustand</span><span class="bp-val bp-mode" id="b-wp-mode">--</span></div>
        <div class="bp-row"><span class="bp-label">Leistung</span><span class="bp-val" id="b-wp-pwr">--<span class="bp-unit"> %</span></span></div>
        <div class="bp-row"><span class="bp-label">VL / RL Sek.</span><span class="bp-val"><span id="b-wp-vl">--</span> / <span id="b-wp-rl">--</span><span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Wasserdruck</span><span class="bp-val" id="b-wp-press">--<span class="bp-unit"> bar</span></span></div>
        <div class="bp-row"><span class="bp-label">Sek.pumpe / Mischer</span><span class="bp-val"><span id="b-wp-pump">--</span> / <span id="b-wp-mix">--</span><span class="bp-unit"> %</span></span></div>
        <div class="bp-separator"></div>
        <div class="bp-row">
          <span class="bp-label">Ext. Betriebsart</span>
          <span class="bp-val" id="b-wp-extmode-ro">--</span>
          <span class="bp-edit" data-hr="10" data-enum="0:Standby,1:Heizen,2:Kuehlen" id="be-wp-mode"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. Leistungs-Soll</span>
          <span class="bp-val" id="b-wp-extpwr-ro">--<span class="bp-unit"> %</span></span>
          <span class="bp-edit" data-hr="12" data-step="5" id="be-wp-pwr"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. VL-Soll</span>
          <span class="bp-val" id="b-wp-exttemp-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="13" data-step="1" id="be-wp-temp"></span>
        </div>
      </div>
      <div class="bp-status" id="b-wp-st"></div>
    </div>

    <!-- Puffer -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#127786;</span> Pufferspeicher</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">Betriebszustand</span><span class="bp-val bp-mode" id="b-buf-mode">--</span></div>
        <div class="bp-row"><span class="bp-label">Oben</span><span class="bp-val" id="b-buf-t">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Oben-Mitte</span><span class="bp-val" id="b-buf-tm">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Unten-Mitte</span><span class="bp-val" id="b-buf-bm">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Unten</span><span class="bp-val" id="b-buf-b">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Soll / Fuellstand</span><span class="bp-val"><span id="b-buf-soll">--</span> deg C / <span id="b-buf-fill">--</span>%</span></div>
      </div>
    </div>

    <!-- TWW -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#128167;</span> Trinkwarmwasser</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">Speicher oben</span><span class="bp-val" id="b-tww-t">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Speicher unten</span><span class="bp-val" id="b-tww-b">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Vorlauf</span><span class="bp-val" id="b-tww-vl">--<span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Fuellstand</span><span class="bp-val" id="b-tww-fill">--<span class="bp-unit"> %</span></span></div>
        <div class="bp-separator"></div>
        <div class="bp-row">
          <span class="bp-label">Soll-Temperatur</span>
          <span class="bp-val" id="b-tww-soll-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="3" data-step="1" id="be-tww-soll"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. Anforderung</span>
          <span class="bp-val" id="b-tww-req-ro">--</span>
          <span class="bp-edit" data-hr="0" data-enum="0:AUS,1:EIN" id="be-tww-req"></span>
        </div>
      </div>
      <div class="bp-status" id="b-tww-st"></div>
    </div>

    <!-- HK1 -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#9728;</span> Heizkreis 1</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">VL-Ist / Soll</span><span class="bp-val"><span id="b-hk1-ist">--</span> / <span id="b-hk1-soll">--</span><span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Mischer</span><span class="bp-val" id="b-hk1-mix">--<span class="bp-unit"> %</span></span></div>
        <div class="bp-separator"></div>
        <div class="bp-row">
          <span class="bp-label">Ext. Soll Heizen</span>
          <span class="bp-val" id="b-hk1-ext-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="37" data-step="1" id="be-hk1-temp"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. Heizen</span>
          <span class="bp-val" id="b-hk1-req-ro">--</span>
          <span class="bp-edit" data-hr="36" data-enum="0:AUS,1:EIN" id="be-hk1-req"></span>
        </div>
      </div>
      <div class="bp-status" id="b-hk1-st"></div>
    </div>

    <!-- HK2 -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#9728;</span> Heizkreis 2</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">VL-Ist / Soll</span><span class="bp-val"><span id="b-hk2-ist">--</span> / <span id="b-hk2-soll">--</span><span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Mischer</span><span class="bp-val" id="b-hk2-mix">--<span class="bp-unit"> %</span></span></div>
        <div class="bp-separator"></div>
        <div class="bp-row">
          <span class="bp-label">Ext. Soll Heizen</span>
          <span class="bp-val" id="b-hk2-ext-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="41" data-step="1" id="be-hk2-temp"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. Heizen</span>
          <span class="bp-val" id="b-hk2-req-ro">--</span>
          <span class="bp-edit" data-hr="40" data-enum="0:AUS,1:EIN" id="be-hk2-req"></span>
        </div>
      </div>
      <div class="bp-status" id="b-hk2-st"></div>
    </div>

    <!-- HK3 -->
    <div class="bp">
      <div class="bp-title"><span class="bp-icon">&#9728;</span> Heizkreis 3</div>
      <div class="bp-rows">
        <div class="bp-row"><span class="bp-label">VL-Ist / Soll</span><span class="bp-val"><span id="b-hk3-ist">--</span> / <span id="b-hk3-soll">--</span><span class="bp-unit"> deg C</span></span></div>
        <div class="bp-row"><span class="bp-label">Mischer</span><span class="bp-val" id="b-hk3-mix">--<span class="bp-unit"> %</span></span></div>
        <div class="bp-separator"></div>
        <div class="bp-row">
          <span class="bp-label">Ext. Soll Heizen</span>
          <span class="bp-val" id="b-hk3-ext-ro">--<span class="bp-unit"> deg C</span></span>
          <span class="bp-edit" data-hr="45" data-step="1" id="be-hk3-temp"></span>
        </div>
        <div class="bp-row">
          <span class="bp-label">Ext. Heizen</span>
          <span class="bp-val" id="b-hk3-req-ro">--</span>
          <span class="bp-edit" data-hr="44" data-enum="0:AUS,1:EIN" id="be-hk3-req"></span>
        </div>
      </div>
      <div class="bp-status" id="b-hk3-st"></div>
    </div>
  </div>
</div>
</div><!-- /tab-beta -->

<div id="tab-alle-daten" class="tab-pane">
  <div class="data-filter">
    <input type="text" id="data-search" placeholder="Suchen (Name, Adresse, Gruppe...)" autocomplete="off">
    <span class="count" id="data-count"></span>
  </div>
  <div class="data-table-wrap">
    <table class="data-table">
      <thead><tr>
        <th>Adresse</th><th>Gruppe</th><th>Name</th><th>Wert</th><th>Einheit</th>
      </tr></thead>
      <tbody id="data-tbody"></tbody>
    </table>
  </div>
</div><!-- /tab-alle-daten -->

<div id="tab-steuerung" class="tab-pane">
<div class="ctrl-wrap">
  <div class="ctrl-warn">
    <b>Achtung:</b> Hier werden Werte direkt an die Waermepumpe geschrieben (Holding Register, FC06).
    Die <b>Freigabe externe Anforderung</b> muss am Bedienteil der WP aktiviert sein, damit Sollwerte uebernommen werden.
  </div>
  <div id="ctrl-controls"></div>
  <div class="changelog-section">
    <div class="ctrl-group-title">Aenderungslog</div>
    <div class="changelog-wrap">
      <table class="changelog-table">
        <thead><tr><th>Zeit</th><th>Register</th><th>Beschreibung</th><th>Alt</th><th>Neu</th><th>Verifiziert</th><th>Rueckgelesen</th></tr></thead>
        <tbody id="changelog-tbody"></tbody>
      </table>
    </div>
  </div>
</div>
</div><!-- /tab-steuerung -->

<footer>read-only | Modbus-Poll 3s | FC04 | Slave 1 | Offizielles Register-Mapping (07/2025)</footer>
</div>

<!-- Settings Modal -->
<div class="modal-overlay" id="settings-modal" hidden>
  <div class="modal">
    <h2>Einstellungen</h2>
    <label>IP-Adresse der Waermepumpe</label>
    <input type="text" id="settings-ip" placeholder="z.B. 192.168.1.100" spellcheck="false">
    <div class="actions">
      <button class="btn-secondary" id="settings-cancel">Abbrechen</button>
      <button class="btn-primary" id="settings-save">Speichern</button>
    </div>
  </div>
</div>

<script>
// ============================================================
// Temperature -> Color mapping
// ============================================================
function tempColor(t){
  if(t===null||t===undefined||isNaN(t)) return "var(--text)";
  if(t<0)  return "#8cb4ff";
  if(t<10) return "#58a6ff";
  if(t<20) return "#79b8ff";
  if(t<30) return "#a8d4ff";
  if(t<35) return "#e6edf3";
  if(t<40) return "#ffe479";
  if(t<50) return "#ffc277";
  if(t<60) return "#ff9e64";
  if(t<70) return "#ff8a85";
  return "#f85149";
}
function pressColor(p){
  if(p===null||p===undefined) return "var(--text)";
  if(p<1.0) return "var(--warn)";
  if(p>3.0) return "var(--err)";
  return "var(--ok)";
}
function pctColor(pct){
  if(pct===null||pct===undefined) return "var(--text)";
  if(pct<20) return "#58a6ff";
  if(pct<50) return "#79b8ff";
  if(pct<80) return "#ffc277";
  return "#ff8a85";
}

// ============================================================
// Helpers
// ============================================================
function setVal(id, v, digits, colorFn){
  const el = document.getElementById(id);
  if(!el) return;
  if(v===null||v===undefined){ el.textContent="--"; el.style.fill=""; return; }
  if(typeof v==="number"){
    if(digits===undefined) digits=Number.isInteger(v)?0:1;
    el.textContent=v.toFixed(digits);
    if(colorFn) el.style.fill=colorFn(v);
  } else {
    el.textContent=String(v);
  }
}
function setHtmlVal(id, v, digits, colorFn){
  const el=document.getElementById(id);
  if(!el) return;
  if(v===null||v===undefined){ el.textContent="--"; el.style.color=""; return; }
  if(typeof v==="number"){
    if(digits===undefined) digits=Number.isInteger(v)?0:1;
    el.textContent=v.toFixed(digits);
    if(colorFn) el.style.color=colorFn(v);
  }
}
const getv=(obj,k)=>obj[k]?obj[k].value:null;

// ============================================================
// Setup & Config
// ============================================================
let currentHost="";

async function loadConfig(){
  try{
    const r=await fetch("/api/config");
    const d=await r.json();
    currentHost=d.host||"";
    return currentHost;
  }catch(e){ return ""; }
}

async function saveConfig(host){
  try{
    await fetch("/api/config",{method:"POST",headers:{"Content-Type":"application/json"},
                                body:JSON.stringify({host:host})});
    currentHost=host;
  }catch(e){ throw e; }
}

async function init(){
  const host=await loadConfig();
  if(!host){
    document.getElementById("setup-screen").style.display="flex";
    document.getElementById("dashboard").style.display="none";
  } else {
    showDashboard(host);
  }
}

function showDashboard(host){
  document.getElementById("setup-screen").style.display="none";
  document.getElementById("dashboard").style.display="block";
  document.getElementById("header-host").textContent="@ "+host;
  tick();
  setInterval(tick,3000);
}

// Setup screen
document.getElementById("setup-btn").addEventListener("click",async()=>{
  const ip=document.getElementById("setup-ip").value.trim();
  const err=document.getElementById("setup-err");
  if(!ip){err.textContent="Bitte IP-Adresse eingeben";return;}
  if(!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)){err.textContent="Ungueltige IP-Adresse";return;}
  err.textContent="Verbinde...";
  try{
    await saveConfig(ip);
    // Wait a moment for the poller to pick up the new host
    await new Promise(r=>setTimeout(r,1500));
    showDashboard(ip);
  }catch(e){err.textContent="Fehler: "+e;}
});
document.getElementById("setup-ip").addEventListener("keydown",e=>{
  if(e.key==="Enter") document.getElementById("setup-btn").click();
});

// Settings modal
document.getElementById("settings-btn").addEventListener("click",()=>{
  document.getElementById("settings-ip").value=currentHost;
  document.getElementById("settings-modal").hidden=false;
});
document.getElementById("settings-cancel").addEventListener("click",()=>{
  document.getElementById("settings-modal").hidden=true;
});
document.getElementById("settings-save").addEventListener("click",async()=>{
  const ip=document.getElementById("settings-ip").value.trim();
  if(!ip) return;
  await saveConfig(ip);
  document.getElementById("header-host").textContent="@ "+ip;
  document.getElementById("settings-modal").hidden=true;
});
document.getElementById("settings-modal").addEventListener("click",e=>{
  if(e.target===e.currentTarget) e.currentTarget.hidden=true;
});

// ============================================================
// Modbus tick
// ============================================================
async function tick(){
  try{
    const r=await fetch("/api/values",{cache:"no-store"});
    const d=await r.json();
    const st=document.getElementById("status");
    if(!d.ok){
      st.innerHTML='<span class="dot err"></span>'+( d.error||"Fehler");
      return;
    }
    st.innerHTML='<span class="dot ok"></span>verbunden';
    document.getElementById("updated").textContent=
      new Date(d.ts*1000).toLocaleTimeString();

    const v=d.values;
    if(v.clk_h){
      const pad=n=>String(n).padStart(2,"0");
      document.getElementById("clock").textContent=
        pad(v.clk_h.value)+":"+pad(v.clk_m.value)+":"+pad(v.clk_s.value);
    }

    // System Betriebsart
    const SYS_MODES={1:"Standby",2:"Heizen",3:"Kuehlen",4:"TWW",5:"Heizen+TWW",
                     6:"Kuehlen+TWW",7:"Heiz.+Kuehl.",8:"Heiz.+Kuehl.+TWW",9:"Aus"};
    const PLANT_MODES={1:"Aus",2:"Frostschutz",3:"Automatik"};
    const WP_MODES={0:"Aus",1:"Standby",2:"CH Anlauf",3:"CH",4:"CH Nachlauf",5:"TWW Anlauf",
                    6:"TWW",7:"TWW Nachlauf",8:"Abtauen",9:"EVU-Sperre",10:"Bereitschaft",
                    11:"CH Leistung",12:"TWW Leistung",13:"Kuehlen",14:"Defrost",
                    15:"Manuell",16:"Notbetrieb",17:"Notabschalt."};
    const BUF_MODES={1:"Standby",2:"Heizen",3:"Kuehlen",4:"Frostschutz",5:"Abtaubereit."};
    const NOISE_MODES={0:"Keine",1:"Leicht",2:"Stark"};

    const sysEl=document.getElementById("v-sys-mode-txt");
    if(sysEl){
      const pm=getv(v,"plant_mode"), sm=getv(v,"system_mode");
      sysEl.textContent=(PLANT_MODES[pm]||"--")+" / "+(SYS_MODES[sm]||"--");
    }
    setVal("v-flow-soll", getv(v,"t_flow_soll"), 0, tempColor);

    // Aussentemperatur
    setVal("v-outdoor", getv(v,"t_outdoor"), 1, tempColor);

    // WP1 Box
    setVal("v-wp1-pwr",  getv(v,"wp1_power_soll"), 0);
    const wpModeEl=document.getElementById("v-wp1-mode-txt");
    if(wpModeEl) wpModeEl.textContent=WP_MODES[getv(v,"wp1_op_mode")]||"--";
    setVal("v-psys",     getv(v,"wp1_pressure"),    2, pressColor);
    setVal("v-wp1-pump2",getv(v,"wp1_pump_soll"),   0);

    // Pipes WP <-> Puffer
    setVal("v-wp1-flow",    getv(v,"wp1_flow_temp"),  1, tempColor);
    setVal("v-wp1-ret",     getv(v,"wp1_return_temp"),1, tempColor);
    setVal("v-flow-main",   getv(v,"t_flow_main"),    1, tempColor);
    setVal("v-return-main", getv(v,"t_return_main"),  1, tempColor);
    setVal("v-wp1-pump",    getv(v,"wp1_pump_soll"),  0);
    setVal("v-wp1-mixval",  getv(v,"wp1_mixer"),      0);

    // Puffer
    setVal("v-buf-top",    getv(v,"buf_top"),    1, tempColor);
    setVal("v-buf-topmid", getv(v,"buf_top_mid"),1, tempColor);
    setVal("v-buf-lowmid", getv(v,"buf_low_mid"),1, tempColor);
    setVal("v-buf-bottom", getv(v,"buf_bottom"), 1, tempColor);
    setVal("v-buf-fill",   getv(v,"buf_fill"),   0);
    setVal("v-buf-soll",   getv(v,"buf_temp_soll"),0);
    const bufModeEl=document.getElementById("v-buf-mode-txt");
    if(bufModeEl) bufModeEl.textContent=BUF_MODES[getv(v,"buf_op_mode")]||"";
    // Dot colors
    ["top","topmid","lowmid","bottom"].forEach((k,i)=>{
      const keys=["buf_top","buf_top_mid","buf_low_mid","buf_bottom"];
      const dot=document.getElementById("buf-dot-"+k);
      const t=getv(v,keys[i]);
      if(dot&&t!==null) dot.setAttribute("fill",tempColor(t));
    });
    // Tank gradient
    const tTop=getv(v,"buf_top"), tBot=getv(v,"buf_bottom");
    if(tTop!==null&&tBot!==null){
      const grad=document.getElementById("tank-grad");
      if(grad){
        const stops=grad.querySelectorAll("stop");
        const topH=Math.min(Math.max((tTop-20)/50,0),1);
        const botH=Math.min(Math.max((tBot-20)/50,0),1);
        stops[0].setAttribute("stop-color",`hsl(${(1-topH)*230+topH*10},40%,18%)`);
        stops[2].setAttribute("stop-color",`hsl(${(1-botH)*230+botH*10},30%,10%)`);
      }
    }

    // Heizkreise
    setVal("v-hk1-ist",getv(v,"hk1_ist"),1,tempColor); setVal("v-hk1-soll",getv(v,"hk1_soll"),0); setVal("v-hk1-mix",getv(v,"hk1_mix"),0);
    setVal("v-hk2-ist",getv(v,"hk2_ist"),1,tempColor); setVal("v-hk2-soll",getv(v,"hk2_soll"),0); setVal("v-hk2-mix",getv(v,"hk2_mix"),0);
    setVal("v-hk3-ist",getv(v,"hk3_ist"),1,tempColor); setVal("v-hk3-soll",getv(v,"hk3_soll"),0); setVal("v-hk3-mix",getv(v,"hk3_mix"),0);

    // Warmwasser
    setVal("v-dhw-top",  getv(v,"dhw_temp_top"),    1, tempColor);
    setVal("v-dhw-bot",  getv(v,"dhw_temp_bottom"), 1, tempColor);
    setVal("v-dhw-soll", getv(v,"dhw_temp_soll"),   0);
    setVal("v-dhw-fill", getv(v,"dhw_fill"),        0);
    setVal("v-dhw-vl",   getv(v,"dhw_flow_temp"),   1, tempColor);
    setVal("v-dhw-pump", getv(v,"dhw_pump_soll"),   0);
    setVal("v-dhw-eh",   getv(v,"dhw_eheater_h"),   0);

    // Status-Leiste
    setVal("v-cmp-h",     getv(v,"wp1_hours"),         0);
    setVal("v-cmp-c",     getv(v,"wp1_cycles"),        0);
    setVal("v-wp1-hyd",   getv(v,"wp1_hyd_return"),    1, tempColor);
    setVal("v-wp1-mix",   getv(v,"wp1_mixer"),         0);
    const noiseEl=document.getElementById("v-wp1-noise");
    if(noiseEl) noiseEl.textContent=NOISE_MODES[getv(v,"wp1_noise_red")]||"--";
    setVal("v-ext-wez",   getv(v,"ext_wez_flow_temp"), 1, tempColor);
    setVal("v-buf-eh",    getv(v,"buf_eheater_h"),     0);
    setVal("v-wp1-plim",  getv(v,"wp1_power_limit"),   0);
    setVal("v-wp1-defr",  getv(v,"wp1_defrost_lvl"),   0);
    setVal("v-wp1-pump3", getv(v,"wp1_pump_soll"),    0);

    // Alle Daten Tabelle
    updateDataTable(v);

    // Beta dashboard
    betaUpdate(v,hrData);

    // Raw dump
    const rawEl=document.getElementById("raw");
    if(rawEl.parentElement.open){
      const lines=Object.keys(d.raw).sort((a,b)=>a-b)
        .map(a=>"IR["+String(a).padStart(3)+"] = "+String(d.raw[a]).padStart(6));
      rawEl.textContent=lines.join("\n");
    }
  }catch(e){
    document.getElementById("status").innerHTML='<span class="dot err"></span>'+e;
  }
}

// ============================================================
// Charts
// ============================================================
const PRESETS={
  temps:{
    keys:["t_outdoor","t_flow_main","t_return_main","t_flow_soll"],
    labels:["Aussentemp.","Anlagenvorlauf","Anlagenruecklauf","VL-Soll"],
    colors:["#58a6ff","#f85149","#3fb950","#d2a8ff"],
    unit:"deg C"
  },
  puffer:{
    keys:["buf_top","buf_top_mid","buf_low_mid","buf_bottom","buf_temp_soll"],
    labels:["Oben","Oben-Mitte","Unten-Mitte","Unten","Soll"],
    colors:["#f85149","#ff9e64","#ffc277","#58a6ff","#d2a8ff"],
    unit:"deg C"
  },
  hk:{
    keys:["hk1_ist","hk1_soll","hk2_ist","hk2_soll","hk3_ist","hk3_soll"],
    labels:["HK1 Ist","HK1 Soll","HK2 Ist","HK2 Soll","HK3 Ist","HK3 Soll"],
    colors:["#f85149","#f8514980","#ff9e64","#ff9e6480","#d2a8ff","#d2a8ff80"],
    unit:"deg C"
  },
  ww:{
    keys:["dhw_temp_top","dhw_temp_bottom","dhw_temp_soll","dhw_flow_temp"],
    labels:["Speicher oben","Speicher unten","Soll","Vorlauf"],
    colors:["#ff9e64","#58a6ff","#d2a8ff","#ffc277"],
    unit:"deg C"
  },
  wp1_temp:{
    keys:["wp1_flow_temp","wp1_return_temp","wp1_hyd_return","wp1_temp_soll","ext_wez_flow_temp"],
    labels:["WP1 VL Sek.","WP1 RL Sek.","WP1 RL Hydr.","WP1 Soll","Ext.WEZ VL"],
    colors:["#f85149","#3fb950","#ffc277","#d2a8ff","#ff9e64"],
    unit:"deg C"
  },
  druck:{
    keys:["wp1_pressure"],
    labels:["WP1 Wasserdruck"],
    colors:["#3fb950"],
    unit:"bar"
  },
  mischer:{
    keys:["hk1_mix","hk2_mix","hk3_mix","wp1_mixer"],
    labels:["HK1 Mischer","HK2 Mischer","HK3 Mischer","WP1 RL-Anhebung"],
    colors:["#f85149","#ff9e64","#d2a8ff","#ffc277"],
    unit:"%"
  },
  pumpen:{
    keys:["wp1_pump_soll","dhw_pump_soll","wp1_power_soll","wp1_power_limit"],
    labels:["Sek.pumpe","TWW Ladepumpe","WP1 Leistung","WP1 Begrenzung"],
    colors:["#58a6ff","#ff9e64","#f85149","#d2a8ff"],
    unit:"%"
  },
  fuellstand:{
    keys:["buf_fill","dhw_fill"],
    labels:["Puffer Fuellstand","TWW Fuellstand"],
    colors:["#58a6ff","#ff9e64"],
    unit:"%"
  }
};

let chartInstance=null;
let chartDate=new Date().toISOString().slice(0,10);
let chartPreset="temps";

const dayPicker=document.getElementById("day-picker");
dayPicker.value=chartDate;

function shiftDay(delta){
  const d=new Date(chartDate+"T12:00:00");
  d.setDate(d.getDate()+delta);
  chartDate=d.toISOString().slice(0,10);
  dayPicker.value=chartDate;
  loadChart();
}
document.getElementById("day-prev").addEventListener("click",()=>shiftDay(-1));
document.getElementById("day-next").addEventListener("click",()=>shiftDay(1));
document.getElementById("day-today").addEventListener("click",()=>{
  chartDate=new Date().toISOString().slice(0,10);
  dayPicker.value=chartDate;
  loadChart();
});
dayPicker.addEventListener("change",()=>{
  chartDate=dayPicker.value;
  loadChart();
});

document.querySelectorAll(".preset").forEach(btn=>{
  btn.addEventListener("click",()=>{
    document.querySelectorAll(".preset").forEach(b=>b.classList.remove("active"));
    btn.classList.add("active");
    chartPreset=btn.dataset.preset;
    loadChart();
  });
});

async function loadChart(){
  const preset=PRESETS[chartPreset];
  if(!preset) return;
  const loading=document.getElementById("chart-loading");
  const empty=document.getElementById("chart-empty");
  loading.style.display="block"; empty.style.display="none";

  try{
    const r=await fetch("/api/history?date="+chartDate+"&keys="+preset.keys.join(","));
    const data=await r.json();
    loading.style.display="none";

    const hasData=preset.keys.some(k=>data[k]&&data[k].length>0);
    if(!hasData){empty.style.display="block";destroyChart();return;}
    empty.style.display="none";
    renderChart(data,preset);
  }catch(e){
    loading.style.display="none";
    empty.textContent="Fehler: "+e;
    empty.style.display="block";
  }
}

function destroyChart(){
  if(chartInstance){chartInstance.destroy();chartInstance=null;}
}

function renderChart(data,preset){
  destroyChart();
  const ctx=document.getElementById("main-chart").getContext("2d");
  const datasets=preset.keys.map((k,i)=>{
    const points=(data[k]||[]).map(p=>({x:p[0],y:p[1]}));
    return{
      label:preset.labels[i],
      data:points,
      borderColor:preset.colors[i],
      backgroundColor:preset.colors[i]+"22",
      borderWidth:1.5,
      pointRadius:0,
      pointHitRadius:6,
      fill:false,
      tension:0.3,
    };
  });

  chartInstance=new Chart(ctx,{
    type:"line",
    data:{datasets},
    options:{
      responsive:true,
      maintainAspectRatio:false,
      interaction:{mode:"index",intersect:false},
      plugins:{
        legend:{
          position:"top",
          labels:{
            color:"#8b949e",
            font:{size:11,family:"-apple-system,Segoe UI,Roboto,sans-serif"},
            boxWidth:12,boxHeight:2,padding:12,
            usePointStyle:false,
          }
        },
        tooltip:{
          backgroundColor:"#161d26ee",
          borderColor:"#2a3140",borderWidth:1,
          titleColor:"#e6edf3",bodyColor:"#e6edf3",
          titleFont:{size:12},bodyFont:{size:12},
          padding:10,
          callbacks:{
            title:function(items){
              if(!items.length) return"";
              return new Date(items[0].parsed.x).toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit",second:"2-digit"});
            },
            label:function(item){
              return" "+item.dataset.label+": "+item.parsed.y.toFixed(1)+" "+preset.unit;
            }
          }
        }
      },
      scales:{
        x:{
          type:"time",
          time:{
            unit:"hour",
            displayFormats:{hour:"HH:mm",minute:"HH:mm"},
            tooltipFormat:"HH:mm:ss"
          },
          min:new Date(chartDate+"T00:00:00").getTime(),
          max:new Date(chartDate+"T23:59:59").getTime(),
          grid:{color:"#1a2233"},
          ticks:{color:"#7d8590",font:{size:11},maxTicksLimit:12},
          border:{color:"#2a3140"}
        },
        y:{
          grid:{color:"#1a2233"},
          ticks:{color:"#7d8590",font:{size:11}},
          border:{color:"#2a3140"},
          title:{display:true,text:preset.unit,color:"#7d8590",font:{size:11}}
        }
      }
    }
  });
}

// ============================================================
// Tabs
// ============================================================
document.querySelectorAll(".tab-btn").forEach(btn=>{
  btn.addEventListener("click",()=>{
    document.querySelectorAll(".tab-btn").forEach(b=>b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach(p=>p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-"+btn.dataset.tab).classList.add("active");
  });
});

// ============================================================
// Alle Daten table
// ============================================================
const GROUP_LABELS={
  system:"System",hydraulik:"Hydraulik",device:"Uhrzeit",ww:"Warmwasser (TWW)",
  puffer:"Pufferspeicher",hk1:"Heizkreis 1",hk2:"Heizkreis 2",hk3:"Heizkreis 3",
  ext_wez:"Ext. Waermeerzeuger",wp1:"Waermepumpe 1",energie:"Energiezaehler"
};
const GROUP_ORDER=["system","hydraulik","wp1","puffer","ww","hk1","hk2","hk3","ext_wez","energie","device"];
let lastDataValues=null;

function updateDataTable(values){
  lastDataValues=values;
  const tbody=document.getElementById("data-tbody");
  const filter=(document.getElementById("data-search").value||"").toLowerCase();
  const rows=[];
  // Group values
  const groups={};
  for(const[key,v] of Object.entries(values)){
    const g=v.group||"other";
    if(!groups[g]) groups[g]=[];
    groups[g].push({key,...v});
  }
  let count=0;
  for(const g of GROUP_ORDER){
    if(!groups[g]) continue;
    const items=groups[g].sort((a,b)=>a.addr-b.addr);
    for(const item of items){
      const searchStr=(item.label+" "+item.key+" IR"+item.addr+" "+(GROUP_LABELS[g]||g)+" "+item.unit).toLowerCase();
      if(filter&&!searchStr.includes(filter)) continue;
      const valStr=typeof item.value==="number"?
        (Number.isInteger(item.value)?item.value.toString():item.value.toFixed(1)):
        String(item.value);
      const color=item.unit&&(item.unit.includes("C")||item.unit.includes("°"))?tempColor(item.value):
                  item.unit==="bar"?pressColor(item.value):"";
      rows.push('<tr><td class="addr">IR['+item.addr+']</td>'+
        '<td class="grp">'+(GROUP_LABELS[g]||g)+'</td>'+
        '<td>'+item.label+'</td>'+
        '<td class="val"'+(color?' style="color:'+color+'"':'')+'>'+valStr+'</td>'+
        '<td class="unit-col">'+item.unit+'</td></tr>');
      count++;
    }
  }
  tbody.innerHTML=rows.join("");
  document.getElementById("data-count").textContent=count+" Datenpunkte";
}

document.getElementById("data-search").addEventListener("input",()=>{
  if(lastDataValues) updateDataTable(lastDataValues);
});

// ============================================================
// Beta Dashboard
// ============================================================
let betaUnlocked=false;

// Init edit controls: build input/select + arrows into each bp-edit span
function betaInitEdits(){
  document.querySelectorAll("#tab-beta .bp-edit").forEach(el=>{
    const hr=parseInt(el.dataset.hr);
    const enumStr=el.dataset.enum||"";
    const step=parseFloat(el.dataset.step||"1");
    if(enumStr){
      // Dropdown
      let html='<select class="bp-sel" data-hr="'+hr+'">';
      enumStr.split(",").forEach(p=>{const[k,v]=p.split(":");html+='<option value="'+k+'">'+v+'</option>';});
      html+='</select>';
      html+='<button class="bp-send" onclick="betaWrite('+hr+',this)">OK</button>';
      el.innerHTML=html;
    } else {
      // Number with arrows
      el.innerHTML='<button class="bp-arr" onclick="betaAdj('+hr+',-'+step+')">&#9660;</button>'+
        '<input type="number" class="bp-in" data-hr="'+hr+'" step="'+step+'" value="0">'+
        '<button class="bp-arr" onclick="betaAdj('+hr+','+step+')">&#9650;</button>'+
        '<button class="bp-send" onclick="betaWrite('+hr+',this)">OK</button>';
    }
  });
}

function betaAdj(hr,delta){
  const inp=document.querySelector('.bp-in[data-hr="'+hr+'"]');
  if(!inp) return;
  let v=parseFloat(inp.value)||0;
  inp.value=Math.round((v+delta)*10)/10;
}

async function betaWrite(hr,btn){
  const edit=btn.closest(".bp-edit");
  const sel=edit.querySelector("select");
  const inp=edit.querySelector("input");
  const value=sel?parseFloat(sel.value):parseFloat(inp.value);
  if(isNaN(value)) return;
  const panel=btn.closest(".bp");
  const st=panel.querySelector(".bp-status");
  if(st) st.innerHTML='<span class="c-pending">...</span>';
  try{
    const r=await fetch("/api/write",{method:"POST",headers:{"Content-Type":"application/json"},
                                       body:JSON.stringify({addr:hr,value:value})});
    const d=await r.json();
    if(st){
      if(d.ok&&d.verified) st.innerHTML='<span class="c-ok">&#10003;</span>';
      else if(d.ok) st.innerHTML='<span class="c-err">&#10007;</span>';
      else st.innerHTML='<span class="c-err">!'+( d.error||"")+'</span>';
      setTimeout(()=>{st.innerHTML="";},4000);
    }
    setTimeout(()=>{loadHoldings();loadChangelog();},500);
  }catch(e){if(st) st.innerHTML='<span class="c-err">'+e+'</span>';}
}

document.getElementById("beta-lock-btn").addEventListener("click",()=>{
  betaUnlocked=!betaUnlocked;
  const btn=document.getElementById("beta-lock-btn");
  const hint=document.getElementById("beta-lock-hint");
  btn.classList.toggle("unlocked",betaUnlocked);
  btn.textContent=betaUnlocked?"Steuerung sperren":"Steuerung freigeben";
  hint.textContent=betaUnlocked?"Sollwerte koennen jetzt geaendert werden":"Klicken um Sollwerte editierbar zu machen";
  document.querySelectorAll("#tab-beta .bp-edit").forEach(el=>{
    el.classList.toggle("active",betaUnlocked);
  });
  if(betaUnlocked) loadHoldings();
});

// Update beta dashboard values from tick data
function betaUpdate(v,hr){
  const g=k=>v[k]?v[k].value:null;
  const s=(id,val,d)=>{const el=document.getElementById(id);if(!el)return;
    if(val===null||val===undefined){el.textContent="--";return;}
    el.textContent=typeof val==="number"?(d!==undefined?val.toFixed(d):(Number.isInteger(val)?val:val.toFixed(1))):val;
    if(typeof val==="number"&&el.closest(".bp-val")){
      const u=(v[Object.keys(v).find(k=>v[k]&&v[k].value===val)]||{}).unit||"";
      if(u.includes("C")||u.includes("°")) el.style.color=tempColor(val);
    }};
  // System
  s("b-outdoor",g("t_outdoor"),1);
  const sm=g("system_mode"),pm=g("plant_mode");
  const SML={1:"Standby",2:"Heizen",3:"Kuehlen",4:"TWW",5:"Heizen+TWW",6:"Kuehlen+TWW",7:"H+K",8:"H+K+TWW",9:"Aus"};
  const PML={1:"Aus",2:"Frostschutz",3:"Automatik"};
  s("b-sys-mode",(PML[pm]||"--")+" / "+(SML[sm]||"--"));
  s("b-vl",g("t_flow_main"),1); s("b-rl",g("t_return_main"),1);
  s("b-vl-soll-ro",g("t_flow_soll"),0);
  // WP1
  const WPM={0:"Aus",1:"Standby",2:"CH Anlauf",3:"CH",4:"CH Nachl.",5:"TWW Anl.",6:"TWW",7:"TWW Nachl.",8:"Abtauen",9:"EVU-Sp.",10:"Bereit",11:"CH Leist.",12:"TWW Leist.",13:"Kuehlen"};
  s("b-wp-mode",WPM[g("wp1_op_mode")]||"--");
  s("b-wp-pwr",g("wp1_power_soll"),0); s("b-wp-vl",g("wp1_flow_temp"),1); s("b-wp-rl",g("wp1_return_temp"),1);
  s("b-wp-press",g("wp1_pressure"),2); s("b-wp-pump",g("wp1_pump_soll"),0); s("b-wp-mix",g("wp1_mixer"),0);
  // Puffer
  const BM={1:"Standby",2:"Heizen",3:"Kuehlen",4:"Frostsch.",5:"Abtauber."};
  s("b-buf-mode",BM[g("buf_op_mode")]||"--");
  s("b-buf-t",g("buf_top"),1); s("b-buf-tm",g("buf_top_mid"),1);
  s("b-buf-bm",g("buf_low_mid"),1); s("b-buf-b",g("buf_bottom"),1);
  s("b-buf-soll",g("buf_temp_soll"),0); s("b-buf-fill",g("buf_fill"),0);
  // TWW
  s("b-tww-t",g("dhw_temp_top"),1); s("b-tww-b",g("dhw_temp_bottom"),1);
  s("b-tww-vl",g("dhw_flow_temp"),1); s("b-tww-fill",g("dhw_fill"),0);
  s("b-tww-soll-ro",g("dhw_temp_soll"),0);
  // HK1-3
  s("b-hk1-ist",g("hk1_ist"),1); s("b-hk1-soll",g("hk1_soll"),0); s("b-hk1-mix",g("hk1_mix"),0);
  s("b-hk2-ist",g("hk2_ist"),1); s("b-hk2-soll",g("hk2_soll"),0); s("b-hk2-mix",g("hk2_mix"),0);
  s("b-hk3-ist",g("hk3_ist"),1); s("b-hk3-soll",g("hk3_soll"),0); s("b-hk3-mix",g("hk3_mix"),0);

  // Update HR read-only values + sync edit inputs
  if(hr&&hr.values){
    const h=hr.values;
    const hv=(k)=>h[k]?h[k].value:null;
    const he=(k)=>{const r=h[k];return r&&r.enum?r.enum[String(Math.round(r.value))]||r.value:hv(k);};
    s("b-sg-ro",he("sg_ready_req"));
    s("b-wp-extmode-ro",he("wp1_ext_mode")); s("b-wp-extpwr-ro",hv("wp1_ext_power"),0); s("b-wp-exttemp-ro",hv("wp1_ext_temp"),0);
    s("b-tww-req-ro",he("dhw_ext_request"));
    s("b-hk1-ext-ro",hv("hk1_ext_heat_temp"),0); s("b-hk1-req-ro",he("hk1_ext_heat_req"));
    s("b-hk2-ext-ro",hv("hk2_ext_heat_temp"),0); s("b-hk2-req-ro",he("hk2_ext_heat_req"));
    s("b-hk3-ext-ro",hv("hk3_ext_heat_temp"),0); s("b-hk3-req-ro",he("hk3_ext_heat_req"));
    // Sync input values with current HR values
    document.querySelectorAll("#tab-beta .bp-in").forEach(inp=>{
      const addr=parseInt(inp.dataset.hr);
      const reg=Object.values(h).find(r=>r.addr===addr);
      if(reg&&!inp.matches(":focus")) inp.value=reg.value;
    });
    document.querySelectorAll("#tab-beta .bp-sel").forEach(sel=>{
      const addr=parseInt(sel.dataset.hr);
      const reg=Object.values(h).find(r=>r.addr===addr);
      if(reg) sel.value=Math.round(reg.value);
    });
  }
}

betaInitEdits();

// Hook into tab switch to load HR data
document.querySelectorAll(".tab-btn").forEach(btn=>{
  if(btn.dataset.tab==="beta"){
    btn.addEventListener("click",()=>{loadHoldings();});
  }
});

// ============================================================
// Steuerung (Holding Register Controls)
// ============================================================
const CTRL_GROUPS=[
  {key:"system",label:"Anlage / System"},
  {key:"tww",label:"Trinkwarmwasser"},
  {key:"wp1",label:"Waermepumpe 1"},
  {key:"hk1",label:"Heizkreis 1"},
  {key:"hk2",label:"Heizkreis 2"},
  {key:"hk3",label:"Heizkreis 3"},
];

let ctrlBuilt=false;
let hrData={};

function buildControls(holdings){
  const container=document.getElementById("ctrl-controls");
  if(!container) return;
  container.innerHTML="";
  const vals=holdings.values||{};
  for(const grp of CTRL_GROUPS){
    const items=Object.values(vals).filter(v=>v.group===grp.key);
    if(!items.length) continue;
    items.sort((a,b)=>a.addr-b.addr);
    let html='<div class="ctrl-group"><div class="ctrl-group-title">'+grp.label+'</div><div class="ctrl-grid">';
    for(const item of items){
      const cur=item.enum?
        (item.enum[String(Math.round(item.value))]||item.value):
        (typeof item.value==="number"?(item.value%1?item.value.toFixed(1):item.value):item.value);
      html+='<div class="ctrl-card" data-key="'+item.addr+'">';
      html+='<div class="c-addr">HR['+item.addr+']</div>';
      html+='<div class="c-label">'+item.label+'</div>';
      html+='<div class="c-current">Aktuell: <b id="c-cur-'+item.addr+'">'+cur+'</b>'+(item.unit?' '+item.unit:'')+'</div>';
      html+='<div class="c-row">';
      if(item.enum){
        html+='<select id="c-in-'+item.addr+'">';
        for(const[k,v] of Object.entries(item.enum)){
          const sel=parseInt(k)===Math.round(item.value)?" selected":"";
          html+='<option value="'+k+'"'+sel+'>'+v+'</option>';
        }
        html+='</select>';
      } else {
        const step=item.scale>1?String(1/item.scale):"1";
        html+='<input type="number" id="c-in-'+item.addr+'" value="'+item.value+'" min="'+item.min+'" max="'+item.max+'" step="'+step+'">';
        if(item.unit) html+='<span class="c-unit">'+item.unit+'</span>';
      }
      html+='<button class="c-btn" onclick="writeHR('+item.addr+')">Senden</button>';
      html+='</div>';
      html+='<div class="c-status" id="c-st-'+item.addr+'"></div>';
      html+='</div>';
    }
    html+='</div></div>';
    container.innerHTML+=html;
  }
  ctrlBuilt=true;
}

function updateControlValues(holdings){
  const vals=holdings.values||{};
  for(const[key,item] of Object.entries(vals)){
    const curEl=document.getElementById("c-cur-"+item.addr);
    if(!curEl) continue;
    const cur=item.enum?
      (item.enum[String(Math.round(item.value))]||item.value):
      (typeof item.value==="number"?(item.value%1?item.value.toFixed(1):item.value):item.value);
    curEl.textContent=cur+(item.unit?" "+item.unit:"");
  }
}

async function writeHR(addr){
  const input=document.getElementById("c-in-"+addr);
  const status=document.getElementById("c-st-"+addr);
  if(!input||!status) return;
  const value=parseFloat(input.value);
  if(isNaN(value)){status.innerHTML='<span class="c-err">Ungueltiger Wert</span>';return;}
  status.innerHTML='<span class="c-pending">Sende...</span>';
  try{
    const r=await fetch("/api/write",{method:"POST",headers:{"Content-Type":"application/json"},
                                       body:JSON.stringify({addr:addr,value:value})});
    const d=await r.json();
    if(d.ok&&d.verified){
      status.innerHTML='<span class="c-ok">&#10003; Verifiziert (rueckgelesen: '+d.read_back+')</span>';
    } else if(d.ok&&!d.verified){
      status.innerHTML='<span class="c-err">&#10007; Geschrieben, aber Verifikation fehlgeschlagen (gelesen: '+d.read_back+')</span>';
    } else {
      status.innerHTML='<span class="c-err">Fehler: '+(d.error||"unbekannt")+'</span>';
    }
    // Refresh holdings + changelog
    setTimeout(()=>{loadHoldings();loadChangelog();},500);
  }catch(e){
    status.innerHTML='<span class="c-err">'+e+'</span>';
  }
}

async function loadHoldings(){
  try{
    const r=await fetch("/api/holdings",{cache:"no-store"});
    hrData=await r.json();
    if(!ctrlBuilt) buildControls(hrData);
    else updateControlValues(hrData);
  }catch(e){}
}

async function loadChangelog(){
  try{
    const r=await fetch("/api/changelog");
    const entries=await r.json();
    const tbody=document.getElementById("changelog-tbody");
    if(!tbody) return;
    if(!entries.length){tbody.innerHTML='<tr><td colspan="7" style="color:var(--muted);text-align:center;padding:20px">Noch keine Aenderungen</td></tr>';return;}
    tbody.innerHTML=entries.map(e=>{
      const dt=new Date(e.ts*1000);
      const time=dt.toLocaleDateString("de-DE")+' '+dt.toLocaleTimeString("de-DE");
      const vOld=e.old_val!==null?e.old_val:"--";
      const vNew=e.new_val!==null?e.new_val:"--";
      const vRead=e.read_back!==null?e.read_back:"--";
      const vIcon=e.verified?'<span class="c-ok">&#10003; Ja</span>':'<span class="c-err">&#10007; Nein</span>';
      return '<tr><td>'+time+'</td><td>HR['+e.addr+']</td><td>'+e.label+'</td><td>'+vOld+'</td><td><b>'+vNew+'</b></td><td>'+vIcon+'</td><td>'+vRead+'</td></tr>';
    }).join("");
  }catch(e){}
}

// Load controls when steuerung tab is shown
document.querySelectorAll(".tab-btn").forEach(btn=>{
  if(btn.dataset.tab==="steuerung"){
    btn.addEventListener("click",()=>{loadHoldings();loadChangelog();});
  }
});

// Load Chart.js dynamically
function loadChartJS(){
  return new Promise((resolve,reject)=>{
    if(window.Chart){resolve();return;}
    const s=document.createElement("script");
    s.src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js";
    s.onload=()=>{
      // Also load the time adapter
      const s2=document.createElement("script");
      s2.src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns@3/dist/chartjs-adapter-date-fns.bundle.min.js";
      s2.onload=resolve;
      s2.onerror=reject;
      document.head.appendChild(s2);
    };
    s.onerror=reject;
    document.head.appendChild(s);
  });
}

// ============================================================
// Init
// ============================================================
async function boot(){
  await init();
  try{
    await loadChartJS();
    loadChart();
  }catch(e){
    console.warn("Chart.js load failed (offline?):",e);
    document.getElementById("chart-empty").textContent="Charts nicht verfuegbar (kein Internet fuer Chart.js CDN)";
    document.getElementById("chart-empty").style.display="block";
  }
}
boot();
</script>
</body>
</html>
"""


# ----------------------------------------------------------------------------
# HTTP server
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a, **k):  # quiet
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/" or path.startswith("/index"):
            body = INDEX_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/values":
            with _lock:
                payload = json.dumps(_snapshot, default=str).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/config":
            with _config_lock:
                payload = json.dumps(_config).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/history":
            qs = parse_qs(urlparse(self.path).query)
            date = qs.get("date", [time.strftime("%Y-%m-%d")])[0]
            keys_raw = qs.get("keys", [None])[0]
            keys = keys_raw.split(",") if keys_raw else None
            data = history_db.query_day(date, keys)
            for k in data:
                data[k] = history_db.downsample(data[k], 2000)
            payload = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/history/days":
            days = history_db.available_days()
            payload = json.dumps(days).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/holdings":
            with _lock:
                payload = json.dumps(_hr_snapshot, default=str).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/changelog":
            entries = history_db.query_changelog(200)
            payload = json.dumps(entries, default=str).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                cfg = json.loads(body)
                host = cfg.get("host", "").strip()
                if not host:
                    raise ValueError("host required")
                save_config({"host": host})
                payload = json.dumps({"ok": True, "host": host}).encode("utf-8")
                self.send_response(200)
            except Exception as e:
                payload = json.dumps({"ok": False, "error": str(e)}).encode("utf-8")
                self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/write":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                req = json.loads(body)
                addr = int(req["addr"])
                value = float(req["value"])
                result = _write_holding(addr, value)
                payload = json.dumps(result, default=str).encode("utf-8")
                self.send_response(200 if result.get("ok") else 400)
            except Exception as e:
                payload = json.dumps({"ok": False, "error": str(e)}).encode("utf-8")
                self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_error(404)


def main():
    ap = argparse.ArgumentParser(description="Vitocal 250-A Pro Dashboard")
    ap.add_argument("--host", help="IP address of heat pump (overrides config.json)")
    ap.add_argument("--listen", default="0.0.0.0:8088",
                    help="Listen address (default: 0.0.0.0:8088)")
    args = ap.parse_args()

    load_config()
    history_db.init()

    if args.host:
        save_config({"host": args.host})

    listen_parts = args.listen.rsplit(":", 1)
    listen_addr = (listen_parts[0], int(listen_parts[1]))

    t = threading.Thread(target=_poll_loop, daemon=True)
    t.start()
    srv = HTTPServer(listen_addr, Handler)
    host = get_host()
    print(f"Vitocal dashboard: http://{listen_addr[0]}:{listen_addr[1]}/")
    if host:
        print(f"Polling {host}:{PORT} slave={SLAVE} IR[{SCAN_START}..{SCAN_START+SCAN_COUNT-1}]")
    else:
        print("No host configured yet -- open the dashboard to set the IP address")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
