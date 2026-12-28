# Withings Local Manager

[Český návod](README.cs.md) · [ESPHome](esphome/README.md) · [Release notes](CHANGELOG.md) · [MIT](LICENSE)

Read a Withings Body Smart **WBS13** over Bluetooth with an ESP32. Keep measurements, profile drafts and backups in Home Assistant. The administrator panel supports English and Czech. For charts, install the optional [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card).

**Before you start** — Use an already activated scale and its existing **32-character association key**. The manager cannot retrieve this key or activate a new or reset scale. The six-digit Bluetooth PIN serves a different purpose. Keep a working installation intact. Once configured, measurements travel locally without a Withings login. The scale may still use its own Wi-Fi connection.

| What you have | What you can do |
| --- | --- |
| Home Assistant alone | Edit up to eight local profiles, screen order and JSON backups. |
| Activated WBS13, key and dedicated ESP32 | Match existing users by weighing, collect readings and create sensors. This path leaves the scale roster and screens unchanged. |
| The above plus a verified full connection backup for this scale | Restore the known device IDs and opt into screen or profile writes. Writes require scale firmware 1311. |

![Three example profiles with different screen choices](docs/profiles-en.png)

<!-- ha-marketplace:exclude-start -->
## Installation

1. As an administrator, open **Settings → Marketplace → ⋮ → Custom repositories → Add from link** with GitHub connected. Enter `https://github.com/rkotulan/ha-withings-local-manager`. In [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/), use **Custom repositories → Integration**.
2. Install **Withings Local Manager** and restart Home Assistant. For manual installation, place the contents of `custom_components/withings_local_manager` in `/config/custom_components/withings_local_manager/` before restarting. The directory must contain `manifest.json` directly.
3. Open **Settings → Devices & services → Add integration → Withings Local Manager**. Confirm and open **Withings Local** in the sidebar. Refresh the browser if needed.

<!-- ha-marketplace:exclude-end -->

## Connect an existing scale without a backup

Use manager and ESPHome components **0.15.0** together. The example targets NodeMCU-32S, ESPHome 2026.12.2 and ESP-IDF 5.5.6. A generic Bluetooth proxy alone cannot run the scale client.

1. In **Profiles**, add each existing user. Give them unique initials (1–3 letters A–Z or digits). Choose weight only for weight and time, or extra screens for additional sensors. The scale decides which readings are available.
2. In **Connection → Find scale**, wake the scale by weighing. Discovery needs recent advertisements from HA Bluetooth. Check the identity, then **Use both addresses**. You can enter the Bluetooth and internal addresses manually. Signal strength alone cannot identify your scale.
3. Open **Connect without a full backup**. Choose a new node name. Keep **GitHub · v0.15.0** and entry of the scale key in HA selected. For an unpublished or offline source, select **Local components folder** and copy `esphome/components` next to the YAML as `components`.
4. Over HTTPS, use **Prepare keys for secrets.yaml**. Append the two generated entries to ESPHome's `secrets.yaml` alongside `wifi_ssid` and `wifi_password`. Clear clipboard history. Keep the node name unchanged. [Manual setup and example YAML](esphome/README.md#first-connection) are also available.
5. **Download ESP32 YAML**, build and install it with ESPHome. Add the encrypted ESPHome device to HA using its API key. Refresh devices in the panel. Select the new node, verify the addresses, enter the value ending in `_wlm_access` from the secrets file and select **Connect for reading**.
6. In **Scale → Association key**, enter the existing key (32 printable ASCII characters without spaces). Choose **Save to ESP32**. This changes only the proxy. The save confirms local storage. Verify access with an actual reading.
7. For a new bond, turn off Bluetooth on nearby phones, keep the scale close, click **Scale → Pair scale**, then hold the scale button for about three seconds. Release at *Open Withings App*. Enter the six-digit display PIN in the panel. Skip this step if paired. Avoid a factory reset.
8. In **Connection**, select one profile, choose **Wait for reading** and have only that person weigh within five minutes. Check the display initials, weight and time before confirming. Repeat per person. Save a private mapping backup and a separate history backup.

Confirmed mappings use a snapshot of the draft. Later draft edits do not automatically change the mapping. Wait for the proxy to confirm profiles after reboot. Use **Check new reading** and verify a new weigh-in before relying on the setup.

## History and dashboard

