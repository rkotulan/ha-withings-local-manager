# Withings Local Manager v0.15.0

This release brings the Home Assistant panel and both ESPHome components together for an **already activated Withings Body Smart WBS13**. You need the existing 32-character association key. The manager cannot retrieve it or activate a factory-new scale.

- Connect a dedicated ESP32 with the setup wizard. Enter or replace the key in HA without rebuilding the firmware. The panel defaults to a versioned GitHub source and managed key entry.
- Match existing users by weighing, keep original measurement times and recover multiple readings from a sync. Review failed transfers, duplicates and queued readings in HA.
- Export mappings and history separately. Correct misassigned weight readings or restore them later. Add [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card) v0.3.0 for charts.
- With a verified full connection backup and firmware 1311, opt into complete screen or roster updates. Review pending changes and restore the previous draft from Backups.

**Upgrade** — Back up your connection, profiles and measurements. Install the integration, restart HA and update both ESPHome components together. Preserve working addresses, API key and pairing. A compiled key may remain as a fallback until a restart and fresh reading confirm the stored key. Keep private backups and firmware out of issue reports.

The public setup has passed simulated HA and Bluetooth sessions and ESP32 builds. A clean installation on physical hardware still needs verification.

[Setup guide](https://github.com/rkotulan/ha-withings-local-manager/tree/v0.15.0) · [Český návod](https://github.com/rkotulan/ha-withings-local-manager/blob/v0.15.0/README.cs.md)

## Česky

Průvodce připraví ESP32 a klíč můžeš zadat přímo v HA. Pro čtení stačí aktivovaná WBS13 a její stávající klíč. Osoby přiřadíš vážením. Zápis obrazovek a profilů vyžaduje úplnou zálohu připojení a firmware váhy 1311. Před aktualizací ulož zálohy připojení, profilů i měření.
