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
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from pymodbus.client import ModbusTcpClient

import climatix_cloud
import history_db

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# Cloud poller is opt-in. Without CLIMATIX_TOKEN the UI toggle stays visible but
# /api/cloud returns an error; with it, start() spins up the background fetcher.
CLOUD_ENABLED = bool(os.environ.get("CLIMATIX_TOKEN"))

PORT = 502
SLAVE = 1
LISTEN = ("0.0.0.0", 8088)

# ----------------------------------------------------------------------------
# Register map (input registers, FC04) — derived from live probe on 2026-04-11.
# Each entry: (addr, key, label, unit, scale, signed, group)
# scale=10  -> raw/10  (e.g. 557 -> 55.7)
# scale=1   -> raw as-is
# ----------------------------------------------------------------------------
# Register labels verified 2026-04-11 against Climatix diagnostic data-point
# screens (HPs.ProcD.HP1.InpReg.*, Buffer.ProcD.r*, HCC1/2/3.rFlowTemp*).
# Exact value matches allow confident naming of most registers.
REGS = [
    # --- Device / clock ---
    (0,  "sw_major",  "SW major",      "",   1, False, "device"),
    (1,  "sw_minor",  "SW minor",      "",   1, False, "device"),
    (2,  "sw_patch",  "SW patch",      "",   1, False, "device"),
    # IR[3] matches the real outdoor-air temperature (verified 2026-04-12:
    # value 14.2 while actual ambient was 14.4). IR[13] reads ~3 deg C and is
    # likely an unused/defective ambient sensor input — keep as unknown.
    (3,  "t_outdoor",    "Aussenluft",                    "°C", 10, True,  "hydraulik"),
    (4,  "clk_h",     "Stunde",        "",   1, False, "device"),
    (5,  "clk_m",     "Minute",        "",   1, False, "device"),
    (6,  "clk_s",     "Sekunde",       "",   1, False, "device"),
    (7,  "clk_y",     "Jahr",          "",   1, False, "device"),
    (8,  "clk_mo",    "Monat",         "",   1, False, "device"),
    (9,  "clk_d",     "Tag",           "",   1, False, "device"),
    (10, "clk_dow",   "Wochentag",     "",   1, False, "device"),

    # --- Hydraulik / Sekundaerkreis ---
    (11, "t_flow_main",  "Vorlauf (Hauptverteiler)",    "°C", 10, True,  "hydraulik"),
    (12, "t_return_main","Ruecklauf (Hauptverteiler)",  "°C", 10, True,  "hydraulik"),
    (13, "t_ir13",       "IR13 (Ambient-Alt?)",         "°C", 10, True,  "status"),
    (84, "t_phx_out",    "PHX Austritt (VL Sek.)",      "°C", 10, True,  "hydraulik"),
    (85, "t_phx_in",     "PHX Eintritt (RL Sek.)",      "°C", 10, True,  "hydraulik"),
    (86, "t_sec_ret",    "Sek.kreis RL (gedaempft)",    "°C", 10, True,  "hydraulik"),
    (87, "p_sys",        "Anlagendruck",                "bar",10, False, "hydraulik"),
    (21, "p_21",         "Druck IR21 (Sauggas?)",       "bar",10, False, "hydraulik"),

    # --- Pufferspeicher ---
    (31, "buf_top",      "Puffer oben",                 "°C", 10, True,  "puffer"),
    (32, "buf_top_mid",  "Puffer oben-Mitte",           "°C", 10, True,  "puffer"),
    (33, "buf_low_mid",  "Puffer unten-Mitte",          "°C", 10, True,  "puffer"),
    (34, "buf_bottom",   "Puffer unten",                "°C", 10, True,  "puffer"),
    (35, "buf_fill",     "Puffer Fill level",           "%",  1,  False, "puffer"),

    # --- Warmwasser ---
    (70, "t_dhw",        "Warmwasser-Ist",              "°C", 10, True,  "ww"),
    (71, "dhw_hyst",     "WW Hysterese/Delta",          "K",  10, False, "ww"),
    (23, "t_dhw_23",     "WW Sensor 23 (?)",            "°C", 10, True,  "ww"),
    (24, "t_dhw_24",     "WW Sensor 24 (?)",            "°C", 10, True,  "ww"),

    # --- Heizkreis 1 ---
    (51, "hk1_ist",   "HK1 VL-Ist",                     "°C", 10, True,  "hk1"),
    (52, "hk1_soll",  "HK1 VL-Soll",                    "°C", 1,  True,  "hk1"),
    (53, "hk1_mix",   "HK1 3-Wege-Mischer",             "%",  1,  False, "hk1"),

    # --- Heizkreis 2 ---
    (56, "hk2_ist",   "HK2 VL-Ist",                     "°C", 10, True,  "hk2"),
    (57, "hk2_soll",  "HK2 VL-Soll",                    "°C", 1,  True,  "hk2"),
    (58, "hk2_mix",   "HK2 3-Wege-Mischer",             "%",  1,  False, "hk2"),

    # --- Heizkreis 3 ---
    (61, "hk3_ist",   "HK3 VL-Ist",                     "°C", 10, True,  "hk3"),
    (62, "hk3_soll",  "HK3 VL-Soll",                    "°C", 1,  True,  "hk3"),
    (63, "hk3_mix",   "HK3 3-Wege-Mischer",             "%",  1,  False, "hk3"),

    # --- Verdichter Zaehler ---
    (81, "cmp_hours", "Verdichter Betriebsstunden",     "h",  1,  False, "counter"),
    (82, "cmp_cycles","Verdichter Starts",              "",   1,  False, "counter"),

    # --- Extended registers (discovered 2026-04-12) ---
    (88, "ir88",      "IR88",                           "",   1,  False, "status"),
    (89, "ir89",      "IR89",                           "",   1,  False, "status"),

    # --- Status / Unbekannt ---
    (27, "misc_27",   "IR27 (nicht Verd.-Hz)",          "",   1,  False, "status"),
    (37, "misc_37",   "IR37",                           "",   1,  False, "status"),
    (19, "misc_19",   "IR19",                           "",   1,  False, "status"),
    (20, "misc_20",   "IR20",                           "",   1,  False, "status"),
    (30, "misc_30",   "IR30",                           "",   1,  False, "status"),
    (49, "misc_49",   "IR49",                           "",   1,  False, "status"),
    (50, "misc_50",   "IR50",                           "",   1,  False, "status"),
    (79, "misc_79",   "IR79",                           "",   1,  False, "status"),
    (80, "misc_80",   "IR80",                           "",   1,  False, "status"),
]

