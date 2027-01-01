# Forecasting Algorithms

The integration combines classic barometric methods (**Zambretti** and **Sager**) with uniform-grid regression, damped multi-window extrapolation, ensemble consensus, physical atmospheric calculations, and closed-loop self-calibration — all running locally with zero external weather APIs.

---

## 1. Zambretti Algorithm

Developed by **Negretti & Zambra (~1915)** for mechanical barometer forecasters (`calculate_zambretti_index` in `algorithms.py`).

### Trend classification (`ΔP_adj` = S₂ tide-compensated 3-hour delta)

| Trend | Condition (`classify_zambretti_trend`) | Zambretti Index Range | Formula (`p_eff` in hPa) |
|---|---|---|---|
| **Falling** | `ΔP_adj ≤ −1.6 hPa`, hysteresis `≤ −1.3 hPa` when previously falling, or sustained slow drop (`−1.6 < ΔP_adj ≤ −0.8`, `ΔP_6h ≤ −2.0`, `R² ≥ 0.5`) | `1 – 9` | `round(127 − 0.12 · p_eff)` (+1 if `≤ −3.5`, +2 if `≤ −5.0`), clamped `[1, 9]` |
| **Steady** | Otherwise | `10 – 19` | `round(144 − 0.13 · p_eff)`, clamped `[10, 19]` |
| **Rising** | `ΔP_adj ≥ +1.6 hPa`, hysteresis `≥ +1.3 hPa` when previously rising, or sustained slow rise (`+0.8 ≤ ΔP_adj < +1.6`, `ΔP_6h ≥ +2.0`, `R² ≥ 0.5`) | `20 – 32` | `round(185 − 0.16 · p_eff)`, clamped `[20, 32]` |

Strict group-level clamping prevents high-pressure readings from overflowing across trend windows.

### Seasonal, wind & S₂ tide adjustments
- **Semi-diurnal tide ($S_2$)**: `A(φ) = 1.16 · cos³(φ)` peaking at 10:00 / 22:00 local solar time is subtracted from `ΔP_3h` when coordinates are known (`calculate_tide_adjusted_delta_3h`).
- **Seasonal offset** (`±1.0 hPa × seasonal_factor`): summer (`+1`, Jun–Aug in Northern Hemisphere / Dec–Feb in Southern Hemisphere), winter (`−1`), transition months (`0`).
- **Wind offset** (`±1.5 hPa × wind_factor`): polar/continental winds (`N`/`NE` in Northern Hemisphere, `S`/`SE` in Southern) add `+1.5 hPa`; equatorial/oceanic winds (`S`/`SW` in Northern, `N`/`NW` in Southern) subtract `−1.5 hPa`.

The resulting index maps to 27 unique localized forecast states (plus `stable` fallback).

---

## 2. Sager Algorithm (Full Offline 5-Factor Upgrade)

Developed by meteorologist **Raymond M. Sager** (`calculate_sager_forecast` in `algorithms.py`).

### Inputs
1. **Baseline-adjusted pressure (`p_adj`)** with bounded local offset (`±10 hPa` relative to `station_baseline`) and 5-band refinement (`> 1028 hPa` extra fair, `< 995 hPa` extra unsettled):
   - `> 1020 hPa` → **Fair**
   - `1005 – 1020 hPa` → **Changeable**
   - `< 1005 hPa` → **Unsettled**
2. **3-hour tide-adjusted trend (`classify_pressure_trend`)**: `rising_rapidly`, `rising_slowly`, `steady`, `falling_slowly`, `falling_rapidly`.
3. **Wind quadrant** (`northerly`, `easterly`, `southerly`, `westerly`) with Southern Hemisphere inversion (`latitude < 0`).
4. **6-hour wind evolution** (`WindHistoryBuffer.classify_evolution`): `backing`, `veering`, `steady`, `calm` (hemisphere-inverted: backing = approaching cyclone in NH, veering = approaching cyclone in SH).
5. **Sky state proxy** (`classify_sky_state`): synthesized from optional `cloud_sensor` (`%`, daytime `lx`/`W/m²`), `rain`, `humidity`, `cloud_base` (LCL), and `fog_probability`.

Outputs 11 localized Sager states plus `sager_completeness` (`0.25–1.0`).

---

## 3. Uniform-Grid Linear Pressure Trend (`linear_pressure_trend`)

To eliminate burst skew and 1-hPa integer quantization noise from Recorder state-change logs:

1. Readings in the last `6` hours are resampled onto a uniform **15-minute grid** via linear interpolation across gaps up to `8` hours.
2. A **recency-weighted least-squares line** (`w = 1 + 0.8 · (x / span)²`) fits the grid points.
3. Outputs `(trend_rate_3h, trend_r2)` — the 3-hour slope (`hPa/3h`) and coefficient of determination `R² ∈ [0, 1]`.

---

## 4. Extended Extrapolations (`+6h`, `+12h`, `+24h`)

`calculate_extrapolations` (`algorithms.py`) replaces naive linear extrapolation with a multi-stage synoptic model:

