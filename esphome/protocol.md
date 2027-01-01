# Body Smart measurement sync

These notes describe the experimental ESPHome client for an activated WBS13. The Android comparison concerns behavior observed in Withings 26.50.1. Firmware and app versions may differ. The timing limits below are choices for this ESP32 client.

## M13 local mapping

An activated scale still needs its own association key. A dedicated `learn_members: true` build advertises `learn` in the last field of `info` instead of compiled IDs. The manager accepts it only on a read-only mapping link. This mode requires RAM history and excludes static members, flash recovery, installation inspection and settings writes. Before the first mapping, the node waits for an explicit sample request or manual pairing. After restart HA restores the confirmed routing table.

The admin selects a draft. HA sends `learn_start` with a one-time ticket, the ten-digit UTC second and one detail flag. For five minutes the proxy may retain one new measurement in RAM from a complete authenticated batch. It filters extras for weight-only drafts and rejects ambiguous, guest and known readings. Only the matching ticket can request the sample or cancel. The browser receives weight and time for review. Confirmation rechecks the draft revision, connection, ticket, measurement and uniqueness, then saves the mapping and first row together. The next sync can recover an interrupted merge into the normal ledger. Nothing is assigned by matching a person's reference weight.

## Installation check

M12 has a separate `inspect_only: true` build for a test WBS13. Its manager accepts only `inspect_start`, `inspect_status`, `inspect_pin` and `inspect_stop` with the configured BLE address as the ticket. An ordinary node rejects all four. This path uses the encrypted ESPHome connection without creating a household link. Only start can request a BLE connection. The explicit pairing step may store a bond.

The transport allows only the initial WPP probe (257). The session ends on its first response, without completing setup or syncing the scale. On firmware 1311 the decoder checks the configured identity and requires a single one-byte field 300. Values 0 and 1 report installed and factory state respectively. A request for authentication leaves installation state unknown. The probe does not establish ownership, key availability or access to readings.

Run the C++ tests in `tests/test_body_smart.cpp` with assertions enabled. The optional `--inspection FILE EXPECTED` mode feeds a synthetic probe body for the fixed test address through the same stream decoder at every split point. Use only synthetic inputs. The local emulator exercised both states with and without the optional field, in compact and colon-separated address formats, plus mismatches. It supplied synthetic device identifiers to the firmware serializer. No radio, physical device, real activation or service call was involved.

