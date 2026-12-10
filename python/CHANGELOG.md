# Changelog

All notable changes to `ecoflow-python` are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
This project uses [semantic versioning](https://semver.org/).

---

## [Unreleased]

### Changed (breaking)
- `StreamUltraStatus.batt_soc` is now `float | None`: `None` while the SOC is
  unknown, instead of a fake `0.0`. Before the first battery-pack push (about
  20 s after connecting) every STREAM unit reported 0 %, and a cascade slave
  read over REST only (where `cmsBattSoc` is the aggregate, 0 on slaves)
  reported 0 % permanently. 0 is now reported only when `bmsBattSoc` or the
  pack `soc` say 0. Selection is `select_batt_soc()`, which implements the
  proved Lean model `EcoflowModel.Soc.select`. Callers formatting the value
  must handle `None`.

### Fixed
- Smart Plug: an MQTT push no longer resets the fields it does not carry. The
  plug never pushes `switchSta`, `current`, `brightness` or `maxWatts`, so the
  first push after a REST refresh reported a plug drawing 103 W as off, with
  brightness 0, and `toggle()` sent "on" to a plug that was on. A REST refresh
  now seeds the fields MQTT has never received; MQTT-held fields keep their
  values and receipt times. Quirk 15 (transient `volt: 0`) now also holds for
  the first push of a session. Replayed against live-20260928.
- MQTT: a JSON message that is not an object (`null`, a number, a list, a
  string) is ignored. It used to raise out of the read loop, which dropped and
  reconnected the account's single MQTT session.
- Devices no longer discard updates when the wall clock steps backwards (e.g.
  an NTP correction). The old receipt-time guard dropped every message until
  the clock caught up.
- Command envelope ids are unique per process. STREAM commands drew their `id`
  from a second counter, so a STREAM command and a plug/battery command could
  carry the same id. All devices now share one sequence.
- `region` is case-insensitive: `region="eu"` selected the US REST host.
- `from ecoflow import *` works without the `wave3` extra. `__all__` listed
  `Wave3Connection` even when protobuf was missing, which raised
  `AttributeError`; it is now listed only when it can be imported.
- Telemetry receipt times are keyed by key path, not by a dotted string. A
  flat key containing a dot (`"a.b"`) and the nested path `a` → `b` used to
  share one receipt time, and replacing `a` deleted the time of the flat key
  while its value stayed. `field_received_at` keeps its shape (dotted
  strings); if both forms render as the same string it shows the later time.
- Service twin: a STREAM strategy-mode command (`cfgEnergyStrategyOperateMode`)
  now survives replay. The twin stored the effect as the flat REST key
  `energyStrategyOperateMode.<mode>`, but recorded pushes carry the modes in a
  nested `energyStrategyOperateMode` object, so the next recorded push reverted
  `self_powered_mode` / `ai_schedule_mode`. Overrides now also apply to the
  nested form.

### Added
- `EcoFlowClient.mqtt_error`: the exception that made the last `connect()`
  fall back to REST-only, or `None`. `connect()` still does not raise, but it
  used to log only a generic warning, which hid the first-connect error 135
  diagnosis required by ADR 0003. It now also logs a WARNING that names the
  cause (another MQTT session holds the account, AGENTS.md Quirk 2; otherwise
  the daily client-ID quota, Quirk 1).
- `SmartMeterData.lifetime_import_export_energy_wh`: lifetime energy imported
  plus exported (Wh), read from `gridConnectionDataRecord.todayActive`. In all
  311 recorded pushes `todayActive` equals `totalActiveEnergy +
  totalReactiveEnergy` and never resets at midnight (AGENTS.md Quirk 16).

### Deprecated
- `SmartMeterData.today_active_energy_wh`: use
  `lifetime_import_export_energy_wh`, which has the same value. The old name
  suggests a daily figure, but the value is lifetime import + export. The
  field still works and will be removed in a later release.
- `RestTransport.get_device()` and `RestTransport.set_quota()` now emit a
  `DeprecationWarning` and will be removed in a later release. The SDK never
  calls them, neither endpoint has been exercised against the live API, and
  every device command goes over MQTT.

### Removed
- `ecoflow.const.TOPIC_OPEN_STATUS` and `TOPIC_OPEN_SET_REPLY`: unused by the
  SDK and not part of the documented API (the topics are still described in
  `docs/api/mqtt-guide.md`). `Wave3Connection` now uses the
  `ECOFLOW_MQTT_HOST`/`ECOFLOW_MQTT_PORT_TLS`/`ECOFLOW_MQTT_KEEPALIVE` and
  `TOPIC_DEVICE_PROPERTY`/`TOPIC_DEVICE_GET` constants instead of repeating
  the same literals; the values are unchanged.
- The private, never-read attributes `BaseDevice._last_updated` and
  `EcoFlowClient._region`.
- The five root investigation scripts `wave3_check_device.py`, `wave3_diag.py`,
  `wave3_live_test.py`, `wave3_raw_mqtt.py` and `wave3_wildcard.py`. They were
  not part of the package. `wave3_diag.py` and `wave3_wildcard.py` used random
  `uuid4()` MQTT client IDs, which burn the daily client-ID quota (Quirk 1);
  `wave3_raw_mqtt.py` called APIs that do not exist; the others duplicated
  `ecoflow.private.auth.login` and `tests/e2e/test_private_read.py`.

### Changed
- Unit-scaling factors live in one module, `ecoflow.units`, with a table of
  every raw field, its raw unit and its conversion. The parsers use the named
  constants instead of inline `/ 1000`, `/ 10`, `× 0.1`, ... Every result is
  bit-for-bit unchanged (tests compare against the old expressions with `==`).
  `ecoflow.models.WATTS_RAW_FACTOR` is kept and is the same object as
  `ecoflow.units.PLUG_WATTS_FACTOR`; the private `_VOL/_CURR/_ENERGY_RAW_FACTOR`
  in `ecoflow.models.plug` are gone.
- Internal telemetry state now owns raw readings and receipt times together.
  STREAM/meter/plug parse candidate updates before committing; malformed data
  cannot poison future partial readings. Public model shapes are preserved.
- STREAM mode normalisation is shared by direct parsing and device accumulation.
  Device adapters consume narrow quota-reader/command-publisher interfaces;
  client routing and device collections have explicit base-device types.
- Failed client context entry and MQTT connection cancellation release owned
  resources; REST cleanup is attempted even when MQTT cleanup fails. Primary
  operation errors/cancellation survive secondary cleanup errors, which are
  reported by exception notes. Broker IDs, retry rules and device commands
  are unchanged. See `docs/architecture.md` for review scope
  and deliberately deferred gaps.

### Fixed
- Smart Plug daily energy is `None` when unavailable, preserving genuine zero.
  Consumers must handle `float | None` before formatting or arithmetic.
- Empty Smart Meter REST refreshes raise `EcoFlowDataUnavailableError` and
  preserve cached MQTT readings instead of reporting online zero consumption.
  Direct empty model parsing has no observation timestamp and is not online.
- STREAM, Smart Meter and Smart Plug expose `field_received_at` for raw-field
  availability and local receipt times. Partial updates preserve untouched
  receive times; nested records merge without losing unrelated readings.
- Keep Smart Plug MQTT chunks and their receipt times separate from REST
  snapshots; normalised and legacy heartbeat callbacks continue after refresh.
- Canonicalise STREAM strategy modes so a newer nested MQTT value supersedes
  an old flat REST value without misleading freshness metadata.
- Correct the README's unsupported claim that STREAM charge limits were
  validated on hardware; see `docs/validation-status.md`.

### Security
- `Endpoints.from_env()` logs a warning for each override it applies:
  `ECOFLOW_REST_BASE` redirects every REST request, including the access-key
  header, to another host; `ECOFLOW_CA_FILE` only changes which CA is trusted for
  TLS. The warning names only the override's `https://host:port`.
  `Endpoints.rest_base` must be `https://` with a host and a valid port, and must
  not contain credentials, a query or a fragment.
- Twin: `server.key` is written owner-only (`0600`), and keys from older runs are
  tightened on reuse. The twin never writes through, or serves, a symlinked
  `ca.pem` / `server.pem` / `server.key`, and it refuses a key owned by another
  user. The server certificate is valid for EcoFlow's real host
  names; `docs/api/digital-twin.md` now says to trust `ca.pem` per process only.
- Recordings: masked identifiers the capture redactor missed in `live-20260928`
  (and `meshId` in `live-20260927`): LAN IPs stored as integers, serial-number
  tails, LAN key/ID fingerprints, mesh/installation IDs and the timezone. The
  redactor matched identifying words only at the end of a key; it now matches
  them anywhere in the key (`scripts/capture_vectors.py: is_identifying_key`).
- `tests/test_recordings.py` enforces an independent copy of that rule on every
  committed recording, so a redactor regression fails CI.

### Fixed
- `ecoflow-twin` / `import ecoflow_twin` without the `twin` extra now fails with
  `pip install 'ecoflow-python[twin]'` instead of a bare `ModuleNotFoundError`
  (the twin ships in the wheel; its dependencies are optional).
- `docs/api/mqtt-guide.md` described every MQTT push as `{"params": ...}`; it now
  shows the recorded shapes (flat STREAM/meter pushes, plug `params` envelope).
- Commit references broken by the history rewrite now cite commit titles.
- Docs showed random (`uuid4`) or refused (`ecoflow-private-…`) MQTT client IDs in
  `getting-started.md`, `mqtt-guide.md` and `private-authentication.md`; they now show
  the stable IDs the SDK actually uses. The raw MQTT command example includes the envelope.
- Smart Plug: a pushed `volt: 0` no longer replaces the known mains voltage. The plug
  sends 0 about 2 s before every real reading (recorded live), which showed as a 0 V glitch.
- Wave 3: the decoder now reads the runtime message (`cmd_id 22`), which carries AC input
  voltage and battery voltage/current. New `ac_plugged_in`, `ac_input_voltage`,
  `battery_voltage`, `battery_current_amps`. `Wave3Device` withholds its status until
  the battery level has arrived, so there are no more placeholder "0 % / off"
  readings. `ac_input_power_watts` is documented as not sent by the firmware; the
  AC power is `ac_power_watts`. All verified live.
- `Wave3Connection.connect()` fails fast with a clear `EcoFlowConnectionError`
  on MQTT 135 at first connect, instead of retrying into a generic timeout.
- Wave 3 private-API MQTT connects again: the client ID is back to the
  `ANDROID_<32 hex>_<userId>` shape the broker requires (every other shape gets
  135), now derived from the user ID so it stays stable (`private_client_id`).
  Since 0.3.0 every Wave 3 connection was refused. Verified live.
- STREAM `charge_discharge_state` docs: `2` means **charging**, not discharging
  (0 = idle; verified live during a 5.2 kW grid charge). `battery_power_watts` is
  positive while charging, negative while discharging. New `StreamUltraStatus.is_charging`.
- STREAM status reads each unit's battery-pack MQTT push (`soc`, `vol`), and
  `refresh()` merges REST into the MQTT state — cascade-slave AC Pros no longer
  report 0 % SOC.
- `device.events()` now yields every update (it previously never yielded), and
  `EcoFlowClient.events()` merges all devices (was a stub).
- Messages sharing a timestamp are no longer discarded as stale (only strictly
  older ones are); coarse clocks could drop chunks of a state dump.
- REST signature now covers the request parameters (sorted query params, or the
  flattened JSON body for `PUT`), as the EcoFlow Developer API spec requires.
  Previously only `accessKey`/`nonce`/`timestamp` were signed.
- `GET` requests no longer send `Content-Type: application/json`. With that header
  the API verifies the signature without the query params, so every signed
  `quota/all` read failed with 8521 "signature is wrong" (verified live).
- Public MQTT pushes are unwrapped from their `params`/`param`/`typeCode` envelope
  into the REST `quota/all` key layout before parsing. Previously live MQTT updates
  produced all-zero STREAM, Smart Meter, Smart Plug and battery statuses.
- `BatteryStatus` parses the flat dotted keys (`pd.soc`, `inv.cfgAcEnabled`, ...)
  returned by REST `quota/all` for DELTA/RIVER devices, and no longer reports the
  EMS/info blocks as BMS modules.
- Every public-API set command now carries the `from`/`id`/`version`/`sn` envelope
  (was STREAM-only), matching the reference integration. Affects Smart Plug and
  battery commands.
- `productName` routing is case-insensitive (`"Delta Pro 3"`, `"WAVE 2"`, ...).

### Added
- Docs: `docs/architecture.md` (Mermaid diagrams), architecture decision records in
  `docs/decisions/`, `docs/history.md`, `docs/validation-status.md` and a docs index.
- **Service digital twin** (`pip install ecoflow-python[twin]`, `ecoflow-twin serve`): a local
  clone of the Developer API that speaks real HTTPS REST and MQTT 3.1.1 over TLS, plays
  back recordings and reproduces EcoFlow's refusals (signature 8521, one session per
  account, client-ID quota). Apps, agents and CI can build against it without
  credentials. Guide: `docs/api/digital-twin.md`.
