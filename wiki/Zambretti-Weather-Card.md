# Zambretti Weather Card

A built-in **Lovelace custom card** (`custom:zambretti-weather-card`, v2.5.1) bundled with the integration. In Storage mode it registers automatically under `/zambretti_sager_card/zambretti-weather-card.js?v=2.5.1` — no manual resource setup required.

**Compiled bundles:**
- `custom_components/zambretti_sager/frontend/zambretti-weather-card.js`
- `custom_components/zambretti_sager/frontend/zambretti-weather-card-editor.js` (lazy-loaded only when editing)

---

## Adding to a dashboard

### Via the UI card picker
1. Open your dashboard → **Edit Dashboard** → **Add Card**
2. Search for **Zambretti Weather Card**
3. Customize settings in the visual editor (all entity IDs are auto-discovered) and save.

### Via YAML
```yaml
type: custom:zambretti-weather-card
```

In most single-station setups, no entity IDs need to be specified manually — the card resolves sibling entities via Home Assistant's `hass.entities` registry (matching `platform: zambretti_sager`, `device_id`, and `translation_key`), with station slug-prefix fallback.

### Lovelace YAML mode
If your dashboard uses `mode: yaml`, add the module to `ui-lovelace.yaml`:

```yaml
resources:
  - url: /zambretti_sager_card/zambretti-weather-card.js
    type: module
```

---

## Card Styles (`card_style`)

| Style | Description |
|---|---|
| `modern` *(default)* | iOS-inspired weather card with adaptive condition gradient, animated SVG weather icon, Sager badge, precipitation gauge, alert chips, confidence/snow/fog/dew-point metrics, verification/calibration badges, `+6h`/`+12h`/`+24h` forecast row, optional trend timeline, and optional 24h chart. |
| `vintage` | Nautical brass aneroid barometer dial with blued-steel current needle, knurled brass 3-hour reference needle, optional 3h trend sub-dial (`show_subdial`), dual `hPa` / `mmHg` scales, Victorian meteorological zones, and engraved brass readout plaque. |
| `tile` | Compact glassmorphic Tile/Mushroom-style layout designed for mobile and dense grid views, wrapping cleanly in narrow columns (`@container (max-width: 360px)`). |

### Grid & Layout Sizing (`getGridOptions` / `getCardSize`)
- Defaults to `columns: 12`, `rows: "auto"`, `min_columns: 6` in Home Assistant Sections views.
- `getCardSize()` returns `2` (`tile`) or `3` (`modern`/`vintage`), plus `+1` if `show_trend` is enabled and `+2` if `show_history` is enabled.

---

## Configuration Options

### Appearance & Display

| Option | Type | Default | Description |
|---|---|---|---|
| `card_style` | string | `"modern"` | `"modern"`, `"vintage"`, or `"tile"`. |
| `compact` | boolean | `false` | Reduces padding, font sizes, and icon dimensions. |
| `language` | string | `"auto"` | `"auto"` (follows HA profile) or any of the 21 supported locale codes. |
| `auto_theme` | boolean | `true` | Dynamically adapts background gradient to weather condition and night mode. |
| `theme_alpha` | number | `100` | Background opacity (`0–100%`) when `auto_theme` is `true`. |
| `custom_bg` | string | `"linear-gradient(135deg,#1565C0 0%,#1976D2 100%)"` | Custom CSS color or gradient when `auto_theme` is `false`. |
| `show_subdial` | boolean | `true` | Vintage mode only: show the 3h pressure trend sub-dial. |
| `show_sager` | boolean | `true` | Show Sager forecast badge/sub-label. |
| `show_precip` | boolean | `true` | Show precipitation probability gauge/indicator. |
| `show_forecasts` | boolean | `true` | Show `+6h`, `+12h`, and `+24h` forecast horizons. |
| `show_alerts` | boolean | `true` | Show active alert chips (rapid drop, storm, frost, fog). |
| `show_metrics` | boolean | `true` | Show forecast confidence, snow/fog probabilities, dew point, and predicted horizon pressures. |
| `show_ledger` | boolean | `true` | Show 24h verification accuracy, last result (`hit`/`miss`), and `α` (`adaptive_damping`). |
| `show_wind` | boolean | `true` | Show wind direction compass/bearing and wind speed. |
| `wind_unit` | string | `"m/s"` | Display wind speed unit: `"m/s"`, `"km/h"`, `"mph"`, or `"kn"`. |
| `show_trend` | boolean | `false` | Show horizontal timeline of recent Zambretti state transitions. |
| `show_history` | boolean | `false` | Show interactive 24-hour sea-level pressure & precipitation chart. |

