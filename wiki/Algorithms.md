# Forecasting Algorithms

The integration combines classic barometric methods (**Zambretti** and **Sager**) with uniform-grid regression, damped multi-window extrapolation, ensemble consensus, physical atmospheric calculations, and closed-loop self-calibration — all running locally with zero external weather APIs.

---

## 1. Zambretti Algorithm

Developed by **Negretti & Zambra (~1915)** for mechanical barometer forecasters (`calculate_zambretti_index` in `algorithms.py`).

### Trend classification (`ΔP = P_now − P_3h`)

| Trend | 3-Hour Delta (`ΔP`) | Zambretti Index Range | Formula (`p_eff` in hPa) |
|---|---|---|---|
| **Falling** | `≤ −1.6 hPa` | `1 – 9` | `round(127 − 0.12 · p_eff)`, clamped `[1, 9]` |
| **Steady** | `−1.6 < ΔP < +1.6 hPa` | `10 – 19` | `round(144 − 0.13 · p_eff)`, clamped `[10, 19]` |
| **Rising** | `≥ +1.6 hPa` | `20 – 32` | `round(185 − 0.16 · p_eff)`, clamped `[20, 32]` |

Strict group-level clamping prevents high-pressure readings from overflowing across trend windows.

### Seasonal & wind adjustments (`p_eff`)
- **Seasonal offset** (`±1.0 hPa × seasonal_factor`): summer (`+1`, Jun–Aug in Northern Hemisphere / Dec–Feb in Southern Hemisphere), winter (`−1`), transition months (`0`).
- **Wind offset** (`±1.5 hPa × wind_factor`): polar/continental winds (`N`/`NE` in Northern Hemisphere, `S`/`SE` in Southern) add `+1.5 hPa`; equatorial/oceanic winds (`S`/`SW` in Northern, `N`/`NW` in Southern) subtract `−1.5 hPa`.

The resulting index maps to 27 unique localized forecast states (plus `stable` fallback).

---

## 2. Sager Algorithm

Developed by meteorologist **Raymond M. Sager** (`calculate_sager_forecast` in `algorithms.py`).

### Inputs
1. **Pressure zone**:
   - `> 1020 hPa` → **Fair**
   - `1005 – 1020 hPa` → **Changeable**
   - `< 1005 hPa` → **Unsettled**
2. **3-hour pressure trend (`classify_pressure_trend`)**:
   - `rising_rapidly`: `≥ +1.4 hPa`
   - `rising_slowly`: `+0.7 to +1.4 hPa`
   - `steady`: `−0.7 to +0.7 hPa`
   - `falling_slowly`: `−1.4 to −0.7 hPa`
   - `falling_rapidly`: `≤ −1.4 hPa`
3. **Wind quadrant** (`northerly`, `easterly`, `southerly`, `westerly`) from 8-point compass (`N, NE, E, SE, S, SW, W, NW`), with meridional inversion (`northerly ↔ southerly`) when `latitude < 0`.

Outputs 11 localized Sager states.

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
Three models vote by coarse severity (`0` = settled, `5` = stormy):

| Model | Weight | Basis |
|---|---|---|
| **Zambretti** | `0.4` | 3-hour delta + sea-level pressure |
| **Sager** | `0.3` | 3-hour trend + pressure zone + wind quadrant |
| **Regression** | `0.3` | Zambretti evaluated with `trend_rate_3h` |

Selects the nearest candidate state (`consensus_state`) and computes `model_divergence = round((max_sev − min_sev) / 5 · 100)`.

### Forecast Confidence (`calculate_forecast_confidence`)
Starts at `40` and adjusts for:
- Present `p_now`, `p_6h`, `p_12h`, `p_24h` (`+10` each), wind (`+7`), humidity (`+5`)
- `trend_r2` (`+5` if `≥ 0.5`, `−5` if `< 0.2`)
- Zambretti vs Sager severity agreement (`+5` on match, up to `−30` on `≥ 2` diff) and `model_divergence` (up to `−20`)
- Pressure sample age (`last_reported`: `−10` >15m, `−20` >30m, `−35` >2h)
- Out-of-bounds physical pressure (`−15` outside `[950, 1060] hPa`)

Quantized to `5%` increments with `4%` hysteresis to avoid Recorder churn.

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

## 7. Sea Level Correction & History Buffer

When enabled for an absolute barometer (`pressure_util.py`, `coordinator.py`):

```text
P_sea = P_abs / (1 − (0.0065 × h) / (T + 0.0065 × h + 273.15))^5.257
```

Raw pressure readings are kept in `_raw_history_buffer` (`25h` capacity) and reduced to `_history_buffer` using current outdoor temperature (rebuilt only on startup, MSLP toggle, or `ΔT ≥ 0.5 °C`), preventing diurnal temperature swings from creating false pressure trends. Quiet intervals are resolved by `20`-minute nearest-point matching or bracketed linear interpolation across gaps up to `8` hours (`history.py`).

---

## 8. Weighted Verification Ledger & Closed-Loop Self-Calibration

`ForecastLedger` (`ledger.py`) persists up to `200` records (recording at most once every `6` hours):

1. Captures observed pressures at `+6h` (`5.0–7.5h`) and `+12h` (`11.0–13.5h`).
2. Tracks precipitation over a **12-hour window** (`RAIN_VERIFY_WINDOW = 12h`).
3. Verifies at `T+24h` using weighted criteria:
   - `+6h` pressure within `±2.5 hPa` (**30%**)
   - `+12h` pressure within `±3.5 hPa` (**30%**)
   - `+24h` pressure within `±4.0–5.0 hPa` (**20%**)
   - Precipitation (`precip_probability ≥ 50%` vs `rain_observed`, **20%**)
   - Marks `hit` when `score ≥ 0.5` (and severity error `≤ 1`).

After `CALIBRATION_MIN_SAMPLES = 3` verified records, 5 parameters self-tune (closed-loop):

| Parameter | Range (Default) | Method |
|---|---|---|
| `adaptive_damping` | `0.45 – 0.85` (`0.65`, step `0.02`) | Weighted RMSE minimization over `+24h` (`1.0`) and `+6h` (`0.5`) |
| `wind_factor` | `0.25 – 1.75` (`1.0`, step `0.05`) | Strictly from observed rain or weather truth (`actual_state`) |
| `seasonal_factor` | `0.25 – 1.75` (`1.0`, step `0.05`) | Strictly from observed rain or weather truth (`actual_state`) |
| `precip_bias` | `−15.0 – +15.0 %` (`0.0`, step `2.0%`) | From 12h precipitation hits/misses |
| `pressure_bias` | `−2.0 – +2.0 hPa` (`0.0`, step `0.1 hPa`) | Nudges when `|24h error| > 2.0 hPa`; decays toward `0.0` otherwise |

---

## Limitations

| Limitation | Explanation |
|---|---|
| Local forecast | Barometric methods do not ingest radar, satellite imagery, or NWP frontal maps |
| Trend warm-up | Full accuracy requires `3–24h` of pressure history in Recorder or memory buffer |
| Short-term horizon | Designed for `3–24` hour synoptic trends rather than multi-day outlooks |
