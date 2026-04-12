# Firmware-Erkenntnisse Vitocontrol 250-A Pro

Dokumentierte Abweichungen zwischen der offiziellen Viessmann Modbus-Parameterliste (07/2025) und dem tatsaechlichen Verhalten der Climatix-Firmware. Alle Tests auf einer Vitocal 250-A Pro mit Siemens Climatix Controller.

## Skalierung / Faktor

### Sollwerte liefern ganzzahlige Grad (Faktor 1 statt 10)

Die offizielle Doku gibt fuer alle Temperatur-Register Faktor 10 an (d.h. Rohwert 450 = 45.0 deg C). In der Praxis:

- **Istwerte** (z.B. Vorlauftemperatur IR[11]): Faktor 10 korrekt -- Rohwert 567 = 56.7 deg C
- **Sollwerte** (z.B. VL-Soll IR[13], TWW-Soll IR[21]): **Faktor 1** -- Rohwert 45 = 45 deg C

| Register | Doku sagt | Tatsaechlich | Beispiel |
|----------|-----------|-------------|----------|
| IR[13] Anlagenvorlauf-Soll | /10 | /1 | raw=45 -> 45 deg C |
| IR[21] TWW Temperatur-Soll | /10 | /1 | raw=62 -> 62 deg C |
| IR[30] Puffer Temperatur-Soll | /10 | /1 | raw=46 -> 46 deg C |
| IR[52] HK1 VL-Soll | /10 | /1 | raw=15 -> 15 deg C |
| IR[57] HK2 VL-Soll | /10 | /1 | raw=29 -> 29 deg C |
| IR[62] HK3 VL-Soll | /10 | /1 | raw=45 -> 45 deg C |

Das gleiche gilt fuer **Holding Register** (Schreibwerte):

| Register | Doku sagt | Tatsaechlich | Beispiel |
|----------|-----------|-------------|----------|
| HR[3] Ext. TWW-Soll | x10 | x1 | raw=45 = 45 deg C |
| HR[4] Ext. VL-Soll Heizen | x10 | x1 | raw=45 = 45 deg C |
| HR[13] WP1 Ext. VL-Soll | x10 | x1 | |
| HR[37,41,45] HK Ext. Soll | x10 | x1 | |

## Nicht implementierte Register

### IR[90] Volumenstrom -- immer 0

Die Doku listet IR[90] als `Heatpump1_volume_flow` (m3/h, Faktor 10). In der Praxis liefert die Firmware **immer 0**, auch wenn die Sekundaerpumpe bei 49% laeuft und die WP aktiv heizt.

### IR[92] Verdichterfrequenz -- immer 0

Die Doku listet IR[92] als `Heatpump1_Compressor_Frequency` (Hz, Faktor 1, 0..100). In der Praxis liefert die Firmware **immer 0**, auch wenn der Verdichter mit 100 Hz laeuft (verifiziert ueber Climatix Cloud und WP-Display).

### IR[93..134] -- komplett leer

Der gesamte Bereich fuer Waermepumpe 2, 3 und 4 liefert nur Nullen. Bei Anlagen mit nur einer WP (Standard) ist das erwartbar.

### IR[135..154] -- ueberwiegend leer

Die erweiterten Register (Abtau-Bedarf, Leistungsbegrenzung, Temperatur-Soll, Regelungsmethode, Bereitschaft) liefern meist 0. Nur bei aktivem WP-Betrieb koennen einzelne Werte erscheinen.

### Vollstaendiger Scan IR[90..350]

Ein Komplettscan aller Input Register von IR[90] bis IR[350] liefert **ausschliesslich Nullen**. Die Energiezaehler (IR[237..256]) sind ebenfalls leer.

**Fazit:** Verdichterfrequenz, Volumenstrom und Energiezaehler sind ueber Modbus nicht verfuegbar. Diese Daten sind nur ueber die **Climatix IC Cloud API** abrufbar (z.B. `HPs.ProcD.HP1.InpReg.ComprCMD` fuer die Verdichterfrequenz).

## DWORD-Register (32-bit)

