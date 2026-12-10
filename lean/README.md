# Lean models of the SDK's expected behaviour

This directory holds Lean 4 models of the behaviour the Python SDK in `python/`
should have. Each model states a property and proves it for every input. A
Hypothesis property test then checks the same property against the real
Python function. The models use Lean core only (no Mathlib). The toolchain is
pinned in `lean-toolchain` (v4.34.1).

Each model describes the code by hand and is checked against it only through
the property tests and the exported vectors. A proof covers the property as
stated, under the assumptions in the model's header comment, and nothing
beyond that.

## Layout

| File | What it models |
|---|---|
| `EcoflowModel/Units.lean` | Raw-to-physical scaling per key layout (plug, STREAM) |
| `EcoflowModel/Soc.lean` | STREAM SOC choice: `bmsBattSoc` → pack `soc` → `cmsBattSoc` |
| `EcoflowModel/Json.lean` | A small JSON value type for the payload models |
| `EcoflowModel/Normalize.lean` | `normalize_quota_payload`: MQTT envelope → REST key layout |
| `EcoflowModel/Merge.lean` | `TelemetryState.updated`: deep merge with receipt times |
| `EcoflowModel/VoltFilter.lean` | Plug MQTT view: REST seeding and the volt-0 filter (Quirk 15) |
| `EcoflowModel/Delivery.lean` | `BaseDevice._handle_message` when the wall clock steps back |
| `EcoflowModel/ChgDsg.lean` | `chgDsgState` / `is_charging`, and power-based charge state |
| `EcoflowModel/Meter.lean` | Smart Meter energy counters and `energyDelta` |
| `EcoflowModel/Conjectures.lean` | Open claims, stated as `Prop`s; nothing here is proved |
| `EcoflowModel/Export.lean` | `lake exe export-vectors`: writes `python/tests/properties/lean_vectors.json` |
| `EcoflowModel/*.statements` | Frozen statement records (see "Checking" below) |
| `EcoflowModel/*.mutations` | Planted bugs that the proofs and `#guard` checks must catch |

## Checking

```shell
cd lean
lake build                                   # proofs and #guard checks; fails on any error
lake exe export-vectors > ../python/tests/properties/lean_vectors.json
cd ../python && uv run pytest tests/properties -o addopts=""
```

CI (the `lean-models` job in `.github/workflows/python-ci.yml`) runs
`lake build` and rejects `sorry`, `axiom`, `admit` and `native_decide` in the
sources. It also fails if `lean_vectors.json` differs from what the models
export.

The `.statements` and `.mutations` files are read by the `agent-formal-verify`
plugin's helpers. They are optional and not run in CI:

```shell
bash <skill-dir>/scripts/lean-check.sh "$PWD"                      # PASS: no sorry, no added axiom, statements unchanged
python3 <skill-dir>/scripts/mutate.py "$PWD/EcoflowModel/Merge.mutations"   # DETECTED per planted bug
```

## Theorems

Python locations are relative to `python/src/ecoflow/`. Tests are relative to
`python/tests/properties/`.

Status values:

- **proved**: the theorem is proved, and the test passes against the code.
- **desired, code differs**: the theorem is proved for the desired behaviour, but the code does not behave that way yet. The test is a strict `xfail` that names the bug.
- **quirk**: the theorem pins observed vendor behaviour or a pending decision.
- **spec only**: the theorem describes a helper the SDK does not have.
- **open**: the claim is a conjecture in `Conjectures.lean` and is not proved.

### Unit scaling (`Units.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `plugWatts_layout_agree`, `plugWatts_tenths` | `models/plug.py:62,94` | `test_units_properties.py::test_rest_layout_scaling`, `::test_heartbeat_layout_scaling` | proved |
| `plugWatts_injective` | `models/plug.py:94` | `::test_watts_injective` | proved |
| `plugWatts_nonneg` | `models/plug.py:94` | `::test_watts_nonneg` | proved |
| `plugVolt_rest_identity` (REST volts as-is) | `models/plug.py:95` | `::test_rest_layout_scaling` | proved (quirk) |
| `plugVolt_heartbeat_tenths` | `models/plug.py:63` | `::test_heartbeat_layout_scaling` | proved |
| `plugVolt_layouts_differ` | `models/plug.py:63,95` | `::test_volt_layouts_differ` | proved |
| `plugCurrent_rest_mA` | `models/plug.py:96` | `::test_rest_layout_scaling` | proved |
| `plugTemp_rest_identity`, `plugTemp_heartbeat_tenths` (÷10 on the heartbeat only) | `models/plug.py:71,99` | `::test_rest_layout_scaling`, `::test_heartbeat_layout_scaling` | proved |
| `brightness_range`, `brightness_full`, `brightness_zero`, `brightness_mono`, `brightness_nearest` | `models/plug.py:100-104` | `::test_brightness_matches_model_exhaustively` | proved |
| `streamVolt_mV`, `wh_zero_volt`, `wh_mono` | `models/stream_ultra.py:220-225,254` | `::test_stream_capacity_wh` | proved |
| `plugWatts_layout_agree` + `Normalize.normalize_plug_layout` | `transport/payload.py:36`, `models/plug.py:94` | `::test_rest_and_mqtt_watts_agree` | proved |

