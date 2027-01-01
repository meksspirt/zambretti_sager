# Development

Information for contributors and developers.

---

## Project structure

```text
zambretti_sager/
├── custom_components/zambretti_sager/
│   ├── __init__.py          # Domain setup, reset/export/synoptic services, WS version, frontend init
│   ├── algorithms.py        # Zambretti, Sager, linear regression, extrapolations, consensus, WMO, comfort
│   ├── binary_sensor.py     # 4 configurable alert binary sensors
│   ├── config_flow.py       # Config, Reconfigure, and Options flows
│   ├── const.py             # Domain, version, event names, defaults, config keys
│   ├── coordinator.py       # DataUpdateCoordinator, outage grace, pressure watcher, sensor readers
│   ├── device_trigger.py    # Device automation triggers bound to bus events
│   ├── diagnostics.py       # Redacted diagnostics export
│   ├── elevation.py         # Local-First elevation service + Open-Elevation / Open-Meteo fallback
│   ├── entity.py            # Shared ZambrettiEntity base (DeviceEntryType.SERVICE)
│   ├── forecast_engine.py   # Pure domain ForecastEngine & ForecastData / WeatherObservations
│   ├── history.py           # Rolling Pressure (25h), Wind (7h), and Temperature (12h) buffers & Recorder queries
│   ├── icons.json           # State-based MDI icons
│   ├── ledger.py            # Persistent weighted multi-horizon verification ledger & self-calibration
│   ├── manifest.json        # Integration metadata (version 2.6.0, hassfest-ordered)
│   ├── pressure_util.py     # Pressure unit normalization & PDAS geopotential MSLP formula
│   ├── sensor.py            # 22 declarative sensors (15 primary + 7 diagnostic) + _unrecorded_attributes
│   ├── services.yaml        # reset_calibration, export_ledger, get_synoptic_summary schemas
│   ├── strings.json         # Base English localization keys
│   ├── weather.py           # Native WeatherEntity (hourly +6h/+12h/+24h, daily +24h, stratus override)
│   ├── brand/               # icon.png, logo.png
│   ├── frontend/            # Static HTTP mount (/zambretti_sager_card) with compiled JS bundles only
│   │   ├── __init__.py
│   │   ├── zambretti-weather-card.js
│   │   └── zambretti-weather-card-editor.js
│   └── translations/        # 21 locale JSON files (100% key parity with strings.json)
├── frontend_src/            # Unbundled ES module sources for the card and visual editor
│   ├── zambretti-card-i18n.js
│   ├── zambretti-weather-card.src.js
│   └── zambretti-weather-card-editor.src.js
├── scripts/                 # Translation & card i18n generators + locale_overlays/
├── tests/                   # 201 pytest unit tests
├── .github/workflows/
│   ├── hacs.yaml            # HACS validation
│   ├── hassfest.yaml        # Home Assistant manifest/strings validation
│   ├── release.yaml         # Tagged GitHub release archive builder
│   └── test.yaml            # Ruff lint/format, pytest (>=95% coverage, Py 3.12/3.13), esbuild check
├── hacs.json
├── package.json             # esbuild scripts for frontend_src -> custom_components/.../frontend/
├── pyproject.toml           # Ruff & pytest configuration
├── CHANGELOG.md
└── README.md
```

---

## Key components

### Coordinator (`coordinator.py`)
- Update interval: `5` minutes, plus a throttled (`60s`) pressure state-change watcher.
- Maintains a `25h` raw hPa rolling buffer (`_raw_history_buffer`) and MSLP-corrected buffer (`_history_buffer`), rebuilding MSLP history only on initialization, mode toggle, or `ΔT ≥ 0.5 °C`.
- Holds the last valid `ForecastData` for `15` minutes (`PRESSURE_UNAVAILABLE_GRACE`) across brief pressure sensor dropouts.
- Fires bus events (`EVENT_FORECAST_CHANGED`, `EVENT_HORIZON_CHANGED`, `EVENT_PRESSURE_DROP`).

### Entity suffixes (`entity.py`, `sensor.py`, `binary_sensor.py`, `weather.py`)
All entity `unique_id` values follow `{entry_id}_{key}`:
- **Weather**: `weather`
- **Primary sensors**: `zambretti`, `sager`, `zambretti_6h`, `zambretti_12h`, `zambretti_24h`, `sea_level_pressure`, `pressure_trend_3h`, `pressure_change_24h`, `precipitation_probability`, `snow_probability`, `fog_probability`, `apparent_temperature`, `cloud_base`, `barometric_stress`, `forecast_confidence`
- **Diagnostic sensors**: `station_pressure`, `wmo_tendency_code`, `model_divergence`, `forecast_accuracy_24h`, `last_forecast_hit`, `adaptive_damping`, `last_update`
- **Binary sensors**: `pressure_falling_rapidly`, `storm_warning`, `frost_risk`, `fog_risk`

### Frontend build pipeline (`frontend_src/` → `frontend/`)
`custom_components/zambretti_sager/frontend/` contains **only** the compiled ESM bundles (plus `__init__.py`). After editing files in `frontend_src/`:

```bash
npm install
npm run build
```

Bump `VERSION` in `const.py`, `manifest.json`, `package.json`, and `frontend_src/zambretti-weather-card.src.js` together so cache-busted URLs (`?v=<VERSION>`) and `test_metadata_and_translations.py` stay synchronized.

---

## Testing & Linting

Run the same checks locally that CI enforces:

```bash
# Lint & formatting
ruff check .
ruff format --check .

# Unit tests (186 tests) with >= 95% coverage gate
pytest -v --cov=custom_components/zambretti_sager --cov-fail-under=95 tests/

# Frontend bundle freshness check
npm run build
git diff --exit-code custom_components/zambretti_sager/frontend/
```

---

## CI/CD

| Workflow | Trigger | Checks |
|---|---|---|
| `test.yaml` | push / PR (`main`, `master`) | `ruff check`, `ruff format --check`, `pytest` (Python `3.12` & `3.13`, `>= 95%` cov), `esbuild` bundle diff |
| `hassfest.yaml` | push / PR / daily | Home Assistant `hassfest` validation |
| `hacs.yaml` | push / PR / daily | HACS integration validation |
| `release.yaml` | semver tags | Extracts `CHANGELOG.md` notes and attaches `zambretti_sager.zip` |

---

## Dependencies

- **Python**: `requirements: []` in `manifest.json` (no external PyPI dependencies).
- **Test/Dev**: `pytest`, `pytest-asyncio`, `pytest-cov`, `voluptuous`, `aiohttp`, `ruff`, and Node.js `22` + `esbuild` for card bundling.