# Determine the contiguous read range: min..max addr
_ADDRS = [r[0] for r in REGS]
SCAN_START = min(_ADDRS)
SCAN_COUNT = max(_ADDRS) - SCAN_START + 1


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


def _decode(raw_words):
    out = {}
    raw_by_addr = {SCAN_START + i: w for i, w in enumerate(raw_words)}
    for addr, key, label, unit, scale, signed, group in REGS:
        w = raw_by_addr.get(addr)
        if w is None:
            continue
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
    return out, raw_by_addr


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
            r = client.read_input_registers(
                address=SCAN_START, count=SCAN_COUNT, device_id=SLAVE
            )
            if r and not r.isError():
                values, raw = _decode(r.registers)
                with _lock:
                    _snapshot.update(
                        ts=time.time(), ok=True, error=None,
                        values=values, raw=raw,
                    )
                try:
                    history_db.log_snapshot(values)
                except Exception:
                    pass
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

/* ========== Cloud Section ========== */
.cloud-wrap{margin-top:16px;background:var(--panel);border:1px solid var(--border);
            border-radius:var(--radius);padding:16px}
.cloud-wrap[hidden]{display:none}
.cloud-wrap h2{margin:0 0 10px;font-size:12px;text-transform:uppercase;
               letter-spacing:.08em;color:var(--muted);font-weight:700;
               display:flex;align-items:center;gap:8px}
.cloud-wrap h2::after{content:"";flex:1;height:1px;background:var(--border)}
.cloud-wrap h2:not(:first-of-type){margin-top:18px}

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

details{margin-top:14px}
details summary{cursor:pointer;color:var(--accent);font-size:12px}
#raw,#cloud-raw{font:12px/1.5 ui-monospace,monospace;color:var(--muted);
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
    <label class="toggle" id="cloud-toggle-lbl">
      <input type="checkbox" id="cloud-toggle">
      <span>Climatix Cloud</span>
    </label>
    <button class="btn-icon" id="settings-btn" title="Einstellungen">&#9881;</button>
  </div>
