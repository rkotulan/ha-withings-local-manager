# Withings Local Manager

[Český návod](README.cs.md) · [ESPHome](esphome/README.md) · [Contributing](CONTRIBUTING.md) · [Release notes](CHANGELOG.md) · [MIT](LICENSE)

Read a Withings Body Smart **WBS13** over Bluetooth with an ESP32. Keep measurements, profile drafts and backups in Home Assistant. The administrator panel supports English and Czech. For charts, install the optional [Body Composition Card](https://github.com/rkotulan/ha-body-composition-card).

**Before you start** — Use an already activated scale and its existing **32-character association key**. The manager cannot retrieve this key or activate a new or reset scale. The six-digit Bluetooth PIN serves a different purpose. Keep a working installation intact. Once configured, measurements travel locally without a Withings login. The scale may still use its own Wi-Fi connection.

| What you have | What you can do |
| --- | --- |
| Home Assistant alone | Edit up to eight local profiles, screen order and JSON backups. |
| Activated WBS13, key and compatible ESP32 | Match existing users by weighing, collect readings and create sensors. This path leaves the scale roster and screens unchanged. |
| The above plus a verified full connection backup for this scale | Restore the known device IDs and opt into screen or profile writes. Writes require scale firmware 1311. |
| Takeover enabled and all users assigned (experimental) | Take over profiles and screens without an earlier connection backup on an activated WBS13 running firmware 1311. |

![Three example profiles with different screen choices](docs/profiles-en.png)

<!-- ha-marketplace:exclude-start -->
## Installation

1. As an administrator, open **Settings → Marketplace → ⋮ → Custom repositories → Add from link** with GitHub connected. Enter `https://github.com/rkotulan/ha-withings-local-manager`. In [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/), use **Custom repositories → Integration**.
2. Install **Withings Local Manager** and restart Home Assistant. For manual installation, place the contents of `custom_components/withings_local_manager` in `/config/custom_components/withings_local_manager/` before restarting. The directory must contain `manifest.json` directly.
3. Open **Settings → Devices & services → Add integration → Withings Local Manager**. Confirm and open **Withings Local** in the sidebar. Refresh the browser if needed.

<!-- ha-marketplace:exclude-end -->

## Upgrade from v0.15.0

1. Wait for transfers in both directions to finish. Back up HA, the ESPHome configuration and the connection. Export measurement history separately.
2. Upgrade Manager to v0.16.0 and restart HA. Update both ESPHome components together by setting `ref` to `v0.16.0` in the existing YAML or replacing both local component directories. Keep the node name, keys, addresses and member mode.
3. Install the firmware and check connectivity under **Scale**. Weigh once and verify the time, assignment and empty queue. Moving from fixed user IDs to HA-managed profiles is a separate optional step.

Before the tag is available, choose **Local components folder** and copy `esphome/components` next to the main YAML. Once published, choose GitHub.

## Connect an existing scale without a backup

### First setup wizard

![Preparing a proxy with components from GitHub](docs/setup-en.png)

Use an activated scale with its existing association key. Automatic detection requires the ESPHome components from this release. This flow connects the scale for reading. Keep the scale activated. No phone or Bluetooth recording is needed to assign people.

1. In an empty Manager, open **Profiles → Start setup**. If no compatible ESP32 appears, prepare a node or package for an existing proxy. Keep **GitHub · v0.16.0**, HA-managed key entry and addresses from HA. Add the entries to `secrets.yaml`, install the firmware, add the encrypted node to HA and refresh devices.
2. Select the ESP32, enter the manager access code `wlm_access` and choose **Find via proxy**. Weigh within a minute, select your scale and confirm **Connect for reading**. This weigh-in is for discovery.
3. At **Enter the association key**, save your existing scale key to ESP32 if missing. The manager access code and the scale key are separate credentials.
4. Check Bluetooth pairing. Skip pairing when the proxy already has a saved bond. Otherwise pair over Bluetooth and enter the PIN from the display. Resume from **Profiles** after an interruption.
5. Open **Profiles** and wait for the weigh-in prompt. Have each member weigh under their own initials. Confirm each assignment by time and weight before moving on.

### Take over without a backup (experimental)

You need an activated scale and its existing association key. Stop after the wizard for read-only access. If Manager already manages the full roster, keep using Profiles as usual.

1. In the first wizard step select **Allow later takeover in HA** with key storage on the ESP32 and addresses from HA. For older readers using `learn_members: true` and `address_from_ha: true`, update the components, add `allow_takeover: true` under `body_smart` and install firmware once. Leave `allow_settings` and `allow_screens` off.
2. Complete the wizard. Ask everyone to weigh in under their own name and confirm each assignment. Each scale ID needs its own profile. Resolve pending and ignored offers. Stay read-only if multiple IDs share a profile or you cannot verify everyone.
3. In **Profiles** select **Edit** for each user. Check initials, name, birth date, sex, height and reference weight. Choose and order screens. **Save in HA** prepares that person for review. Weigh-ins cannot tell you the original personal settings or screen order.
4. Compare the preview against everyone on the scale, including infrequent users. Enter the actual user count. **The transfer replaces the entire roster and all screens. Missing people would be removed.** If unsure, stop before confirmation. Readings cannot reconstruct the old scale settings.
5. Select **Confirm and send**, then weigh in once. HA saves the first complete connection backup after the scale acknowledges both groups. If only profiles were acknowledged, finish the screen transfer on the **Scale** tab. Verify screen order on another weigh-in.
6. Download **First confirmed backup** under **Scale → Connection settings → Connection backup**. This captures the first confirmed state after takeover. Use the regular connection backup for later changes. Both exports contain unencrypted personal data. Store them securely. Export history separately and keep the scale key available separately.

When starting from a legacy read-only mapping, verify flagged users with another weigh-in during the same HA session. Restoring history alone cannot verify assignments.

### Manual setup

Use manager and ESPHome components **0.16.0** together. The example targets NodeMCU-32S, ESPHome 2026.12.2 and ESP-IDF 5.5.6. A generic Bluetooth proxy alone cannot run the scale client.

1. In **Profiles**, add each existing user. Give them unique initials (1–3 letters A–Z or digits). Choose weight only for weight and time, or extra screens for additional sensors. The scale decides which readings are available.
2. You can [discover the scale after installing the ESP32](#m27) and skip this step. For fixed addresses, choose **Connection → Find via HA Bluetooth** and weigh yourself. Verify the scale and select **Use this scale**. Manual entry is available under **Scale addresses and manual entry**.
3. Open **Connect without a full backup**. Choose a new node name. Keep **GitHub · v0.16.0** and entry of the scale key in HA selected. For an unpublished or offline source, select **Local components folder** and copy `esphome/components` next to the YAML as `components`.
4. Over HTTPS, use **Prepare keys for secrets.yaml**. Append the two generated entries to ESPHome's `secrets.yaml` alongside `wifi_ssid` and `wifi_password`. Clear clipboard history. Keep the node name unchanged. [Manual setup and example YAML](esphome/README.md#first-connection) are also available.
5. **Download ESP32 YAML**, build and install it with ESPHome. Add the encrypted ESPHome device to HA using its API key. Refresh devices in the panel. Select the new node, verify the addresses, enter the value ending in `_wlm_access` from the secrets file and select **Connect for reading**.
6. In **Scale → Association key**, enter the existing key (32 printable ASCII characters without spaces). Choose **Save to ESP32**. This changes only the proxy. The save confirms local storage. Verify access with an actual reading.
7. For a new bond, turn off Bluetooth on nearby phones, keep the scale close, click **Scale → Bluetooth pairing → Pair scale**, then hold the scale button for about three seconds. Release at *Open Withings App*. Enter the six-digit display PIN in the panel. Skip this step if paired. Avoid a factory reset.
8. After linking, **Scale → Connection settings** replaces the standalone **Connection** tab. Select one profile, choose **Wait for reading** and have only that person weigh within five minutes. Check the display initials, weight and time before confirming. Repeat per person. Save a private mapping backup and a separate history backup.

Confirmed mappings use a snapshot of the draft. Later draft edits do not automatically change the mapping. Wait for the proxy to confirm profiles after reboot. Use **Check new reading** and verify a new weigh-in before relying on the setup.

### Adding a scale to an existing Bluetooth proxy

For first-time read access, steps 3–5 can use an existing ESP-IDF proxy with encrypted API and a spare Bluetooth connection. Skip this package if the node already runs `body_smart` or `withings_manager`.

1. Back up your configuration. Select **Use an existing Bluetooth proxy**, enter the current `esphome.name` and keep scale key entry in HA enabled. Append only the new manager access code to `secrets.yaml`. Keep your existing API key.
2. Select **Download proxy package** and save it as `packages/withings.yaml` relative to the main proxy YAML. If you already have a `packages` section, add just the second line.

```yaml
packages:
  withings: !include packages/withings.yaml
```

3. Check your Bluetooth settings. The package assumes three proxy connections plus one scale connection and needs `io_capability: keyboard_display`. The main YAML takes precedence. Validate, build and install once. Refresh the node list in Manager and connect for reading. Map additional users in HA without editing YAML.

<a id="m27"></a>
### Direct proxy discovery

1. Use matching versions of Manager and the ESPHome components. In step 3 choose **GitHub · v0.16.0**, key entry through HA and **Supply scale addresses from HA**. Install the firmware as in steps 4–5. The YAML contains only a zero BLE placeholder.
2. In **Connection**, refresh devices, choose the encrypted proxy and enter its manager access code. Select **Find via proxy** and weigh yourself within a minute. Leave pairing off. Direct discovery works without a separate HA Bluetooth receiver.
3. Confirm **Use this scale** to fill both addresses. If several scales appear, check when each woke up and inspect its technical details. If unsure, let the observations expire and wake only your scale. Confirm the read connection and continue at step 6.

The proxy can report eight address pairs per scan. For older v0.15.0 firmware use HA Bluetooth discovery.

After each ESP32 restart the node waits for Manager over the encrypted API. It can then tolerate a temporary HA outage. The selected target stays fixed until reboot. Address delivery does not replace pairing or the association key. Existing fixed-address configurations still work.

Moving ESPHome sensors to Manager requires a [separate transfer plan](esphome/README.md#existing-sensor-transfer-m26). Changing address delivery alone leaves sensor ownership unchanged.

<a id="m28"></a>

### Two scales on one proxy (experimental)

Use two previously activated Body Smart WBS13 scales and matching builds of Manager and the proxy firmware. Enable the encrypted API, `address_from_ha`, `allow_key_update` and `store_history`. Connect the first scale as described above. Wait for any profile or screen writes to finish.

1. As an administrator, open **Scale → Connection settings → Find and add a second scale**. Select **Find via proxy** and weigh yourself on the second scale within a minute.
2. Check which scale just woke up. Choose **Add second scale** on that result and confirm **Add scale**. Manager reloads. No further YAML changes are needed.
3. Switch to **Scale 2** and save its own association key to the ESP32. If Bluetooth pairing is needed, start it on this tab. This requires `allow_pairing`.
4. Create local profiles for the second scale and assign a fresh reading to each person. Check the time and weight before confirming. Profiles stay separate across scales.

The first scale retains its entity IDs, history and write capabilities. Each scale has its own key, queue, diagnostics, sensors and history. Recovering undelivered readings after an ESP32 restart requires a configuration that supports `persist_history` with that option enabled.

The ESP32 connects to one scale at a time. A waiting scale has priority on its next advertisement for up to eight seconds. If it stops advertising, wake it again. Two physical scales have yet to be tested together.

#### Managing the second scale

- **Scale 2 → Scale → Connection settings → Manage profiles and screens** accepts a full connection backup of that scale. Verify all initials. For legacy backups without addresses, first map everyone in step 4. Manager checks user IDs and initials. You can skip step 4 if the backup contains both addresses. A mapping alone cannot enable writes.
- **Confirm full backup** saves a copy of any existing draft and loads profiles into HA. This sends nothing to the scale. Later edits under Profiles can replace the whole list on the next weigh-in. Confirm that your backup is current, as the scale cannot verify the full list. Firmware must allow `allow_screens` for screen changes or `allow_settings` for both.
- **Unlink second scale** is in the same settings. Wait until transfers finish. HA keeps profiles, backups and history. The ESP32 keeps the key and Bluetooth pairing. Linking the same address pair restores its mappings. Before editing, check that the settings on the scale have not changed.
- **Replace proxy** on the first scale moves both together. Back up both connections and histories. Keep the old proxy online until Manager checks both queues and the new proxy. Avoid weighing during the switch. Disconnect the old proxy and confirm within two minutes. Configure each scale’s key and pairing separately on the new proxy.

<a id="m29"></a>

### Combined people and history (experimental)

Link profiles from [two scales](#m28) in HA. For source labels, use a Body Composition Card version that supports combined history. This feature has been tested in simulation only.

1. Map users to profiles on both scales. **People** suggests pairs with matching names and nonempty birth dates. Names ignore case and extra whitespace. Accents remain significant. Weight and initials have no effect on matching.
2. Select **Compare**, verify both profiles and confirm **Link**. If several pairs match, choose the correct pair manually. No link is automatic. The combined profile takes its initial personal details from scale 1.
3. **Combined history** shows the original timestamps, source scales and exclusions. Both readings survive a timestamp collision. The latest valid measurement supplies all sensor values together. Scale 1 wins exact ties.
4. **Edit person** saves shared details in HA. For a writable scale, choose **Prepare draft** and review the transfer on its **Scale** tab. Initials and screen settings stay independent. The manager preserves unfinished drafts.

Each linked person gets a set of **Combined** sensors. Users who can access those sensors can see data from both scales. Review their HA permissions. The `scale_number` attribute identifies the source of the latest valid reading. Existing per-scale entities remain available for automations. With `managed: withings`, the card discovers one combined profile in place of its two members. Manual entity selections stay unchanged.

**Unlink** stops combined sensor updates and restores individual discovery. The combined view reads both source histories without copying data. Corrections and exclusions remain with their source after unlinking. HA stores links privately in `withings_local_manager.people`. Use a full HA backup to move installations. Individual scale exports do not include cross-scale links.

### Queue, heart rate and HA-managed profiles

Update Manager first, then the proxy. Drain the ESP32 queue before upgrading or rolling back. For an already linked scale with confirmed profiles, select **Supply scale addresses from HA**. With `managed_members: true` HA also supplies the confirmed user IDs and metric scope. Adding a person requires no firmware rebuild. First-time mapping continues to use `learn_members`.

Before removing a static member list, check that HA owns the personal sensors. Convert any `ignore_timestamp` settings into history exclusions in HA. Editing YAML alone cannot migrate ESPHome sensor history.

**Measurements** and combined history show heart rate per weighing. After a successful transfer and an empty queue, **Scale** shows the latest saved weighing with its original timestamp. It may predate the most recent connection.

- **No heart rate recorded** describes a missing value. The cause is unknown. A separate label shows the profile setting as of today.
- **Heart rate awaiting weight** counts standalone pulse readings. Matching requires the same scale, original profile and UTC second. A pulse alone creates no chart point. HA saves up to 256 most recent pending pulses per profile and includes them in the history backup.
- **Transfer failed** refers to a connection or sync attempt. That attempt cannot establish whether the scale measured heart rate.

Detailed diagnostics count weight conflicts on the proxy and in HA separately. Differences up to 0.05 grams accommodate numeric rounding. Larger differences leave the original reading intact. Body Smart (WBS13) remains the supported model. Discovery of a Withings candidate does not establish model support.

### Detect new users during ordinary weigh-ins

Use matching Manager and proxy builds with `managed_members` or `learn_members`. Wait for the first Manager poll after connecting. Additional users require no YAML edits, firmware rebuilds or five-minute enrollment window.

1. Weigh in under an existing user on the scale. Detection requires a weight and an unfamiliar device user ID. Guests, standalone heart rates and readings older than the start of detection do not trigger offers.
2. In **Profiles**, check the time and weight under **New scale user detected**. Only administrators see offers. Each ID has one offer. Confirming **Ignore** suppresses future offers for that ID. Choose **Suggest ignored users again after their next weigh-in** to resume detection. Each previously ignored person needs to weigh in again.
3. Choose **Create profile** and enter name, birth date, sex and height. Editing the prefilled reference weight preserves the original weight and timestamp in history. Opt in to heart rate and body composition for subsequent readings if desired.
4. If the person already has a profile, choose **Link to existing profile**. Both IDs share history and sensors. Check that they belong to the same person before confirming. Wait for the proxy to confirm the assignment and check another reading.

HA shows one notification per scale for new offers, without personal details. Follow the link to Manager and select the second scale if applicable. Dismissing a notification keeps the offers available. Resolving the last offer clears the notification.

Only the first detected weight and time per ID are retained before assignment. Offers live in proxy RAM until HA saves them and then survive HA restarts. A new local profile gets weight and timestamp sensors. Additional metrics are optional for future readings. Each scale supports up to eight assigned IDs.

Assignment leaves the scale unchanged. Use a full HA backup to retain local links. A profile export alone omits them.

### Manage profiles and screens together

![Profile and screen order editor](docs/profile-en.png)

Open **Profiles** and select **Edit** on the assigned person. Receiving heart rate and body composition in HA does not enable measurements on the scale. On a read-only connection you can edit a detected user's local details and choose which readings to receive. See the takeover instructions above for takeover without a backup.

If Manager already manages the roster for this scale and the proxy permits profile writes (`allow_settings`), you can take over additional detected users.

1. Complete each detected profile. Check initials, birth date, sex, height and reference weight. Initials and screen order are suggestions because weigh-ins do not supply them. Weight stays first. Select and reorder other screens with the arrows. Leave the existing managed profiles unchanged for now.
2. **Save in HA** saves a draft. Review opens once all detected users are ready. To return later choose **Review transfer**. Pending or ignored IDs and multiple IDs sharing one profile block takeover.
3. Check everyone, including people who have not weighed recently. **Anyone missing would be removed from the scale.** The previous Manager backup covers only the previously known roster. If the list is complete, approve the takeover and select **Confirm and send**. The next weigh-in transfers the list. After the display turns off, check the screens during another weigh-in.
4. The original IDs and history remain in place after acknowledgement. Download a new connection backup. Subsequent ordinary screen-only edits enter the queue on save without rewriting personal details.

### Import from Android (experimental)

An administrator can import a draft of Body Smart profiles and screen order from a Withings app Bluetooth capture. Only the HA Manager needs updating.

1. Use your own full Android Bluetooth HCI recording. It must include the profile and screen transfers and both scale acknowledgements. A regular weigh-in may omit these transfers. Turn HCI logging off after capture.
2. Select the intended scale and open **Backups → Import from Android → Choose Bluetooth log**. Select `btsnoop_hci.log`, `btsnoop_hci.log.last` (up to 64 MiB each) or a standard Android bugreport ZIP (up to 512 MiB) containing these files. If ZIP decompression is unavailable, choose the log directly.
3. Select a transfer by time, newest complete transfer first, then **Compare with HA**. Check the source, names, initials, birth dates, sex, height, reference weight and screen order. Birth dates use the HA time zone. Older transfers may contain outdated details.
4. Select only the people to add or update and choose **Save to draft**. HA automatically backs up the previous draft and keeps everyone else unchanged. Reviews expire after ten minutes, a reconnection or a draft change.

Import preserves known local profile IDs and leaves reading assignments, history and the scale untouched. Confirm measurement assignments separately for new users. A capture cannot replace a full connection backup. Check the complete current roster and mappings before manually sending any profiles.

The browser reads the file locally. Only the selected transfer time, scale identification and necessary profile and screen fields go to HA for comparison. The full log or ZIP may contain sensitive data from other devices. Keep it private and out of `www`. The reader supports known WBS13 screens on firmware 1311. Incomplete transfers and unknown screens are rejected.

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

1. On a working full connection, finish pending edits and open **Scale → Connection settings → Connection backup** and download the file. It contains device IDs, profiles, screens and archived members. Export measurements separately. A profile export or read-only mapping cannot reconstruct the full device list.
2. On the new installation load a trusted connection backup for this scale in **Connection**. Generate the ESP32 YAML with the verified addresses. This path uses `wlm_access` and `api_encryption_key` without the node prefix. Start with read access. Enable pairing for an unpaired proxy. Install, select the node, confirm the scale and check the profile count. Enter the key and pair as above.
3. For an existing link open **Scale → Connection settings → Replace proxy**. Wait for an empty queue, check the replacement, then disconnect the original and confirm within two minutes. Keep it disconnected. Review manual entity references after replacement.
4. Only enable `allow_screens` or `allow_settings` after reviewing **every** member. The scale accepts the entire screen list or all profiles followed by all screens. HA compares against its last confirmed list. It cannot read the full current list. Changes from another app can be overwritten.

**Save** can queue a permitted change until the next recognized weigh-in. A later save may replace a waiting change. **Save in HA** keeps a local draft. For deletions, imports and restores, review the list under **Scale** and confirm sending separately. Cancel outstanding jobs while connected before switching apps or removing the manager.

After a dropped screen transfer the proxy can retry on the next recognized reading. An uncertain profile write requires review. If profiles were acknowledged, only screens are retried. Check the physical display after delivery.

![Profile editor with synthetic data](docs/profile-en.png)

## Recovery and privacy

- **Backups** keeps 20 automatic and up to 10 manual snapshots. The separate pre-write copy is replaced at the next profile write. Restore replaces the whole local draft after saving the current one. History stays intact.
- **Scale** shows the last successful transfer, queued readings and Bluetooth signal. Open **Detailed diagnostics** for counters and previous failures. A missed advertisement may leave no error. Check distance, phone connections and profile confirmation first. If readings remain queued, check HA connectivity before pairing again. The first-connection queue lives in RAM and loses unacknowledged data on reboot. [Flash storage and limits](esphome/README.md#measurement-queue).
- Prefer HTTPS. Local HTTP requires consent on each attempt. A modified HTTP page could capture the key even though the browser encrypts it. HA briefly processes the key in memory and excludes it from manager exports. Keep an independent safe copy for changes to addresses or the ESPHome API key. [Key storage](esphome/README.md#managed-association-key).
- Exports and HA stores contain private data. Limit entity access and protect backups. Removing the integration leaves local data in place. To erase it, drain the queue, remove the integration, stop HA and remove the relevant `.storage/withings_local_manager` files (including `.bridge`, `.previous_bridge` and `.history`) and any legacy `withings_local_manager_history.json` or bootstrap file. Exports, Recorder, device storage and system backups remain separate.

## Development

Open feature pull requests into `develop`. A merge into `main` triggers CI and produces downloadable packages. See [Development and releases](CONTRIBUTING.md) for the checks, version tags and manual publication steps.

Run `python -m unittest discover -s tests`, then the [project checks](.github/workflows/checks.yml). With Python Playwright and Chromium installed, run `python tests/panel_smoke.py` and regenerate fictional previews with `python tests/preview.py`. The optional `tests/ha_smoke.py` exercises HA Core 2026.12.3 with temporary storage. See [ESPHome checks](esphome/README.md#development) for C++ tests and build instructions.

Independent community project, unaffiliated with Withings. The public configuration still needs end-to-end testing on physical hardware.