HA polls pending readings every 20 seconds. One profile and one original UTC second identify a reading. A repeat can fill missing metrics. In **Measurements**, you can reassign weight and time, including explicitly unassigned readings, and undo the correction. Body metrics stay with their original record. Recorder and the scale are unchanged.

Install **Body Composition Card 0.3.0** and paste this into a manual dashboard card to show profiles accessible to the viewer.

```yaml
type: custom:body-composition-card
managed: withings
language: auto
days: 7
```

## Full connection backup and writes

1. On a working full connection, finish pending edits and download the **Connection** backup. It contains device IDs, profiles, screens and archived members. Export measurements separately. A profile export or read-only mapping cannot reconstruct the full device list.
2. On the new installation load a trusted connection backup for this scale in **Connection**. Generate the ESP32 YAML with the verified addresses. This path uses `wlm_access` and `api_encryption_key` without the node prefix. Start with read access. Enable pairing for an unpaired proxy. Install, select the node, confirm the scale and check the profile count. Enter the key and pair as above.
3. For an existing link use **Replace proxy**. Wait for an empty queue, check the replacement, then disconnect the original and confirm within two minutes. Keep it disconnected. Review manual entity references after replacement.
4. Only enable `allow_screens` or `allow_settings` after reviewing **every** member. The scale accepts the entire screen list or all profiles followed by all screens. HA compares against its last confirmed list. It cannot read the full current list. Changes from another app can be overwritten.

**Save** can queue a permitted change until the next recognized weigh-in. A later save may replace a waiting change. **Save in HA** keeps a local draft. For deletions, imports and restores, review the list under **Scale** and confirm sending separately. Cancel outstanding jobs while connected before switching apps or removing the manager.

After a dropped screen transfer the proxy can retry on the next recognized reading. An uncertain profile write requires review. If profiles were acknowledged, only screens are retried. Check the physical display after delivery.

![Profile editor with synthetic data](docs/profile-en.png)

## Recovery and privacy

- **Backups** keeps 20 automatic and up to 10 manual snapshots. The separate pre-write copy is replaced at the next profile write. Restore replaces the whole local draft after saving the current one. History stays intact.
- **Scale** shows Bluetooth attempts and the HA queue. A missed advertisement may leave no error. Check distance, phone connections and profile confirmation first. If readings remain queued, check HA connectivity before pairing again. The first-connection queue lives in RAM and loses unacknowledged data on reboot. [Flash storage and limits](esphome/README.md#measurement-queue).
- Prefer HTTPS. Local HTTP requires consent on each attempt. A modified HTTP page could capture the key even though the browser encrypts it. HA briefly processes the key in memory and excludes it from manager exports. Keep an independent safe copy for changes to addresses or the ESPHome API key. [Key storage](esphome/README.md#managed-association-key).
- Exports and HA stores contain private data. Limit entity access and protect backups. Removing the integration leaves local data in place. To erase it, drain the queue, remove the integration, stop HA and remove the relevant `.storage/withings_local_manager` files (including `.bridge`, `.previous_bridge` and `.history`) and any legacy `withings_local_manager_history.json` or bootstrap file. Exports, Recorder, device storage and system backups remain separate.

## Development

Use `develop` for ongoing work and open a pull request into `main` when ready. **Checks** runs tests and verifies the packages on pushes to either branch and on pull requests targeting them.

After a successful push to `main` (including a merge) or a matching version tag, the workflow uploads an artifact named `withings-local-<commit>` with the two installation ZIPs and `SHA256SUMS.txt`. Extract the outer artifact before installing. The HA ZIP goes directly into `/config/custom_components/withings_local_manager/`. The ESPHome ZIP contains source and examples. To reproduce the packages from the current commit, run `python tools/package.py <new-directory>`. For a release, use the artifact from the matching `v` tag. The workflow does not publish releases.

Run `python -m unittest discover -s tests`, then the [project checks](.github/workflows/checks.yml). With Python Playwright and Chromium installed, run `python tests/panel_smoke.py` and regenerate fictional previews with `python tests/preview.py`. The optional `tests/ha_smoke.py` exercises HA Core 2026.12.3 with temporary storage. See [ESPHome checks](esphome/README.md#development) for C++ tests and build instructions.

Independent community project, unaffiliated with Withings. The public configuration still needs end-to-end testing on physical hardware.
