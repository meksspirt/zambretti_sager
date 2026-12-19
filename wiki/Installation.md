# Installation

## Via HACS (recommended)

### One-click install

[![Install with HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=meksspirt&repository=zambretti_sager&category=integration)

### Manual HACS setup

1. Open **HACS → Integrations**
2. Click **⋮ → Custom repositories**
3. Add URL: `https://github.com/meksspirt/zambretti_sager`
4. Category: **Integration**
5. Click **Download**
6. Restart Home Assistant

---

## Manual installation

1. Copy the `custom_components/zambretti_sager` folder into your Home Assistant `custom_components` directory
2. Restart Home Assistant

Expected structure after installation:

```text
config/
└── custom_components/
    └── zambretti_sager/
        ├── __init__.py
        ├── algorithms.py
        ├── binary_sensor.py
        ├── config_flow.py
        ├── const.py
        ├── coordinator.py
        ├── device_trigger.py
        ├── diagnostics.py
        ├── elevation.py
        ├── entity.py
        ├── forecast_engine.py
        ├── history.py
        ├── icons.json
        ├── ledger.py
        ├── manifest.json
        ├── pressure_util.py
        ├── sensor.py
        ├── services.yaml
        ├── strings.json
        ├── weather.py
        ├── brand/
        │   ├── icon.png
        │   └── logo.png
        ├── frontend/
        │   ├── __init__.py
        │   ├── zambretti-weather-card.js
        │   └── zambretti-weather-card-editor.js
        └── translations/
            └── (21 locale JSON files)
```

---

## First run

After installation and restart:

[![Open in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zambretti_sager)

Or go to **Settings → Devices & Services → Add Integration → Zambretti and Sager**.

Then follow the steps on the [Configuration](Configuration) page.

---

## Updating

### HACS
HACS shows available updates automatically. Install the update and restart Home Assistant.

### Manual
Replace `custom_components/zambretti_sager` with the latest version from the repository and restart Home Assistant.

### Upgrade notes for v2.5.x
- **Upgrading from pre-2.5.0**: Run the `zambretti_sager.reset_calibration` service once in **Developer Tools → Actions/Services** to clear any pre-2.5.0 drifted calibration factors.
- **Rain / Precipitation sensor**: If you previously configured a liquid-only rain sensor (e.g. `sensor.openweathermap_rain_intensity`), consider switching to an all-precipitation sensor (e.g. `sensor.openweathermap_precipitation_kind`) in **Configure** so snow and mixed precipitation are also verified.
- **Legacy `0 m` elevation migration**: Stations upgraded from pre-2.3.0 with a persisted `0.0 m` elevation automatically re-resolve altitude from their coordinates on startup.

---

## Uninstalling

1. **Settings → Devices & Services → Zambretti and Sager → ⋮ → Delete**
   - When the last integration entry is removed, `async_remove_entry` automatically unregisters the Lovelace card resource from Home Assistant storage and removes the station's device.
2. Remove the integration via **HACS → Remove** (or delete `custom_components/zambretti_sager` manually).
3. Restart Home Assistant.