- `Endpoints` (`ECOFLOW_REST_BASE` / `ECOFLOW_CA_FILE`, read by default): point any
  SDK-based app at a twin without code changes.
- The replay tier now runs over real sockets against the twin. A CI job checks
  non-Python clients (curl + mosquitto_sub).
- STREAM status: `self_powered_mode`, `ai_schedule_mode`, `grid_voltage`,
  `real_health`, min/max cell temperature and voltage, and lifetime
  charge/discharge energy (Wh). Smart Plug: `frequency_hz`, `max_watts`. Each
  confirmed against the reference integration and the live recording.
- `EcoFlowClient(..., enable_mqtt=False)` REST-only mode — never opens MQTT, so it
  can run alongside another integration using the same keys.
- `device.wait_for_update()` — await the next MQTT update (bound it with
  `asyncio.timeout`).
- Tiered live tests behind an explicit `--live=rest|mqtt` flag, an MQTT-vs-REST
  consistency check and `scripts/capture_vectors.py`. Runbook:
  `docs/api/live-testing.md`.
- Record/replay simulation for CI: `capture_vectors.py --record NAME` writes a
  redacted `tests/recordings/NAME/recording.json` (full REST bodies + raw MQTT
  timeline); `pytest tests/e2e --live=replay` runs the live REST/MQTT test modules
  offline against every recording through the real SDK code, with a
  signature-verifying fake REST server and a fake MQTT broker
  (`tests/support/replay.py`). CI runs it on every push. `tests/test_recordings.py`
  adds per-recording MQTT-vs-REST agreement and a PII guard.

