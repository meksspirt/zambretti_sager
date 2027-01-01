# Configuration

The integration is configured through a **Config Flow** in the Home Assistant UI and can be updated at any time via **Configure** (Options Flow) or **Reconfigure**.

---

## Initial setup wizard

**Settings → Devices & Services → Add Integration → Zambretti and Sager**

| Parameter | Required | Selector / Allowed | Description |
|---|---|---|---|
| **Pressure sensor** | ✅ | `sensor` (`atmospheric_pressure`, `pressure`) | Barometric pressure sensor (`hPa`, `mbar`, `Pa`, `kPa`, `mmHg`, `inHg`, `bar`, `psi`). |
| **Wind direction sensor** | ❌ | `sensor` (any domain `sensor`) | Wind bearing in degrees (`0–360°`, state or `wind_bearing`/`wind_degrees`/`bearing`/`degrees` attribute) or 16-point compass string (`N`, `NNE`, `SW`, …). Improves Zambretti and Sager forecasts. |
| **Wind speed sensor** | ❌ | `sensor` (`device_class: wind_speed`) | Wind speed (`m/s`, `km/h`, `mph`, `kn`, `ft/s`). Used for wind chill, fog probability, precipitation tuning, and the card. |
| **Temperature sensor** | ❌ | `sensor` (`device_class: temperature`) | Outdoor temperature (`°C`, `°F`, `K`) for MSLP reduction, apparent temperature, dew point, cloud base, snow probability, and frost risk. |
| **Humidity sensor** | ❌ | `sensor` (`device_class: humidity`) | Outdoor relative humidity (`%`) for precipitation probability, dew point, fog probability, cloud base, heat index, and stratus override. |
| **Rain / precipitation sensor** | ❌ | `sensor` or `binary_sensor` | Optional precipitation truth sensor used by the 12-hour verification window (binary, enum/string, cumulative counter, or intensity rate). |
| **Cloud / illuminance sensor** | ❌ | `sensor` (any domain `sensor`) | Optional cloud coverage (`%`) or daytime illuminance/irradiance (`lx`/`lux`/`W/m²`) sensor used to refine Sager's sky state estimate. |
| **Rapid drop threshold** | ❌ | `0.3–10.0` (step `0.1` `hPa/3h`, default `1.6`) | 3-hour pressure fall that triggers `binary_sensor.*_pressure_falling_rapidly` and `storm_warning`. |
| **Storm precipitation threshold** | ❌ | `30–100` (step `1` `%`, default `75`) | Minimum precipitation probability required for `binary_sensor.*_storm_warning`. |
| **Frost temperature threshold** | ❌ | `-20.0–10.0` (step `0.1` `°C`, default `2.0`) | Temperature at or below which `binary_sensor.*_frost_risk` turns on. |
| **Fog humidity threshold** | ❌ | `70.0–100.0` (step `1.0` `%`, default `95.0`) | Minimum humidity required (with `fog_probability ≥ 50%`) for `binary_sensor.*_fog_risk`. |
| **Enable sea level correction** | ❌ | boolean (default `false`) | Enable if your sensor reports **absolute** station pressure above sea level. |
| **Location (map)** | ❌ | map coordinates | Pre-filled with your Home Assistant home coordinates; used for hemisphere detection and altitude lookup. |

---

## Rain / precipitation sensor support

The rain sensor selector intentionally allows any `sensor` or `binary_sensor` without a restrictive `device_class`, so all common weather integrations work out of the box (`_get_rain()` in `coordinator.py`):

| Sensor Type | Accepted Values / Behaviour |
|---|---|
| **Binary / Boolean** | `"on"`, `"true"`, `"wet"` → `True`; `"off"`, `"false"`, `"dry"`, `"none"`, `"no"`, `"clear"`, `"no_rain"` → `False`. |
| **String / Enum** (e.g. `sensor.openweathermap_precipitation_kind`) | `"None"` / `"Clear"` → `False`; `"Rain"`, `"Snow"`, `"Drizzle"`, `"Sleet"`, `"Hail"`, `"Rain and Snow"`, `"Mixed"`, or substrings (`rain`, `snow`, `drizzle`, `sleet`, `hail`, `shower`, `precip`) → `True`. |
| **Cumulative Counter** (`state_class: total` / `total_increasing`, or `device_class: precipitation` in `mm`/`cm`/`in`) | Detects active precipitation by positive delta since the previous cycle (handles midnight counter resets). |
| **Intensity / Rate** (`device_class: precipitation_intensity` or `mm/h` / `in/h`) | Applies a trace noise filter: active when `≥ 0.2 mm/h` (or `≥ 0.008 in/h`). |
| **Generic Numeric** | Active when value `> 0`. |

