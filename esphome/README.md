# Optional ESPHome bridge

This external component owns pairing requests, a short-lived PIN and a single settings transaction. It requires an adapted BLE host for an already provisioned WBS13. The BLE host, device association material and backup converter are installation-specific and are **not included**. A stock Bluetooth proxy or unmodified WPP component cannot perform these operations. The reference deployment uses firmware 1311.

## ESPHome 2026.12

Copy the `withings_manager` directory under the node's local `components/` directory. Merge these keys with the existing encrypted API. Generate a unique 32-byte random value as 64 lowercase hex characters for `wlm_access`. Keep both secrets out of version control.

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

- Bind `pair` to the host's pairing action. On a passkey request call `request_pin()`, wait for `pin() >= 0` within the BLE timeout, submit it via the normal BLE client and call `clear_pin()`. Finish with `paired(success)` after the setup response. Do not log PINs, payloads or credentials.
- During an authenticated normal sync to the configured scale, call `job.start(millis(), supported, known_user)` only after verifying firmware, installed state and a measurement from a mapped user. If true, send `job.packet()` through the host's existing transport. After the whole packet is sent, advance via `job.advance_chunk()` while the group continues.
- Wait for a matching device acknowledgement per group. Call `job.acknowledge(cmd, payload)`. Continue to the next packet only on success while `job.sending()` remains true. Call `job.dropped()` on every failure, timeout or disconnect. A partial write is uncertain. Never replay it automatically.
- The API returns `ticket|status|pairing` or a refusal. A queued job expires in 180 seconds and may be cancelled before it starts. Only complete screen settings (1292) or users (269) followed by screens are allowed. The adapter must supply session and device checks independently of packet validation.

## Home Assistant binding

Use a verified backup from the same device. The private file `/config/withings_local_manager_bootstrap.json` contains `node` (ESPHome node name), `access` (the same management secret) and `base`. In `base`, supply `profiles` in the manager export format and `users` as the original complete device user records in the same order. Preserve all device IDs and unknown fields. Verify the initials, ordering and encoded packet groups against a known good backup before enabling writes. Never invent device records from a panel export.

Load the integration once. The binding is stored separately in `.storage/withings_local_manager.bridge`. The initial list populates only an empty manager with no backups. Verify the panel and remove the temporary bootstrap file. Protect the private store, ESPHome builds and backups. HA private storage does not encrypt these files.

After a lost acknowledgement, check the device and recover a verified baseline before further writes. An administrator can stop Core, preserve both stores securely, move the bridge store aside and rebind with a verified current backup. Rebinding preserves the local draft. Do not clear an uncertain transaction just to retry it.
