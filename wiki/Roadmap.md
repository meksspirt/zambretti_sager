# Roadmap

Current project status and development history.

---

## Current status — `v2.6.1` ✅

| Component | Status |
|---|---|
| Zambretti (S₂ tide, slow-front, hysteresis, storm boost) & 5-factor offline Sager | ✅ v2.6.0 |
| Multi-window synoptic decay extrapolations (`+6h`/`+12h`/`+24h`) | ✅ v2.5.0+ |
| PDAS geopotential MSLP reduction with 12h rolling mean temperature | ✅ v2.6.0 |
| Low-cloud stratus override (`RH` + `LCL`) & per-horizon `is_night` | ✅ v2.5.0+ |
| 22 sensors + 4 configurable alert binary sensors + 1 `weather` entity | ✅ Stable |
| Dynamic ensemble consensus, `model_divergence`, `forecast_confidence`, cyclone bearing | ✅ v2.6.0 |
| Scientific ledger (`BSS`, `ROC AUC`, `CSI`/`F1`, morning solar split, `export_ledger`) | ✅ v2.6.0 |
| Closed-loop 6-parameter self-calibration (`precip_scale` Brier loss) + `reset_calibration` | ✅ v2.6.0 |
| Assist / LLM synoptic summary service (`get_synoptic_summary`) | ✅ v2.6.0 |
| 15-min pressure outage grace & Recorder DB shielding | ✅ v2.5.0+ |
| Config, Reconfigure, and Options Flows (incl. optional `cloud_sensor`) | ✅ v2.6.0 |
| Lovelace Weather Card (`Modern`, `Vintage`, `Tile`) + Visual Editor | ✅ v2.6.0 |
| 21-locale translation parity (`strings.json` + card/editor i18n) | ✅ v2.6.0 |
| CI (`ruff`, `pytest ≥95%` on Py 3.12/3.13, `esbuild`, `hassfest`, `hacs`) | ✅ Configured |

---

## Completed

- [x] Core Zambretti (27 unique states) & wind-refined Sager (11 states)
- [x] Multi-window rate blending, 15-min resampled regression, and exponential synoptic decay (`+6h`/`+12h`/`+24h`)
- [x] Native `weather` entity with hourly/daily forecasts, `snowy`/`snowy-rainy`/`fog`/`clear-night`, and stratus override
- [x] Precipitation, snow, and fog probabilities + dew point, apparent temperature, cloud base (LCL), barometric stress, WMO `0–8` tendency
- [x] Multiple pressure units (`hPa`, `mbar`, `Pa`, `kPa`, `mmHg`, `inHg`, `bar`, `psi`)
- [x] Local-First elevation resolution with Open-Elevation / Open-Meteo fallbacks and MSLP auto-detection
- [x] Ensemble consensus (`model_divergence`) and hysteresis-smoothed `forecast_confidence`
- [x] Weighted multi-horizon verification ledger (`mae_6h`/`12h`/`24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`)
- [x] Closed-loop 5-parameter self-calibration (`adaptive_damping`, `wind_factor`, `seasonal_factor`, `precip_bias`, `pressure_bias`) + `zambretti_sager.reset_calibration`
- [x] All-precipitation sensor support (binary, string/enum, cumulative, rate with trace filter)
- [x] Configurable alert binary sensors, device triggers, bus events, and redacted diagnostics
- [x] Lovelace card (`Modern`, `Vintage Aneroid`, `Tile`) with responsive Section grid (`12` cols), animated SVG icons, interactive 24h chart scrubbing, `hass-more-info`, and lazy-loaded visual editor
- [x] 21-locale translation parity and XSS-hardened card rendering

---