### Entity Overrides (Optional / Multi-Station)

| Option | Auto-discovered by | Description |
|---|---|---|
| `entity_zambretti` | `translation_key: zambretti_forecast` | Main Zambretti forecast sensor (also selectable in the visual editor for multi-station setups). |
| `entity_wind_speed` | attribute `wind_speed` or picker | Optional dedicated wind speed sensor override (`device_class: wind_speed`). |
| `entity_sager` | `translation_key: sager_forecast` | Sager forecast sensor. |
| `entity_6h` / `entity_12h` / `entity_24h` | `zambretti_forecast_6h` / `_12h` / `_24h` | Extended horizon sensors. |
| `entity_precip` | `precipitation_probability` | Precipitation probability sensor. |
| `entity_pressure` | `sea_level_pressure` | Sea-level pressure sensor (used for barometer dial & chart alignment). |
| `entity_confidence` | `forecast_confidence` | Forecast confidence sensor. |
| `entity_snow` / `entity_fog` | `snow_probability` / `fog_probability` | Snow and fog probability sensors. |
| `entity_accuracy` / `entity_last_hit` / `entity_damping` | `forecast_accuracy_24h` / `last_forecast_hit` / `adaptive_damping` | Verification & calibration sensors. |
| `entity_alert_pressure` / `entity_alert_storm` / `entity_alert_frost` / `entity_alert_fog` | matching binary sensor keys | Alert binary sensors. |

### Full YAML example

```yaml
type: custom:zambretti-weather-card
entity_zambretti: sensor.weather_station_zambretti_forecast
card_style: modern
compact: false
language: auto
auto_theme: true
theme_alpha: 100
show_sager: true
show_precip: true
show_forecasts: true
show_alerts: true
show_metrics: true
show_ledger: true
show_wind: true
wind_unit: km/h
show_trend: true
show_history: true
```

---

## Interactive & Visual Features

- **`hass-more-info` dialogs**: Clicking (or pressing `Enter`/`Space` on) the main forecast, Sager badge, `+6h`/`+12h`/`+24h` tiles, precipitation gauge, wind chip, metrics, ledger badges, or vintage barometer dial opens Home Assistant's native entity details dialog.
- **Interactive 24h chart scrubbing**: Touch or mouse hover/drag across the 24h chart displays a tracker dot, vertical guide line, floating tooltip, and live readout with past timestamp, sea-level-aligned pressure, and precipitation probability. IQR outlier filtering removes spikes caused by unit/MSLP changes.
- **Animated SVG icons & Night Mode**: Smooth animations for sun, crescent moon + twinkling stars (`is_night`), partly cloudy, cloudy, rain, pouring, thunderstorm, snow, and wind.
- **Graceful unavailable/unknown handling**: Missing or unavailable sensors render `"—"` and dim via `.is-unavailable` instead of showing misleading fallback numbers.
- **Performance & Security**:
  - Full DOM render runs only on first load, style/availability change, or weather icon change; subsequent updates patch text, gauges, and SVG needles in place without restarting SVG animations.
  - Background tabs pause WebSocket history polling via `visibilitychange`.
  - All dynamic strings are escaped via `escapeHtml()`, and theme backgrounds use CSSOM `style.background` assignments.
