# Vitocal 250-A Pro Dashboard

[![Ko-fi](https://img.shields.io/badge/Ko--fi-support-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/711it)
[![PayPal](https://img.shields.io/badge/PayPal-tip-00457C?logo=paypal&logoColor=white)](https://paypal.me/711IT)

[Deutsch](#deutsch) | [English](#english)

---

## Disclaimer

This project is not affiliated with, endorsed by, or associated with Viessmann Group or Siemens AG. Viessmann, Vitocal, Siemens, and Climatix are registered trademarks of their respective owners. This software is an independent, community-developed tool for interoperability purposes.

---

## Deutsch

Lokales Echtzeit-Dashboard fuer die **Viessmann Vitocal 250-A Pro** Waermepumpe mit Siemens Climatix-Steuerung. Rein lokaler Betrieb per **Modbus/TCP** -- keine Cloud, keine externen Abhaengigkeiten.

Register-Mapping basiert auf der **offiziellen Viessmann Modbus-Parameterliste** (Vitocontrol 250-A Pro, 07/2025).

### Features

- **Live-Anlagenschema** -- SVG mit Waermepumpe (Verdichter-Hz, Betriebszustand, Leistung, Druck), Pufferspeicher (4 Schichttemps + Soll + Fuellstand), 3 Heizkreise (Ist/Soll/Mischer) und Frischwasserstation (TWW Speichertemps, Soll, Fuellstand, Ladepumpe)
- **Dynamische Farben** -- Temperaturwerte faerben sich automatisch (blau bis rot), Druck gruen/gelb/rot
- **80 Modbus Input-Register** -- Temperaturen, Sollwerte, Druecke, Verdichter-Frequenz, Volumenstrom, Betriebszustaende, Mischer, Pumpen, Energiezaehler, Betriebsstunden
- **23 Holding-Register mit Schreibzugriff** -- Externe Anforderungen, Sollwerte, SG Ready, WP-Steuerung, Heizkreis-Vorgaben
- **Tab "Alle Daten"** -- Tabelle aller Register mit Suche/Filter, gruppiert nach Kategorie
- **Tab "Steuerung"** -- Grafisches UI zum Schreiben von Holding-Registern mit Dropdowns, Zahleneingabe, automatischer Verifikation (Ruecklesen) und Aenderungslog
- **10 Chart-Presets** -- Temperaturen, Puffer, Heizkreise, Warmwasser, WP1-Temperaturen, Verdichter, Druck/Volumen, Mischer, Pumpen/Leistung, Fuellstand
- **SQLite-Logging** -- Alle Messwerte + Aenderungslog automatisch in lokaler Datenbank mit Tagesverlauf-Charts und Kalender-Navigation
- **Windows .exe** -- Standalone-Version ohne Python-Installation (PyInstaller), siehe [Releases](https://github.com/pit711/vitocal-250a-pro-dashboard/releases)
- **Mobilfreundlich** -- Responsive Design fuer Smartphone, Tablet und Desktop
- **Konfigurierbar** -- IP-Adresse ueber UI, CLI oder config.json; Setup-Screen beim ersten Start
- **Zero Dependencies** -- Nur `pymodbus` als Python-Abhaengigkeit, kein Framework, kein Build-Schritt

### Voraussetzungen

- Python 3.10+ (oder die .exe aus den Releases)
- `pymodbus` (3.10+)
- Netzwerkzugang zur Waermepumpe (Modbus/TCP, Port 502)
- Modbus/TCP muss am Bedienteil der WP aktiviert sein: Hauptmenue > Einstellungen > Netzwerk > Erweiterung Gebaeudeleit.
- Fuer Schreibzugriff (Tab "Steuerung"): **Freigabe externe Anforderung** muss aktiv sein

### Installation

```bash
git clone https://github.com/pit711/vitocal-250a-pro-dashboard.git
cd vitocal-250a-pro-dashboard
pip install -r requirements.txt
```

Oder: `vitocal-dashboard.exe` aus den [Releases](https://github.com/pit711/vitocal-250a-pro-dashboard/releases) herunterladen -- kein Python noetig.

### Starten

```bash
python vitocal_dashboard.py --host 192.168.1.100
```

Dann im Browser oeffnen: **http://localhost:8088/**

Beim ersten Start ohne `--host` erscheint ein Setup-Bildschirm zur IP-Eingabe. Die IP kann jederzeit ueber das Zahnrad-Symbol im Dashboard geaendert werden.

### Konfiguration

| Parameter | Quelle | Beschreibung |
|-----------|--------|-------------|
| `--host` | CLI | IP-Adresse der Waermepumpe |
| `--listen` | CLI | Listen-Adresse (Standard: `0.0.0.0:8088`) |

### Tabs

| Tab | Beschreibung |
|-----|-------------|
| **Dashboard** | Live-Anlagenschema mit allen Temperaturen, Druecken, Betriebszustaenden und Tagesverlauf-Charts |
| **Alle Daten** | Tabelle aller 80 Input-Register mit Suche, gruppiert nach Kategorie |
| **Steuerung** | Schreibzugriff auf 23 Holding-Register (Sollwerte, Anforderungen, SG Ready) mit Verifikation und Aenderungslog |

### API-Endpunkte

| Endpunkt | Beschreibung |
|----------|-------------|
| `GET /` | HTML-Dashboard |
| `GET /api/values` | Aktuelle Modbus Input-Register (JSON) |
| `GET /api/holdings` | Aktuelle Holding-Register (JSON) |
| `POST /api/write` | Holding-Register schreiben (`{"addr":10,"value":1}`) |
| `GET /api/changelog` | Aenderungsprotokoll der Schreibvorgaenge |
| `GET /api/config` | Konfiguration lesen |
| `POST /api/config` | Konfiguration schreiben |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historische Tageswerte |
| `GET /api/history/days` | Liste verfuegbarer Tage |

### Registermap

Basierend auf der offiziellen Viessmann Modbus-Parameterliste. Vollstaendige Liste: [docs/Modbus-Parameterliste.md](docs/Modbus-Parameterliste.md)

#### Input Register (Lesen, FC04) -- Auszug

| Register | Parameter | Einheit | Faktor |
|----------|-----------|---------|--------|
| IR[0] | Betriebsprogramm (Aus/Frostschutz/Automatik) | Enum | 1 |
| IR[1] | Betriebsart (Standby/Heizen/Kuehlen/TWW/...) | Enum | 1 |
| IR[3] | Aussentemperatur | deg C | /10 |
| IR[11-12] | Anlagenvorlauf / -ruecklauf | deg C | /10 |
| IR[13] | Anlagenvorlauf-Soll | deg C | 1 |
| IR[31-34] | Puffer Schichtung (4 Sensoren) | deg C | /10 |
| IR[84-86] | WP1 VL / RL Sek. / RL Hydraulikmodul | deg C | /10 |
| IR[87] | WP1 Wasserdruck | bar | /10 |
| IR[90] | WP1 Volumenstrom | m3/h | /10 |
| IR[92] | WP1 Verdichter Frequenz | Hz | 1 |
| IR[237-255] | Energiezaehler (Strom/Waerme) | kWh | DWORD |

#### Holding Register (Schreiben, FC06) -- Auszug

| Register | Parameter | Werte |
|----------|-----------|-------|
| HR[0] | TWW Ext. Anforderung | 0=AUS / 1=EIN |
| HR[1] | Ext. Anforderung Heizen | 0=AUS / 1=EIN |
| HR[4] | Ext. VL-Soll Heizen | 0-100 deg C (x10) |
| HR[7] | SG Ready Vorgabe | 0=EVU-Sperre / 1=Normal / 2=Erhoet / 3=Max |
| HR[10] | WP1 Ext. Betriebsart | 0=Standby / 1=Heizen / 2=Kuehlen |
| HR[12] | WP1 Ext. Leistungs-Soll | 0-100% |
| HR[13] | WP1 Ext. VL-Soll | 0-100 deg C (x10) |
| HR[36-45] | HK1-3 Ext. Heizen/Kuehlen Anforderung + Soll | EIN/AUS, deg C |

**Hinweis:** Sollwert-Register liefern beim Lesen ganzzahlige Grad (Faktor 1), obwohl die offizielle Doku Faktor 10 angibt. Beim Schreiben wird Faktor 10 verwendet (Wert x10 senden).

### Projektstruktur

```
vitocal_dashboard.py   # Hauptanwendung (Modbus-Poller + HTTP-Server + HTML/JS/CSS)
history_db.py          # SQLite-Datenbank fuer historische Werte + Aenderungslog
config.json            # Lokale Konfiguration (wird automatisch erstellt)
vitocal_history.db     # SQLite-Datenbank (wird automatisch erstellt)
docs/                  # Vollstaendige Modbus-Parameterliste
```

### Kompatibilitaet

Getestet mit:
- Viessmann Vitocal 250-A Pro mit Siemens Climatix Controller
- Modbus-Server ignoriert Slave-ID -- alle IDs 0-247 liefern gleiche Daten
- Scan-Bereich: IR[0..142] + IR[237..256] in 3 Bloecken (max 125 Register/Request)
- Holding Register: HR[0..45] (23 definierte Register)

Andere Vitocal-Modelle mit Climatix-Steuerung koennten kompatibel sein, die Register-Belegung kann aber abweichen.

### Lizenz

MIT License -- siehe [LICENSE](LICENSE)

### Unterstützen

Das Projekt ist kostenlos und werbefrei. Wenn es dir hilft, hält ein kleines Trinkgeld es am Leben:

- ☕ **Ko-fi:** https://ko-fi.com/711it
- 💸 **PayPal:** https://paypal.me/711IT

---

## English

Local real-time dashboard for the **Viessmann Vitocal 250-A Pro** heat pump with Siemens Climatix controller. Fully local via **Modbus/TCP** -- no cloud, no external dependencies.

Register mapping based on the **official Viessmann Modbus parameter list** (Vitocontrol 250-A Pro, 07/2025).

### Features

- **Live system schematic** -- SVG with heat pump (compressor Hz, operating state, power, pressure), buffer tank (4 stratification temps + setpoint + fill level), 3 heating circuits (actual/setpoint/mixer), and freshwater station (DHW storage temps, setpoint, fill level, loading pump)
- **Dynamic colors** -- Temperatures auto-colored (blue to red), pressure green/yellow/red
- **80 Modbus input registers** -- Temperatures, setpoints, pressures, compressor frequency, volume flow, operating states, mixers, pumps, energy counters, operating hours
- **23 holding registers with write access** -- External requests, setpoints, SG Ready, heat pump control, heating circuit overrides
- **"All Data" tab** -- Searchable table of all registers grouped by category
- **"Control" tab** -- Graphical UI for writing holding registers with dropdowns, number inputs, automatic verification (read-back), and change log
- **10 chart presets** -- Temperatures, buffer, heating circuits, DHW, HP1 temps, compressor, pressure/flow, mixers, pumps/power, fill levels
- **SQLite logging** -- All values + change log auto-stored in local database with daily trend charts and calendar navigation
- **Windows .exe** -- Standalone version without Python installation (PyInstaller), see [Releases](https://github.com/pit711/vitocal-250a-pro-dashboard/releases)
- **Mobile-friendly** -- Responsive design for phone, tablet, and desktop
- **Configurable** -- IP via UI, CLI, or config.json; setup screen on first launch
- **Zero dependencies** -- Only `pymodbus` as Python dependency, no framework, no build step

### Requirements

- Python 3.10+ (or the .exe from Releases)
- `pymodbus` (3.10+)
- Network access to the heat pump (Modbus/TCP, port 502)
- Modbus/TCP must be enabled on the heat pump: Main menu > Settings > Network > Building management extension
- For write access ("Control" tab): **External request authorization** must be active

### Installation

```bash
git clone https://github.com/pit711/vitocal-250a-pro-dashboard.git
cd vitocal-250a-pro-dashboard
pip install -r requirements.txt
```

Or: download `vitocal-dashboard.exe` from [Releases](https://github.com/pit711/vitocal-250a-pro-dashboard/releases) -- no Python needed.

### Usage

```bash
python vitocal_dashboard.py --host 192.168.1.100
```

Then open **http://localhost:8088/** in your browser.

On first start without `--host`, a setup screen appears for IP entry. The IP can be changed anytime via the settings icon.

### API Endpoints

| Endpoint | Description |
|----------|------------|
| `GET /` | HTML dashboard |
| `GET /api/values` | Current Modbus input register values (JSON) |
| `GET /api/holdings` | Current holding register values (JSON) |
| `POST /api/write` | Write holding register (`{"addr":10,"value":1}`) |
| `GET /api/changelog` | Write operation change log |
| `GET /api/config` | Read configuration |
| `POST /api/config` | Write configuration |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historical daily values |
| `GET /api/history/days` | List of available days |

### Register Map

Based on the official Viessmann Modbus parameter list. Full list: [docs/Modbus-Parameterliste.md](docs/Modbus-Parameterliste.md)

**Note:** Setpoint registers deliver whole degrees (factor 1) when reading, despite the official docs stating factor 10. Writing uses factor 10 (send value x10).

### Compatibility

Tested with:
- Viessmann Vitocal 250-A Pro with Siemens Climatix controller
- Modbus server ignores slave ID -- all IDs 0-247 return the same data
- Scan range: IR[0..142] + IR[237..256] in 3 blocks (max 125 registers/request)
- Holding registers: HR[0..45] (23 defined registers)

Other Vitocal models with Climatix controllers may be compatible, but register layout could differ.

### License

MIT License -- see [LICENSE](LICENSE)

### Support

This project is free and open-source. If it's useful to you, a small tip keeps it going:

- ☕ **Ko-fi:** https://ko-fi.com/711it
- 💸 **PayPal:** https://paypal.me/711IT