</header>

<main>
<div class="scheme-wrap">
<svg class="schem" viewBox="0 0 1280 920" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="tank-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2a1c1c"/>
      <stop offset="0.35" stop-color="#22202a"/>
      <stop offset="1" stop-color="#0f1520"/>
    </linearGradient>
  </defs>

  <!-- =============================================================== -->
  <!--  ROW 1: Aussentemperatur (y: 30..90)                            -->
  <!-- =============================================================== -->
  <g transform="translate(40 30)">
    <rect class="box" width="190" height="58" rx="8"/>
    <text class="lbl" x="14" y="20">Aussenluft</text>
    <text class="stat-v" x="14" y="46"><tspan class="val" id="v-outdoor">--</tspan><tspan class="u"> deg C</tspan></text>
  </g>

  <!-- =============================================================== -->
  <!--  ROW 2: WP | Pipes | Puffer | Pipes | HK1-3  (y: 110..520)     -->
  <!-- =============================================================== -->

  <!-- === Waermepumpe (x:40..230, y:160..380) === -->
  <g>
    <rect class="hp-body" x="40" y="160" width="190" height="220" rx="10"/>
    <line class="hp-grill" x1="52" y1="350" x2="218" y2="350"/>
    <line class="hp-grill" x1="52" y1="358" x2="218" y2="358"/>
    <line class="hp-grill" x1="52" y1="366" x2="218" y2="366"/>
    <g transform="translate(135 268)">
      <circle class="fan-ring" r="55"/>
      <g class="fan-blades">
        <path d="M0,-45 C13,-28 13,-13 0,0 C-13,-13 -13,-28 0,-45 Z"/>
        <path d="M45,0 C28,13 13,13 0,0 C13,-13 28,-13 45,0 Z"/>
        <path d="M0,45 C-13,28 -13,13 0,0 C13,13 13,28 0,45 Z"/>
        <path d="M-45,0 C-28,-13 -13,-13 0,0 C-13,13 -28,13 -45,0 Z"/>
      </g>
      <circle class="fan-hub" r="6"/>
    </g>
    <text class="box-hdr" x="135" y="185" text-anchor="middle">Waermepumpe</text>
    <text class="box-sub" x="135" y="340" text-anchor="middle">Vitocal 250-A Pro</text>
  </g>

  <!-- === Pipes WP <-> Puffer === -->
  <!-- Vorlauf (rot): WP rechts y240 -> rechts -> hoch -> Puffer oben links -->
  <path class="pipe flow" d="M 230 240 H 380 V 150 H 470"/>
  <text class="pipe-lbl flow-t" x="305" y="138">VL <tspan class="val" id="v-flow-main">--</tspan> deg C</text>
  <!-- Ruecklauf (blau): Puffer unten links -> runter -> links -> WP rechts y320 -->
  <path class="pipe ret" d="M 470 470 H 380 V 320 H 230"/>
  <text class="pipe-lbl ret-t" x="305" y="488">RL <tspan class="val" id="v-return-main">--</tspan> deg C</text>

  <!-- === Pufferspeicher (x:470..630, y:120..500) === -->
  <g>
    <path class="tank-body" d="M 470 140 Q 470 112 550 112 Q 630 112 630 140
          L 630 480 Q 630 508 550 508 Q 470 508 470 480 Z" fill="url(#tank-grad)"/>
    <!-- Schichtungsgrenzen -->
    <line class="tank-strat" x1="480" y1="200" x2="620" y2="200"/>
    <line class="tank-strat" x1="480" y1="275" x2="620" y2="275"/>
    <line class="tank-strat" x1="480" y1="350" x2="620" y2="350"/>
    <line class="tank-strat" x1="480" y1="420" x2="620" y2="420"/>
    <!-- 4 Sensor-Tags links -->
    <g class="tank-tag" text-anchor="end">
      <circle id="buf-dot-top" cx="470" cy="170" r="3" fill="#ff8a85"/>
      <text x="462" y="174">T1 oben <tspan class="val" id="v-buf-top">--</tspan> deg C</text>
      <circle id="buf-dot-topmid" cx="470" cy="240" r="3" fill="#ffc277"/>
      <text x="462" y="244">T2 oben-M. <tspan class="val" id="v-buf-topmid">--</tspan> deg C</text>
      <circle id="buf-dot-lowmid" cx="470" cy="310" r="3" fill="#ffe479"/>
      <text x="462" y="314">T3 unten-M. <tspan class="val" id="v-buf-lowmid">--</tspan> deg C</text>
      <circle id="buf-dot-bottom" cx="470" cy="450" r="3" fill="#79b8ff"/>
      <text x="462" y="454">T4 unten <tspan class="val" id="v-buf-bottom">--</tspan> deg C</text>
    </g>
    <text class="tank-label" x="550" y="530" text-anchor="middle">Pufferspeicher</text>
    <text class="tank-sub" x="550" y="547" text-anchor="middle">Fuellstand <tspan class="val" id="v-buf-fill">--</tspan>%</text>
  </g>

  <!-- === Pipes Puffer -> HK Verteiler === -->
  <path class="pipe flow" d="M 630 180 H 700 V 210 H 760"/>
  <path class="pipe flow" d="M 630 300 H 760"/>
  <path class="pipe flow" d="M 630 400 H 700 V 390 H 760"/>

  <!-- === HK1 (y-Mitte: 210) === -->
  <g id="hk-row-1">
    <path class="pipe flow" d="M 760 210 H 820"/>
    <circle class="mix-ring" cx="845" cy="210" r="20"/>
    <text class="sym" x="845" y="215">M</text>
    <text class="mix-val" x="845" y="250"><tspan id="v-hk1-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 865 210 H 910"/>
    <circle class="pump-ring" cx="935" cy="210" r="18"/>
    <text class="sym" x="935" y="215">P</text>
    <path class="pipe flow" d="M 953 210 H 990"/>
    <g transform="translate(995 186)">
      <rect class="hk-panel" width="240" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK1 -- Heizkreis 1</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk1-ist">--</tspan> / Soll <tspan class="val" id="v-hk1-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- === HK2 (y-Mitte: 300) === -->
  <g id="hk-row-2">
    <path class="pipe flow" d="M 760 300 H 820"/>
    <circle class="mix-ring" cx="845" cy="300" r="20"/>
    <text class="sym" x="845" y="305">M</text>
    <text class="mix-val" x="845" y="340"><tspan id="v-hk2-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 865 300 H 910"/>
    <circle class="pump-ring" cx="935" cy="300" r="18"/>
    <text class="sym" x="935" y="305">P</text>
    <path class="pipe flow" d="M 953 300 H 990"/>
    <g transform="translate(995 276)">
      <rect class="hk-panel" width="240" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK2 -- Heizkreis 2</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk2-ist">--</tspan> / Soll <tspan class="val" id="v-hk2-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- === HK3 (y-Mitte: 390) === -->
  <g id="hk-row-3">
    <path class="pipe flow" d="M 760 390 H 820"/>
    <circle class="mix-ring" cx="845" cy="390" r="20"/>
    <text class="sym" x="845" y="395">M</text>
    <text class="mix-val" x="845" y="430"><tspan id="v-hk3-mix">--</tspan>%</text>
    <path class="pipe flow" d="M 865 390 H 910"/>
    <circle class="pump-ring" cx="935" cy="390" r="18"/>
    <text class="sym" x="935" y="395">P</text>
    <path class="pipe flow" d="M 953 390 H 990"/>
    <g transform="translate(995 366)">
      <rect class="hk-panel" width="240" height="50" rx="6"/>
      <text class="hk-title" x="12" y="17">HK3 -- Heizkreis 3</text>
      <text class="hk-vals" x="12" y="36">
        VL <tspan class="val" id="v-hk3-ist">--</tspan> / Soll <tspan class="val" id="v-hk3-soll">--</tspan> deg C
      </text>
    </g>
  </g>

  <!-- =============================================================== -->
  <!--  ROW 3: Frischwasserstation (y: 570..680)                       -->
  <!--  Heizseite: Puffer-Wasser raus/rein,  Trinkseite: kalt/warm     -->
  <!-- =============================================================== -->

  <!-- Heizseite: Puffer oben rechts -> runter zur FWS (Vorlauf, rot) -->
  <path class="pipe flow" d="M 630 200 H 660 V 595 H 630"/>
  <!-- Heizseite: FWS Ruecklauf -> hoch -> Puffer unten rechts (blau) -->
  <path class="pipe ret" d="M 630 645 H 660 V 450 H 630"/>

  <!-- Heizseiten-Labels -->
  <text fill="#ff8a85" font-size="10" font-weight="600" x="665" y="400">heiss</text>
  <text fill="#79b8ff" font-size="10" font-weight="600" x="665" y="500">kalt</text>

  <!-- FWS Gehaeuse -->
  <g transform="translate(440 580)">
    <rect fill="#141a24" stroke="#3b4252" stroke-width="2" x="0" y="0" width="190" height="80" rx="8"/>
    <text fill="#e6edf3" font-size="12" font-weight="700" x="95" y="18" text-anchor="middle">Frischwasserstation</text>
    <!-- Waermetauscher-Symbol (3 Wellenlinien) -->
    <path d="M 20 32 Q 42 20 63 32 Q 84 44 105 32 Q 126 20 148 32 Q 169 44 170 32" fill="none" stroke="#ff9e64" stroke-width="2" opacity="0.7"/>
    <path d="M 20 46 Q 42 34 63 46 Q 84 58 105 46 Q 126 34 148 46 Q 169 58 170 46" fill="none" stroke="#58a6ff" stroke-width="2" opacity="0.7"/>
    <path d="M 20 60 Q 42 48 63 60 Q 84 72 105 60 Q 126 48 148 60 Q 169 72 170 60" fill="none" stroke="#ff9e64" stroke-width="1.5" opacity="0.4"/>
    <text fill="var(--muted)" font-size="9" x="95" y="75" text-anchor="middle">Plattenwaermetauscher</text>
  </g>

  <!-- Trinkwasser: Kaltwasser rein von links -->
  <path class="pipe" style="stroke:#58a6ff" d="M 100 645 H 440"/>
  <text fill="#58a6ff" font-size="11" font-weight="600" x="100" y="638">Kaltwasser</text>
  <!-- Pfeil-Symbol Kaltwasser -->
  <polygon fill="#58a6ff" points="430,639 440,645 430,651" opacity="0.7"/>

  <!-- Trinkwasser: Warmwasser raus nach links -->
  <path class="pipe dhw" d="M 440 595 H 100"/>
  <text fill="#ff9e64" font-size="11" font-weight="600" x="100" y="588">Warmwasser</text>
  <!-- Pfeil-Symbol Warmwasser -->
  <polygon fill="#ff9e64" points="110,589 100,595 110,601" opacity="0.7"/>

  <!-- WW Austrittstemperatur -->
  <g transform="translate(140 570)">
    <rect class="box" width="110" height="42" rx="6"/>
    <text class="lbl" x="10" y="14" style="font-size:9px">WW Austritt</text>
    <text style="fill:#e6edf3;font-size:18px;font-weight:700" x="10" y="35"><tspan class="val" id="v-dhw">--</tspan><tspan style="fill:var(--muted);font-size:12px"> deg C</tspan></text>
  </g>

  <!-- =============================================================== -->
  <!--  ROW 4: Statusleiste (y: 710..880)                              -->
  <!-- =============================================================== -->
  <g transform="translate(40 720)">
    <rect class="stats-bg" width="1200" height="170" rx="8"/>
    <!-- Zeile 1 -->
    <g transform="translate(24 28)">
      <text class="stat-lbl">Anlagendruck</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-psys">--</tspan><tspan class="u"> bar</tspan></text>
    </g>
    <g transform="translate(220 28)">
      <text class="stat-lbl">PHX Austritt (VL Sek.)</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-phx-out">--</tspan><tspan class="u"> deg C</tspan></text>
    </g>
    <g transform="translate(460 28)">
      <text class="stat-lbl">PHX Eintritt (RL Sek.)</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-phx-in">--</tspan><tspan class="u"> deg C</tspan></text>
    </g>
    <g transform="translate(700 28)">
      <text class="stat-lbl">Sek.kreis RL (gedaempft)</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-sec-ret">--</tspan><tspan class="u"> deg C</tspan></text>
    </g>
    <g transform="translate(960 28)">
      <text class="stat-lbl">WW Hysterese</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-dhw-hyst">--</tspan><tspan class="u"> K</tspan></text>
    </g>
    <!-- Zeile 2 -->
    <g transform="translate(24 100)">
      <text class="stat-lbl">Verdichter Betriebsstunden</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-cmp-h">--</tspan><tspan class="u"> h</tspan></text>
    </g>
    <g transform="translate(320 100)">
      <text class="stat-lbl">Verdichter Starts</text>
      <text class="stat-v" y="32"><tspan class="val" id="v-cmp-c">--</tspan></text>
    </g>
  </g>
</svg>
</div>

<!-- Cloud section -->
<section class="cloud-wrap" id="cloud-section" hidden>
  <h2>Climatix Cloud -- Status</h2>
  <div id="cloud-status" style="font-size:12px;color:var(--muted);margin:-4px 0 10px 2px">lade...</div>

  <h2>Kaeltekreis</h2>
  <div class="grid" id="grid-cloud-refrig"></div>

  <h2>Heat pump</h2>
  <div class="grid" id="grid-cloud-hp"></div>

  <h2>General / Plant</h2>
  <div class="grid" id="grid-cloud-general"></div>

  <details>
    <summary>Alle Cloud-Seiten (Rohdaten)</summary>
    <pre id="cloud-raw"></pre>
  </details>
</section>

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
    <button class="preset" data-preset="druck">Druck</button>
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
<footer>read-only | Modbus-Poll 3s | FC04 | Slave 1 | Cloud-Poll 15s</footer>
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

    // Hydraulik - with dynamic colors
    setVal("v-outdoor",     getv(v,"t_outdoor"),  1, tempColor);
    setVal("v-flow-main",   getv(v,"t_flow_main"),1, tempColor);
    setVal("v-return-main", getv(v,"t_return_main"),1,tempColor);
    setVal("v-phx-out",     getv(v,"t_phx_out"),  1, tempColor);
    setVal("v-phx-in",      getv(v,"t_phx_in"),   1, tempColor);
    setVal("v-sec-ret",     getv(v,"t_sec_ret"),   1, tempColor);
    setVal("v-psys",        getv(v,"p_sys"),       2, pressColor);

    // Puffer - with dynamic dot colors
    setVal("v-buf-top",    getv(v,"buf_top"),    1, tempColor);
    setVal("v-buf-topmid", getv(v,"buf_top_mid"),1, tempColor);
    setVal("v-buf-lowmid", getv(v,"buf_low_mid"),1, tempColor);
    setVal("v-buf-bottom", getv(v,"buf_bottom"), 1, tempColor);
    setVal("v-buf-fill",   getv(v,"buf_fill"),   0);
    // Update dot colors
    ["top","topmid","lowmid","bottom"].forEach((k,i)=>{
      const keys=["buf_top","buf_top_mid","buf_low_mid","buf_bottom"];
      const dot=document.getElementById("buf-dot-"+k);
      const t=getv(v,keys[i]);
      if(dot&&t!==null) dot.setAttribute("fill",tempColor(t));
    });

    // Tank gradient update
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

    // Warmwasser
    setVal("v-dhw",      getv(v,"t_dhw"),    1, tempColor);
    setVal("v-dhw-hyst", getv(v,"dhw_hyst"), 1);

    // Heizkreise
    setVal("v-hk1-ist",getv(v,"hk1_ist"),1,tempColor); setVal("v-hk1-soll",getv(v,"hk1_soll"),0); setVal("v-hk1-mix",getv(v,"hk1_mix"),0);
    setVal("v-hk2-ist",getv(v,"hk2_ist"),1,tempColor); setVal("v-hk2-soll",getv(v,"hk2_soll"),0); setVal("v-hk2-mix",getv(v,"hk2_mix"),0);
    setVal("v-hk3-ist",getv(v,"hk3_ist"),1,tempColor); setVal("v-hk3-soll",getv(v,"hk3_soll"),0); setVal("v-hk3-mix",getv(v,"hk3_mix"),0);

    // Verdichter
    setVal("v-cmp-h", getv(v,"cmp_hours"),0);
    setVal("v-cmp-c", getv(v,"cmp_cycles"),0);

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
// Cloud
// ============================================================
const cloudToggle=document.getElementById("cloud-toggle");
const cloudLbl=document.getElementById("cloud-toggle-lbl");
const cloudSection=document.getElementById("cloud-section");
let cloudTimer=null;

function fmtCloud(v,unit){
  if(v===null||v===undefined) return "--";
  const u=(unit||"").trim();
  if(u.includes("*")){
    const labels=u.split("*");
    if(typeof v==="boolean") return v?labels[labels.length-1]:labels[0];
    if(typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<labels.length) return labels[v]||String(v);
    return String(v);
  }
  if(typeof v==="boolean") return v?"ON":"OFF";
  if(typeof v==="number"){
    const s=Math.abs(v)>=100||Number.isInteger(v)?v.toString():v.toFixed(1);
    return s+'<span class="unit">'+u+'</span>';
  }
  return v+'<span class="unit">'+u+'</span>';
}
function cloudCardColor(dp){
  const u=(dp.unit||"").trim().toLowerCase();
  const v=dp.value;
  if(typeof v!=="number") return "";
  if(u.includes("bar")||u.includes("press")) return pressColor(v);
  if(u.includes("deg")||u.includes("c")||u.includes("temp")) return tempColor(v);
  if(u.includes("%")) return pctColor(v);
  return "";
}
function cloudCard(dp){
  const c=cloudCardColor(dp);
  const bar=c?'<div class="bar" style="background:'+c+'"></div>':"";
  return '<div class="card">'+
    '<div class="addr">'+((dp.page||"").split(" ").slice(-1)[0])+'</div>'+
    '<div class="label">'+dp.name+'</div>'+
    '<div class="value"'+(c?' style="color:'+c+'"':"")+'>'+fmtCloud(dp.value,dp.unit)+'</div>'+
    bar+'</div>';
}
async function cloudTick(){
  try{
    const r=await fetch("/api/cloud",{cache:"no-store"});
    const d=await r.json();
    const st=document.getElementById("cloud-status");
    if(!d.ok){
      st.innerHTML='<span style="color:var(--err)">'+( d.error||"kein Token")+'</span>';
      return;
    }
    st.innerHTML='verbunden | '+new Date(d.ts*1000).toLocaleTimeString();

    const refrig=d.pages["Refrigeration circuit"]||{};
    const hp=d.pages["Heat pump"]||{};
    const gen={...(d.pages["General"]||{}),...(d.pages["Plant"]||{})};

    const refrigOrder=[
      "HPs.ProcD.HP1.InpReg.ComprCMD","HPs.ProcD.HP1.InpReg.ComprEnable",
      "HPs.ProcD.HP1.InpReg.DischPress","HPs.ProcD.HP1.InpReg.SucPress",
      "HPs.ProcD.HP1.InpReg.DischTemp","HPs.ProcD.HP1.InpReg.SucTemp",
      "HPs.ProcD.HP1.InpReg.OilTemp","HPs.ProcD.HP1.InpReg.AirInletTemp",
      "HPs.ProcD.HP1.InpReg.AirHtgExTemp","HPs.ProcD.HP1.InpReg.EvapOutHtgTemp",
      "HPs.ProcD.HP1.InpReg.TempBeforeAccu","HPs.ProcD.HP1.InpReg.CondOutHtgTemp",
      "HPs.ProcD.HP1.InpReg.CondOutClgTemp","HPs.ProcD.HP1.InpReg.BypJuncOutTemp",
      "HPs.ProcD.HP1.InpReg.EEVHtgCMD","HPs.ProcD.HP1.InpReg.EEVClgCMD",
      "HPs.ProcD.HP1.InpReg.BallValveCMD","HPs.ProcD.HP1.InpReg.FourValveCMD",
      "HPs.ProcD.HP1.InpReg.FanRotSpeedReq","HPs.ProcD.HP1.InpReg.FanHeaterCMD",
      "HPs.ProcD.HP1.InpReg.ElcHtgCondPan1","HPs.ProcD.HP1.InpReg.SupHtgBefAcc",
      "HPs.ProcD.HP1.InpReg.SupHtgComprSuc","HPs.ProcD.HP1.InpReg.SupHtgAfterEvap",
      "HPs.ProcD.HP1.InpReg.SecCircOpMode","HPs.ProcD.HP1.InpReg.DefrDetLevel",
      "HPs.ProcD.HP1.InpReg.FanOpHours","HPs.ProcD.HP1.InpReg.FanOpCycles",
      "HPs.ProcD.HP1.InpReg.ReversCycleCount","HPs.ProcD.HP1.InpReg.DefrostCounter",
      "HPs.ProcD.HP1.InpReg.DelTPHXWatersAllt",
    ];
    document.getElementById("grid-cloud-refrig").innerHTML=
      refrigOrder.filter(k=>refrig[k]).map(k=>cloudCard(refrig[k])).join("");
    document.getElementById("grid-cloud-hp").innerHTML=
      Object.values(hp).map(cloudCard).join("");
    document.getElementById("grid-cloud-general").innerHTML=
      Object.values(gen).map(cloudCard).join("");

    const raw={};
    for(const[pname,pdata] of Object.entries(d.pages)){
      raw[pname]={};
      for(const[k,val] of Object.entries(pdata))
        raw[pname][val.name]=val.value+(val.unit||"");
    }
    document.getElementById("cloud-raw").textContent=JSON.stringify(raw,null,2);
  }catch(e){
    document.getElementById("cloud-status").innerHTML=
      '<span style="color:var(--err)">'+e+'</span>';
  }
}
function syncCloud(){
  const on=cloudToggle.checked;
  cloudLbl.classList.toggle("on",on);
  cloudSection.hidden=!on;
  if(on){
    if(!cloudTimer){cloudTick();cloudTimer=setInterval(cloudTick,15000);}
  }else{
    if(cloudTimer){clearInterval(cloudTimer);cloudTimer=null;}
  }
}
cloudToggle.checked=localStorage.getItem("cloudEnabled")==="1";
cloudToggle.addEventListener("change",()=>{
  localStorage.setItem("cloudEnabled",cloudToggle.checked?"1":"0");
  syncCloud();
});
syncCloud();

// ============================================================
// Charts
// ============================================================
const PRESETS={
  temps:{
    keys:["t_outdoor","t_flow_main","t_return_main","t_phx_out","t_phx_in"],
    labels:["Aussenluft","Vorlauf","Ruecklauf","PHX Austritt","PHX Eintritt"],
    colors:["#58a6ff","#f85149","#3fb950","#ff9e64","#ffc277"],
    unit:"deg C"
  },
  puffer:{
    keys:["buf_top","buf_top_mid","buf_low_mid","buf_bottom"],
    labels:["Oben","Oben-Mitte","Unten-Mitte","Unten"],
    colors:["#f85149","#ff9e64","#ffc277","#58a6ff"],
    unit:"deg C"
  },
  hk:{
    keys:["hk1_ist","hk2_ist","hk3_ist"],
    labels:["HK1 Heizkreis 1","HK2 Heizkreis 2","HK3 Heizkreis 3"],
    colors:["#f85149","#ff9e64","#d2a8ff"],
    unit:"deg C"
  },
  ww:{
    keys:["t_dhw","t_dhw_23","t_dhw_24"],
    labels:["WW Ist","WW Sensor 23","WW Sensor 24"],
    colors:["#ff9e64","#ffc277","#ffe479"],
    unit:"deg C"
  },
  druck:{
    keys:["p_sys","p_21"],
    labels:["Anlagendruck","IR21 Druck"],
    colors:["#3fb950","#58a6ff"],
    unit:"bar"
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
        if path == "/api/cloud":
            if not CLOUD_ENABLED:
                snap = {"ok": False, "ts": time.time(),
                        "error": "Cloud disabled -- set CLIMATIX_TOKEN env var and restart",
                        "pages": {}}
            else:
                snap = climatix_cloud.snapshot()
            payload = json.dumps(snap, default=str).encode("utf-8")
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
    if CLOUD_ENABLED:
        climatix_cloud.start()
    srv = HTTPServer(listen_addr, Handler)
    host = get_host()
    print(f"Vitocal dashboard: http://{listen_addr[0]}:{listen_addr[1]}/")
    if host:
        print(f"Polling {host}:{PORT} slave={SLAVE} IR[{SCAN_START}..{SCAN_START+SCAN_COUNT-1}]")
    else:
        print("No host configured yet -- open the dashboard to set the IP address")
    print(f"Climatix Cloud: {'ENABLED' if CLOUD_ENABLED else 'disabled (set CLIMATIX_TOKEN to enable)'}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