The [Body Smart installation guide](https://support.withings.com/hc/en-us/articles/14106532860689-Body-Smart-Installation-Process) describes Bluetooth as a connection option. The [partner SDK setup](https://developer.withings.com/sdk/v2/tree/overview/device-setup/) uses an account on Withings servers and does not list WBS13. Neither documents offline key provisioning for this model. Demonstrating account-free activation would require a new device on stock firmware, an authorized enrollment method and new measurements on two later, separate wake-ups.

## One weigh-in

M11 exposes an authenticated, read-only `info` request for the HA manager. Its response is `protocol|firmware|model|history|ble_address|internal_address|compiled_user_ids`. Protocol 1 represents WBS13, a 0/1 history flag, an optional internal address and comma-separated decimal IDs. This describes firmware configuration. It does not read the scale roster or expose the association key. The manager validates the protocol, model and known IDs before sending the confirmed routing table. New links pin the reported addresses. An older client can return `rejected` on an existing legacy link.

| Phase | Client behavior |
| --- | --- |
| BLE | Wait for the configured peer. Require an existing bond on ordinary connections. Discover the service and wait for both security and notification setup. |
| Identity | Start command 257 and handle the normal 296 exchange using the configured association. Verify the device identity and response before reading. |
| Reason | Request 273. Require one two-byte field 280. Value 2 selects normal sync. Pairing has a separate, manually requested path. |
| Inventory | Request 271 with action 0. Read field 277 for the stored count. An action result in field 276 may appear before or after it. Zero skips the list. |
| List | Request 271 with action 1. Count metadata fields 278 before merging values 279 by user and time. A zero-length field 256 ends the list. |
| Publish | After complete list validation, M7 optionally queues all mapped readings. Live entities still publish the newest usable reading per member. |
| Finish | In read-only mode, send 277 to finish sync and 272 to leave. No stored measurements are deleted. |

Commands and fields use separate number spaces. For example, **command 256** reports a device error, while **field 256** ends a list. A WPP frame has a five-byte header followed by typed, length-delimited fields. A BLE notification can split a frame or contain several. A reply can arrive before the last GATT write callback. The client holds that reply until the callback confirms submission.

A real read-only trial exposed a 17-byte inventory payload. The earlier decoder assumed 11 bytes and rejected the response after BLE security and subscription had succeeded. The decoder now checks field types and lengths independently. Tests cover both field orders.

## M7 delivery to HA

With `store_history` enabled, a complete list also feeds a 256-entry RAM queue. An entry requires a configured member, an original UTC second and a valid weight. Per-member ignored timestamps stay ignored. A full queue stops the session before the sync command. A new measurement session can retry retained data after HA drains the queue.

The authenticated `history` operation returns a JSON array with up to six rows. Each row carries the numeric member ID, UTC second, weight, fat mass, muscle mass, water, bone mass, pulse, visceral fat, BMR, metabolic age, fat ratio and fat-free mass. Missing or disabled metrics are null. The page stays fixed as new entries arrive. HA verifies a private Store write before echoing the exact page to `history_ack`. A stale acknowledgement cannot release a different page. Losing a response can cause replay. HA merges repeats by local member ID and UTC second independently of exclusion flags. This acknowledgement only controls the proxy queue.

## Queue storage and recovery

M8 adds optional `persist_history` for one manager and scale per ESP32. It requires `store_history`. A changed queue is saved as one versioned blob in ESP-IDF NVS (`wlm_history` namespace, `pending` key, up to 13,316 bytes). Leave room for NVS overhead and replacement of a full blob. The component does not resize partitions or add encryption to NVS. A checkpoint contains device user IDs, timestamps and measurement values. Keep physical access restricted.

The proxy removes the snapshot only after the final verified page acknowledgement. A reboot midway can resend a previously committed page. HA merges it without losing exclusion flags. A corrupt snapshot, incompatible roster or storage failure raises a warning. A failed write can leave newer rows only in RAM. Allow the queue to drain with a working backup before disabling persistence, reassigning members or changing the proxy. Disabling the feature does not erase existing NVS data. Recovery cannot recreate records the scale never sent.

The authenticated `diagnostics` action is read-only. It returns counts, RSSI, timing and predefined status codes without measurements, member IDs or credentials. The public BLE client samples connected RSSI when available. A host that receives advertisements can supply RSSI at discovery. The last error is retained independently of the current status. Pairing is excluded. Zero signal and unsynchronized timestamps are shown as unavailable.

To test offline, run `python tests/ha_smoke.py /path/to/test_body_smart` with HA Core installed and the host C++ test executable built. This simulates a full queue, a restart after one page, and redelivery into HA storage. For a hardware check, use a test node, interrupt the HA connection, verify a nonempty queue with a healthy checkpoint, reboot the node, reconnect HA and compare the recovered timestamps against the scale. Avoid disrupting an active settings transfer.

## Which failures permit a retry?

The Android app distinguishes an operation that Bluetooth declined to start from a later error or missing callback. It also distinguishes a busy scale from an incomplete list. The ESP32 uses a single outstanding request and a 30-second budget from BLE open for normal sync. A retry on the same connection consumes that same budget.

| Event | Decision |
| --- | --- |
| Notification descriptor write fails before normal sync (`notify error`) | Disconnect. Allow one early reconnect on a matching advertisement from the bonded scale after 1.5 seconds and before the 15-second cooldown expires. Count the failure and the new connection separately. Increment retries only when taking the early opportunity. A second failure uses the normal cooldown. Pairing and inspection are excluded. |
| Immediate ESP_FAIL when registering for notifications or submitting the first fragment of a measurement request | Wait one second. Allow two extra submissions shared across that connection. ESP-IDF 5.5.6 reports congestion or enqueue failure through this path. |
| A valid terminator arrives with fewer metadata groups than announced | Discard the partial batch and request the list once more after one second. A second short list stops the session before publishing or starting settings. |
| Command 256, field 272 identifies request 271 and error -2 | Report a busy scale and end the session. Wait for another connection. |
| Missing terminator, failed write callback, unexpected command or invalid response | End the session. Never replay a possibly accepted request on that link. |
| Interrupted screen-only transfer via `screens` | On disconnect or timeout, restart the entire list at the next new recognized weigh-in. Stop on a protocol error or an unexpected acknowledgement. |
| M6 profile transfer without a 269 acknowledgement | Mark delivery uncertain. Only allow a manually reviewed retry using the stored list and original device IDs. |
| M6 transfer after a 269 acknowledgement | Move from `profiles_received` to `screens_retry` on disconnect. The next fresh mapped reading restarts at the first 1292 frame. Cancellation or an invalid response yields `partial` and requires screen review. |
| Interrupted legacy `queue` | Mark delivery uncertain and require manual verification. |

The count check is a lower bound. A group can contain several values, and separate groups can describe one weigh-in. A matching count cannot prove that every value arrived. The Android list reader has special handling for heart rate. Its exact counting rule is unconfirmed. Verify the group counts on hardware before relaxing the check or enabling settings.

## Read-only hardware test

Keep settings disabled and retain the existing bond. Compare two spaced weigh-ins and a batch of several measurements. Check the original measurement time in HA. The debug summary reports elapsed time, security, subscription, received and announced groups, and whether the list was requested again. It omits measurement values, identifiers, credentials and packet contents.

If the summary shows a persistent shortage, record the two counts and firmware version. A missing terminator, a device refusal and a failed Bluetooth submission need different investigations. Successful sync alone does not establish that the retry paths have run.

[Session state machine](components/body_smart/session.h) · [Transport](components/body_smart/body_smart.cpp) · [Synthetic tests](../tests/test_body_smart.cpp)

## M15 connection diagnostics

The admin panel reads cached HA advertisements matching the WBS13 service. The scanner address and the nonzero six-byte suffix of its service UUID represent separate fields. A zero suffix is a pairing advertisement. Discovery never enrolls a device or changes a linked proxy. Refreshing discovery reads HA's cache without initiating a BLE session.

The encrypted manager action `scale_status` returns `1|bond|firmware|installation|pair`. The bond field is `saved`, `missing` or `unknown`. It reflects the ESP32's local bond list for its current peer. The scale firmware number and installation state come from the most recent accepted identity reply in a normal session or supported pairing session since ESP32 boot. The initial result is `0|unknown`. A missing installation flag stays unknown. The last field describes the existing pairing state and never includes a PIN. Inspection-only nodes reject this operation. No new WPP command was added.

The HA reading check watches new rows saved by the normal ESPHome queue consumer for five minutes. It only tracks profile IDs and timestamps in memory. The administrator must use the same WebSocket connection and proxy for the result. A new check supersedes the previous check. New data must have a scale timestamp after the check started and at most 15 seconds ahead of HA at receipt. Guests, excluded or moved records, historical imports and repeated rows cannot confirm a transfer. A saved row can be verified before an outstanding acknowledgement reaches the proxy. Consult transfer diagnostics for the queue state.

## Own-key provisioning (theoretical, factory unit only)

Not implemented. This records the firmware-side framing from a static and Unicorn study of firmware 1311 (BodySmart M18/M19 notes), for a possible future provisioning path on a **factory** or `association_required` scale only. Never on an installed scale: overwriting the association secret would break the Withings app link.

Principle: do not recover the Withings key. Mint a fresh 32-byte association key, write it to the scale during the open setup window, and keep it as the proxy's `scale_association_key`. Where the key is minted, and whether HA retains an encrypted backup, is an implementation choice — the design below mints it in HA and backs it up there so a proxy can be replaced without re-provisioning. The firmware framing is identical either way.

Auth gate. The firmware dispatcher serves most commands only when a session is authenticated, or while an internal "auth required" flag is clear. That flag is cleared by the device's own setup/listen state (entered from boot in the unprovisioned state, an internal event, or a `device_setup listen` / `btconnect` console command) — not by a remote request. In that window the unauthenticated whitelist (257 hello, 296 probe, 341 MTU) is bypassed and the secret write is accepted without the 296 proof.

Command. `WPP_CMD_ACCOUNT_SECRET_SET` is **command 308**. It carries field **310** to set the secret and optional field **309** to request a read-back; the reply is command 308.
- Field 310 value is length-prefixed: `[L][L bytes]`, so the WPP field length is `L+1`, with `L ≤ 32`. The firmware copies `min(L,32)` bytes plus a NUL into a 34-byte item (`32 + NUL + pad`) and writes only if it differs from the current value.
- The same 32 bytes then satisfy the normal identity exchange `sha1(nonce ∥ mac ∥ key)`.

Sequence (one open session): `257` hello (fields 298, 2344) → `341` MTU → [`296` proof only if the window is closed] → `308` with field 310 = `[32][key]` → setup completion / `SETUP_OK` → `272` leave.

Unconfirmed, needs a factory unit: the exact trigger into the setup window on a factory device; whether completion (`SETUP_OK`, installed-state flip) is required for the key to persist and for later sync; and the precise 298/2344 hello contents for setup versus normal sync. Keep this out of ordinary nodes; gate hard on factory / `association_required` state and explicit confirmation.

### Implementation design (this component)

This maps the theoretical framing above onto the existing client. It describes intended behaviour only; no code is written yet. Names reference the current sources: `session.h`, `transport.h`, `key_store.h`, `control.h`, `body_smart.cpp` and the two `__init__.py` files.

The design reuses the provisioning path that pairing already follows (setup advertisement with the zero identity at the configured address, `candidate(..., setup=true)`), and differs from ordinary pairing in exactly one respect: instead of assuming the scale already knows the key, a freshly minted key is written to a factory scale before setup completes. The key is minted in HA and kept there (encrypted) as a backup, then delivered to the proxy through the existing managed-key pipeline (`key_transfer.py` → `key_save`); the proxy only writes the already-stored key to the scale. Ordinary pairing on an installed scale is unchanged.

#### Configuration surface

A new opt-in `provision_key: true` on `body_smart`, defaulting to false. It is accepted only together with, and validated in `body_smart/__init__.py` (`validate_members`) against, the following:

- `allow_pairing: true` — provisioning is a pairing operation and reuses its radio path and 90-second window.
- `allow_key_update: true` — the minted key is delivered and persisted through the existing `key_save` / `USE_WLM_KEY_STORE` path (see *Persistence*). Without it there is no sealed key store on the node, so the option is refused.
- `association_key` omitted — a compiled key would contradict a freshly minted one. The key arrives at runtime through `key_save`, never as a compiled input.
- not `inspect_only`, not `learn_members`, not `managed_members` — those modes exclude key writes already.

`device_address`/`address_from_ha` follow the normal pairing rules for reaching a factory unit. Leaving `provision_key` off keeps ordinary nodes byte-for-byte as today.

#### State machine (`session.h`)

Today the pairing branch of `Step::PROBE` requires an installed scale and rejects a factory one:

```
PROBE (cmd 257) : require pairing && device.installed && firmware==1311  → REASON → SETUP(275) → LEAVE(272)
```

Provisioning adds a parallel branch guarded by the new `provisioning` session flag (set from `begin()` like `pairing`). A factory scale reports `device.uninstalled` (tag 300 value 1, `Identity::parse`), which the installed branch refuses, so the two paths never overlap.

```
PROBE (cmd 257) : require provisioning && device.uninstalled && firmware==1311 && key present
                  → send the stored key: cmd 308 field 310 = [32][key]
                  → step = PROVISION
PROVISION       : require cmd 308 reply ok                → step = SETUP, send 275
SETUP (cmd 275) : ok → paired = true                     → step = LEAVE, send 272
LEAVE (cmd 272) : ok                                      → step = FINISHED, persist key
```

New enum member `Step::PROVISION` between `PROBE` and `REASON`. The 296 proof is never sent in the provisioning branch — the firmware accepts 308 unauthenticated inside its own setup window. Whether a 273 `REASON` exchange is needed before or after 308, or the flow goes straight from 308 to 275, is an open question (below); the step is written so a `REASON` hop can be inserted without disturbing the rest.

The key is not minted on the proxy. It is minted in HA, backed up there, and delivered ahead of provisioning through the existing `key_save` path, so by the time provisioning starts the node already holds it (`key_source == stored`). The `PROVISION` step therefore requires a present key and refuses to start without one; it writes that stored key verbatim (32 printable bytes, range 33–126, matching what the firmware stores as a NUL-terminated blob). Nothing is committed to flash during provisioning — the key was already sealed by `key_save` — so a failed write leaves the node's stored key intact for a retry.

Installation-state reporting. The existing `observed_scale` hook that fills `scale_status` `installation` fires only on the `REASON` step (`body_smart.cpp`, guarded by `step == REASON`). The provisioning branch never reaches `REASON`, so it must report the parsed identity (firmware and factory state) itself at `PROBE`; otherwise `installation` stays `unknown` and the factory gate used by the dispatch and UI below never activates.

#### Transport whitelist (`transport.h`)

`permitted()` gates every outgoing frame. Command 308 is not currently allowed and must be added with a hard gate, mirroring how 275 is gated today:

```
case 308: return provisioning && manager.allow_pairing && session.provisioning &&
                 session.step == Session::Step::PROVISION && session.device.uninstalled &&
                 session.device.matched && session.device.firmware == 1311 &&
                 <frame is cmd 308 with exactly one field 310 of length 33, first byte 32>;
```

The frame shape is checked exactly as 296 and the setting writes are checked: fixed command, fixed single field tag 310, length `32+1`, leading length byte `32`. The gated step is `PROVISION`, not `PROBE`: `permitted()` runs when the frame is fragmented (in `pump_`), after `receive()` has already advanced the step while queuing 308 — the same ordering by which 275 is gated on `SETUP`. This guarantees a provisioning node can emit 308 only at the one valid moment, to a factory scale, and never on an installed one.

#### Persistence (`key_store.h`)

No new firmware crypto. Because the key is minted in HA and delivered through the existing `key_transfer.py` → `key_save` → `KeyStore::save` pipeline, it is sealed and stored exactly like a managed Withings key: under the same wrapping KEK (`wrapping_`, HKDF-SHA256 of the node API key), as the same 60-byte NVS record, reported as `key_source = stored`. `key_store.h` is unchanged. Earlier drafts that minted on the ESP and added a `seal_local` path, or a distinct `generated` source, are dropped as unnecessary.

The key is already stored before provisioning writes it to the scale, so nothing new is committed to flash during the 308 write. A failed or cancelled provisioning leaves the stored key intact for a retry.

AAD binding still applies: the record is tied to `address` and `identity` (`wlm/v1|address|identity`). A factory unit reached through `address_from_ha` must have its internal identity bound before `key_save`, or the record fails its AAD check on the next boot and loads as `storage_error` — the same rule as for a managed key.

#### Manager dispatch (`control.h`)

A dedicated verb `provision` / `provision_start`, separate from `pair`, exactly as the `inspect_*` verbs are kept separate today, so a provisioning request can never fall through into ordinary pairing. It is accepted only when:

- the node was compiled with `provision_key` (advertised to the panel, see below);
- the most recent identity reply did not report `installation` = `installed`; a known-installed scale is refused, while `factory` and the initial `unknown` are allowed, because the firmware branch itself only writes to a scale that reports `uninstalled` (tag 300 = 1) and a first attempt has no observed state yet;
- `allow_pairing` is on (`can_pair`) and no job, pairing or sampling is in flight;
- the request carries an explicit confirmation, mirroring how `key_save` requires a deliberate admin action.

It reuses the existing `pair_state_` progression (`pairing → [pin] → verifying → paired` / `pair_failed`) so the manager, bridge and panel need no new status vocabulary. `provision` is refused unless the node already holds the minted key (`key_source == stored`), since the proxy does not mint it. On success `key_status` stays `stored` and `scale_status` reports the post-setup `installation`. The `info` capability field is today a single mutually-exclusive slot (`learn` / `managed` / empty, `control.h`), so provisioning capability cannot simply be appended beside them: widen it to a delimited list or add a separate capability field, so the panel can tell a provisioning-capable node from an ordinary one without probing.

#### UI and pairing flow (`panel.js`)

The panel already has every surface this needs; provisioning slots into three of them rather than adding a new screen.

1. **Factory state stops being a dead end.** Today a factory scale ends the guided wizard and the diagnostics note with "activate with the manufacturer" (`deviceGuide`, the `installation === "factory"` branch, and the diagnostics factory note). On a provisioning-capable node this becomes an actionable step: the 5-step guide (`Connect ESP32 → Find your scale → Enter the association key → Check Bluetooth pairing → Weigh in`) keeps its shape, but step 3 offers **"Generate a new key"** instead of "Enter the existing key" when the scale reports factory and the node advertises `provision`. A node without the capability keeps today's dead-end copy unchanged.

2. **Association key fold gains a generate action.** `associationForm` renders the `key_source` label (`missing` / `firmware` / `stored` / …) and, over HTTPS, the existing-key input with **Save to ESP32** (`save-association`). For a factory scale on a provisioning node it adds a **Generate new key** button with an explicit confirmation checkbox (the `lab-confirm` / `learn-confirm` pattern) and a warning that it writes a brand-new secret and must never be used on an activated scale. It reuses the key-entry path rather than the text box: the panel mints 32 random printable bytes with `getRandomValues`, offers them once as a backup (see *Recovery*), then sends them through the same RSA-OAEP → `key_save` flow as a typed key. It therefore keeps the same HTTPS / SubtleCrypto (`canSealKey`) requirement, because the minted key does pass through the browser and HA in transit — the same exposure as entering an existing key today.

3. **Bluetooth pairing fold drives the write.** Provisioning reuses the pairing UX: a `dev-provision` action parallel to `dev-pair`, the same `dev-stop_pair` cancel, and the same 90-second window and state labels. Whether the factory setup-window write raises a BLE passkey request is an open question; if it does, the existing `dev-pin` PIN entry is reused as-is, and if it does not, the flow simply skips the `pin` state, which the panel already tolerates. On `paired`, `key_source` flips to `stored` and (pending the installed-state question) `installation` flips to `installed`, so the guided wizard advances into the normal step 4/5 reading check with no special casing.

After provisioning, every later connection is an ordinary authenticated weigh-in against the now-stored key — there is no second provisioning path at runtime.

#### Recovery and ESP replacement

Because HA mints the key and keeps an encrypted backup, a provisioned scale is not hostage to one proxy. Replacing a dead or swapped ESP is the managed-key flow, not a re-provision:

1. Flash the replacement node. Reusing the same node API key lets an existing backup's wrapping match directly; any key works too, since the backup is restored through `key_save`, which re-seals under the new node's KEK regardless.
2. Restore the backed-up key into the new node via the existing **Save to ESP32** (`key_save`) path — `key_source` becomes `stored`.
3. Re-establish the BLE bond with ordinary **Pair scale**. The bond is always per-ESP; the scale is already installed, so this is normal pairing, not provisioning.

No factory reset and no second 308 write are involved. This is the reason the key is minted in HA rather than on the proxy: the earlier "never leaves the ESP" stance made a lost proxy mean a lost key and a destructive re-provision, which is stricter than the rest of the system already is — HA handles the key in transit today and the wrapping KEK is compiled into firmware. The backup is held with the node link, excluded from ordinary manager exports (as the credential already is), and restorable only by an admin over the same encrypted path as first entry.

#### Setup form and onboarding (`panel.js` setup page, `onboarding.py` / `wizard.py`)

- The compile-time setup form gains a `provision_key` opt-in beside `enable-pair` and `start-takeover`, defaulting off, with experimental/warning copy and the same constraint surfacing used for takeover (`takeover_yaml`-style validation error when prerequisites such as `allow_key_update` are missing). The generated YAML omits `association_key` and sets `provision_key: true` together with `allow_pairing: true` and `allow_key_update: true`.
- The wizard/onboarding factory path mirrors the existing "enter the existing key" path but inverts it: discover the factory unit, confirm via a read-only identity check that it reports `factory` (the `inspect_only` machinery already reads this without a key), provision, wait for completion, then confirm with a fresh measurement — reusing the existing reading check and its freshness rules.

#### Open questions (blocking; need a factory or spare WBS13)

Carried from the theoretical section, plus design-level unknowns:

1. The exact trigger that puts a factory unit into the open setup window (boot-unprovisioned, internal event, or console `device_setup listen`) — the proxy cannot force it remotely.
2. Whether a 273 `REASON` exchange is required around the 308 write, or the flow is 308 → 275 directly.
3. Whether `SETUP_OK` / the installed-state flip is required before the scale keeps the written secret and accepts later normal sync.
4. The precise 298/2344 hello contents for the setup session versus normal sync.
5. Whether to read the key back with field 309 to confirm the scale accepted the write, rather than trusting the 308 acknowledgement.

Until these are answered on hardware, `provision_key` stays experimental, hard-gated on factory / `association_required` state and explicit confirmation, and absent from ordinary nodes.
