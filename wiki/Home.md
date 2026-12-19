# Zambretti & Sager Weather Forecaster

A **Home Assistant custom integration** that forecasts weather locally using the classic **Zambretti** and **Sager** barometric algorithms — no cloud weather API subscription required.

| | |
|---|---|
| **Version** | `2.5.1` |
| **Domain** | `zambretti_sager` |
| **Integration Type** | `service` (`iot_class: calculated`) |
| **HACS** | ✅ Supported |
| **License** | MIT |
| **Author** | Maksym ([@meksspirt](https://github.com/meksspirt)) |

---

## Features

- **Native Weather Entity** — `weather` platform with `FORECAST_HOURLY` (`+6h`, `+12h`, `+24h`), `FORECAST_DAILY` (`+24h`), per-horizon `is_night` & precipitation probability, `clear-night`, `snowy`, `snowy-rainy`, `fog`, and low-cloud stratus override (`RH` + `LCL`)
- **27 Zambretti States** — derived from the 32-point Zambretti scale (plus `stable`), 3-hour barometric trends, hemisphere-aware season, and wind direction
- **11 Sager States** — wind-refined synoptic forecast combining pressure zone, 3-hour trend, and wind quadrant (with Southern Hemisphere inversion)
- **Extended Forecasts (`+6h`, `+12h`, `+24h`)** — multi-window rate blending (`12h`/`6h`/regression/`3h`), uniform 15-minute resampled recency-weighted regression, `R²` scaling on all horizons, exponential synoptic decay, deep-anomaly wave exhaustion, and station-baseline reversion
- **22 Sensors & 4 Alert Binary Sensors** — precipitation/snow/fog probabilities, apparent temperature (Wind Chill & Heat Index), cloud base (Espy's LCL), barometric stress, WMO `0–8` tendency, sea-level & station pressure, `forecast_confidence`, `model_divergence`, and configurable alerts (`pressure_falling_rapidly`, `storm_warning`, `frost_risk`, `fog_risk`)
- **Ensemble Consensus** — weighted Zambretti (`0.4`), Sager (`0.3`), and pressure-regression (`0.3`) consensus
- **Weighted Multi-Horizon Verification Ledger** — scores `+6h`, `+12h`, `+24h` pressures and a 12-hour precipitation window, exposing `forecast_accuracy_24h` (`mae_6h`, `mae_12h`, `mae_24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`) and `last_forecast_hit`
- **Closed-Loop Self-Calibration** — adapts `adaptive_damping`, `wind_factor`, `seasonal_factor`, `precip_bias`, and `pressure_bias` from verified outcomes (with `zambretti_sager.reset_calibration` service)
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
- Optional: wind direction, wind speed, outdoor temperature, outdoor humidity, and rain/precipitation sensors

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
