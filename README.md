# Withings Local Manager

Manage Withings Body Smart (WBS13) profile plans, screen preferences and local backups in a Home Assistant administrator panel. The panel follows the Home Assistant user language and switches between Czech and English without discarding open edits. Other languages fall back to English. [Český návod](README.cs.md)

**Version 0.2.0 adds optional ESPHome control.** The panel works as a local editor on its own. The **Scale** tab needs an [adapted BLE host and a verified local backup](esphome/README.md). A stock Bluetooth proxy is insufficient.

## Sending settings

1. Saving a profile updates the HA draft. Provide birth date and sex for new device users. New profiles do not automatically get measurement sensors.
2. Open **Scale → Review changes**. Check the entire list. A screen edit replaces all screen preferences. A user edit replaces both users and screens. Stop if another app changed the scale. The baseline is the local backup or last acknowledged transfer. No live roster is read.
3. Tick the confirmation and press **Confirm and send**. A recognized user must weigh in within three minutes. You can cancel before transmission begins. Leave the tab open or check the connection again for the result. Verify the effect at the next weigh-in. Uncertain outcomes block further writes and are never retried automatically.
4. Use **Pair scale** only to re-establish pairing on a provisioned scale. Turn off phone Bluetooth, start pairing on the scale and enter the displayed code in the panel when prompted. Factory provisioning is unsupported.

## Install through Marketplace or HACS

[Open the custom repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=rkotulan&repository=ha-withings-local-manager&category=integration)

1. In HACS, open **⋮ → Custom repositories**. Add `https://github.com/rkotulan/ha-withings-local-manager` as **Integration**.
2. Download **Withings Local Manager** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**. Select **Withings Local Manager** and confirm.
4. Open **Withings Local** in the sidebar with an administrator account. Refresh the browser if needed.

For manual installation, copy `custom_components/withings_local_manager` into the Home Assistant configuration directory under `custom_components/`, then follow steps 2–4 starting with the restart.

## Use the manager

- Create up to eight profiles with a display name, unique one-to-three-character initials, height and reference weight. Birth date and sex are optional. Local profile IDs are independent of device user IDs.
- Keep weight first. Choose and reorder fat mass, muscle mass, visceral fat and heart rate, or select weight only. These preferences do not imply that a given scale or profile supports each measurement.
- Before a profile change, import or restore, the manager saves the current list. It keeps the 20 most recent automatic snapshots and up to 10 manual snapshots. A stale browser session must reload before editing.
- Download the current list or a snapshot as JSON. Import and restore replace **all local profiles** after confirmation. The file contains profiles and screen order only. Import accepts the manager's own `withings-local-manager/1` format. A device backup or a Home Assistant system backup uses a different format.

![Profile editor in English](docs/profile-en.png)

## Privacy and removal

Administrators can view all profiles. The integration keeps the roster and snapshots in the Home Assistant config directory under `.storage/withings_local_manager`. A linked installation also keeps a private device roster and management credential in .storage/withings_local_manager.bridge. Protect Home Assistant backups and exported JSON files as personal data. Downloads are unencrypted. Never include a real backup in a public issue.

Removing the integration leaves its local data available for reinstallation. To erase it permanently, remove the integration first, stop Home Assistant, and delete the manager store and its optional bridge file. Separate exports and system backups remain.

## Development

- Run `python -m unittest discover -s tests` for the data model.
- Run `python tests/panel_smoke.py` with Playwright and Chromium installed. Set `TEST_BROWSER=msedge` to use Edge.
- Run `python tests/ha_smoke.py` with Home Assistant Core 2026.12.3 and its dependencies. The test uses a temporary configuration directory, the real Store and panel registry, and a simulated HTTP registration and WebSocket client.

This repository is an independent community project and is unaffiliated with Withings.
