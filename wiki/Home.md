# Zambretti & Sager Weather Forecaster

A **Home Assistant custom integration** that forecasts weather locally using the classic **Zambretti** and **Sager** barometric algorithms — no cloud weather API subscription required.

| | |
|---|---|
| **Version** | `2.6.1` |
| **Domain** | `zambretti_sager` |
| **Integration Type** | `service` (`iot_class: calculated`) |
| **HACS** | ✅ Supported |
| **License** | MIT |
| **Author** | Maksym ([@meksspirt](https://github.com/meksspirt)) |

---

## Features

- **Native Weather Entity** — `weather` platform with `FORECAST_HOURLY` (`+6h`, `+12h`, `+24h`), `FORECAST_DAILY` (`+24h`), per-horizon `is_night` & precipitation probability, `clear-night`, `snowy`, `snowy-rainy`, `fog`, and low-cloud stratus override (`RH` + `LCL`)
- **27 Zambretti States** — derived from the 32-point Zambretti scale (plus `stable`), S₂ tide-compensated 3h trends, slow-front 6h detection with hysteresis, storm boost, hemisphere-aware season, and wind direction
- **11 Offline 5-Factor Sager States** — baseline-adjusted pressure zone, tide-compensated 3h trend, hemisphere-aware wind quadrant, 6h wind evolution (`backing`/`veering`), and sky state proxy (with optional `cloud_sensor`)
- **Extended Forecasts (`+6h`, `+12h`, `+24h`)** — multi-window rate blending (`12h`/`6h`/regression/`3h`), uniform 15-minute resampled recency-weighted regression, `R²` scaling on all horizons, exponential synoptic decay, deep-anomaly wave exhaustion, and station-baseline reversion
- **22 Sensors & 4 Alert Binary Sensors** — precipitation/snow/fog probabilities, apparent temperature (Wind Chill & Heat Index), cloud base (Espy's LCL), barometric stress, WMO `0–8` tendency, PDAS sea-level (12h mean temp) & station pressure, Buys Ballot cyclone bearing, `forecast_confidence`, `model_divergence`, and configurable alerts
- **Dynamic Ensemble Consensus** — Zambretti, Sager, and pressure-regression consensus with weights driven by `sager_completeness`
- **Scientific Verification Ledger** — scores `+6h`, `+12h`, `+24h` pressures and a 12-hour precipitation window, exposing `forecast_accuracy_24h` (`mae_6h`/`12h`/`24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`, `rain_climatology_rate`, `rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, `morning_accuracy`, `non_morning_accuracy`) and `last_forecast_hit`
- **Closed-Loop 6-Parameter Self-Calibration** — adapts `adaptive_damping`, `wind_factor`, `seasonal_factor`, `precip_bias` (`±25%`), `precip_scale` (Brier loss), and `pressure_bias` from verified outcomes
- **Services for Science & Assist/LLMs** — `reset_calibration`, `export_ledger` (JSON/CSV), and `get_synoptic_summary` (structured JSON snapshot)
- **Local-First Altitude & MSLP Protection** — temperature-compensated barometric reduction with automatic MSLP/QNH detection, Local-First altitude resolution, and 15-minute sensor outage grace period
- **Built-in Lovelace Card** — `Modern`, `Vintage Aneroid Barometer`, and `Compact Tile` styles with visual editor, animated SVG icons, `hass-more-info` dialogs, and interactive 24h chart scrubbing
- **Localization** — **21 locales** across Home Assistant backend and Lovelace card/editor

---

## Quick Start

1. Install via [HACS](Installation) or manually
2. Configure the integration in **Settings → Devices & Services → Add Integration → Zambretti and Sager**
3. Add the [Zambretti Weather Card](Zambretti-Weather-Card) to your dashboard

[![Install with HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=meksspirt&repository=zambretti_sager&category=integration)

[![Open in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zambretti_sager)

---

## Requirements

- Home Assistant **2024.1.0** or newer
- Barometric pressure sensor (`hPa`, `mbar`, `Pa`, `kPa`, `mmHg`, `inHg`, `bar`, `psi`)
- Optional: wind direction, wind speed, outdoor temperature, outdoor humidity, rain/precipitation, and cloud/illuminance sensors

---

## Wiki Pages

| Page | Description |
|---|---|
| [Installation](Installation) | HACS and manual setup, upgrades, and removal |
| [Configuration](Configuration) | Setup wizard, thresholds, rain sensors, and services |
| [Sensors](Sensors) | All 27 entities, attributes, states, events, and triggers |
| [Lovelace Card](Zambretti-Weather-Card) | Card styles, options, visual editor, and auto-discovery |
| [Algorithms](Algorithms) | Zambretti, Sager, extrapolations, ledger, and calibration |
| [Localization](Localization) | Supported 21 locales and translation scripts |
| [Troubleshooting](Troubleshooting) | Diagnostics, outage grace, and common fixes |
| [Development](Development) | Project structure, frontend build, tests, and CI |
| [Roadmap](Roadmap) | Project status, shipped milestones, and version history |

---

## Support

- 🐛 [Report a bug](https://github.com/meksspirt/zambretti_sager/issues)
- 📖 [Repository README](https://github.com/meksspirt/zambretti_sager)
- 📋 [Changelog](https://github.com/meksspirt/zambretti_sager/blob/main/CHANGELOG.md)
