# Zambretti & Sager Weather Forecaster

Classic local barometric weather forecasting for Home Assistant with a built-in Lovelace card. No cloud API keys required — just your local sensors.

## What does it do?

Provides local short-term weather forecasts by combining classic barometric algorithms with modern trend smoothing and self-verification:

- **Zambretti Forecast** — 27 localized states from the 32-point scale based on 3-hour pressure trends, season, and wind direction
- **Sager Weathercaster** — pressure-zone, 3-hour trend, and hemisphere-aware wind-quadrant forecast (11 states)
- **Extended Horizons (`+6h`, `+12h`, `+24h`)** — multi-window rate blending, 15-minute resampled regression, and exponential synoptic decay
- **Native `weather` Entity** — hourly (`+6h`, `+12h`, `+24h`) and daily (`+24h`) forecasts, night mode, snow/sleet/fog mapping, and low-cloud stratus detection (`RH` + `LCL`)
- **22 Sensors & 4 Alert Binary Sensors** — precipitation, snow, and fog probabilities; apparent temperature; cloud base (LCL); barometric stress; WMO tendency; sea-level & station pressure; `forecast_confidence`; `model_divergence`; and alerts for rapid pressure drops, storms, frost, and fog
- **Weighted Verification Ledger & Self-Calibration** — scores forecasts across `+6h`, `+12h`, `+24h`, and a 12-hour precipitation window, tuning 5 station parameters automatically (`zambretti_sager.reset_calibration` service included)
- **Device Triggers & Bus Events** — automation triggers for forecast changes, horizon updates, and rapid pressure drops
- **21 Locales** — full Home Assistant and Lovelace card localization

## Built-in Lovelace Card

An interactive Lovelace card (`Modern`, `Compact Tile`, and `Vintage Aneroid Barometer` styles) with a visual editor is **bundled and registered automatically** — no manual resource setup needed in Storage mode.

After installing via HACS and restarting Home Assistant, add the card from the UI card picker or via YAML:

```yaml
type: custom:zambretti-weather-card
```

Sibling entities are discovered automatically via the Home Assistant entity registry. Override `entity_zambretti` in the visual editor or YAML only if you run multiple stations.

## Requirements

- Home Assistant `2024.1.0` or newer
- Barometric pressure sensor (`hPa`, `mbar`, `Pa`, `kPa`, `mmHg`, `inHg`, `bar`, `psi`)
- Optional: wind direction, wind speed, outdoor temperature, outdoor humidity, and rain/precipitation sensors

## Setup

1. Install via HACS and restart Home Assistant
2. Add the integration under **Settings → Devices & Services → Add Integration → Zambretti and Sager**
3. Select your pressure sensor and any optional sensors
4. Confirm your station coordinates on the map and enable **Sea Level Pressure Correction** if your sensor reports absolute station pressure
5. Optionally adjust alert thresholds via **Configure**

27 entities (1 `weather`, 22 `sensor`, 4 `binary_sensor`) are created automatically under a single device. See the [GitHub Wiki](https://github.com/meksspirt/zambretti_sager/wiki) for full documentation.