1. **Multi-window rate blending** (in `hPa/3h`) using `r12 = (P_now − P_12h)/4`, `r6 = (P_now − P_6h)/2`, `trend_rate_3h`, and `r3 = P_now − P_3h`:
   - `+6h`: `0.40·r12 + 0.35·r6 + 0.15·reg + 0.10·r3`
   - `+12h`: `0.50·r12 + 0.30·r6 + 0.15·reg + 0.05·r3`
   - `+24h`: `0.55·r12 + 0.25·r6 + 0.15·reg + 0.05·r3`
2. **`R²` confidence scaling** applied to **all horizons**:
   - `+6h`: `0.55 + 0.45·R²`
   - `+12h`: `0.50 + 0.50·R²`
   - `+24h`: `0.45 + 0.55·R²`
3. **Wave exhaustion**: attenuates continuing trends during deep anomalies (`|P_now − baseline| > 12 hPa`) or large 12h moves (`> 6 hPa`).
4. **Station baseline reversion**: for `|anomaly| > 16 hPa`, gently pulls `+12h`/`+24h` toward `station_baseline` (up to `±4 hPa`), while avoiding pulling down steady/rising anticyclones (`anomaly > 0` and `r3 ≥ −0.3`).
5. **Exponential synoptic decay**:
   ```text
   f(t) = (τ / 3) · (1 − exp(−t / τ)),   τ = 20 · α   (α ∈ [0.3, 1.0], default 0.65)
   ```
   plus calibrated `pressure_bias` (`0.5×` at `+12h`, `1.0×` at `+24h`), clamped to `[950, 1060] hPa`.

---

## 5. Ensemble Consensus & Confidence

### Ensemble Consensus (`calculate_consensus_forecast`)
Three models vote by coarse severity (`0` = settled, `5` = stormy). Weights adapt dynamically to `sager_completeness`:

| Sager completeness | Zambretti | Sager | Regression |
|---|---|---|---|
| `≥ 0.75` (full offline inputs) | `0.30` | `0.45` | `0.25` |
| `≥ 0.50` | `0.35` | `0.35` | `0.30` |
| `< 0.50` | `0.45` | `0.20` | `0.35` |
| Default (omitted) | `0.40` | `0.30` | `0.30` |

Selects the nearest candidate state (`consensus_state`) and computes `model_divergence = round((max_sev − min_sev) / 5 · 100)`.

### Forecast Confidence (`calculate_forecast_confidence`)
Starts at `40` and adjusts for:
- Present `p_now`, `p_6h`, `p_12h`, `p_24h` (`+10` each), wind (`+7`), humidity (`+5`)
- `trend_r2` (`+5` if `≥ 0.5`, `−5` if `< 0.2`)
- Zambretti vs Sager severity agreement (`+5` on match, up to `−30` on `≥ 2` diff) and `model_divergence` (up to `−20`)
- Pressure sample age (`last_reported`: `−10` >15m, `−20` >30m, `−35` >2h)
- Mid-latitude applicability penalties (`|latitude| < 25°`: `−10`, `< 15°`: `−15`; `altitude > 1000 m`: `−10`, `> 2000 m`: `−15`) with `applicability_warnings`
- Out-of-bounds physical pressure (`−15` outside `[950, 1060] hPa`)

Quantized to `5%` increments with `4%` hysteresis to avoid Recorder churn.

### Buys Ballot Cyclone Bearing (`calculate_cyclone_bearing`)
During falling pressure (`ΔP_adj ≤ −0.7 hPa/3h`) with active wind (`≥ 1.5 m/s`) outside the equatorial band (`|lat| ≥ 10°`), estimates the approximate bearing toward the approaching low-pressure center (`wind_degrees + 110°` in NH, `− 110°` in SH).

---

## 6. Atmospheric, Comfort & Stratus Models

- **Precipitation Probability** (`0–100%`): Combines sea-level pressure tier (`5–90%`), 3h trend modifier (`−35%` to `+30%`, with extra `−10%` rear-of-cyclone clearing when `P < 1010` and `ΔP ≥ +1.6`), humidity (`−15%` to `+15%`), Magnus dew-point spread (`−10%` to `+10%`), wind speed (`+10%` at `≥ 12 m/s`, `−5%` calm high pressure), and calibrated `precip_bias`.
- **Dew Point** (`°C`): Magnus formula (`a = 17.62`, `b = 243.12`).
- **Snow Probability** (`0–100%`): `100%` of precip prob at `T ≤ 1.0 °C`, linear ramp to `0%` at `T ≥ 3.5 °C`.
- **Fog Probability** (`0–100%`): Combines humidity (`≥ 85–98%`), dew-point spread (`≤ 0.5–3.0 °C`), nighttime cooling (`+10`), and low wind (`< 1.0 m/s` → `+15`, `> 6.0 m/s` → `−20`).
- **Apparent Temperature** (`°C`): Environment Canada/NOAA Wind Chill (`T ≤ 10 °C`, wind `≥ 4.8 km/h`), Rothfusz Heat Index (`T ≥ 26.7 °C`, `RH ≥ 40%`), or dry-bulb `T`.
- **Cloud Base / LCL** (`m`): Espy's formula `round(125 · max(0, T − T_dew))`.
- **Barometric Stress** (`0–100%`): Combines `|ΔP_3h|`, `|ΔP_24h|`, and regression instability `(1 − R²)` when `|ΔP_3h| ≥ 0.5`.
- **WMO Tendency Code (`0–8`)**: Uses `P_3h`, `P_1.5h`, and `P_now` (`WMO_STEADY_EPSILON = 0.3 hPa`) per WMO code table 0200.
- **Low-Cloud Stratus Override** (`weather.py`): Upgrades `sunny`/`clear-night` current condition to `cloudy` (`RH ≥ 85%`, `LCL ≤ 400 m`) or `partlycloudy` (`RH ≥ 75%`, `LCL ≤ 700 m`).

