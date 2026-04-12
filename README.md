# Vitocal 250-A Pro Dashboard

[Deutsch](#deutsch) | [English](#english)

---

## Deutsch

Lokales Echtzeit-Dashboard fuer die **Viessmann Vitocal 250-A Pro** Waermepumpe mit Siemens Climatix-Steuerung.

Liest live Daten per **Modbus/TCP** direkt aus der Waermepumpe und optional per **Siemens Climatix IC Cloud API** (Kaeltekreis-Daten) und stellt alles auf einem interaktiven Web-Dashboard dar.

### Features

- **Live-Anlagenschema** -- SVG-Darstellung mit Waermepumpe, Pufferspeicher, 3 Heizkreisen und Frischwasserstation
- **Dynamische Farben** -- Temperaturwerte faerben sich automatisch (blau = kalt, rot = heiss)
- **Modbus/TCP** -- Direkte Abfrage der Climatix Input-Register (Temperaturen, Druecke, Puffer-Schichtung, Heizkreise, Verdichter-Zaehler)
- **Climatix IC Cloud** -- Optionaler Zugriff auf den kompletten Kaeltekreis (Hochdruck, Niederdruck, Heissgas, Sauggas, EEV, Verdichterleistung, Luefter, Abtauzaehler, COP/JAZ)
- **Tagesverlauf-Charts** -- Historische Daten mit Kalender-Navigation, 5 Preset-Ansichten (Temperaturen, Puffer, Heizkreise, Warmwasser, Druck)
- **SQLite-Logging** -- Alle Messwerte werden automatisch in einer lokalen Datenbank gespeichert
- **Mobilfreundlich** -- Responsive Design, funktioniert auf Smartphone, Tablet und Desktop
- **Konfigurierbar** -- IP-Adresse ueber UI, CLI oder config.json einstellbar; Dashboard kann an Freunde mit gleicher WP weitergegeben werden
- **Zero Dependencies** -- Nur `pymodbus` als Python-Abhaengigkeit, kein Framework, kein Build-Schritt

### Voraussetzungen

- Python 3.10+
- Netzwerkzugang zur Waermepumpe (Modbus/TCP, Port 502)
- Optional: Climatix IC Cloud Token fuer Kaeltekreis-Daten

### Installation

```bash
git clone https://github.com/DEIN-USERNAME/vitocal-250a-dashboard.git
cd vitocal-250a-dashboard
pip install -r requirements.txt
```

### Starten

```bash
# Nur Modbus (ohne Cloud)
python vitocal_dashboard.py --host 192.168.1.100

# Mit Climatix Cloud (Kaeltekreis-Daten)
CLIMATIX_TOKEN="<token>" CLIMATIX_PLANT_ID="<plant-id>" CLIMATIX_TENANT_ID="<tenant-id>" python vitocal_dashboard.py --host 192.168.1.100
```

Dann im Browser oeffnen: **http://localhost:8088/**

Beim ersten Start ohne `--host` wird ein Setup-Bildschirm angezeigt, auf dem die IP-Adresse eingegeben werden kann.

### Konfiguration

| Parameter | Quelle | Beschreibung |
|-----------|--------|-------------|
| `--host` | CLI | IP-Adresse der Waermepumpe |
| `--listen` | CLI | Listen-Adresse (Standard: `0.0.0.0:8088`) |
| `CLIMATIX_TOKEN` | Env | Bearer-Token aus `localStorage._token` von climatixic.com |
| `CLIMATIX_PLANT_ID` | Env / config.json | Plant-ID der Anlage |
| `CLIMATIX_TENANT_ID` | Env / config.json | Tenant-ID des Kontos |

Die IP-Adresse kann auch ueber das Zahnrad-Symbol im Dashboard geaendert werden und wird in `config.json` gespeichert.

#### Climatix Cloud Token

Das Token kommt aus der Browser-Session von https://www.climatixic.com:

1. Einloggen auf climatixic.com
2. Chrome DevTools oeffnen (F12)
3. Application -> Local Storage -> `_token` kopieren
4. Als Umgebungsvariable `CLIMATIX_TOKEN` setzen

Das Token rotiert mit der Browser-Session und muss bei 401-Fehlern erneuert werden.

### API-Endpunkte

| Endpunkt | Beschreibung |
|----------|-------------|
| `GET /` | HTML-Dashboard |
| `GET /api/values` | Aktuelle Modbus-Werte (JSON) |
| `GET /api/cloud` | Aktuelle Cloud-Werte (JSON) |
| `GET /api/config` | Konfiguration lesen |
| `POST /api/config` | Konfiguration schreiben |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historische Tageswerte |
| `GET /api/history/days` | Liste verfuegbarer Tage |

### Registermap

Die Modbus-Register wurden empirisch durch Abgleich mit der Climatix-Diagnose ermittelt:

| Register | Parameter | Einheit |
|----------|-----------|---------|
| IR[3] | Aussentemperatur | deg C (x0.1) |
| IR[11] | Vorlauf Hauptverteiler | deg C (x0.1) |
| IR[12] | Ruecklauf Hauptverteiler | deg C (x0.1) |
| IR[31-34] | Puffer Schichtung (4 Sensoren) | deg C (x0.1) |
| IR[35] | Puffer Fuellstand | % |
| IR[51-53] | HK1 Ist/Soll/Mischer | deg C / % |
| IR[56-58] | HK2 Ist/Soll/Mischer | deg C / % |
| IR[61-63] | HK3 Ist/Soll/Mischer | deg C / % |
| IR[70] | Warmwasser Ist | deg C (x0.1) |
| IR[81] | Verdichter Betriebsstunden | h |
| IR[82] | Verdichter Starts | - |
| IR[84-86] | PHX Austritt/Eintritt/Sek.RL | deg C (x0.1) |
| IR[87] | Anlagendruck | bar (x0.1) |

### Projektstruktur

```
vitocal_dashboard.py   # Hauptanwendung (Modbus-Poller + HTTP-Server + eingebettetes HTML/JS/CSS)
climatix_cloud.py      # Climatix IC Cloud API Poller
history_db.py          # SQLite-Datenbank fuer historische Werte
config.json            # Lokale Konfiguration (wird automatisch erstellt)
vitocal_history.db     # SQLite-Datenbank (wird automatisch erstellt)
```

### Kompatibilitaet

Getestet mit:
- Viessmann Vitocal 250-A Pro mit Siemens Climatix Controller
- Der Modbus-Server ignoriert die Slave-ID -- alle IDs 0-247 liefern die gleichen Daten
- Register-Bereich: IR[0..89], HR[3,4,213], 6 Coils

Andere Vitocal-Modelle mit Climatix-Steuerung (z.B. Vitocal 252-A) koennten kompatibel sein, die Register-Belegung kann aber abweichen.

### Lizenz

MIT License -- siehe [LICENSE](LICENSE)

---

## English

Local real-time dashboard for the **Viessmann Vitocal 250-A Pro** heat pump with Siemens Climatix controller.

Reads live data via **Modbus/TCP** directly from the heat pump and optionally via the **Siemens Climatix IC Cloud API** (refrigerant circuit data), displaying everything on an interactive web dashboard.

### Features

- **Live system schematic** -- SVG diagram showing heat pump, buffer tank, 3 heating circuits, and freshwater station
- **Dynamic colors** -- Temperature values automatically color-coded (blue = cold, red = hot)
- **Modbus/TCP** -- Direct polling of Climatix input registers (temperatures, pressures, buffer stratification, heating circuits, compressor counters)
- **Climatix IC Cloud** -- Optional access to the full refrigerant circuit (discharge pressure, suction pressure, hot gas, suction gas, EEV, compressor power, fan, defrost counters, COP/JAZ)
- **Daily trend charts** -- Historical data with calendar navigation, 5 preset views (temperatures, buffer, heating circuits, DHW, pressure)
- **SQLite logging** -- All measurements automatically stored in a local database
- **Mobile-friendly** -- Responsive design, works on smartphone, tablet, and desktop
- **Configurable** -- IP address configurable via UI, CLI, or config.json; dashboard can be shared with friends who have the same heat pump
- **Zero dependencies** -- Only `pymodbus` as Python dependency, no framework, no build step

### Requirements

- Python 3.10+
- Network access to the heat pump (Modbus/TCP, port 502)
- Optional: Climatix IC Cloud token for refrigerant circuit data

### Installation

```bash
git clone https://github.com/YOUR-USERNAME/vitocal-250a-dashboard.git
cd vitocal-250a-dashboard
pip install -r requirements.txt
```

### Usage

```bash
# Modbus only (no cloud)
python vitocal_dashboard.py --host 192.168.1.100

# With Climatix Cloud (refrigerant circuit data)
CLIMATIX_TOKEN="<token>" CLIMATIX_PLANT_ID="<plant-id>" CLIMATIX_TENANT_ID="<tenant-id>" python vitocal_dashboard.py --host 192.168.1.100
```

Then open in browser: **http://localhost:8088/**

On first start without `--host`, a setup screen is shown where the IP address can be entered.

### Configuration

| Parameter | Source | Description |
|-----------|--------|------------|
| `--host` | CLI | Heat pump IP address |
| `--listen` | CLI | Listen address (default: `0.0.0.0:8088`) |
| `CLIMATIX_TOKEN` | Env | Bearer token from `localStorage._token` on climatixic.com |
| `CLIMATIX_PLANT_ID` | Env / config.json | Plant ID of the installation |
| `CLIMATIX_TENANT_ID` | Env / config.json | Tenant ID of the account |

The IP address can also be changed via the settings icon in the dashboard header and is persisted in `config.json`.

#### Climatix Cloud Token

The token comes from the browser session on https://www.climatixic.com:

1. Log in to climatixic.com
2. Open Chrome DevTools (F12)
3. Application -> Local Storage -> copy `_token`
4. Set as environment variable `CLIMATIX_TOKEN`

The token rotates with the browser session and must be renewed when 401 errors occur.

### API Endpoints

| Endpoint | Description |
|----------|------------|
| `GET /` | HTML dashboard |
| `GET /api/values` | Current Modbus values (JSON) |
| `GET /api/cloud` | Current cloud values (JSON) |
| `GET /api/config` | Read configuration |
| `POST /api/config` | Write configuration |
| `GET /api/history?date=2026-04-12&keys=t_flow_main,buf_top` | Historical daily values |
| `GET /api/history/days` | List of available days |

### Register Map

The Modbus registers were determined empirically by matching live values against the Climatix diagnostic screens:

| Register | Parameter | Unit |
|----------|-----------|------|
| IR[3] | Outdoor temperature | deg C (x0.1) |
| IR[11] | Flow temperature (main) | deg C (x0.1) |
| IR[12] | Return temperature (main) | deg C (x0.1) |
| IR[31-34] | Buffer stratification (4 sensors) | deg C (x0.1) |
| IR[35] | Buffer fill level | % |
| IR[51-53] | HC1 actual/setpoint/mixer | deg C / % |
| IR[56-58] | HC2 actual/setpoint/mixer | deg C / % |
| IR[61-63] | HC3 actual/setpoint/mixer | deg C / % |
| IR[70] | DHW temperature | deg C (x0.1) |
| IR[81] | Compressor operating hours | h |
| IR[82] | Compressor starts | - |
| IR[84-86] | PHX outlet/inlet/sec. return | deg C (x0.1) |
| IR[87] | System pressure | bar (x0.1) |

### Compatibility

Tested with:
- Viessmann Vitocal 250-A Pro with Siemens Climatix controller
- The Modbus server ignores the slave ID -- all IDs 0-247 return the same data
- Register range: IR[0..89], HR[3,4,213], 6 coils

Other Vitocal models with Climatix controllers (e.g., Vitocal 252-A) may be compatible, but the register layout could differ.

### License

MIT License -- see [LICENSE](LICENSE)
