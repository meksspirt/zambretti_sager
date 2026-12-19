# Localization

The integration and Lovelace card + visual editor support **21 locales** with **100% key parity** enforced by automated tests (`tests/test_metadata_and_translations.py`).

---

## Supported languages (21)

| Language | HA / Card Code |
|---|---|
| 🇬🇧 English | `en` |
| 🇩🇪 German | `de` |
| 🇦🇹 German (Austria) | `de-AT` |
| 🇪🇸 Spanish | `es` |
| 🇫🇷 French | `fr` |
| 🇮🇹 Italian | `it` |
| 🇳🇱 Dutch | `nl` |
| 🇵🇱 Polish | `pl` |
| 🇵🇹 Portuguese | `pt` |
| 🇷🇺 Russian | `ru` |
| 🇺🇦 Ukrainian | `uk` |
| 🇨🇳 Chinese (Simplified) | `zh-Hans` |
| 🇹🇼 Chinese (Traditional) | `zh-Hant` |
| 🇯🇵 Japanese | `ja` |
| 🇰🇷 Korean | `ko` |
| 🇨🇿 Czech | `cs` |
| 🇸🇪 Swedish | `sv` |
| 🇩🇰 Danish | `da` |
| 🇳🇴 Norwegian | `nb` |
| 🇭🇺 Hungarian | `hu` |
| 🇹🇷 Turkish | `tr` |

---

## Home Assistant backend translations

Config Flow, Options Flow, Reconfigure Flow, entity names, all 27 Zambretti states, 11 Sager states, `last_forecast_hit` states (`hit`/`miss`), device triggers, exceptions (`invalid_pressure`), and the `reset_calibration` service automatically use your Home Assistant profile language (**Profile → Language**).

Translation files live in `custom_components/zambretti_sager/translations/*.json`, generated from `strings.json` and `scripts/locale_overlays/`.

---

## Lovelace card & editor localization

The card (`zambretti-weather-card.js`) and visual editor (`zambretti-weather-card-editor.js`) localize all forecast labels, pressure trend badges (`Rising Fast` … `Falling Fast`), 16-point compass directions, wind speed units, section headers (`Trend`, `24h`), chart labels, vintage barometer dial labels, alert chips, and editor fields across all 21 locales.

You can follow your Home Assistant profile language (`language: auto`, default) or force a specific locale in the visual editor or YAML:

```yaml
type: custom:zambretti-weather-card
language: de
```

---

## Adding or updating a language

1. Add or edit `scripts/locale_overlays/<lang>.json` (copy from an existing overlay such as `de.json`).
2. Regenerate Home Assistant translation JSONs:
   ```bash
   python scripts/gen_translations.py
   ```
3. Regenerate the card i18n module (`frontend_src/zambretti-card-i18n.js`):
   ```bash
   python scripts/gen_card_i18n.py
   ```
4. Rebuild the compiled Lovelace card bundles:
   ```bash
   npm install
   npm run build
   ```
5. Verify key parity and tests pass (`pytest`), then submit a Pull Request.

---

## Translation credits

- 🇫🇷 French — [@gael1980](https://github.com/gael1980)