---

## 7. Sea Level Correction & History Buffers

When enabled for an absolute barometer (`pressure_util.py`, `coordinator.py`), station pressure is reduced to MSLP using the **PDAS / WMO standard atmosphere** with geopotential height and the **12-hour rolling mean outdoor temperature** (`TemperatureHistoryBuffer`):

```text
H = (R_e × h) / (R_e + h),   R_e = 6356766 m
T_0 = T_s + 0.0065 × H
P_0 = P_s × (T_0 / T_s)^5.255877
```

Raw pressure readings are kept in `_raw_history_buffer` (`25h` capacity) and reduced to `_history_buffer` using the 12-hour mean temperature (rebuilt only on startup, MSLP toggle, or `ΔT_mean ≥ 0.5 °C`), preventing diurnal temperature swings from creating false pressure trends or breathing MSLP baselines. Quiet intervals are resolved by `20`-minute nearest-point matching or bracketed linear interpolation across gaps up to `8` hours (`history.py`). A companion `WindHistoryBuffer` (`7h` capacity) tracks 6-hour backing/veering wind evolution.

---

## 8. Scientific Verification Ledger, Online Calibration & Services

`ForecastLedger` (`ledger.py`) persists up to `200` records (recording at most once every `6` hours):

1. Captures observed pressures at `+6h` (`5.0–7.5h`) and `+12h` (`11.0–13.5h`).
2. Tracks precipitation over a **12-hour window** (`RAIN_VERIFY_WINDOW = 12h`).
3. Flags forecasts issued inside the **09:00 local solar time window** (`07:30–10:30`) to report `morning_accuracy` separately from `non_morning_accuracy`.
4. Computes skill metrics against climatology and baselines:
   - `rain_climatology_rate`, `rain_brier_score`, **`rain_brier_skill_score` (`1 − BS / BS_clim`)**, **`rain_roc_auc`** (exact Mann-Whitney U)
   - **`storm_csi`** and **`storm_f1`** for storm events
   - `mae_6h`, `mae_12h`, `mae_24h`, `skill_score_24h`

After `CALIBRATION_MIN_SAMPLES = 3` verified records, 6 parameters self-tune (closed-loop):

| Parameter | Range (Default) | Method |
|---|---|---|
| `adaptive_damping` | `0.45 – 0.85` (`0.65`, step `0.02`) | Weighted RMSE minimization over `+24h` (`1.0`) and `+6h` (`0.5`) |
| `wind_factor` | `0.25 – 1.75` (`1.0`, step `0.05`) | Strictly from observed rain or weather truth (`actual_state`) |
| `seasonal_factor` | `0.25 – 1.75` (`1.0`, step `0.05`) | Strictly from observed rain or weather truth (`actual_state`) |
| `precip_bias` | `−25.0 – +25.0 %` (`0.0`, step `2.0%`) | From 12h precipitation hits/misses |
| `precip_scale` | `0.55 – 1.25` (`1.0`, step `0.03`) | Online Platt-style Brier-loss minimization around 50% |
| `pressure_bias` | `−2.0 – +2.0 hPa` (`0.0`, step `0.1 hPa`) | Nudges when `|24h error| > 2.0 hPa`; decays toward `0.0` otherwise |

### Response Services
- **`zambretti_sager.export_ledger`** (`SupportsResponse.ONLY`): exports records, summary metrics, and full methodological metadata (formula branch, MSLP reduction, tide compensation, coordinates, altitude, active sensors) as JSON or CSV.
- **`zambretti_sager.get_synoptic_summary`** (`SupportsResponse.ONLY`): returns a structured JSON snapshot (24h pressure trajectory, WMO tendency description, wind evolution, cyclone bearing, LCL, sky state, model divergence, applicability warnings, and ledger metrics) ready for Home Assistant Assist / local LLMs.

---

## Limitations

| Limitation | Explanation |
|---|---|
| Local forecast | Barometric methods do not ingest radar, satellite imagery, or NWP frontal maps |
| Trend warm-up | Full accuracy requires `3–24h` of pressure history in Recorder or memory buffer |
| Short-term horizon | Designed for `3–24` hour synoptic trends rather than multi-day outlooks |
