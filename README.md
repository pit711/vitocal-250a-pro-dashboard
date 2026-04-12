# Vitocal 250-A Pro Dashboard

[Deutsch](#deutsch) | [English](#english)

---

## Deutsch

Lokales Echtzeit-Dashboard fuer die **Viessmann Vitocal 250-A Pro** Waermepumpe mit Siemens Climatix-Steuerung. Rein lokaler Betrieb per **Modbus/TCP** -- keine Cloud, keine externen Abhaengigkeiten.

Register-Mapping basiert auf der **offiziellen Viessmann Modbus-Parameterliste** (Vitocontrol 250-A Pro, 07/2025).

### Features

- **Live-Anlagenschema** -- SVG mit Waermepumpe (Verdichter-Hz, Betriebszustand, Leistung, Druck), Pufferspeicher (4 Schichttemps + Soll + Fuellstand), 3 Heizkreise (Ist/Soll/Mischer) und Frischwasserstation (TWW Speichertemps, Soll, Fuellstand, Ladepumpe)
- **Dynamische Farben** -- Temperaturwerte faerben sich automatisch (blau → rot), Druck gruen/gelb/rot
- **80 Modbus-Register** -- Temperaturen, Sollwerte, Druecke, Verdichter-Frequenz, Volumenstrom, Betriebszustaende, Mischer, Pumpen, Energiezaehler, Betriebsstunden
- **Tab "Alle Daten"** -- Tabelle aller Register mit Suche/Filter, gruppiert nach Kategorie
- **10 Chart-Presets** -- Temperaturen, Puffer, Heizkreise, Warmwasser, WP1-Temperaturen, Verdichter, Druck/Volumen, Mischer, Pumpen/Leistung, Fuellstand
- **SQLite-Logging** -- Alle Messwerte automatisch in lokaler Datenbank mit Tagesverlauf-Charts und Kalender-Navigation
- **Mobilfreundlich** -- Responsive Design fuer Smartphone, Tablet und Desktop
- **Konfigurierbar** -- IP-Adresse ueber UI, CLI oder config.json; Setup-Screen beim ersten Start
- **Zero Dependencies** -- Nur `pymodbus` als Python-Abhaengigkeit, kein Framework, kein Build-Schritt

### Voraussetzungen

- Python 3.10+
- `pymodbus` (3.10+)
- Netzwerkzugang zur Waermepumpe (Modbus/TCP, Port 502)
- Modbus/TCP muss am Bedienteil der WP aktiviert sein: Hauptmenue > Einstellungen > Netzwerk > Erweiterung Gebaeudeleit.

### Installation

```bash
git clone https://github.com/pit711/vitocal-250a-pro-dashboard.git
cd vitocal-250a-pro-dashboard
pip install -r requirements.txt
```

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

### API-Endpunkte

| Endpunkt | Beschreibung |
|----------|-------------|
| `GET /` | HTML-Dashboard |
| `GET /api/values` | Aktuelle Modbus-Werte (JSON) |
| `GET /api/config` | Konfiguration lesen |
| `POST /api/config` | Konfiguration schreiben |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historische Tageswerte |
| `GET /api/history/days` | Liste verfuegbarer Tage |

### Registermap (Auszug)

Basierend auf der offiziellen Viessmann Modbus-Parameterliste. Vollstaendige Map siehe Tab "Alle Daten" im Dashboard.

| Register | Parameter | Einheit | Faktor |
|----------|-----------|---------|--------|
| IR[0] | Betriebsprogramm (Aus/Frostschutz/Automatik) | Enum | 1 |
| IR[1] | Betriebsart (Standby/Heizen/Kuehlen/TWW/...) | Enum | 1 |
| IR[2] | SG Ready (EVU-Sperre/Normal/Erhoet/Max) | Enum | 1 |
| IR[3] | Aussentemperatur | deg C | /10 |
| IR[11-12] | Anlagenvorlauf / -ruecklauf | deg C | /10 |
| IR[13] | Anlagenvorlauf-Soll | deg C | 1 |
| IR[21] | TWW Temperatur-Soll | deg C | 1 |
| IR[23-24] | TWW Speicher oben / unten | deg C | /10 |
| IR[31-34] | Puffer Schichtung (4 Sensoren) | deg C | /10 |
| IR[35] | Puffer Fuellstand | % | 1 |
| IR[51-53] | HK1 Ist/Soll/Mischer | deg C / % | /10, 1, 1 |
| IR[56-58] | HK2 Ist/Soll/Mischer | deg C / % | /10, 1, 1 |
| IR[61-63] | HK3 Ist/Soll/Mischer | deg C / % | /10, 1, 1 |
| IR[81] | WP1 Betriebsstunden | h | 1 |
| IR[82] | WP1 Starts | - | 1 |
| IR[84-86] | WP1 VL / RL Sek. / RL Hydraulikmodul | deg C | /10 |
| IR[87] | WP1 Wasserdruck | bar | /10 |
| IR[90] | WP1 Volumenstrom | m3/h | /10 |
| IR[92] | WP1 Verdichter Frequenz | Hz | 1 |
| IR[237-255] | Energiezaehler (Strom/Waerme Heizen/WW) | kWh | DWORD |

**Hinweis:** Sollwert-Register liefern ganzzahlige Grad (Faktor 1), obwohl die offizielle Doku Faktor 10 angibt. Die Ist-Werte haben korrekt Faktor 10.

### Projektstruktur

```
vitocal_dashboard.py   # Hauptanwendung (Modbus-Poller + HTTP-Server + HTML/JS/CSS)
history_db.py          # SQLite-Datenbank fuer historische Werte
config.json            # Lokale Konfiguration (wird automatisch erstellt)
vitocal_history.db     # SQLite-Datenbank (wird automatisch erstellt)
```

### Kompatibilitaet

Getestet mit:
- Viessmann Vitocal 250-A Pro mit Siemens Climatix Controller
- Modbus-Server ignoriert Slave-ID -- alle IDs 0-247 liefern gleiche Daten
- Scan-Bereich: IR[0..142] + IR[237..256] in 3 Bloecken (max 125 Register/Request)
- Max 125 Register pro FC04-Anfrage (Modbus-Spezifikation)

Andere Vitocal-Modelle mit Climatix-Steuerung koennten kompatibel sein, die Register-Belegung kann aber abweichen.

### Lizenz

MIT License -- siehe [LICENSE](LICENSE)

---

## English

Local real-time dashboard for the **Viessmann Vitocal 250-A Pro** heat pump with Siemens Climatix controller. Fully local via **Modbus/TCP** -- no cloud, no external dependencies.

Register mapping based on the **official Viessmann Modbus parameter list** (Vitocontrol 250-A Pro, 07/2025).

### Features

- **Live system schematic** -- SVG with heat pump (compressor Hz, operating state, power, pressure), buffer tank (4 stratification temps + setpoint + fill level), 3 heating circuits (actual/setpoint/mixer), and freshwater station (DHW storage temps, setpoint, fill level, loading pump)
- **Dynamic colors** -- Temperatures auto-colored (blue to red), pressure green/yellow/red
- **80 Modbus registers** -- Temperatures, setpoints, pressures, compressor frequency, volume flow, operating states, mixers, pumps, energy counters, operating hours
- **"All Data" tab** -- Searchable table of all registers, grouped by category
- **10 chart presets** -- Temperatures, buffer, heating circuits, DHW, HP1 temps, compressor, pressure/flow, mixers, pumps/power, fill levels
- **SQLite logging** -- All values auto-stored in local database with daily trend charts and calendar navigation
- **Mobile-friendly** -- Responsive design for phone, tablet, and desktop
- **Configurable** -- IP via UI, CLI, or config.json; setup screen on first launch
- **Zero dependencies** -- Only `pymodbus` as Python dependency, no framework, no build step

### Requirements

- Python 3.10+
- `pymodbus` (3.10+)
- Network access to the heat pump (Modbus/TCP, port 502)
- Modbus/TCP must be enabled on the heat pump: Main menu > Settings > Network > Building management extension

### Installation

```bash
git clone https://github.com/pit711/vitocal-250a-pro-dashboard.git
cd vitocal-250a-pro-dashboard
pip install -r requirements.txt
```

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
| `GET /api/values` | Current Modbus values (JSON) |
| `GET /api/config` | Read configuration |
| `POST /api/config` | Write configuration |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historical daily values |
| `GET /api/history/days` | List of available days |

### Register Map (excerpt)

Based on the official Viessmann Modbus parameter list. Full map available in the "All Data" tab.

| Register | Parameter | Unit | Factor |
|----------|-----------|------|--------|
| IR[0] | Operating program (Off/Frost protection/Auto) | Enum | 1 |
| IR[1] | Operating mode (Standby/Heating/Cooling/DHW/...) | Enum | 1 |
| IR[3] | Outdoor temperature | deg C | /10 |
| IR[11-12] | System flow / return temperature | deg C | /10 |
| IR[13] | System flow setpoint | deg C | 1 |
| IR[31-34] | Buffer stratification (4 sensors) | deg C | /10 |
| IR[84-86] | HP1 flow / return sec. / return hydraulic module | deg C | /10 |
| IR[87] | HP1 water pressure | bar | /10 |
| IR[90] | HP1 volume flow | m3/h | /10 |
| IR[92] | HP1 compressor frequency | Hz | 1 |
| IR[237-255] | Energy counters (electricity/heat, heating/DHW) | kWh | DWORD |

**Note:** Setpoint registers deliver whole degrees (factor 1), despite the official docs stating factor 10. Actual values correctly use factor 10.

### Compatibility

Tested with:
- Viessmann Vitocal 250-A Pro with Siemens Climatix controller
- Modbus server ignores slave ID -- all IDs 0-247 return the same data
- Scan range: IR[0..142] + IR[237..256] in 3 blocks (max 125 registers/request)

Other Vitocal models with Climatix controllers may be compatible, but register layout could differ.

### License

MIT License -- see [LICENSE](LICENSE)