### Betriebsstunden sind KEINE echten DWORDs

Die Doku beschreibt z.B. `Heatpump1_hours` bei Adresse I81/I82 als FC4_DWord (32-bit). In der Praxis sind IR[81] und IR[82] **separate 16-bit Register**:

| Register | Doku sagt | Tatsaechlich |
|----------|-----------|-------------|
| IR[81] | hours HIGH word | **Betriebsstunden** (16-bit, z.B. 3327 h) |
| IR[82] | hours LOW word | **Anzahl Starts** (16-bit, z.B. 3475) |
| IR[36] | Puffer E-Heizstab HIGH | **E-Heizstab Betriebsstunden** (z.B. 2 h) |
| IR[37] | Puffer E-Heizstab LOW | separater Wert (61) |
| IR[26] | TWW E-Heizstab HIGH | **E-Heizstab Betriebsstunden** (z.B. 0 h) |
| IR[27] | TWW E-Heizstab LOW | separater Wert (57) |

Wenn man diese als DWORD (HIGH<<16|LOW) liest, erhaelt man unsinnige Werte (z.B. 217 Mio Stunden).

## Register-Mapping Korrekturen

Die folgende Register waren in der urspruenglichen empirischen Zuordnung falsch benannt:

| Register | Empirisch (alt) | Offiziell (korrekt) |
|----------|----------------|-------------------|
| IR[0] | SW major (Softwareversion) | **Betriebsprogramm** (Aus/Frostschutz/Automatik) |
| IR[1] | SW minor | **Betriebsart** (Standby/Heizen/Kuehlen/TWW/...) |
| IR[2] | SW patch | **SG Ready Betriebszustand** |
| IR[13] | Ambient-Alt? (Temperatursensor) | **Anlagenvorlauf-Sollwert** |
| IR[21] | Druck IR21 (Sauggas?) in bar | **TWW Temperatur-Sollwert** in deg C |
| IR[70] | Warmwasser-Ist | **Ext. Waermeerzeuger Vorlauftemperatur** |
| IR[71] | WW Hysterese/Delta | **Ext. Waermeerzeuger Temperatur-Sollwert** |

## Holding Register

### Nur HR[0..45] belegt

Ein Scan von HR[0..50] zeigt nur zwei nicht-null Werte bei Standard-Konfiguration:
- HR[3] = 45 (Ext. TWW-Soll = 45 deg C)
- HR[4] = 45 (Ext. VL-Soll Heizen = 45 deg C)

Alle anderen HR sind 0 (Standardwerte / nicht aktiviert).

### Schreibzugriff erfordert Freigabe

Holding Register koennen nur beschrieben werden, wenn am Bedienteil der WP die **"Freigabe externe Anforderung"** aktiviert ist. Ohne Freigabe werden geschriebene Werte zwar vom Modbus-Server akzeptiert (kein Fehler), aber von der Regelung **nicht uebernommen**.

## Coils

### Aktive Coils bei Heizbetrieb

| Coil | Bedeutung | Wert |
|------|-----------|------|
| S0 | Anlage Sammelstoemeldung | 0 (keine Stoerung) |
| S1 | WP1 Sekundaerpumpe | 1 (EIN) |
| S5 | TWW Beladungsventil | 1 (EIN) |
| S10 | HK1 Pumpe | 1 (EIN) |
| S12 | HK2 Pumpe | 1 (EIN) -- (je nach Betrieb) |
| S14 | HK3 Pumpe | 1 (EIN) -- (je nach Betrieb) |
| S19 | unbekannt | 1 |

## Netzwerk

- **Port 502**: Modbus/TCP -- einziger nuetzlicher Port
- **Port 80**: Climatix Web Server V1.00 (2008) -- auth-geschuetzt, Standard-Credentials funktionieren nicht
- **Slave ID**: Wird ignoriert, alle IDs 0..247 liefern identische Daten
- **Max Register/Request**: 125 (Modbus-Spezifikation)
- **UDP**: BACnet (47808), SNMP (161), mDNS, CoAP -- alle stumm
