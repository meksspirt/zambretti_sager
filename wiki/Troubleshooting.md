# Troubleshooting

---

## Entities show `Unavailable` at startup or during sensor blips

- **At startup**: Wait until your barometric pressure sensor reports a numeric value. The coordinator subscribes to pressure sensor state changes (`_start_pressure_watcher`, throttled to 60s) and triggers an immediate update as soon as the sensor comes online.
- **Brief sensor dropouts**: Once initialized, `PRESSURE_UNAVAILABLE_GRACE` holds the last valid forecast snapshot for up to **15 minutes** during short Wi-Fi / ESPHome / Zigbee outages. If the sensor remains unavailable longer than 15 minutes, entities switch to `Unavailable` until it recovers.

---

## `Forecast Accuracy (24h)` or `Last Forecast Hit` shows `Unknown`

**Expected behavior.** Both sensors remain `Unknown` (while still exposing `calibration_samples` and `adaptive_damping` attributes) during the first **24 hours** after initial setup or after running `zambretti_sager.reset_calibration`, until the first issued forecast matures and is verified.

---

## Optional sensors (`Frost Risk`, `Fog Risk`, `Apparent Temperature`, `Cloud Base`, `Snow Probability`) show `Unavailable` or `Unknown`

These entities depend on optional weather sensors configured in **Configure**:
- **Snow Probability**, **Apparent Temperature**, and **Frost Risk** require a **Temperature sensor**.
- **Cloud Base (LCL)**, **Fog Probability**, and **Fog Risk** require both **Temperature** and **Humidity** sensors.

---

## Inaccurate forecasts or drifted calibration

| Cause | Fix |
|---|---|
| Altitude above sea level | Enable **Sea Level Pressure Correction**, confirm map coordinates, and configure an outdoor **Temperature sensor**. |
| Barometer already reports MSLP / QNH | Keep **Sea Level Pressure Correction** disabled (the integration also auto-skips common `sea_level`/`mslp`/`qnh`/`relative` sensors). |
| Pre-2.5.0 calibration drift | Call `zambretti_sager.reset_calibration` once in **Developer Tools → Actions/Services**. |
| Snow/sleet counted as missed dry/wet forecast | In **Configure**, set **Rain / Precipitation Sensor** to an all-precipitation sensor (e.g. `sensor.openweathermap_precipitation_kind`) rather than a liquid-only rain sensor. |
| Noisy 1-hPa integer barometer | Normal — v2.5.0+ uses 15-minute uniform resampling and multi-window blending (`6h`/`12h`) to smooth step quantization. |

---

## Altitude not detected or stuck at `0 m`

- **Local-First resolution**: If your coordinates match Home Assistant's configured home location (within `0.005°`) and HA elevation is `> 0 m`, the local elevation is used with zero network calls.
- **Custom coordinates**: Queries Open-Elevation API first, then Open-Meteo Elevation API, and caches the result in the config entry.
- **Legacy `0.0 m` entries**: Automatically re-resolved from coordinates on startup when migrating from pre-2.3.0.
- To force a re-lookup after moving the pin, update **Location** in **Configure** or **Reconfigure** and reload.

---

## Card not displaying (`Custom element doesn't exist: zambretti-weather-card`)

1. Confirm the integration is loaded in **Settings → Devices & Services**.
2. Hard-refresh the browser (`Ctrl+Shift+R`) or clear the mobile Companion App webview cache.
3. In **Storage mode**, verify `/zambretti_sager_card/zambretti-weather-card.js?v=2.5.1` appears under **Settings → Dashboards → Resources**.
4. In **YAML mode**, add the resource manually to `ui-lovelace.yaml`:
   ```yaml
   resources:
     - url: /zambretti_sager_card/zambretti-weather-card.js
       type: module
   ```

---

## Recorder not storing pressure history

Check your `configuration.yaml` to ensure your source barometer is not excluded from Recorder:

```yaml
recorder:
  include:
    entities:
      - sensor.your_pressure_sensor
```

---

## Diagnostics & Debug Logs

### Download Diagnostics
Go to **Settings → Devices & Services → Zambretti and Sager → ⋮ → Download diagnostics**. Coordinates (`latitude`, `longitude`, `location`) are automatically redacted, while full `ForecastData`, coordinator config, history buffer size, and ledger metrics are included.

### Enable Debug Logging

```yaml
logger:
  logs:
    custom_components.zambretti_sager: debug
```

Restart Home Assistant (or call `logger.set_level`) and check **Settings → System → Logs**.

---

## Report an issue

If the problem persists, [open an Issue](https://github.com/meksspirt/zambretti_sager/issues) and include:
- Integration version (currently `2.5.1`)
- Home Assistant Core version
- Downloaded diagnostics JSON (secrets/coordinates are already redacted)
- Relevant debug log output
