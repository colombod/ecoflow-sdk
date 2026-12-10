# Validation status

What has been proven against real EcoFlow hardware, what has only been
recorded, and what rests on the reference integration or on nothing yet. Update
this page whenever a live run confirms or refutes something
([ADR 0013](decisions/0013-history-and-evidence.md)).

**Labels**

| Label | Meaning |
|---|---|
| ✅ **live** | Exercised on the hardware named in the row, and the effect was confirmed (date given). |
| 🎞 **recorded** | Seen in a committed recording, and replayed in CI on every PR. |
| 📚 **reference** | Taken from [tolwi/hassio-ecoflow-cloud](https://github.com/tolwi/hassio-ecoflow-cloud) or the spec. Not run here. |
| ⚠️ **suspect** | Unverified, and there is a concrete reason to think it is wrong. |
| ❌ **gap** | Missing or not wired up. |

The **Hardware** column names the units a check ran on, by model and redacted SN prefix (for example `BK31…`), with the region. Serial numbers are never written in full. A family with no check says "no hardware check"; DELTA/RIVER batteries, PowerStream and Smart Home Panel have none, so those rows rest on the reference.

The committed recordings `live-20260927` (60 s) and `live-20260928` (600 s) were both captured on the EU region from one account with a STREAM Ultra (`BK11…`), four STREAM AC Pro units (`BK31…`), a Smart Meter (`BK21…`), a Smart Plug (`HW52…`) and a Wave 3 (`AC71…`). That list describes what those recordings contain, not a current installation. Their `cascadeSys*` fields show several cascade groups, not a single five-unit cascade.

## Developer API: connection

| What | Status | Hardware | Evidence |
|---|---|---|---|
| REST signing incl. sorted params; no Content-Type on GET | ✅ live 2026-09-27 | every unit in `live-20260927`, EU | [ADR 0004](decisions/0004-rest-request-signing.md) |
| `device/list` discovery, routing by `productName` then SN prefix | ✅ live 2026-09-27 · 🎞 | every unit in `live-20260927`, EU | STREAM has no `productName` |
| `/certification` → MQTT connect with stable client ID | ✅ live 2026-09-27 · 🎞 | account-level, EU (`live-20260927`) | [ADR 0002](decisions/0002-stable-mqtt-client-ids.md) |
| 135 fail-fast at first connect | ✅ 135 seen live 2026-05-31 and 2026-09-27; fail-fast unit-tested and enforced by the twin | account-level, EU | [ADR 0003](decisions/0003-fail-fast-on-first-connect-135.md) |
| Wave 3 on the Developer API → `1006` | ✅ live 2026-05-30 · 🎞 | Wave 3 `AC71…`, EU | [ADR 0001](decisions/0001-two-separate-api-paths.md) |
| US region (`api.ecoflow.com`) | 📚 | none | no check has run against the US region |
| `RestTransport.get_device()` | ❌ | none | deprecated; not called by the SDK; endpoint never exercised |
| `RestTransport.set_quota()` (REST `PUT` commands) | ❌ | none | deprecated; not called; every command goes over MQTT |
| `/set_reply` command acknowledgements | ❌ | none | not consumed, so a command the device ignores still looks like success |

## Developer API: reads

| Device | REST | MQTT | Hardware | Notes |
|---|---|---|---|---|
| STREAM Ultra / AC Pro | ✅ live · 🎞 | ✅ live · 🎞 (flat; per-pack pushes) | STREAM Ultra `BK11…`, STREAM AC Pro `BK31…` (cascade master and slave), EU; `live-20260927`, `live-20260928` | cascade-slave SOC only via the pack push; `chgDsgState` 2 = charging |
| Smart Meter | ✅ live: `data: {}` | ✅ live · 🎞 (flat) | Smart Meter `BK21…`, EU; `live-20260927`, `live-20260928` | reports only over MQTT |
| Smart Plug | ✅ live · 🎞 | ✅ live · 🎞 (`params` envelope, `2_1.*`) | Smart Plug `HW52…`, EU; `live-20260927`, `live-20260928` | transient `volt: 0` ignored (Quirk 15); issue #20 lists unmapped fields |
| DELTA / RIVER (`BatteryDevice`) | 📚 | 📚 (`typeCode` wrapper) | no hardware check | reference only |
| PowerStream (`MicroInverterDevice`) | 📚 | 📚 (`cmdFunc/cmdId/param`) | no hardware check | ⚠️ reuses `SmartMeterData` as a placeholder model |
| Smart Home Panel | 📚 | 📚 | no hardware check | ❌ no typed model; `refresh()` returns a raw dict |

### Offline telemetry guarantees

Mock regressions exercise unknown daily energy, per-field receipt times,
partial merges, and plug MQTT callbacks after REST snapshots. Committed
recordings replay parsing and the empty Smart Meter REST contract. Both flat
REST and nested MQTT STREAM strategy layouts occur in the recordings.
These are offline SDK checks, not new hardware
validation. See the [migration notes](../README.md#telemetry-availability-and-freshness).
`updated_at` is snapshot parse time, not proof that every cached field is fresh.

## Developer API: writes

None of these ever run in CI. A live run needs the double opt-in ([ADR 0008](decisions/0008-live-tests-ad-hoc-never-ci.md)).

| Command | Status | Hardware | Notes |
|---|---|---|---|
| STREAM `set_relay2(on=…)` | ✅ live 2026-06-01 | STREAM Ultra `BK11…`, EU | outlet toggled, confirmed by a REST refresh |
| STREAM `set_relay3(on=…)` | 📚 | no hardware check | same envelope and key family as relay 2 |
| STREAM `set_grid_export`, `set_backup_reserve`, `set_self_powered_mode`, `set_ai_schedule_mode` | 📚 | no hardware check | keys from the reference; the twin applies their effect, but that is our model, not EcoFlow's |
| STREAM `set_charge_limit`, `set_discharge_limit` | ⚠️ suspect | no hardware check | sends the *read* keys `cmsMaxChgSoc` / `cmsMinDsgSoc`, without the STREAM `cmdId 17` envelope that every validated STREAM command needs |
| Smart Plug `turn_on/off`, `toggle`, `set_brightness`, `set_max_watts` | 📚 | no hardware check | envelope matches the reference; never run live |
| Battery `set_ac_output`, `set_dc_output`, charge/discharge limits, AC charging power | ⚠️ suspect | no hardware check | the write format differs by family (DELTA 2 vs Pro 3 vs RIVER) in the reference; the SDK sends one shape |
| PowerStream `set_feed_in_power` | 📚 | no hardware check | reference only |

## App API (Wave 3, `Wave3Connection`)

| What | Status | Hardware | Notes |
|---|---|---|---|
| Login, certification, `ANDROID_…` client ID, connect | ✅ live 2026-09-27 | Wave 3 `AC71…`, EU | restored in PR #11 after being broken since 0.3.0 |
| Reads: display (254/21), runtime (254/22) | ✅ live 2026-09-28 | Wave 3 `AC71…`, EU | PR #26; issue #18 lists values still to check against the app |
| `turn_on/off`, `set_mode`, `set_temperature`, `set_fan_speed` | ✅ live 2026-05-31 | Wave 3 `AC71…`, EU | not re-run since the client-ID fix, so re-validate before relying on them |
| `set_humidity_target`, `set_charge_limit`, `set_discharge_limit` | 📚 | no hardware check | never run live |
| Write acknowledgement (`cmd_id 18`) | ❌ | none | not decoded |
| `connect()` timeout | ❌ | none | raises the built-in `TimeoutError`, not an `EcoFlowError` |
| `Wave3Device` write methods on a device from `EcoFlowClient` | ❌ | none | publish JSON to the public topic, which the Wave 3 ignores; use `Wave3Connection` |
| Twin playback | ❌ | none | Twin 1b, #22 |

## How to move a row

1. Run the lowest live tier that exercises the behaviour ([live-testing.md](api/live-testing.md)). Ask first if it takes the MQTT session. Writes need the owner's explicit request and both opt-ins.
2. If the run shows new data, capture a recording with `capture_vectors.py --record`. After the owner's PII review it goes into CI.
3. Change the row's label, add the date, and fill the Hardware column with the model, redacted SN prefix and region the check ran on. Record any new quirk in AGENTS.md.