---

## Sea level pressure correction & altitude resolution

Enable **Sea Level Pressure Correction** if your barometer reports **absolute** (station) pressure rather than mean sea level pressure (MSLP/QNH).

### Automatic MSLP/QNH protection
If the pressure sensor's `entity_id` contains `sea_level`, `sealevel`, `mslp`, `relative`, `qnh`, or `barometric` — or its `pressure_type`/`sensor_type`/`type` attribute contains `sea`, `relative`, or `mslp` — the integration logs a warning and skips altitude reduction to prevent double conversion.

### Local-First altitude resolution (`elevation.py`)
Station altitude `h` is resolved in this order and persisted in the config entry:

1. **Persisted entry elevation** (skipped if legacy `0 m` with coordinates present, triggering one-time re-resolution).
2. **Local Home Assistant elevation** — if coordinates match `hass.config.latitude/longitude` within `0.005°` and `hass.config.elevation > 0`.
3. **External APIs** (only when needed for custom coordinates): **Open-Elevation API** first, then **Open-Meteo Elevation API** fallback (cached in memory).
4. **Fallback** to `hass.config.elevation`.

When enabled, pressure is reduced using the **PDAS / WMO standard atmosphere** with geopotential height and the **12-hour rolling mean outdoor temperature** (`TemperatureHistoryBuffer`):

```text
H = (R_e × h) / (R_e + h),   R_e = 6356766 m
T_0 = T_s + 0.0065 × H
P_0 = P_s × (T_0 / T_s)^5.255877
```

---

## Multiple instances

You can add multiple integration instances for different weather stations. Each instance is keyed by a unique `pressure_sensor` (`unique_id = zambretti_sager_<pressure_sensor>`).

---

## Changing settings (Configure / Reconfigure)

- **Settings → Devices & Services → Zambretti and Sager → Configure** (Options Flow) or **⋮ → Reconfigure**.
- Both flows share the same schema: sensors, alert thresholds, sea level correction toggle, and map coordinates.
- Updating coordinates clears the cached elevation so it is re-resolved once on reload.
- Changing the pressure sensor resets the in-memory pressure history buffers and warms them from the Recorder.

---

## Verification ledger & Services

Issued forecasts are stored in `.storage/zambretti_sager.<entry_id>.ledger` (at most every 6 hours, up to 200 records).

### `zambretti_sager.reset_calibration`
Clears verification history and restores all 6 adaptive calibration parameters (`adaptive_damping = 0.65`, `wind_factor = 1.0`, `seasonal_factor = 1.0`, `precip_bias = 0.0%`, `precip_scale = 1.0`, `pressure_bias = 0.0 hPa`):

```yaml
action: zambretti_sager.reset_calibration
# Optional: target a specific config entry
# data:
#   entry_id: "01JABC123DEF456GHI789"
```

### `zambretti_sager.export_ledger` (`SupportsResponse.ONLY`)
Exports verification records, summary skill metrics, and specification metadata (formula branch, MSLP reduction, tide compensation, coordinates, altitude, active sensors) as `json` or `csv`:

```yaml
action: zambretti_sager.export_ledger
data:
  format: csv  # or json
response_variable: ledger_export
```

### `zambretti_sager.get_synoptic_summary` (`SupportsResponse.ONLY`)
Returns a structured JSON synoptic snapshot (24h pressure trajectory, WMO tendency description, wind evolution, cyclone bearing, comfort/atmosphere metrics, forecasts, applicability warnings, and ledger skill metrics) for Home Assistant Assist or local LLMs:

```yaml
action: zambretti_sager.get_synoptic_summary
response_variable: synoptic
```

---

## Integration dependencies

From `manifest.json`:

| Dependency | Purpose |
|---|---|
| `recorder` | Historical pressure warm-up and fallback queries |
| `frontend` | Lovelace card module registration |
| `http` | Serving bundled card and editor JavaScript files |
| `lovelace` | Storage-mode resource management |

Ensure **recorder** is enabled and not excluding your pressure sensor.
