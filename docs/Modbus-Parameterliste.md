> **Hinweis:** Diese Parameterliste basiert auf der offiziellen Viessmann Datenpunktliste (07/2025) und wird hier ausschließlich zum Zweck der Interoperabilität gemäß EU-Richtlinie 2009/24/EG (Software-Richtlinie, Art. 6) dokumentiert. Alle Markenrechte liegen bei der Viessmann Group.

# Modbus-Parameterliste Vitocontrol 250-A Pro

Quelle: Offizielle Viessmann Datenpunktliste (07/2025).

> **Wichtige Abweichungen zur offiziellen Doku** -- siehe [Firmware-Erkenntnisse.md](Firmware-Erkenntnisse.md)
>
> - Sollwert-Register liefern ganzzahlige Grad (Faktor 1), nicht Faktor 10
> - IR[90] Volumenstrom und IR[92] Verdichterfrequenz werden von der Firmware nicht befuellt (immer 0)
> - IR[93..134] (WP2-4) sind komplett leer (nur WP1 angeschlossen)
> - Holding-Register Temperaturen ebenfalls Faktor 1 statt 10

## Inhaltsverzeichnis

- [Allgemein (System)](#allgemein-system)
- [Waermepumpe 1](#waermepumpe-1)
- [Waermepumpe 2](#waermepumpe-2)
- [Waermepumpe 3](#waermepumpe-3)
- [Waermepumpe 4](#waermepumpe-4)
- [Trinkwarmwasser (TWW)](#trinkwarmwasser-tww)
- [Heiz-/Kuehlwasser-Pufferspeicher](#heiz--kuehlwasser-pufferspeicher)
- [Heizkreis 1](#heizkreis-1)
- [Heizkreis 2](#heizkreis-2)
- [Heizkreis 3](#heizkreis-3)
- [Externer Waermeerzeuger](#externer-waermeerzeuger)
- [Fremdsteuerung (Externer Systemregler)](#fremdsteuerung-externer-systemregler)
- [Fremdsteuerung WP1](#fremdsteuerung-wp1)
- [Fremdsteuerung WP2](#fremdsteuerung-wp2)
- [Fremdsteuerung WP3](#fremdsteuerung-wp3)
- [Fremdsteuerung WP4](#fremdsteuerung-wp4)
- [Meldemanagement](#meldemanagement)
- [Energiezaehler](#energiezaehler)
- [Fremdsteuerung HK1](#fremdsteuerung-hk1)
- [Fremdsteuerung HK2](#fremdsteuerung-hk2)
- [Fremdsteuerung HK3](#fremdsteuerung-hk3)

## Allgemein (System)

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 1 | General_system_error_status | Anlage: Sammelstörmeldung | S0 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine Störungen / 1=Störungen vorhanden |
| 2 | General_system_external_heating_request | Externe Anforderung Anlagenvorlauf Heizen | H1 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 3 | General_system_external_cooling_request | Externe Anforderung Anlagenvorlauf Kühlen | H2 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 4 | General_outside_air_temperature | Außentemperatur | I3 (Input) | FC4_Int | 10 | °C | RO | -64..64 |
| 5 | General_system_flow_temperature | Anlagenvorlauftemperatur | I11 (Input) | FC4_Int | 10 | °C | RO | -100..100 |
| 6 | General_system_return_temperature | Anlagenrücklauftemperatur | I12 (Input) | FC4_Int | 10 | °C | RO | -100..100 |
| 7 | General_system_flow_temperature_setpoint | Aktueller Anlagenvorlauftemperatur-Sollwert | I13 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 8 | General_system_external_heating_temperature_setpoint | Externer Anlagenvorlauftemperatur-Sollwert Heizen | H4 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 9 | General_system_external_cooling_temperature_setpoint | Externer Anlagenvorlauftemperatur-Sollwert Kühlen | H5 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 10 | General_time_Hour | Systemzeit - Stunde | I4 (Input) | FC4_Word | 1 | h | RO | 0..23 |
| 11 | General_time_Minute | Systemzeit - Minute | I5 (Input) | FC4_Word | 1 | min | RO | 0..59 |
| 12 | General_time_Second | Systemzeit - Sekunde | I6 (Input) | FC4_Word | 1 | s | RO | 0..59 |
| 13 | General_date_Year | Systemzeit - Jahr | I7 (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 14 | General_date_Month | Systemzeit - Monat | I8 (Input) | FC4_Word | 1 | -- | RO | 1..12 |
| 15 | General_date_Day | Systemzeit - Tag | I9 (Input) | FC4_Word | 1 | -- | RO | 1..7 |
| 16 | General_date_Weekday | Systemzeit - Wochentag | I10 (Input) | FC4_Word | 1 | -- | RO | 0(Mo)..6(Su) |
| 17 | General_actual_plant_mode | Anlage: Betriebsprogramm | I0 (Input) | FC4_Word | 1 | -- | RO | 1=Aus / 2=Frostschutz-Standby / 3=Automatik |
| 18 | General_actual_system_mode | Anlage: Betriebsart | I1 (Input) | FC4_Word | 1 | -- | RO | 1=Standby / 2=Heizen / 3=Kühlen / 4=TWW / 5=Heizen+TWW / 6=Kühlen+TWW / 7=Heizen+Kühlen / 8=Heizen+Kühlen+TWW / 9=Aus |
| 19 | General_SmartGrid_Operation_Mode | SG Ready Betriebszustand | I2 (Input) | FC4_Word | 1 | -- | RO | 1=EVU-Sperre / 2=Normal / 3=Erhöht / 4=Maximal |
| 21 | General_External_SmartGrid_Operation_Mode_Request | Externe Vorgabe SG Ready Betriebszustand | H7 (Holding) | FC3_Word | 1 | -- | RW | 0=EVU-Sperre / 1=Normal / 2=Erhöht / 3=Maximal |
| 22 | General_Communication_Lifebit | Kommunikations-Heartbeat | S35 (Coil) | FC2_Coil | 1 | -- | RO | 5s EIN / 5s AUS |

## Waermepumpe 1

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 23 | Heatpump1_secondary_circuit_pump_request | Wärmepumpe 1: Sekundärpumpe Anforderung | S1 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 24 | Heatpump1_power_setpoint | Wärmepumpe 1: Aktueller Leistungs-Sollwert | I80 (Input) | FC4_Word | 1 | -- | RO | 0..100 |
| 28 | Heatpump1_flow_temperature | Wärmepumpe 1: Vorlauftemperatur Sekundärkreis | I84 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 29 | Heatpump1_return_temperature | Wärmepumpe 1: Rücklauftemperatur Sekundärkreis | I85 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 30 | Heatpump1_pump_module_return_temperature | Wärmepumpe 1: Rücklauftemperatur Hydraulikmodul | I86 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 31 | Heatpump1_water_pressure | Wärmepumpe 1: Wasserdruck Sekundärkreis | I87 (Input) | FC4_Int | 10 | bar | RO | 0..35 |
| 32 | Heatpump1_secondary_circuit_pump_setpoint | Wärmepumpe 1: Sekundärpumpe Sollwert | I88 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 33 | Heatpump1_mixer_position | Wärmepumpe 1: Mischer Rücklaufanhebung Position | I89 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 34 | Heatpump1_hours | Wärmepumpe 1: Betriebsstunden | I81/I82 (Input (DWord)) | FC4_DWord | 1 | h | RO | 0..16777216 |
| 35 | Heatpump1_cycles | Wärmepumpe 1: Anzahl Starts | - (Input (DWord)) | FC4_DWord | 1 | -- | RO | - |
| 36 | Heatpump1_operation_mode | Wärmepumpe 1: Betriebszustand | I79 (Input) | FC4_Word | 1 | -- | RO | 0=Aus..17=Notabschaltung |
| 37 | Heatpump1_noise_reduction | Wärmepumpe 1: Geräuschreduzierter Betrieb Status | I83 (Input) | FC4_Word | 1 | -- | RO | 0=Keine / 1=Leicht / 2=Stark reduziert |
| 38 | Heatpump1_volume_flow | Wärmepumpe 1: Volumenstrom Sekundärkreis | I90 (Input) | FC4_Int | 10 | m3/h | RO | 0..24 |
| 39 | Heatpump1_manual_operation_mode | Wärmepumpe 1: Manueller Betrieb | I91 (Input) | FC4_Word | 1 | -- | RO | 0=Automatik / 1=Manuell |
| 40 | Heatpump1_Compressor_Frequency | Wärmepumpe 1: Verdichter Frequenz | I92 (Input) | FC4_Word | 1 | Hz | RO | 0..100 |
| 41 | Heatpump1_error_status | Wärmepumpe 1: Sammelstörmeldung | S20 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 42 | Heatpump1_com_error_status | Wärmepumpe 1: Kommunikationsfehler | S21 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 201 | Heatpump1_power_limitation | Wärmepumpe 1: Aktuelle Leistungsbegrenzung | - (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 202 | Heatpump1_temperature_setpoint | Wärmepumpe 1: Aktueller Temperatur-Sollwert | - (Input) | FC4_Word | 10 | °C | RO | 0..100 |
| 203 | Heatpump1_control_method | Wärmepumpe 1: Aktuelle Regelungsmethode | - (Input) | FC4_Word | 1 | -- | RO | 0=Leistungs-SW / 1=Temperatur-SW |
| 204 | Heatpump1_Ready_For_Operation | Wärmepumpe 1: Betriebsbereitschaft | - (Input) | FC4_Word | 1 | -- | RO | 0=Nicht bereit / 1=Bereit |

## Waermepumpe 2

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 44 | Heatpump2_secondary_circuit_pump_request | Wärmepumpe 2: Sekundärpumpe Anforderung | S22 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 62 | Heatpump2_error_status | Wärmepumpe 2: Sammelstörmeldung | S23 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 63 | Heatpump2_com_error_status | Wärmepumpe 2: Kommunikationsfehler | S24 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 205-208 | Heatpump2_power_limitation etc. | WP2 power/temp/ctrl/ready | - (Input) | FC4_Word | 1 | -- | RO | - |

## Waermepumpe 3

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 65 | Heatpump3_secondary_circuit_pump_request | Wärmepumpe 3: Sekundärpumpe Anforderung | S25 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 83 | Heatpump3_error_status | Wärmepumpe 3: Sammelstörmeldung | S26 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 84 | Heatpump3_com_error_status | Wärmepumpe 3: Kommunikationsfehler | S27 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 209-212 | Heatpump3_power_limitation etc. | WP3 power/temp/ctrl/ready | - (Input) | FC4_Word | 1 | -- | RO | - |

## Waermepumpe 4

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 86 | Heatpump4_secondary_circuit_pump_request | Wärmepumpe 4: Sekundärpumpe Anforderung | S28 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 104 | Heatpump4_error_status | Wärmepumpe 4: Sammelstörmeldung | S29 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 105 | Heatpump4_com_error_status | Wärmepumpe 4: Kommunikationsfehler | S30 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 213-216 | Heatpump4_power_limitation etc. | WP4 power/temp/ctrl/ready | - (Input) | FC4_Word | 1 | -- | RO | - |

## Trinkwarmwasser (TWW)

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 107 | DHW_external_request | Externe Anforderung: Speicher-Wassererwärmer | H0 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 108 | DHW_valve_request | Warmwasser: Wärmepumpebeladung Ventil Anforderung | S5 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 109 | DHW_electrical_heater_request | Speicher-Wassererwärmer: Elektro-Heizeinsatz Anforderung | S2 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 110 | DHW_circulation_pump_request | Speicher-Wassererwärmer: Zirkulationspumpe Anforderung | S3 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 111 | DHW_supply_pump_request | Warmwasser: Speicherladepumpe Anforderung | S4 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 112 | DHW_temperature_setpoint | Speicher-Wassererwärmer: Aktueller Temperatur-Sollwert | I21 (Input) | FC4_Int | 10 | °C | RO | 5..100 |
| 113 | DHW_actual_state_of_charge | Speicher-Wassererwärmer: Füllstand | I20 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 114 | DHW_external_temperature_setpoint | Externer Warmwassertemperatur-Sollwert | H3 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 115 | DHW_flow_temperature | Speicher-Wassererwärmer: Vorlauftemperatur Speicherladesystem | I22 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 116 | DHW_buffer_temperature_top | Warmwasser-Speicher: Temperatur oben | I23 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 117 | DHW_buffer_temperature_bottom | Warmwasser-Speicher: Temperatur unten | I24 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 118 | DHW_supply_pump_setpoint | Warmwasser-Speicherladepumpe Sollwert | I25 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 119 | DHW_electrical_heater_hours | Speicher-Wassererwärmer: Elektro-Heizeinsatz Betriebsstunden | I26/I27 (Input (DWord)) | FC4_DWord | 1 | h | RO | 0..4294967295 |
| 121 | DHW_time_programm | Speicher-Wassererwärmer: Zeitprogramm | I19 (Input) | FC4_Word | 1 | -- | RO | 1=Frostschutz/Standby / 2=Normal / 3=Erhöht |
| 122 | DHW_operation_mode | Speicher-Wassererwärmer: Betriebsart | I28 (Input) | FC4_Word | 1 | -- | RO | 1=Standby / 2=Heizen |
| 241 | DHW_electrical_heater_cycles | Speicher-WW: Elektro-Heizeinsatz Anzahl Starts | - (Input (DWord)) | FC4_DWord | 1 | -- | RO | 0..4294967295 |

## Heiz-/Kuehlwasser-Pufferspeicher

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 123 | Buffer_valve_request | Heiz-/Kühlwasser-Pufferspeicher: Beladeventil Anforderung | S6 (Coil) | FC2_Coil | 1 | -- | RO | 0=Geschlossen / 1=Geöffnet |
| 124 | Buffer_inversion_valve_request | Heiz-/Kühlwasser-Pufferspeicher: Umschaltventile Anforderung | S7 (Coil) | FC2_Coil | 1 | -- | RO | 0=Heizen / 1=Kühlen |
| 125 | Buffer_electrical_heater_request | Heiz-/Kühlwasser-Pufferspeicher: Elektro-Heizeinsatz Anforderung | S8 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 126 | Buffer_temperature_setpoint | Heiz-/Kühlwasser-Pufferspeicher: Aktueller Temperatur-Sollwert | I30 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 127 | Buffer_actual_state_of_charge | Heiz-/Kühlwasser-Pufferspeicher: Füllstand | I35 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 128 | Buffer_temperature_top | Heiz-/Kühlwasser-Pufferspeicher: Temperatur oben | I31 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 129 | Buffer_temperature_top_middle | Heiz-/Kühlwasser-Pufferspeicher: Temperatur mitte oben | I32 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 130 | Buffer_temperature_bottom_middle | Heiz-/Kühlwasser-Pufferspeicher: Temperatur mitte unten | I33 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 131 | Buffer_temperature_bottom | Heiz-/Kühlwasser-Pufferspeicher: Temperatur unten | I34 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 132 | Buffer_electrical_heater_hours | Heiz-/Kühlwasser-Pufferspeicher: Elektro-Heizeinsatz Betriebsstunden | I36/I37 (Input (DWord)) | FC4_DWord | 1 | h | RO | 0..4294967295 |
| 134 | Buffer_operation_mode | Heiz-/Kühlwasser-Pufferspeicher: Betriebszustand | I29 (Input) | FC4_Word | 1 | -- | RO | 1=Standby / 2=Heizen / 3=Kühlen / 4=Frostschutz / 5=Abtaubereitschaft |
| 242 | Buffer_electrical_heater_cycles | Puffer: Elektro-Heizeinsatz Anzahl Starts | - (Input (DWord)) | FC4_DWord | 1 | -- | RO | 0..4294967295 |

## Heizkreis 1

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 135 | HeatingCoolingCircuit1_humidity_switch_state | Heiz-/Kühlkreis 1: Feuchteanbauschalter Status | S9 (Coil) | FC2_Coil | 1 | -- | RO | 0=Nicht aktiv / 1=Aktiv |
| 136 | HeatingCoolingCircuit1_pump_request | Heiz-/Kühlkreis 1: Heiz-/Kühlkreispumpe Anforderung | S10 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 137 | HeatingCoolingCircuit1_flow_temperature | Heiz-/Kühlkreis 1: Vorlauftemperatur | I51 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 138 | HeatingCoolingCircuit1_flow_temperature_setpoint | Heiz-/Kühlkreis 1: Aktueller Vorlauftemperatur-Sollwert | I52 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 139 | HeatingCoolingCircuit1_mixer_position | Heiz-/Kühlkreis 1: Mischer Position | I53 (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 140 | HeatingCoolingCircuit1_operation_mode | Heiz-/Kühlkreis 1: Betriebsart | I49 (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Heizen / 3=Kühlen |
| 141 | HeatingCoolingCircuit1_time_program | Heiz-/Kühlkreis 1: Zeitprogramm | I50 (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Reduziert / 3=Normal / 4=Festwert |

## Heizkreis 2

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 142 | HeatingCoolingCircuit2_humidity_switch_state | Heiz-/Kühlkreis 2: Feuchteanbauschalter Status | S11 (Coil) | FC2_Coil | 1 | -- | RO | 0=Nicht aktiv / 1=Aktiv |
| 143 | HeatingCoolingCircuit2_pump_request | Heiz-/Kühlkreis 2: Heiz-/Kühlkreispumpe Anforderung | S12 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 144 | HeatingCoolingCircuit2_flow_temperature | Heiz-/Kühlkreis 2: Vorlauftemperatur | I56 (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 145 | HeatingCoolingCircuit2_flow_temperature_setpoint | Heiz-/Kühlkreis 2: Aktueller Vorlauftemperatur-Sollwert | - (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 146 | HeatingCoolingCircuit2_mixer_position | Heiz-/Kühlkreis 2: Mischer Position | - (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 147 | HeatingCoolingCircuit2_operation_mode | Heiz-/Kühlkreis 2: Betriebsart | I54 (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Heizen / 3=Kühlen |
| 148 | HeatingCoolingCircuit2_time_program | Heiz-/Kühlkreis 2: Zeitprogramm | I55 (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Reduziert / 3=Normal / 4=Festwert |

## Heizkreis 3

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 149 | HeatingCoolingCircuit3_humidity_switch_state | Heiz-/Kühlkreis 3: Feuchteanbauschalter Status | S13 (Coil) | FC2_Coil | 1 | -- | RO | 0=Nicht aktiv / 1=Aktiv |
| 150 | HeatingCoolingCircuit3_pump_request | Heiz-/Kühlkreis 3: Heiz-/Kühlkreispumpe Anforderung | S14 (Coil) | FC2_Coil | 1 | -- | RO | 0=AUS / 1=EIN |
| 151 | HeatingCoolingCircuit3_flow_temperature | Heiz-/Kühlkreis 3: Vorlauftemperatur | - (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 152 | HeatingCoolingCircuit3_flow_temperature_setpoint | Heiz-/Kühlkreis 3: Aktueller Vorlauftemperatur-Sollwert | - (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 153 | HeatingCoolingCircuit3_mixer_position | Heiz-/Kühlkreis 3: Mischer Position | - (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 154 | HeatingCoolingCircuit3_operation_mode | Heiz-/Kühlkreis 3: Betriebsart | - (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Heizen / 3=Kühlen |
| 155 | HeatingCoolingCircuit3_time_program | Heiz-/Kühlkreis 3: Zeitprogramm | - (Input) | FC4_Word | 1 | -- | RO | 1=Standby/Frostschutz / 2=Reduziert / 3=Normal / 4=Festwert |

## Externer Waermeerzeuger

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 156 | External_heat_generator_request | Externer Wärmeerzeuger: Anforderung | S15 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Anforderung |
| 157 | External_heat_generator_error_status | Externer Wärmeerzeuger: Sammelstörmeldung | S16 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Störungen |
| 158 | External_heat_generator_return_valve_request | Externer Wärmeerzeuger: Heizen Ventil Anforderung | S17 (Coil) | FC2_Coil | 1 | -- | RO | 0=Geschlossen / 1=Geöffnet |
| 159 | External_heat_generator_DHW_return_valve_request | Externer Wärmeerzeuger: TWW Ventil Rücklauf Anforderung | S18 (Coil) | FC2_Coil | 1 | -- | RO | 0=Geschlossen / 1=Geöffnet |
| 160 | External_heat_generator_DHW_flow_valve_request | Externer Wärmeerzeuger: TWW Ventil Vorlauf Anforderung | S19 (Coil) | FC2_Coil | 1 | -- | RO | 0=Geschlossen / 1=Geöffnet |
| 161 | External_heat_generator_temperature_setpoint | Externer Wärmeerzeuger: Aktueller Temperatur-Sollwert | - (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 162 | External_heat_generator_flow_temperature | Externer Wärmeerzeuger: Vorlauftemperatur | - (Input) | FC4_Int | 10 | °C | RO | 0..100 |
| 163 | External_heat_generator_mixer_position | Externer Wärmeerzeuger: Bivalenzmischer Position | - (Input) | FC4_Word | 1 | % | RO | 0..100 |
| 164 | External_heat_generator_hours | Externer Wärmeerzeuger: Betriebsstunden | - (Input (DWord)) | FC4_DWord | 1 | h | RO | 0..4294967295 |
| 165 | External_heat_generator_cycles | Externer Wärmeerzeuger: Starts | - (Input (DWord)) | FC4_DWord | 1 | -- | RO | - |
| 166 | External_heat_generator_operation_mode | Externer Wärmeerzeuger: Betriebsart | - (Input) | FC4_Word | 1 | -- | RO | 1=Standby / 2=Heizen / 3=WW / 4=Pufferbeladung / 5=Manuell AUS / 6=Manuell EIN |

## Fremdsteuerung (Externer Systemregler)

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 167 | External_Outside_Air_Temperature | Externe Außentemperatur | H8 (Holding) | FC3_Int | 10 | °C | RW | -100..100 |
| 168 | External_Outside_Air_Temperature_Error_Status | Externer Außentemperatursensor Status | H9 (Holding) | FC3_Word | 1 | -- | RW | 0=Keine / 1=Unterbrechung / 5=Kurzschluss |

## Fremdsteuerung WP1

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 169 | External_Heatpump1_Operation_Mode_Request | Wärmepumpe 1: Externe Betriebsart Anforderung | H10 (Holding) | FC3_Word | 1 | -- | RW | 0=Standby / 1=Heizen / 2=Kühlen |
| 170 | External_Heatpump1_Control_Method | Wärmepumpe 1: Externe Regelungsmethode Vorgabe | H11 (Holding) | FC3_Word | 1 | -- | RW | 0=Leistungs-SW / 1=Temperatur-SW |
| 171 | External_Heatpump1_Power_Setpoint | Wärmepumpe 1: Externer Leistungs-Sollwert | H12 (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 172 | External_Heatpump1_Temperature_Setpoint | Wärmepumpe 1: Externer Vorlauftemperatur-Sollwert | H13 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 173 | External_Heatpump1_Power_Limitation | Wärmepumpe 1: Externe Leistungsbegrenzung | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 174 | External_Heatpump1_Block_Defrosting | Wärmepumpe 1: Externe Abtau-Sperre/Freigabe | H14 (Holding) | FC3_Word | 1 | -- | RW | 0=Freigegeben / 1=Gesperrt |
| 175 | External_Heatpump1_Defrosting_Readiness | Wärmepumpe 1: Abtau-Bereitschaft | S31 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Erforderlich |
| 176 | External_Heatpump1_Defrosting_Detection_Level | Wärmepumpe 1: Abtau-Bedarf | - (Input) | FC4_Word | 1 | -- | RO | 0=Kein / 1=Normal / 2=Erhöht / 3=Hoch |

## Fremdsteuerung WP2

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 177 | External_Heatpump2_Operation_Mode_Request | Wärmepumpe 2: Externe Betriebsart Anforderung | H15 (Holding) | FC3_Word | 1 | -- | RW | 0=Standby / 1=Heizen / 2=Kühlen |
| 178 | External_Heatpump2_Control_Method | Wärmepumpe 2: Externe Regelungsmethode Vorgabe | H16 (Holding) | FC3_Word | 1 | -- | RW | 0=Leistungs-SW / 1=Temperatur-SW |
| 179 | External_Heatpump2_Power_Setpoint | Wärmepumpe 2: Externer Leistungs-Sollwert | H17 (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 180 | External_Heatpump2_Temperature_Setpoint | Wärmepumpe 2: Externer Vorlauftemperatur-Sollwert | H18 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 181 | External_Heatpump2_Power_Limitation | Wärmepumpe 2: Externe Leistungsbegrenzung | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 182 | External_Heatpump2_Block_Defrosting | Wärmepumpe 2: Externe Abtau-Sperre/Freigabe | - (Holding) | FC3_Word | 1 | -- | RW | 0=Freigegeben / 1=Gesperrt |
| 183 | External_Heatpump2_Defrosting_Readiness | Wärmepumpe 2: Abtau-Bereitschaft | S32 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Erforderlich |
| 184 | External_Heatpump2_Defrosting_Detection_Level | Wärmepumpe 2: Abtau-Bedarf | - (Input) | FC4_Word | 1 | -- | RO | 0=Kein / 1=Normal / 2=Erhöht / 3=Hoch |

## Fremdsteuerung WP3

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 185 | External_Heatpump3_Operation_Mode_Request | Wärmepumpe 3: Externe Betriebsart Anforderung | - (Holding) | FC3_Word | 1 | -- | RW | 0=Standby / 1=Heizen / 2=Kühlen |
| 186 | External_Heatpump3_Control_Method | Wärmepumpe 3: Externe Regelungsmethode Vorgabe | - (Holding) | FC3_Word | 1 | -- | RW | 0=Leistungs-SW / 1=Temperatur-SW |
| 187 | External_Heatpump3_Power_Setpoint | Wärmepumpe 3: Externer Leistungs-Sollwert | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 188 | External_Heatpump3_Temperature_Setpoint | Wärmepumpe 3: Externer Vorlauftemperatur-Sollwert | - (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 189 | External_Heatpump3_Power_Limitation | Wärmepumpe 3: Externe Leistungsbegrenzung | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 190 | External_Heatpump3_Block_Defrosting | Wärmepumpe 3: Externe Abtau-Sperre/Freigabe | - (Holding) | FC3_Word | 1 | -- | RW | 0=Freigegeben / 1=Gesperrt |
| 191 | External_Heatpump3_Defrosting_Readiness | Wärmepumpe 3: Abtau-Bereitschaft | S33 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Erforderlich |
| 192 | External_Heatpump3_Defrosting_Detection_Level | Wärmepumpe 3: Abtau-Bedarf | - (Input) | FC4_Word | 1 | -- | RO | 0=Kein / 1=Normal / 2=Erhöht / 3=Hoch |

## Fremdsteuerung WP4

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 193 | External_Heatpump4_Operation_Mode_Request | Wärmepumpe 4: Externe Betriebsart Anforderung | - (Holding) | FC3_Word | 1 | -- | RW | 0=Standby / 1=Heizen / 2=Kühlen |
| 194 | External_Heatpump4_Control_Method | Wärmepumpe 4: Externe Regelungsmethode Vorgabe | - (Holding) | FC3_Word | 1 | -- | RW | 0=Leistungs-SW / 1=Temperatur-SW |
| 195 | External_Heatpump4_Power_Setpoint | Wärmepumpe 4: Externer Leistungs-Sollwert | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 196 | External_Heatpump4_Temperature_Setpoint | Wärmepumpe 4: Externer Vorlauftemperatur-Sollwert | - (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 197 | External_Heatpump4_Power_Limitation | Wärmepumpe 4: Externe Leistungsbegrenzung | - (Holding) | FC3_Word | 1 | % | RW | 0..100 |
| 198 | External_Heatpump4_Block_Defrosting | Wärmepumpe 4: Externe Abtau-Sperre/Freigabe | - (Holding) | FC3_Word | 1 | -- | RW | 0=Freigegeben / 1=Gesperrt |
| 199 | External_Heatpump4_Defrosting_Readiness | Wärmepumpe 4: Abtau-Bereitschaft | S34 (Coil) | FC2_Coil | 1 | -- | RO | 0=Keine / 1=Erforderlich |
| 200 | External_Heatpump4_Defrosting_Detection_Level | Wärmepumpe 4: Abtau-Bedarf | - (Input) | FC4_Word | 1 | -- | RO | 0=Kein / 1=Normal / 2=Erhöht / 3=Hoch |

## Meldemanagement

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 217 | Active_Error_1_oldest | Störungsmeldung 1 (älteste) | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 218-226 | Active_Error_2..10 | Störungsmeldungen 2..10 | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 227 | Active_Warning_1_oldest | Warnmeldung 1 (älteste) | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 228-236 | Active_Warning_2..10 | Warnmeldungen 2..10 | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 237 | Active_Information_1_oldest | Informationsmeldung 1 (älteste) | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 238-246 | Active_Information_2..10 | Informationsmeldungen 2..10 | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 247 | Active_Status_1_oldest | Statusmeldung 1 (älteste) | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |
| 248-256 | Active_Status_2..10 | Statusmeldungen 2..10 | - (Input) | FC4_Word | 1 | -- | RO | 0..65535 |

## Energiezaehler

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 243 | DHW_electrical_heater_power_consumption_current_year | Speicher-WW: Stromverbrauch E-Heizung aktuelles Jahr | I237/I238 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 244 | DHW_electrical_heater_power_consumption_last_year | Speicher-WW: Stromverbrauch E-Heizung letztes Jahr | I239/I240 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 245 | Heatpump1_heating_electrical_consumption_current_year | WP1: Stromverbrauch Heizen aktuelles Jahr | I241/I242 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 246 | Heatpump1_heating_electrical_consumption_last_year | WP1: Stromverbrauch Heizen letztes Jahr | I243/I244 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 247 | Heatpump1_heating_power_consumption_current_year | WP1: Wärmeerzeugung Heizen aktuelles Jahr | I245/I246 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 248 | Heatpump1_heating_power_consumption_last_year | WP1: Wärmeerzeugung Heizen letztes Jahr | I247/I248 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 249 | Heatpump1_DHW_electrical_consumption_current_year | WP1: Stromverbrauch WW aktuelles Jahr | I249/I250 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 250 | Heatpump1_DHW_electrical_consumption_last_year | WP1: Stromverbrauch WW letztes Jahr | I251/I252 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 251 | Heatpump1_DHW_power_consumption_current_year | WP1: Wärmeerzeugung WW aktuelles Jahr | I253/I254 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 252 | Heatpump1_DHW_power_consumption_last_year | WP1: Wärmeerzeugung WW letztes Jahr | I255/I256 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 253-260 | Heatpump2 Energie (Heiz/WW Strom+Wärme Aktuell/Letztes) | WP2 Energiezähler | I257..I272 (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 261-268 | Heatpump3 Energie | WP3 Energiezähler | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 269-276 | Heatpump4 Energie | WP4 Energiezähler | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..1000000 |
| 277 | Heatpump1_heating_power_consumption_cumulative | WP1: Wärmeerzeugung kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..4294967295 |
| 278 | Heatpump1_cooling_power_consumption_cumulative | WP1: Kälteerzeugung kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..4294967295 |
| 279 | Heatpump1_electrical_power_consumption_cumulative | WP1: Stromverbrauch kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | 0..4294967295 |
| 280-282 | Heatpump2 kumulierte Energie (Wärme/Kälte/Strom) | WP2 kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | - |
| 283-285 | Heatpump3 kumulierte Energie | WP3 kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | - |
| 286-288 | Heatpump4 kumulierte Energie | WP4 kumuliert | - (Input (DWord)) | FC4_DWord | 1 | kWh | RO | - |

## Fremdsteuerung HK1

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 289 | HeatingCoolingCircuit1_external_heating_request | Externe HK1 Anforderung Heizen | H36 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 290 | HeatingCoolingCircuit1_external_heating_temperature_setpoint | Externer HK1 Temperatur-Sollwert Heizen | H37 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 291 | HeatingCoolingCircuit1_external_cooling_request | Externe HK1 Anforderung Kühlen | H38 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 292 | HeatingCoolingCircuit1_external_cooling_temperature_setpoint | Externer HK1 Temperatur-Sollwert Kühlen | H39 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |

## Fremdsteuerung HK2

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 293 | HeatingCoolingCircuit2_external_heating_request | Externe HK2 Anforderung Heizen | H40 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 294 | HeatingCoolingCircuit2_external_heating_temperature_setpoint | Externer HK2 Temperatur-Sollwert Heizen | H41 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 295 | HeatingCoolingCircuit2_external_cooling_request | Externe HK2 Anforderung Kühlen | H42 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 296 | HeatingCoolingCircuit2_external_cooling_temperature_setpoint | Externer HK2 Temperatur-Sollwert Kühlen | H43 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |

## Fremdsteuerung HK3

| Idx | Name | Beschreibung | Modbus | Typ | Faktor | Einheit | Zugriff | Wertebereich |
|----:|------|-------------|--------|-----|-------:|---------|---------|-------------|
| 297 | HeatingCoolingCircuit3_external_heating_request | Externe HK3 Anforderung Heizen | H44 (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 298 | HeatingCoolingCircuit3_external_heating_temperature_setpoint | Externer HK3 Temperatur-Sollwert Heizen | H45 (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
| 299 | HeatingCoolingCircuit3_external_cooling_request | Externe HK3 Anforderung Kühlen | - (Holding) | FC3_Word | 1 | -- | RW | 0=AUS / 1=EIN |
| 300 | HeatingCoolingCircuit3_external_cooling_temperature_setpoint | Externer HK3 Temperatur-Sollwert Kühlen | - (Holding) | FC3_Word | 10 | °C | RW | 0..100 |
