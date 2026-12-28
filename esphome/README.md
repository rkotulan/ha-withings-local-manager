# Body Smart for ESPHome

The experimental `body_smart` component implements BLE transport, pairing and measurement sync for a previously activated WBS13. Its companion `withings_manager` handles panel requests, the temporary PIN and one settings transaction. Both components are original [MIT-licensed source](../LICENSE). No external WPP implementation is built into this example. ESPHome and its dependencies retain their respective licenses, including [GPLv3 for ESPHome's runtime](https://github.com/esphome/esphome/blob/dev/LICENSE). This repository distributes source only.

**Validation level** — simulated sessions and an ESP32 build. A private variant completed measurement sync and a screen reorder on an already bonded WBS13 running firmware 1311. M6 profile writes, interrupted transfers and physical pairing still need hardware testing. Leave a working installation in place until you have a rollback plan.

See the [BLE and WPP protocol notes](protocol.md) for the read sequence, retry limits, diagnostic messages and hardware test plan.

## Managed association key (M23)

Use matching 0.15.0 components and manager. For an existing installation, keep the BLE address, verified identity, manager access code, pairing and member settings. Add `allow_key_update: true` to the existing `body_smart` block and set a static [ESPHome API encryption key](https://esphome.io/components/api/). Omit `association_key` to avoid compiling the scale key. Leaving it in the YAML retains a fallback in the firmware. Key updates are opt-in and unavailable on inspection nodes.

After one firmware installation, link the encrypted node, then open **Scale → Association key** as an HA administrator. Prefer HTTPS. On trusted local HTTP, review the warning and opt in before entering the key. Enter the existing scale key before pairing a new proxy. This saves to the ESP32 only. Use a new measurement to confirm that the scale recognizes the credential. The manager never reads the key back. Wait for pairing, sampling and settings transfers to finish first. On a timeout, check the status before trying again.

- The browser uses a one-use RSA-OAEP public key. The 60-second offer belongs to one admin connection and target. HA briefly handles plaintext in memory. The credential is excluded from the manager's persisted data and exports.
- [Web Crypto](https://developer.mozilla.org/en-US/docs/Web/API/Crypto/subtle) is used in secure contexts. On HTTP without SubtleCrypto, the panel uses bundled [Forge](https://github.com/digitalbazaar/forge) with an explicit OAEP seed from [getRandomValues](https://developer.mozilla.org/en-US/docs/Web/API/Crypto/getRandomValues). It never falls back to sending an unencrypted key. HTTP cannot prevent page or public key substitution. No CDN is used. To reproduce the bundled helper, run `npm ci` and `npm run build` in `tools/http-key`. The BSD license is included in the panel.
- The proxy receives an AES-256-GCM record bound to the configured Bluetooth and internal addresses. The wrapping key is derived from the node API key with HKDF-SHA256. Use a unique random API key per node. The same record is committed to NVS and read back before switching the active key. A bad record is never activated. Correct a typo by submitting the known working key again.
- Re-enter the key after changing the API key or addresses. Keep an independent safe copy. The compiled wrapping key means this does not protect against full firmware extraction. It does not enable [device-wide NVS encryption](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/storage/nvs_flash.html) or change flash partitions.
- For host testing build `tests/key_store/test_key_store.cpp` with C++17, `-Itests/key_store` and Mbed TLS 3.x (`mbedcrypto`). Pass that executable as the second argument to `tests/ha_smoke.py`, after the Body Smart test executable. The integration sends two synthetic records to the production reader with in-memory NVS. A physical power cycle still needs hardware testing.

## Trial configuration

You can generate a dedicated node from **Withings Local → Connection**. For a manually maintained configuration, the following source replaces the local block after the release tag exists. Keep both components at the same version. The local example below works before publication.

For an activated scale without a profile backup, use [M13 local mapping](protocol.md#m13-local-mapping). The generated YAML names its private entries after the node. Omit static members, flash persistence and all settings permissions. Use a new dedicated ESP32. A mapping backup cannot be used to overwrite users on the scale.

M12 also offers a [separate installation check](protocol.md#installation-check) for a spare ESP32 and test scale. Use the inspection YAML from the panel. Keep `auto_connect: false`. With `inspect_only: true`, omit the association key, members, write permissions, pairing completion and history. Normal scale use still requires the credentials below.

```yaml
external_components:
  - source:
      type: git
      url: https://github.com/rkotulan/ha-withings-local-manager.git
      ref: v0.15.0
      path: esphome/components
    refresh: never
    components: [withings_manager, body_smart]
```

M11 uses a BLE tracker listener before the client. Leave `auto_connect: false`. Pairing accepts setup advertisements only at the configured BLE address. Regular connections require an existing bond plus a matching address or an explicitly configured internal identity. The same client validates the exact queued settings frame before transmission. The optional local presentation adapter for an existing household is separate from this client.

1. Copy [body-smart.example.yaml](body-smart.example.yaml) and both directories under `components/` together. Use a dedicated ESP32 BLE client and one manager for a single scale. The example uses ESPHome 2026.12.2, ESP-IDF 5.5.6 and NodeMCU-32S. A regular Bluetooth proxy alone cannot run the scale protocol.
2. Provide the Wi-Fi credentials, ESPHome API encryption key, a randomly generated 64-character lowercase hex `wlm_access`, `scale_ble_address`, numeric user IDs and, for compiled-key mode only, the existing 32-character `scale_association_key` via ESPHome secrets. If the scale reports a different internal address, supply its verified `device_address` under `body_smart`. Do not guess IDs. No password collection, key retrieval or factory activation is provided.
3. Configure one to eight distinct device user IDs. Only weight is mandatory. The latest complete reading per mapped user is published after list termination. Missing metrics become unknown. Unassigned and ambiguous records are ignored. `measured_at` is UTC text. Optional `ignore_timestamp` excludes one UTC epoch second for a single member. The last timestamp is held in RAM. Reboots can republish a reading. The component does not import historical points into the HA recorder.
4. Leave all three permissions off for a read-only trial. A normal weigh-in requires a stored bond and the existing association key. If the bond needs renewal, build with `allow_pairing: true`. Start pairing in HA, then wake the already activated scale in pairing mode. Enter its six-digit PIN in the panel. You can cancel while waiting for the PIN. The request expires after 90 seconds at most. Do not factory reset.
5. To test screen order alone, set `allow_screens: true` and keep `allow_settings: false`. For complete profile replacement set `allow_settings: true`, which also authorizes screen edits. Pairing is independent. Rebuild and install firmware to change permissions. A screen edit sends the complete list of screens. A profile edit sends all users followed by all screens. Acknowledgement of the first group alone cannot complete a profile transfer.
6. Review all users and their screens in HA. The single-use preview expires after two minutes. After approval, M6 waits for a new mapped reading without a deadline. The legacy `queue` operation expires after three minutes. The proxy checks for a measurement with a UTC timestamp after confirmation and no later than its own clock. Sync the ESPHome clock from HA. Missing installation state or firmware other than 1311 blocks writes. There is no live profile readback.

The public sample creates new example entities. It does not migrate an existing proxy's entity IDs, custom dashboards or history. A shared node running Bluetooth Proxy with three active connection slots needs `esp32_ble.max_connections: 4` to leave a slot for the scale. Keep credentials, captures, compiled images and household data private.

## Optional measurement queue on M7 and M8

Link the manager first and follow the [history setup](../README.md#measurement-history-on-m7-and-m8). Enabling `store_history` requires a working receiver. An undrained queue can block new syncs after 256 records. The queue is volatile unless you enable M8 [flash recovery](protocol.md#queue-storage-and-recovery). Neither option grants permission to pair or change settings. The existing latest-value entities and Recorder continue to work as before.

## Development

The protocol implementation uses independent observations and published [WBS13 protocol notes](https://github.com/pierosavi/withings-local/blob/main/docs/protocol.md), [Body Smart session observations](https://github.com/pierosavi/withings-local/blob/main/docs/recon.md) and [WPP field descriptions](https://github.com/totruok/openwithings/blob/main/docs/protocol.md). The BLE client relies on ESPHome and ESP-IDF. The session tests supply a simulated identity proof and simulated acknowledgements.

From the repository root run `g++ -std=c++17 tests/test_body_smart.cpp -o /tmp/test_body_smart && /tmp/test_body_smart`. Use `esphome compile esphome/body-smart.example.yaml` with private test secrets to verify the ESP32 build. No firmware upload is necessary.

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
- M6 implements `status_v4` with the same fields as v3. Its `profiles` operation requires profile permission, a matching prior ticket followed by a pipe, and both groups in hex. The proxy refuses replacement while a roster is queued. A disconnect before the first acknowledgement requires explicit review in HA. After the 269 acknowledgement the proxy can only retry the 1292 group. HA records the first acknowledgement if observed, so a later reboot can resume with manual screen review. A complete `ack` requires both groups.

## Home Assistant binding

Use a verified backup from the same device. The private file `/config/withings_local_manager_bootstrap.json` contains `node` (ESPHome node name), `access` (the same management secret) and `base`. In `base`, supply `profiles` in the manager export format and `users` as the original complete device user records in the same order. Preserve all device IDs and unknown fields. Verify the initials, ordering and encoded packet groups against a known good backup before enabling writes. Never invent device records from a panel export.

Load the integration once. The binding is stored separately in `.storage/withings_local_manager.bridge`. The initial list populates only an empty manager with no backups. Verify the panel and remove the temporary bootstrap file. Protect the private store, ESPHome builds and backups. HA private storage does not encrypt these files.

If M6 loses the outcome of a profile transfer, check the scale before reviewing the original list in the panel. Only repeat that list if it still matches your intent. For an unrelated ticket or an uncertain legacy transaction, recover a verified baseline before further writes. An administrator can stop Core, preserve both stores securely, move the bridge store aside and rebind with a verified current backup. Rebinding preserves the local draft. Do not clear an uncertain transaction just to retry it.