### Changed
- Live integration tests are no longer part of CI.
- `ecoflow.__version__` is read from the installed package metadata (was stuck at
  `"0.2.0"`).
- `wave3_*.py` investigation scripts no longer default to a hardcoded device
  serial; set `ECOFLOW_WAVE3_SN`. `wave3_diag.py` / `wave3_wildcard.py` are
  flagged as burning MQTT client-ID quota (random `uuid4()` IDs).

### Security
- Replaced real device serial numbers and a real `certificateAccount` in docs and
  test fixtures with placeholders. They were later purged from git history as well
  (2026-09-28; see `docs/decisions/0012-pii-policy.md`).

---

## [0.3.0] - 2026-06-01

### Added
- Wave 3 support through the private API (`ecoflow.private.Wave3Connection`):
  email/password login, Protobuf decoding (XOR-decrypted), and write commands
  (`turn_on`, `turn_off`, `set_mode`, `set_temperature`, `set_fan_speed`,
  `set_humidity_target`, `set_charge_limit`, `set_discharge_limit`).
  Requires the `wave3` extra (`protobuf`).
- `EcoFlowClient.mqtt_connected` and `EcoFlowClient.mqtt_subscriptions`.
- Read-only E2E tests (`@pytest.mark.integration`).

### Fixed
- STREAM set commands now include the full envelope (`from`, `id`, `version`,
  `dirDest`, `dirSrc`, `dest`, `needAck`); without it the device ignores them.
  `set_relay2()` validated on BK11 hardware.
