# Withings Local Manager

Manage Withings Body Smart (WBS13) profile plans, screen preferences and local backups in a Home Assistant administrator panel. The panel follows the Home Assistant user language and switches between Czech and English without discarding open edits. Other languages fall back to English. [Český návod](README.cs.md)

**Development version 0.15.0 (M23)** lets administrators enter an existing scale association key in the panel. For local editing and backups, [install the manager](#install-through-marketplace-or-hacs). Connecting to a scale also requires an ESP32 with the `body_smart` and `withings_manager` components.

## Managed association key (M23)

Use an activated scale with a known key. This updates only the proxy. The manager cannot retrieve a key from the scale or activate a new unit. The six-digit Bluetooth PIN is separate.

1. Install the manager and both ESPHome components at 0.15.0. Select **Enter the scale key after linking in HA** in the YAML wizard or set `allow_key_update: true` under the existing `body_smart` block. Configure `api.encryption.key` and keep your manager access code.
2. Omit `association_key` to keep that credential out of the compiled firmware. Leave it in place for a compiled fallback during migration. An authenticated stored value takes precedence. Flash the firmware once and link the node. With no key, the proxy waits for input.
3. As an administrator, open HA (preferably over HTTPS) and select **Withings Local → Scale → Association key**. Enter the existing 32 printable ASCII characters without spaces. Confirm **Save to ESP32**. Wait for pairing, active connections and settings transfers to finish first. Subsequent key changes require no rebuild.
4. A successful save means the ESP32 wrote and read back the record. Verify with a new weigh-in. To correct a typo, enter the right key again. This operation leaves profiles and pairing unchanged.

**Local HTTP** requires checking “I trust this network and want to continue over HTTP” for each attempt. The browser encrypts the key before sending it, but HTTP does not authenticate the page or server. Someone able to modify traffic could replace the page and capture what you type. Use HTTPS on shared or public networks. Encryption failures stop the transfer.

The manager processes the key briefly in HA memory and excludes it from storage and backups. The encrypted ESP32 record depends on the configured addresses and API key. Keep a safe copy to re-enter after changing these. Record encryption alone cannot protect against someone reading the whole firmware. [Storage details](esphome/README.md#managed-association-key-m23).

## M15 connection guide

1. Open **Connection → Find scale** and wake Body Smart with a normal weigh-in. For up to one minute, the panel checks the advertisements already received by HA Bluetooth. If multiple scales appear, verify both addresses. Signal strength alone cannot identify your scale.
2. For a new connection, choose **Use both addresses** to fill the BLE address (`mac_address`) and internal address (`device_address`) together. With an existing link, discovery only compares addresses. Advertisements with conflicting or missing identities or older than two minutes cannot be selected. Manual entry remains available.
3. For a new setup, follow the instructions below for your backup type. If transfers already work, keep your current link, profiles and pairing. M15 uses the same history as M13.
4. **Connection check** separates the ESPHome component version from the scale firmware. M15 can report a bond saved on the ESP32. Scale details become available after a normal connection. After reboot, wait for a connection and click **Refresh devices**. A saved bond and installation state 00 do not prove access to readings.
5. With a mapped profile, click **Check new reading**, wait for the prompt and weigh once. Keep the panel open for up to five minutes. It shows the name and original time after HA saves a new measurement. Check the name against the initials shown on the scale. Restores, older readings, guests and duplicate transfers do not count as success. For troubleshooting open the **Scale** tab.

HA discovery and fresh reading checks also work with an M13 proxy. Bond, scale firmware and installation details require the M15 component. Discovery and verification never initiate pairing or activate a new scale.

## First connection without a backup

Use an activated Body Smart that already recognizes the people weighing themselves. You need its existing 32-character association key. The display PIN is only for pairing. Leave working installations connected and do not reset your scale.

1. Create a local draft per person under **Profiles**. Select weight alone for weight and time only. Multiple screens enable additional available metrics. This mode leaves the users and display settings on the scale unchanged.
2. Open HA as an administrator over HTTPS. In **Connection → Connect without a full backup**, choose a new dedicated node name and verify the scale address. The helper creates a manager access code and API key in the browser. Only the original compiled-key mode adds the association key as a third entry. Names are prefixed with the node name. The clipboard contains plaintext credentials. Clear it and its history after appending the entries to ESPHome's `secrets.yaml`. Alternatively, enter the required values directly in ESPHome using the downloaded YAML as a reference.
3. Keep your existing `wifi_ssid` and `wifi_password`. Download the YAML, copy `esphome/components` beside it as `components` and install on a dedicated NodeMCU-32S. Add the encrypted ESPHome node to HA, refresh devices and check the node and address. Enter the code from the entry ending in `_wlm_access` and choose **Connect for reading**.
4. In managed mode, save the association key first. Pair the new proxy under **Scale**. In **Connection**, select one person and choose **Wait for reading**. Have only that person weigh once within five minutes. Confirm the scale initials, weight and timestamp. Guest, ambiguous and already assigned readings stop the process. Repeat for each person.
5. Download the private mapping backup. It restores read-only mappings for this scale. Back up history separately. Install [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card) and paste the generated configuration into a manual card. The `managed: withings` option discovers accessible profiles automatically.

Mappings use a snapshot of the draft at confirmation. Later draft edits do not automatically change the mapping. HA stores confirmed mappings and measurements. The ESP32 holds pending readings in RAM and can lose unsent readings on restart. Wait for HA to restore routes after the node boots. Writing the complete scale roster and screen list requires the separate full-backup workflow.

## Experimental installation check

In **Connection → Check installation state without a scale key**, an administrator can prepare a separate ESP32 for a test WBS13 running firmware 1311. This path has only been tested in simulation. Leave any working scale connected and do not reset it. Bluetooth can store a bond on both devices. The display may show “Setup failed”.

1. Enter a new node name and the verified Bluetooth address of the test scale. Download the inspection YAML. Copy `esphome/components` beside it as `components`. Supply Wi-Fi, encrypted API and manager credentials in `secrets.yaml` as described below. Omit the scale key and members.
2. Add the separate ESPHome node to HA, refresh devices and re-enter its name, address and manager access code over a secure HA session. Confirm consent to bonding and start the check. When prompted, wake the test scale in pairing mode and enter any six-digit PIN in the panel. The check expires within 90 seconds. You can cancel before submitting the PIN.
3. **01** means factory state. **00** means the device reports installation complete. A request for authentication, unsupported firmware or mismatched identity leaves the state undetermined. Retrieve the last result until the node restarts or another check starts.

The check stops after the initial query. It cannot retrieve keys, create accounts or verify access to measurements. See [protocol notes and test coverage](esphome/protocol.md#installation-check).

## Scale management with a full connection backup

Start with an activated Body Smart (WBS13), its association key and a verified connection backup. Ordinary profile exports and the display PIN cannot supply these. Without them, you can still manage local drafts. Do not reset the scale. This project does not retrieve keys or activate a factory-new scale.

1. If already linked, keep your current connection. In **Connection** download a connection backup when there are no pending edits. This contains confirmed profiles, device user IDs, screens and archived members. Keep it private. Back up measurements separately under **Measurements**. Ordinary profile backups restore drafts only.
2. On a new installation, open **Connection** as an administrator. Use a secure HA session. Load a trusted connection backup or an existing bootstrap JSON. The wizard discards the original bootstrap access code. BLE discovery reads recent HA advertisements. A matching service is a candidate only. Check both the scale identity and the configured ESPHome node yourself.
3. Open **Prepare YAML for a new ESP32** for a dedicated NodeMCU-32S. Choose a unique node name, verified BLE address and, if different, the verified internal address. Once tag `v0.15.0` is published, ESPHome can fetch the components from GitHub at build time. Until then choose the local source and copy `esphome/components` next to the YAML as `components`. The YAML contains member IDs. Keep your existing shared proxy configuration intact.
4. In ESPHome's `secrets.yaml`, provide `wifi_ssid`, `wifi_password`, the encrypted API key `api_encryption_key`, a random 64-character lowercase hex manager access code `wlm_access` and, for compiled-key mode only, the existing 32-character `scale_association_key`. Start with read access. Enable manual pairing on an unbonded ESP32. Flash storage is optional. Compile and install the YAML in ESPHome, add the encrypted node to HA and refresh devices. Select the node, enter `wlm_access` and confirm the backup belongs to that scale. The wizard checks connectivity and, on M11, configured user IDs. It retains existing drafts and reloads the integration.
5. Check the **Scale** tab. Only renew the bond when necessary. Start pairing manually, wake the scale in pairing mode and submit the display PIN in HA. No factory reset. A working association key and prior activation are still required. Test on hardware before relying on this experimental setup.

### Replacing a proxy

1. Check for pending settings and queued readings under **Scale**. Download the connection backup and history. Readings still held only on a failed ESP32 cannot be recovered from HA.
2. In **Connection → Replace proxy**, prepare a differently named M11 node for the same scale with the confirmed IDs. Give it its own manager access code. Profile permissions include screen changes. Replacement does not send anything to the scale.
3. Choose **Check replacement**. Review the addresses, firmware, permissions and profile count. Disconnect the original proxy, wait for HA to see it offline and confirm within two minutes. Repeat the check if the preview expires. Resolve any pending settings transaction first.
4. Pair the new ESP32 and verify a weigh-in. HA keeps history and corrections. Legacy ESPHome sensors get new HA-native entities. Update manual references in dashboards and automations. Leave the old node disconnected.

The manager checks protocol compatibility automatically. Older firmware without version reporting is labelled as legacy. Replacement requires a compatible M11 proxy. The old connection and its credential are saved privately in `.storage/withings_local_manager.previous_bridge`. Include this file when removing all data.

## Measurements on M9

With history enabled, HA sends confirmed numeric IDs and a detail flag to the proxy every 20 seconds. This does not initiate a connection to the scale. Wait for **Proxy profiles → Confirmed** before weighing. With persistence enabled these IDs and queued readings are stored in ESP32 NVS without added encryption. A pending queue drains before the roster changes.

HA adds weight and time sensors for confirmed profiles without a legacy weight binding, plus eight body metrics for profiles with extra screens. Removed profiles become unavailable. Body Composition Card 0.3.0 supports opt-in discovery with `managed: withings`. Keep existing bindings to avoid duplicate entities.

In **Measurements**, pick the original person or **Unassigned**, choose a destination and confirm. Undo on the original row. Only weight and time move. The scale, ESPHome states and Recorder remain untouched. Only explicit guest readings are collected. Ambiguous IDs are ignored. Export and restore cover the manager ledger, flags and corrections. Restore adds missing readings, preserves existing edits and rejects conflicting weights or unknown profiles. Keep the unencrypted file private.

The [experimental ESPHome client](esphome/body-smart.example.yaml) implements BLE under MIT. It requires an activated scale and existing device credentials. Pairing and settings writes default to off. The panel treats older firmware without permission reporting as read-only. A private variant has read measurements and changed screen order on WBS13 firmware 1311. Pairing and M6 roster transfers still need hardware verification.

## Transfer diagnostics on M8

If enabling notifications fails before reading data (`notify error`), the proxy disconnects. It can reconnect once after 1.5 seconds if the same bonded scale advertises again. If the scale goes to sleep, the next weigh-in provides another opportunity. The previous error timestamp remains visible after a successful transfer.

Open **Withings Local → Scale → Scale transfers** as an administrator. The panel refreshes every ten seconds while the Scale tab is open. **Check connection** refreshes immediately. M7 still supports history, but does not provide these counters.

- **Bluetooth** shows the last observed signal, time, duration, phase, data groups, retries and final result. Counts start from proxy boot. Pairing is separate. A missed advertisement cannot increment the failure count. One successful session may include many old measurements and several read attempts.
- **Home Assistant storage** shows queue depth, recovered entries, flash status and when HA saved or acknowledged a page. HA timestamps start with the integration session. A repeat can be acknowledged without another save. If a batch spans several polls, the new reading count applies to the most recent poll that changed history.
- **Last failure** remains visible after a successful retry. If Bluetooth succeeds but the queue stays full, check the HA link, profile bindings and storage before pairing again.

To keep pending measurements over proxy restarts, enable both `store_history` and `persist_history` under `body_smart`. Both default to false. This stores personal data on the ESP32. Read [queue storage and recovery](esphome/protocol.md#queue-storage-and-recovery) before enabling it. M8 has passed simulated reboot and HA Core tests and an ESP32 build. Physical power-loss testing is pending.

## Measurement history on M7 and M8

1. Link the manager and check the profile roster. Download the current profiles from the panel. Match each member's local 32-character `id` to the correct weight sensor. Create `withings_local_manager_history.json` in the HA config directory, using one entry per member. For example, `{"sensor.example_weight":"0123456789abcdef0123456789abcdef"}`. Keep this file private and update it if you change the assignment of a sensor.
2. Reload the integration. Enable `store_history: true` under `body_smart` in M7 and install the firmware. This requires no setting or pairing permission. The proxy queues complete, assigned weigh-ins including configured metrics. HA polls every 20 seconds and stores measurements by profile and original UTC second. A repeat can fill missing metrics. Two readings in the same second for one member count as one.
3. Use Body Composition Card 0.2.0 with `weight` and `measured_at`. Anyone with read permission for the mapped weight entity can see the last 32 days of weight and exclusion flags through the local history endpoint. Only administrators can change flags. Exclusions affect supported cards. They leave the scale, sensor states and Recorder intact.

The private store `.storage/withings_local_manager.history` retains measurements and flags across restarts without automatic expiry. It is separate from panel exports. Include it and the mapping file in your backup or removal plan. For RAM-only queues or a failed checkpoint, recovery after a proxy reboot depends on the scale still returning the readings. A private M7 build recovered a delayed reading during a subsequent transfer on WBS13 firmware 1311.

## Sending settings

1. In **Profiles**, include birth date and sex for new members. On a connected `status_v4` proxy with profile writes enabled, **Save** backs up the draft and queues changes for the next recognized weigh-in. Saving again replaces a waiting job until transfer starts. Check progress beside each profile. Manager sensors appear after acknowledgement.
2. **Save in HA** keeps the draft local. Screen-only access allows automatic delivery of screen-only edits. After deletion, backup restore or import, or when other unsent changes exist, open **Scale → Review changes** and use **Confirm and send** after checking the list.
3. Screen edits replace the full screen list. Profile edits replace all users and screens. HA compares your draft with a local backup or the last acknowledged transfer. It cannot read the live roster. If another app changed the scale, check the list before saving. Verify the result on the display at the next weigh-in.

### Waiting for a weigh-in

On a proxy supporting `status_v3`, Home Assistant saves one approved screen list without a deadline. You can close the panel. A new confirmation replaces the waiting list. Draft edits alone leave it unchanged. After a proxy reboot, HA restores the queue at its next successful check. Cancel the waiting job while connected before using another app or removing the integration.

A new reading from any mapped member triggers delivery. If the connection drops before acknowledgement, the proxy starts the entire list again at the next recognized weigh-in. Stopping retries cannot undo a previous attempt. Explicit scale errors and unexpected responses stop automatic retries.

### Profiles on M6

On a proxy with `allow_settings: true` and `status_v4`, review the previous and proposed values. Removing people requires a separate confirmation. HA saves the last known list before sending. Find it under **Backups → Before the last write to the scale**. The next profile write replaces this downloadable copy. It does not count towards either the automatic or manual backup limit.

Choose **Restore** on any backup and confirm replacement of the draft. HA backs up the current draft before changing it, then shows the restored profiles. Measurement history is preserved. Sending the restored list requires separate approval on the **Scale** tab.

The proxy holds the approved roster in RAM until a new mapped weigh-in. Close the panel at any time or cancel before delivery begins. Older firmware retains a three-minute window for profiles.

- If the scale confirms profiles and the connection drops, only screens are retried. Stopping retries preserves the acknowledged profiles and allows another screen review.
- If the profile acknowledgement is missing or the proxy reboots with an unknown outcome, no roster is replayed automatically. Check the scale. To retry, review and approve the original snapshot with its original device IDs. Newer draft edits stay in HA.

### Pairing

Use **Pair scale** only to re-establish pairing on a provisioned scale. Turn off phone Bluetooth. With the new client, start pairing in the panel first, then on the scale. Enter the displayed code in the panel when prompted. Factory provisioning is unsupported.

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

Removing the integration leaves its local data available for reinstallation. If flash recovery is enabled, let the proxy queue drain first. To remove the HA data, remove the integration, stop Home Assistant, and delete the manager store, its optional bridge and history stores, and the sensor mapping file. Separate exports and system backups remain.

## Development

- Run `python -m unittest discover -s tests` for the data model.
- Run `python tests/panel_smoke.py` with Playwright and Chromium installed. Set `TEST_BROWSER=msedge` to use Edge.
- Run `python tests/ha_smoke.py` with Home Assistant Core 2026.12.3 and its dependencies. The test uses a temporary configuration directory, the real Store and panel registry, and a simulated HTTP registration and WebSocket client.

This repository is an independent community project and is unaffiliated with Withings.