### SOC fallback (`Soc.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `select_prefers_bms` | `models/stream_ultra.py:208-211` | `test_soc_properties.py::test_soc_prefers_bms` | proved |
| `select_slave_uses_pack` (cascade slave `cmsBattSoc = 0`) | same | `::test_cascade_slave_uses_pack` | proved |
| `select_cms_fallback` | same | `::test_cms_is_last_resort` | proved |
| `select_no_invention`, `select_range`, `python_agrees_when_known` | same | `::test_soc_matches_model_when_known` | proved |
| `select_zero_only_from_unit`, `select_unknown`, `select_rest_only_slave_unknown` (missing SOC is unknown, not 0 %) | same | `::test_soc_unknown_is_not_zero` (2 cases) | **proved; code matches** (C4 fixed: `batt_soc` is `None` when unknown) |
| `Merge.merge_untouched` + `select_slave_uses_pack` (REST refresh keeps the pack SOC) | `devices/stream_ultra.py:29-38` | `::test_cascade_slave_soc_survives_refresh` | proved |

### MQTT normalisation (`Normalize.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `normalize_non_object`, `normalize_is_object` (total on all JSON) | `transport/payload.py:36-45` | `test_normalize_properties.py::test_normalize_non_object_is_empty` | proved. Fixed in PR #34; it was C2 |
| `normalize_flat_id` | `transport/payload.py:46-48` | `::test_normalize_flat_identity` | proved |
| `normalize_unwraps`, `normalize_plug_layout`, `prefixKeys_keys`, `prefixKeys_lookup`, `prefixKeys_length` (metadata dropped, every inner value kept) | `transport/payload.py:50-57` | `::test_normalize_plug_layout` | proved |
| `normalize_typecode_layout` | `transport/payload.py:51-53` | `::test_normalize_typecode_layout` | proved |
| `params_over_param` | `transport/payload.py:46` | `::test_params_over_param` | proved |
| `normalize_idem` (if the unwrapped keys form no new envelope) | `transport/payload.py:36` | `::test_normalize_idempotent_given_precondition`, `::test_normalize_not_idempotent_on_nested_envelope` | proved |

### Telemetry merge (`Merge.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `get_merge` (leaf-by-leaf definition) | `telemetry.py:33-74` | `test_merge_properties.py::test_updated_matches_model` | proved |
| `updated_right_bias` (last writer wins, receipt time = now) | same | `::test_merge_right_bias_and_no_loss` | proved |
| `updated_untouched` (value and receipt time kept) | same | `::test_merge_right_bias_and_no_loss` | proved for keys without dots |
| `updated_untouched` with a flat key that contains a dot | `telemetry.py:47-50` | `::test_dotted_flat_key_keeps_receipt_time` | **desired, code differs**: newly found; see below |
| `updated_forgets_replaced` (no stale receipt time) | `telemetry.py:47-50,60,69` | `::test_merge_right_bias_and_no_loss` | proved |
| `merge_idem`, `updated_idem_values` | `telemetry.py:33` | `::test_merge_idempotent` | proved |
| `merge_assoc`, `updated_assoc` (for shape-compatible pushes) | same | `::test_merge_assoc_when_compatible` | proved |
| `merge_not_assoc` (the condition is needed) | same | `::test_merge_not_assoc_without_compatibility` | proved |
| `merge_disjoint_comm` (chunk order does not matter) | same | `::test_disjoint_chunks_commute` | proved |