- Wave 3 (`AC71`) devices are routed to `client.wave3_units` via the SN prefix.
- Stable, deterministic MQTT client IDs (public and private API) to avoid the
  broker's daily unique-client-ID quota; fail-fast on first-connect error 135.

---

## [0.2.0] - 2026-05-29

### Fixed
- `StreamUltraStatus` capacity unit bug: `remainCap`/`fullCap`/`designCap` were incorrectly
  treated as 10 mAh units (×0.01). They are in mAh; Wh is now computed as
  `(mAh × vBat_mV) / 1_000_000`. Result: ~936 Wh at 47% SOC on 1.92 kWh battery (was 465 Wh).
- `SmartMeterData.total_reactive_energy_varh` renamed to `total_exported_energy_wh`.
  EcoFlow's `totalReactiveEnergy` field measures exported energy (Wh), not reactive power.
- `StreamUltraStatus.grid_power_watts` and `grid_connection_power` sign-convention
  difference documented as QUIRK (opposite signs on `powGetSysGrid` vs `gridConnectionPower`).

### Added
- `StreamUltraStatus.soc_precise` — `f32ShowSoc` floating-point SOC (what the EcoFlow app
  displays, e.g. 45.54 %).
- `StreamUltraStatus.remaining_cap_mah`, `full_cap_mah`, `design_cap_mah` — raw mAh values.
- `StreamUltraStatus.remaining_cap_wh`, `full_cap_wh` — Wh computed from mAh × vBat.
- `StreamUltraStatus` power source breakdown: `load_from_battery_watts`,
  `load_from_grid_watts`, `load_from_pv_watts`.