- [x] Full offline 5-factor Sager (6h wind evolution backing/veering, sky state proxy + optional `cloud_sensor`, baseline offset, dynamic ensemble weights)
- [x] Zambretti slow-front detection, hysteresis, severe drop boost, S₂ semi-diurnal tide compensation, and PDAS 12h-mean-temperature MSLP reduction
- [x] Low-latitude (`|lat| < 25°`) & high-altitude (`> 1000 m`) confidence penalties and Buys Ballot cyclone bearing
- [x] Scientific verification metrics (`rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, `morning_accuracy`, online `precip_scale` Brier calibration)
- [x] Forecast ledger CSV/JSON export service (`zambretti_sager.export_ledger`)
- [x] Synoptic JSON summary service for HA Assist / LLM tools (`zambretti_sager.get_synoptic_summary`)

## Planned

- [ ] **HACS default repository** — inclusion in the official HACS default catalog
- [ ] **Ledger visualization** — optional accuracy/error trend view in the Lovelace card
- [ ] **Notification blueprint** — ready-to-import Home Assistant blueprint for storm and frost alerts

---

## Ideas (backlog)

- Multi-sensor pressure averaging
- Optional external benchmark comparison helper (e.g. Met.no / OpenWeatherMap)

---

## How to influence the roadmap

1. ⭐ Star the [GitHub repo](https://github.com/meksspirt/zambretti_sager)
2. 💬 [Open an Issue](https://github.com/meksspirt/zambretti_sager/issues) with a suggestion
3. 🔧 Submit a Pull Request
4. 🌍 Help translate or refine a locale

---

## Version history

Full changelog: [CHANGELOG.md](https://github.com/meksspirt/zambretti_sager/blob/main/CHANGELOG.md)

| Version | Date | Highlights |
|---|---|---|
| **2.6.1** | 2027-01-01 | Propagate `delta_6h` and `trend_r2` into `regression_state` and `+6h`/`+12h`/`+24h` horizon forecasts so sustained fronts stay in the falling/rising branch |
| **2.6.0** | 2027-01-01 | Offline 5-factor Sager (`backing`/`veering`, sky proxy, `cloud_sensor`), S₂ tide, PDAS 12h-mean-temp MSLP, slow-front Zambretti + storm boost, `BSS`/`ROC AUC`/`CSI`/`F1`, `precip_scale`, `export_ledger`, `get_synoptic_summary`, Buys Ballot cyclone bearing |
| **2.5.2** | 2026-12-26 | Added `weather_alerts.forecasts` category to `manifest.json` for HACS compliance |
| **2.5.1** | 2026-12-16 | Weighted multi-horizon scoring (`+6h`/`+12h`/`+24h` + 12h rain), all-precipitation selector, trace filter, calmer `pressure_bias` |
| **2.5.0** | 2026-12-04 | Multi-window decay extrapolation, 15-min resampled regression, stratus override, closed-loop calibration, 15-min outage grace, `frontend_src/` split |
| **2.4.1** | 2026-11-28 | Pressure watcher `async_request_refresh` task scheduling fix |
| **2.3.2** | 2026-11-17 | Full 21-locale card localization (trends, compass, wind units, chart labels) |
| **2.3.1** | 2026-11-17 | Card readability & Tile layout polish, `Unknown` before 24h verification, auto legacy `0 m` elevation migration |
| **2.3.0** | 2026-11-17 | `apparent_temperature`, `cloud_base`, `barometric_stress`, `reset_calibration` service, full calibration, card v2.3.0 |
| **2.2.0** | 2026-11-17 | Ensemble consensus, verification ledger, adaptive damping, alert binary sensors, device triggers & bus events |
| **2.1.2** | 2026-11-16 | Sections `12`-col default grid & responsive narrow Tile container queries |
| **2.1.0** | 2026-11-08 | HA Quality Scale architecture, `ZambrettiEntity`, `icons.json`, 21-locale parity, `hass-more-info` |
| **2.0.0** | 2026-10-20 | Recorder shielding (`_unrecorded_attributes`), synoptic damping, Southern Hemisphere support, multi-station picker |