### Plug MQTT view and volt-0 filter (`VoltFilter.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `keeps_known` (a known non-zero voltage is never replaced by 0) | `devices/plug.py:48-49` | `test_plug_view_properties.py::test_volt_trace_safety`, `::test_volt_zero_with_other_keys` | proved |
| `accepts_real` (a real reading is accepted, including the first) | `devices/plug.py:43-65` | `::test_volt_trace_safety` | proved |
| `only_volt_dropped` | `devices/plug.py:48-49` | `::test_volt_zero_with_other_keys` | proved |
| `trace_safety` (no 0 V once a voltage is known) | `devices/plug.py:43-65` | `::test_volt_trace_safety` | proved |
| `untouched_kept`, `seed_adds_missing`, `rest_field_survives_push` (REST state survives pushes) | `devices/plug.py:22-41,52` | `::test_rest_fields_survive_pushes`, `::test_plug_view_matches_model` | proved. Fixed in PR #34; it was C1 |
| `seed_keeps_mqtt` | `devices/plug.py:36-39` | `::test_seed_keeps_mqtt_readings` | proved |
| `seeded_first_zero_filtered` | `devices/plug.py:36-39,48` | `::test_seeded_first_zero_is_filtered` | proved |
| `unseeded_first_zero_visible` | `devices/plug.py:48` | `::test_unseeded_first_zero_is_visible` | quirk: review C16, a pending decision |

### Delivery under clock steps (`Delivery.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `deliver_all` (every message reaches `_on_message`, in order) | `devices/base.py:142-152` | `test_plug_view_properties.py::test_every_message_is_delivered` | proved. Fixed in PR #34; it was C3 |
| `guarded_monotone`, `guarded_drops_on_step_back` (the removed guard) | removed in PR #34 | none (the guard is gone) | proved |

### chgDsgState (`ChgDsg.lean`) and meter counters (`Meter.lean`)

| Theorem | Python | Test | Status |
|---|---|---|---|
| `is_charging_iff`, `missing_code_not_charging` | `models/stream_ultra.py:183-185,250` | `test_meter_chgdsg_properties.py::test_is_charging_iff_code_2` | proved, but the mapping itself is unvalidated (C7) |
| `classify_charging`, `classify_discharging`, `classify_idle`, `classify_sign` | none | none | spec only |
| `code2_means_charging` | `models/stream_ultra.py:185` | none | **open** (`Conjectures.lean`) |
| `parse_projection` | `models/meter.py:96-101` | `::test_meter_parse_is_projection` | proved |
| `today_is_lifetime_sum`, `today_ge_lifetime` (`todayActive` = import + export) | `models/meter.py:97` | `::test_meter_today_is_lifetime_sum_in_recordings` (311 recorded pushes) | quirk: C6. The field name says "today" but the value is lifetime |
| `today_resets_at_midnight` | `models/meter.py:49` | none | **open**, and refuted by the recordings (C6) |
| `delta_no_reset`, `delta_le_cur`, `deltaSum_telescopes` | none (`energyDelta` is proposed) | none | spec only |

### Differential vectors

`test_lean_vectors.py` runs the SDK on the inputs in `lean_vectors.json` and
compares its output with the values Lean computed. The file covers the unit
conversions, brightness, STREAM Wh, the SOC grid of 125 cases (the
`python_current` value always; `desired` when it is known), normalisation of
objects and non-objects, the plug view traces, and merges.

## Known differences between the model and the code

- **C4: SOC unknown reported as 0 %.** Fixed: `select_batt_soc` in `models/stream_ultra.py` implements `select`, and `batt_soc` is `None` while unknown.
- **Receipt-time key collision.** This was found while writing `Merge.lean` and is not in the review. `TelemetryState` records receipt times under dotted strings such as `"a.b"`, so it cannot tell a flat key `"a.b"` from the nested path `a → b`. When a later push sets `a` to a scalar or to a dict, `forget("a")` removes the receipt time of the flat key `"a.b"`, but its value is kept (`telemetry.py:47-50`). A collision also overwrites one receipt time with another. The STREAM parser does produce flat keys `energyStrategyOperateMode.*` (`models/stream_ultra.py:22-25`). So a STREAM push that carries a non-dict `energyStrategyOperateMode`, such as `null`, would drop those receipt times. No recording contains such a push. Keying the times by key tuples would fix it.
- **Legacy heartbeat brightness is unscaled.** This is not modelled. `from_mqtt_payload` passes `brightness` through as-is (`models/plug.py:72`), while REST maps 0–1023 to 0–100 %. No recording contains a heartbeat push, so it is unclear whether the heartbeat value is already a percentage.