- `StreamUltraStatus.schuko1_watts`, `schuko2_watts` — per Schuko AC outlet power.
- `StreamUltraStatus.system_grid_power_watts` — multi-unit system aggregate.
- `StreamUltraStatus.remaining_time_min`, `charge_time_remaining_min`,
  `discharge_time_remaining_min`.
- `SmartMeterData.lifetime_energy_l1_wh`, `lifetime_energy_l2_wh`, `lifetime_energy_l3_wh`
  — per-phase cumulative energy (note: EcoFlow names these `todayActiveL1/2/3` but they are
  lifetime totals, not daily).
- `SmartPlugDevice.turn_on()`, `turn_off()`, `set_brightness(0–1023)`,
  `set_max_watts(0–2500)` — write commands via Public API JSON `cmdCode` format.
- `StreamUltraDevice.set_relay2()`, `set_relay3()`, `set_grid_export()`,
  `set_backup_reserve()`, `set_self_powered_mode()`, `set_ai_schedule_mode()`.
- `TOPIC_OPEN_SET`, `TOPIC_OPEN_SET_REPLY` constants in `const.py`.
- PV firmware split documented: `powGetPvSum` always reliable; per-channel fields differ
  by firmware version (< 1.0.1.88 vs ≥ 1.0.1.88).

### Changed
- `BaseDevice._publish()` now targets `TOPIC_OPEN_SET` (`/open/{user_id}/{sn}/set`) and
  raises `EcoFlowConnectionError` if MQTT is unavailable.
- `StreamUltraDevice.set_charge_limit()` / `set_discharge_limit()` command keys updated
  to `cfgXxx` naming convention per community research.

---

## [0.1.0]

Initial release.

### Added
- `EcoFlowClient` — async entry point with typed device collections
- MQTT transport via `aiomqtt` with automatic reconnection and exponential backoff
- REST transport via `httpx` with HMAC-SHA256 signed headers
- Device models: `BatteryDevice`, `SmartPlugDevice`, `SmartMeterDevice`, `MicroInverterDevice`, `Wave3Device`, `StreamUltraDevice`, `StreamAcProDevice`, `SmartHomePanelDevice`
- Real-time event streaming via `/open/{user_id}/{sn}/quota` MQTT topics
- MQTT chunk accumulation — multiple partial messages merged into complete device state
- Read-only E2E tests (`@pytest.mark.integration`) + write E2E double opt-in (`@pytest.mark.write_integration`)
- 232 unit tests, 0 external dependencies for unit test suite

### Fixed
- MQTT subscription topic corrected to `/open/{certificateAccount}/{sn}/quota` (Developer API)
- `bmsBattSoc` used for battery SOC (replaces `cmsBattSoc` which returns 0 on slave units)
- Smart Meter fields aligned to real MQTT payload (`gridConnectionVolL1/L2/L3`, etc.)
- MQTT client callbacks registered before `connect()` to capture initial state dump

---

[Unreleased]: https://github.com/colombod/ecoflow-sdk/compare/python-v0.3.0...HEAD
[0.3.0]: https://github.com/colombod/ecoflow-sdk/compare/python-v0.2.0...python-v0.3.0
[0.2.0]: https://github.com/colombod/ecoflow-sdk/compare/python-v0.1.0...python-v0.2.0
[0.1.0]: https://github.com/colombod/ecoflow-sdk/releases/tag/python-v0.1.0
