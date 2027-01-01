# Body Smart for ESPHome

The experimental `body_smart` component implements BLE transport, pairing and measurement sync for a previously activated WBS13. Its companion `withings_manager` handles panel requests, the temporary PIN and one settings transaction. Both components are original [MIT-licensed source](../LICENSE). No external WPP implementation is built into this example. ESPHome and its dependencies retain their respective licenses, including [GPLv3 for ESPHome's runtime](https://github.com/esphome/esphome/blob/dev/LICENSE). This repository distributes source only.

**Compatibility** — The reference is an activated WBS13 running firmware 1311. The build targets a dedicated NodeMCU-32S, ESPHome 2026.12.2 and ESP-IDF 5.5.6. ESPHome warns about the explicit framework version. Both wizard configurations were compiled with this pin. A private installation was used for scale trials. End-to-end testing of a clean public installation is pending.

## First connection

Already running an encrypted ESPHome Bluetooth proxy? Use the [proxy package](../README.md#adding-a-scale-to-an-existing-bluetooth-proxy) for read access. Keep the existing API key and node settings. The standalone example below is for a separate ESP32.

### Two scales on one ESP32 (experimental)

Use [the Manager setup steps](../README.md#m28) with a single BLE client, encrypted API and `address_from_ha: true`, `allow_key_update: true`, `store_history: true`. Keep one `body_smart` instance in YAML. The firmware creates a second target internally. Fixed-address nodes remain single-scale. Manager supplies each pair of addresses after boot.

The original target keeps the existing API and storage. The second target accepts only requests scoped to its two addresses and learns local profile mappings. It has a separate measurement queue and acknowledgements. When persistence is enabled, the second queue has its own flash namespace. The two targets share one BLE connection and take turns on fresh advertisements. Simulations cover simultaneous wakeups, replay and matching user IDs and timestamps. Testing with two physical scales is pending.

The second target starts in learning mode. After a confirmed full connection backup, Manager requests the write permissions compiled into the node using the scoped `manage` operation. The scoped `rights` query reports the upper limit. While the second target has a pending write, sample, pairing, active connection or undelivered measurements, `unlink` cannot release it. Successful unlinking recreates only the secondary session and leaves pairing, keys and historical stores intact. A replacement node must support both targets and the required management permissions.

### Existing sensor transfer (M26)

This is an opt-in maintenance operation for an existing full Manager link with a verified roster and weight bindings. Skip it on new installs. It changes the entity platform, device attachment and unique ID. The entity ID and registry entry ID stay stable. Check device-based automations separately. Rehearse on a copy of HA before proceeding.

1. Back up HA including Recorder, the previous firmware and YAML. Drain the queue and finish all pending settings changes. Save a private forward and reverse plan for the exact registry. See [migration.py](../custom_components/withings_local_manager/migration.py) for the fields and checks. Each sensor needs an explicit profile and metric. Never infer ownership from order or a display name.
2. Unload the ESPHome entry for this node and Manager. Keep the registry entries. Install firmware that no longer advertises the transferred sensors. Put the verified import plan at `config/withings_local_manager_migration.json` alongside the original `withings_local_manager_history.json` mapping. Load Manager first, then re-enable the node.
3. Check all entity IDs, units, statistics and a new reading. Profiles without a stored Manager reading can initially show unknown. Move the plan and old weight mapping out of the config directory to private backup storage before changing profiles.
4. To reverse the transfer with an unchanged roster, unload both entries, restore the original mapping, use the same plan with direction `restore` and load Manager. Restore the old firmware before re-enabling the ESPHome entry. If the registry or roster has diverged, use the pre-transfer backup.

The plan is private administrative data. Never commit it, edit HA registry files directly or remove the ESPHome integration to force a transfer.

### Standalone node setup

Follow the [HA setup guide](../README.md#connect-an-existing-scale-without-a-backup) to generate a YAML file for your device. For manual setup copy [first-reading.example.yaml](first-reading.example.yaml) and the `components` directory together. The example uses a dedicated node named `body-smart-start`. It allows manual pairing and key entry, learns mappings in HA and disables profile and screen writes.

Set these entries in ESPHome's private `secrets.yaml`.

| Entry | Value |
| --- | --- |
| `wifi_ssid` and `wifi_password` | The local network credentials. |
| `scale_ble_address` | The verified Bluetooth address. With addresses supplied by HA, the wizard uses a zero placeholder. |
| `scale_device_address` | Only when the internal address differs. Uncomment `device_address` in the sample in this case. |
| `body_smart_start_wlm_access` | A unique 64-character lowercase hex manager code. |
| `body_smart_start_api_encryption_key` | A unique 32-byte ESPHome API key in Base64. |

To generate the last two values locally in that order, run the following in a private terminal. Paste the values into the corresponding entries. Do not share the output.

```sh
python -c "import secrets,base64; print(secrets.token_hex(32)); print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

For the versioned [external components](https://esphome.io/components/external_components/) replace the entire local source block with the following after the tag has been published.

```yaml
external_components:
  - source:
      type: git
      url: https://github.com/rkotulan/ha-withings-local-manager.git
      ref: v0.16.0
      path: esphome/components
    refresh: never
    components: [withings_manager, body_smart]
```

## Managed association key

Use matching 0.16.0 components and manager. For an existing installation, keep the BLE address, verified identity, manager access code, pairing and member settings. Add `allow_key_update: true` to the existing `body_smart` block and set a static [ESPHome API encryption key](https://esphome.io/components/api/). Omit `association_key` to avoid compiling the scale key. Leaving it in the YAML retains a fallback in the firmware. Key updates are opt-in and unavailable on inspection nodes.

After one firmware installation, link the encrypted node, then open **Scale → Association key** as an HA administrator. Prefer HTTPS. On trusted local HTTP, review the warning and opt in before entering the key. Enter the existing scale key before pairing a new proxy. This saves to the ESP32 only. Use a new measurement to confirm that the scale recognizes the credential. The manager never reads the key back. Wait for pairing, sampling and settings transfers to finish first. On a timeout, check the status before trying again.

- The browser uses a one-use RSA-OAEP public key. The 60-second offer belongs to one admin connection and target. HA briefly handles plaintext in memory. The credential is excluded from the manager's persisted data and exports.
- [Web Crypto](https://developer.mozilla.org/en-US/docs/Web/API/Crypto/subtle) is used in secure contexts. On HTTP without SubtleCrypto, the panel uses bundled [Forge](https://github.com/digitalbazaar/forge) with an explicit OAEP seed from [getRandomValues](https://developer.mozilla.org/en-US/docs/Web/API/Crypto/getRandomValues). It never falls back to sending an unencrypted key. HTTP cannot prevent page or public key substitution. No CDN is used. To reproduce the bundled helper, run `npm ci` and `npm run build` in `tools/http-key`. The BSD license is included in the panel.
- The proxy receives an AES-256-GCM record bound to the configured Bluetooth and internal addresses. The wrapping key is derived from the node API key with HKDF-SHA256. Use a unique random API key per node. The same record is committed to NVS and read back before switching the active key. A bad record is never activated. Correct a typo by submitting the known working key again.
- Re-enter the key after changing the API key or addresses. Keep an independent safe copy. The compiled wrapping key means this does not protect against full firmware extraction. It does not enable [device-wide NVS encryption](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/storage/nvs_flash.html) or change flash partitions.
- For host testing build `tests/key_store/test_key_store.cpp` with C++17, `-Itests/key_store` and Mbed TLS 3.x (`mbedcrypto`). Pass that executable as the second argument to `tests/ha_smoke.py`, after the Body Smart test executable. The integration sends two synthetic records to the production reader with in-memory NVS. A physical power cycle still needs hardware testing.

## Static members and optional writes

The client uses a BLE tracker listener before the client. Leave `auto_connect: false`. Pairing accepts setup advertisements only at the configured BLE address. Regular connections require an existing bond plus a matching address or an explicitly configured internal identity. The same client validates the exact queued settings frame before transmission.

1. Copy [body-smart.example.yaml](body-smart.example.yaml) and both directories under `components/` together. Use a dedicated ESP32 BLE client and one manager for a single scale. The example uses ESPHome 2026.12.2, ESP-IDF 5.5.6 and NodeMCU-32S. A regular Bluetooth proxy alone cannot run the scale protocol.
2. Provide the Wi-Fi credentials, ESPHome API encryption key, a randomly generated 64-character lowercase hex `wlm_access`, `scale_ble_address`, numeric user IDs and, for compiled-key mode only, the existing 32-character `scale_association_key` via ESPHome secrets. If the scale reports a different internal address, supply its verified `device_address` under `body_smart`. Do not guess IDs. No password collection, key retrieval or factory activation is provided.
3. Configure one to eight distinct device user IDs. Only weight is mandatory. The latest complete reading per mapped user is published after list termination. Missing metrics become unknown. Unassigned and ambiguous records are ignored. `measured_at` is UTC text. Optional `ignore_timestamp` excludes one UTC epoch second for a single member. The last timestamp is held in RAM. Reboots can republish a reading. The component does not import historical points into the HA recorder.
4. Leave all three permissions off for a read-only trial. A normal weigh-in requires a stored bond and the existing association key. If the bond needs renewal, build with `allow_pairing: true`. Start pairing in HA, then wake the already activated scale in pairing mode. Enter its six-digit PIN in the panel. You can cancel while waiting for the PIN. The request expires after 90 seconds at most. Do not factory reset.
5. To test screen order alone, set `allow_screens: true` and keep `allow_settings: false`. For complete profile replacement set `allow_settings: true`, which also authorizes screen edits. Pairing is independent. Rebuild and install firmware to change permissions. A screen edit sends the complete list of screens. A profile edit sends all users followed by all screens. Acknowledgement of the first group alone cannot complete a profile transfer.
6. Review all users and their screens in HA. The single-use preview expires after two minutes. After approval, the manager waits for a new mapped reading without a deadline. The legacy `queue` operation expires after three minutes. The proxy checks for a measurement with a UTC timestamp after confirmation and no later than its own clock. Sync the ESPHome clock from HA. Missing installation state or firmware other than 1311 blocks writes. There is no live profile readback.

The public sample creates new example entities. It does not migrate an existing proxy's entity IDs, custom dashboards or history. A shared node running Bluetooth Proxy with three active connection slots needs `esp32_ble.max_connections: 4` to leave a slot for the scale. Keep credentials, captures, compiled images and household data private.

## Optional takeover after learning (experimental)

For an activated WBS13 with a known key, the setup wizard can generate `learn_members: true` with `allow_takeover: true`. This option defaults to false. It requires `address_from_ha: true`, managed key storage and an encrypted API. Leave `allow_settings`, `allow_screens` and `persist_history` off in learning mode. The Manager must establish the member routes and request activation before sending a reviewed roster. Keep the opt-in enabled after commissioning so Manager can resume management after a reboot. See [the takeover steps](../README.md#take-over-without-a-backup-experimental) before replacing any users.

## Measurement queue

### Passive user detection

Once the Manager has checked the target and synchronized known routes, `discover_users` enables observation on that scale. Its payload is the original ten-digit UTC start time in seconds. Only dynamic modes accept the request. Older proxies return `rejected` and manual enrollment remains available. A compatible Manager polls every 20 seconds.

The response contains up to eight `[user_id, utc_seconds, kg]` rows, one per unknown ID. The separate volatile buffer excludes guests, invalid IDs, pulse-only samples and the active manual enrollment window. No composition fields enter the buffer. HA saves offers privately before echoing the exact page to `discover_ack`. A stale ACK leaves the buffer intact. Neither operation starts BLE or writes scale settings. Only an administrator’s confirmed assignment can add the ID to `history_members`. A busy measurement queue may delay the routing change until the next poll.

### Managed profiles and measurement delivery

Install the matching Manager first. With an existing confirmed roster use `managed_members: true` instead of `members`, along with `store_history: true`, `allow_key_update: true` and `address_from_ha: true`. Keep the BLE client idle with the zero address. The primary proxy advertises `managed` in the info response and waits for a roster. Enrollment still advertises `learn` and keeps its existing write restrictions. A second scale keeps its own routing table.

A standalone pulse uses the usual history row with a null weight and only index 5 populated in the metric array. The sender preserves page contents until an exact acknowledgement. Flash snapshots with standalone pulses use WLM2, with the same row size as WLM1. The proxy reads both formats and writes WLM1 whenever all rows have weights. Drain the queue before downgrading. Older Managers cannot consume a standalone pulse page.

The WBS13 driver uses the model descriptor in `components/withings_manager/models.h`. The Manager registry is in `custom_components/withings_local_manager/const.py`. Adding a driver requires its own identity checks, decoding fixtures, field mapping, separate firmware compatibility checks and physical validation before enabling any writes. Discovery alone must never authorize a model.

The proxy merges missing metrics for the same scale, user and original second. Conflicting weights never merge. A metric without weight can complete a queued weighing but cannot create one. While HA is saving a page, retries return the exact same payload. Its acknowledgement releases only unchanged rows. Updated rows remain queued and are included in the flash snapshot when persistence is enabled. HA merges them into the original weighing. Missing heart rate alone does not trigger a BLE retry.

Link the manager before enabling `store_history`. HA polls and acknowledges saved pages. A full queue of 256 measurements can block further syncs. Without `persist_history` pending measurements live in RAM. For static members you can opt into both settings to recover the queue after a reboot. IDs and pending readings in flash are personal data and have no additional encryption. Learning mode requires persistence off. Wait for HA to confirm the mappings after reboot.

For older installations with existing weight entities, map the weight entity ID to the local profile ID in `/config/withings_local_manager_history.json` and reload the integration. A minimal example is `{"sensor.example_weight":"0123456789abcdef0123456789abcdef"}`. Use the actual ID from the private profile export. This is separate from numeric device user IDs. Omit the file for new HA-managed sensors. The manager stores history independently of Recorder. The viewer needs read access to the weight entity.

If notification setup fails before a transfer, the client can reconnect once after 1.5 seconds if the bonded scale advertises again. A sleeping scale may require a new weigh-in. Check the last failure time and last success separately. Neither queue option grants write access.

## Development

The protocol implementation uses independent observations and published [WBS13 protocol notes](https://github.com/pierosavi/withings-local/blob/main/docs/protocol.md), [Body Smart session observations](https://github.com/pierosavi/withings-local/blob/main/docs/recon.md) and [WPP field descriptions](https://github.com/totruok/openwithings/blob/main/docs/protocol.md). The BLE client relies on ESPHome and ESP-IDF. The session tests supply a simulated identity proof and simulated acknowledgements.

With ESPHome installed run `python tests/check_esphome.py` to validate both sample configurations using temporary settings. From the repository root run `g++ -std=c++17 tests/test_body_smart.cpp -o /tmp/test_body_smart && /tmp/test_body_smart`. Use `esphome compile esphome/body-smart.example.yaml` with private test secrets to verify the ESP32 build. No firmware upload is necessary.

## Manager API for other BLE hosts

This shorter snippet is only for developers implementing their own BLE host. For the included client use the full example above. Merge the action into the existing encrypted API.

```yaml
external_components:
  - source:
      type: local
      path: components
    components: [withings_manager]

withings_manager:
  id: wlm
  access: !secret wlm_access

api:
  encryption:
    key: !secret api_encryption_key
  actions:
    - action: wlm_control
      supports_response: only
      variables:
        access_code: string
        operation: string
        ticket: string
        payload_hex: string
      then:
        - api.respond:
            data: !lambda |-
              root["result"] = id(wlm).call(access_code, operation, ticket, payload_hex);
```

## BLE host contract

- Opt in to the required permissions on the manager. Bind both `pair` and `abort_pair` before enabling pairing. On a passkey request require `request_pin()` to succeed, wait for `pin() >= 0` within the BLE timeout, submit it via the BLE client and call `clear_pin()`. Finish with `paired(success)` after the setup response. Do not log PINs, payloads or credentials.
- During an authenticated normal sync to the configured scale, call `job.start(millis(), supported, known_user)` only after verifying firmware, installed state and a measurement from a mapped user. If true, send `job.packet()` through the host's existing transport. After the whole packet is sent, advance via `job.advance_chunk()` while the group continues.
- Wait for a matching device acknowledgement per group. Call `job.acknowledge(cmd, payload)`. Continue to the next packet only on success while `job.sending()` remains true. Call `job.refused()` for an explicit command error and `job.dropped()` on close. Use `job.fresh(measured_utc, current_utc, millis())` for each new mapped measurement. The host supplies session and device checks independently of packet validation.
- The API returns `ticket|status|pairing` or a refusal. Both `status_v3` and `status_v2` append pairing permission (0 or 1) and write permission (`none`, `screens` or `profiles`). Hosts supporting neither query appear read-only. Legacy `queue` allows complete screen settings (1292) or users (269) followed by screens, expires after 180 seconds and never retries.
- v3 and v4 support the `screens` operation. Its payload is the last observed ticket, a pipe and the complete 1292 payload in hex. The proxy checks the ticket before replacing a waiting list. HA stores the approved snapshot before submission and checks it every 20 seconds while pending. A proxy reboot clears RAM, so HA resubmits the screen snapshot to an idle proxy. Disconnects during delivery move the job to `retry` until a fresh mapped reading. A matching ACK clears the queue. An explicit error stops retries. Cancel while waiting before removing HA, as an online proxy can deliver a queued list independently.
- The manager implements `status_v4` with the same fields as v3. Its `profiles` operation requires profile permission, a matching prior ticket followed by a pipe, and both groups in hex. The proxy refuses replacement while a roster is queued. A disconnect before the first acknowledgement requires explicit review in HA. After the 269 acknowledgement the proxy can only retry the 1292 group. HA records the first acknowledgement if observed, so a later reboot can resume with manual screen review. A complete `ack` requires both groups.

## Home Assistant binding

Use a verified backup from the same device. The private file `/config/withings_local_manager_bootstrap.json` contains `node` (ESPHome node name), `access` (the same management secret) and `base`. In `base`, supply `profiles` in the manager export format and `users` as the original complete device user records in the same order. Preserve all device IDs and unknown fields. Verify the initials, ordering and encoded packet groups against a known good backup before enabling writes. Never invent device records from a panel export.

Load the integration once. The binding is stored separately in `.storage/withings_local_manager.bridge`. The initial list populates only an empty manager with no backups. Verify the panel and remove the temporary bootstrap file. Protect the private store, ESPHome builds and backups. HA private storage does not encrypt these files.

If the manager loses the outcome of a profile transfer, check the scale before reviewing the original list in the panel. Only repeat that list if it still matches your intent. For an unrelated ticket or an uncertain legacy transaction, recover a verified baseline before further writes. An administrator can stop Core, preserve both stores securely, move the bridge store aside and rebind with a verified current backup. Rebinding preserves the local draft. Do not clear an uncertain transaction just to retry it.
