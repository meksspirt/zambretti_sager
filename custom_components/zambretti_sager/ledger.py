"""Forecast verification ledger with persistence and adaptive calibration."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, fields
import datetime
import io
import logging
import math
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .algorithms import DAMPING_EXPONENT, extrapolation_decay_factor, zambretti_severity
from .const import DOMAIN
from .forecast_engine import ForecastData

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
RECORD_INTERVAL = datetime.timedelta(hours=6)
VERIFY_AFTER = datetime.timedelta(hours=24)
RAIN_VERIFY_WINDOW = datetime.timedelta(hours=12)
PRESSURE_HIT_TOLERANCE = 4.0
CALIBRATION_PRESSURE_TOLERANCE = 2.0
INTERMEDIATE_HIT_TOLERANCE = 2.5
PRESSURE_HIT_TOLERANCE_12H = 3.5
SCORE_WEIGHT_6H = 0.30
SCORE_WEIGHT_12H = 0.30
SCORE_WEIGHT_24H = 0.20
SCORE_WEIGHT_RAIN = 0.20
HIT_SCORE_THRESHOLD = 0.5
MIN_CALIBRATION_DELTA = 1.0
MAX_RECORDS = 200
MAX_ACCURACY_ENTRIES = 60
CALIBRATION_MIN_SAMPLES = 3
DAMPING_MIN = 0.45
DAMPING_MAX = 0.85
DAMPING_STEP = 0.02
WIND_FACTOR_DEFAULT = 1.0
WIND_FACTOR_MIN = 0.25
WIND_FACTOR_MAX = 1.75
WIND_FACTOR_STEP = 0.05
SEASONAL_FACTOR_DEFAULT = 1.0
SEASONAL_FACTOR_MIN = 0.25
SEASONAL_FACTOR_MAX = 1.75
SEASONAL_FACTOR_STEP = 0.05
PRECIP_BIAS_DEFAULT = 0.0
PRECIP_BIAS_MIN = -25.0
PRECIP_BIAS_MAX = 25.0
PRECIP_BIAS_STEP = 2.0
PRECIP_SCALE_DEFAULT = 1.0
PRECIP_SCALE_MIN = 0.55
PRECIP_SCALE_MAX = 1.25
PRECIP_SCALE_STEP = 0.03
PRESSURE_BIAS_DEFAULT = 0.0
PRESSURE_BIAS_MIN = -2.0
PRESSURE_BIAS_MAX = 2.0
PRESSURE_BIAS_STEP = 0.1


def _clamp(value: float, low: float, high: float, precision: int = 3) -> float:
    """Clamp ``value`` to ``[low, high]`` and round to ``precision`` decimals."""
    return round(max(low, min(high, value)), precision)


@dataclass
class LedgerRecord:
    """One issued forecast awaiting (or holding) verification."""

    issued_at: str
    zambretti_state: str | None
    sager_state: str | None
    consensus_state: str | None
    precip_probability: int | None
    p_now: float
    predicted_p_24h: float | None
    predicted_delta_24h: float | None
    delta_3h: float | None
    temperature: float | None = None
    rain: bool | None = None
    rain_observed: bool | None = None
    wind_adjustment_sign: int = 0
    season_sign: int = 0
    verified: bool = False
    hit: bool | None = None
    pressure_error: float | None = None
    actual_state: str | None = None
    predicted_p_6h: float | None = None
    predicted_p_12h: float | None = None
    zambretti_24h: str | None = None
    p_6h_observed: float | None = None
    p_12h_observed: float | None = None
    damping_used: float | None = None
    score: float | None = None
    is_morning_solar: bool = False
    precip_scale_used: float | None = None
    precip_bias_used: float | None = None


class ForecastLedger:
    """Persistent 24-hour forecast verification ledger.

    Records a forecast at most once every six hours and verifies it 24 hours
    later against the observed pressure and, optionally, an observed rain window.
    Verified records also tune the extrapolation damping exponent, wind and
    seasonal adjustment multipliers, precipitation probability bias, and
    24-hour pressure bias.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        store: Store | None = None,
    ) -> None:
        """Initialize the ledger, optionally with an injected store."""
        self._store = store or Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.ledger")
        self._records: list[LedgerRecord] = []
        self._damping = DAMPING_EXPONENT
        self._wind_factor = WIND_FACTOR_DEFAULT
        self._seasonal_factor = SEASONAL_FACTOR_DEFAULT
        self._precip_bias = PRECIP_BIAS_DEFAULT
        self._precip_scale = PRECIP_SCALE_DEFAULT
        self._pressure_bias = PRESSURE_BIAS_DEFAULT
        self._loaded = False
        self._dirty = False

    # ── Persistence ──────────────────────────────────────────────────────

    @staticmethod
    def _load_clamped(
        stored: dict[str, Any],
        key: str,
        default: float,
        low: float,
        high: float,
        precision: int = 3,
    ) -> float:
        """Read and clamp a persisted numeric calibration factor."""
        try:
            return _clamp(float(stored.get(key, default)), low, high, precision)
        except (TypeError, ValueError):
            return default

    async def async_load(self) -> None:
        """Load ledger records from storage once."""
        if self._loaded:
            return
        self._loaded = True
        try:
            stored = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - storage is optional
            _LOGGER.debug("Could not load forecast ledger: %s", err)
            return

        if not isinstance(stored, dict):
            return

        valid_fields = {field.name for field in fields(LedgerRecord)}
        for raw in stored.get("records", []):
            if not isinstance(raw, dict):
                continue
            try:
                self._records.append(
                    LedgerRecord(**{k: v for k, v in raw.items() if k in valid_fields})
                )
            except TypeError:
                continue

        self._damping = self._load_clamped(
            stored, "damping", DAMPING_EXPONENT, DAMPING_MIN, DAMPING_MAX
        )
        self._wind_factor = self._load_clamped(
            stored, "wind_factor", WIND_FACTOR_DEFAULT, WIND_FACTOR_MIN, WIND_FACTOR_MAX
        )
        self._seasonal_factor = self._load_clamped(
            stored,
            "seasonal_factor",
            SEASONAL_FACTOR_DEFAULT,
            SEASONAL_FACTOR_MIN,
            SEASONAL_FACTOR_MAX,
        )
        self._precip_bias = self._load_clamped(
            stored, "precip_bias", PRECIP_BIAS_DEFAULT, PRECIP_BIAS_MIN, PRECIP_BIAS_MAX, 1
        )
        self._precip_scale = self._load_clamped(
            stored, "precip_scale", PRECIP_SCALE_DEFAULT, PRECIP_SCALE_MIN, PRECIP_SCALE_MAX, 3
        )
        self._pressure_bias = self._load_clamped(
            stored,
            "pressure_bias",
            PRESSURE_BIAS_DEFAULT,
            PRESSURE_BIAS_MIN,
            PRESSURE_BIAS_MAX,
            2,
        )

        # Retroactively re-score persisted verified records under current criteria.
        for record in self._records:
            if (
                not record.verified
                or record.predicted_p_24h is None
                or record.pressure_error is None
            ):
                continue
            actual_p = record.predicted_p_24h + record.pressure_error
            new_score = self._evaluate_record_score(
                record,
                actual_p,
                record.actual_state,
                record.rain_observed,
                record.pressure_error,
            )
            new_hit = new_score >= HIT_SCORE_THRESHOLD
            if new_score != record.score or new_hit != record.hit:
                record.score = new_score
                record.hit = new_hit
                self._dirty = True

    async def async_save(self) -> None:
        """Persist the ledger if it changed."""
        if not self._dirty:
            return
        payload: dict[str, Any] = {
            "damping": self._damping,
            "wind_factor": self._wind_factor,
            "seasonal_factor": self._seasonal_factor,
            "precip_bias": self._precip_bias,
            "precip_scale": self._precip_scale,
            "pressure_bias": self._pressure_bias,
            "records": [asdict(record) for record in self._records],
        }
        try:
            await self._store.async_save(payload)
            self._dirty = False
        except Exception as err:  # noqa: BLE001 - storage is optional
            _LOGGER.debug("Could not persist forecast ledger: %s", err)

    async def async_reset(self) -> None:
        """Clear all verification records and restore default calibration factors."""
        await self.async_load()
        self._records.clear()
        self._damping = DAMPING_EXPONENT
        self._wind_factor = WIND_FACTOR_DEFAULT
        self._seasonal_factor = SEASONAL_FACTOR_DEFAULT
        self._precip_bias = PRECIP_BIAS_DEFAULT
        self._precip_scale = PRECIP_SCALE_DEFAULT
        self._pressure_bias = PRESSURE_BIAS_DEFAULT
        self._dirty = True
        await self.async_save()

    # ── Recording and verification ───────────────────────────────────────

    async def async_record(
        self,
        forecast: ForecastData,
        now: datetime.datetime,
        rain: bool | None = None,
        wind_adjustment_sign: int = 0,
        season_sign: int = 0,
        is_morning_solar: bool = False,
    ) -> None:
        """Record the current forecast when the six-hour sampling window allows."""
        await self.async_load()
        if forecast.p_now is None:
            return

        last = self._records[-1] if self._records else None
        if last is not None:
            last_issued = self._parse_time(last.issued_at)
            if last_issued is not None and now - last_issued < RECORD_INTERVAL:
                return

        predicted = forecast.predicted_p_24h
        record = LedgerRecord(
            issued_at=now.isoformat(),
            zambretti_state=forecast.zambretti_state,
            sager_state=forecast.sager_state,
            consensus_state=forecast.consensus_state,
            precip_probability=forecast.precip_probability,
            p_now=forecast.p_now,
            predicted_p_24h=predicted,
            predicted_delta_24h=(
                round(predicted - forecast.p_now, 2) if predicted is not None else None
            ),
            delta_3h=forecast.delta_3h,
            temperature=forecast.temperature if forecast.temperature_available else None,
            rain=rain,
            wind_adjustment_sign=wind_adjustment_sign,
            season_sign=season_sign,
            predicted_p_6h=forecast.predicted_p_6h,
            predicted_p_12h=forecast.predicted_p_12h,
            zambretti_24h=forecast.zambretti_24h,
            damping_used=forecast.adaptive_damping,
            is_morning_solar=is_morning_solar,
            precip_scale_used=getattr(forecast, "precip_scale", PRECIP_SCALE_DEFAULT),
            precip_bias_used=getattr(forecast, "precip_bias", PRECIP_BIAS_DEFAULT),
        )
        self._records.append(record)
        if len(self._records) > MAX_RECORDS:
            del self._records[: len(self._records) - MAX_RECORDS]
        self._dirty = True
        await self.async_save()

    async def async_observe_pressure(
        self,
        actual_pressure: float | None,
        now: datetime.datetime,
    ) -> None:
        """Record intermediate 6h and 12h observed pressures across open windows."""
        await self.async_load()
        if actual_pressure is None:
            return

        changed = False
        for record in self._records:
            if record.verified:
                continue
            issued = self._parse_time(record.issued_at)
            if issued is None or now < issued:
                continue
            elapsed_hours = (now - issued).total_seconds() / 3600.0
            if 5.0 <= elapsed_hours <= 7.5 and record.p_6h_observed is None:
                record.p_6h_observed = round(actual_pressure, 1)
                changed = True
            if 11.0 <= elapsed_hours <= 13.5 and record.p_12h_observed is None:
                record.p_12h_observed = round(actual_pressure, 1)
                changed = True

        if changed:
            self._dirty = True

    async def async_observe_rain(
        self,
        rain: bool | None,
        now: datetime.datetime,
    ) -> None:
        """Record rain observations across all open 12-hour precipitation windows."""
        await self.async_load()
        if rain is None:
            return

        changed = False
        newly_wet = False
        for record in self._records:
            if record.verified:
                continue
            issued = self._parse_time(record.issued_at)
            if issued is None or now < issued or now - issued >= RAIN_VERIFY_WINDOW:
                continue
            if rain is True and record.rain_observed is not True:
                record.rain_observed = True
                changed = True
                newly_wet = True
            elif rain is False and record.rain_observed is None:
                record.rain_observed = False
                changed = True

        if changed:
            self._dirty = True
        if newly_wet:
            await self.async_save()

    @staticmethod
    def _evaluate_pressure_hit(
        record: LedgerRecord,
        actual_pressure: float,
        pressure_error: float | None,
    ) -> bool:
        """Evaluate whether a 24h pressure forecast counts as a meteorological hit."""
        if record.predicted_p_24h is None or pressure_error is None:
            return True

        actual_delta = actual_pressure - record.p_now
        effective_tolerance = min(
            5.0,
            PRESSURE_HIT_TOLERANCE + 0.1 * max(0.0, abs(actual_delta) - 6.0),
        )
        return abs(pressure_error) <= effective_tolerance

    @classmethod
    def _evaluate_record_score(
        cls,
        record: LedgerRecord,
        actual_pressure: float,
        actual_state: str | None,
        rain_observed: bool | None,
        pressure_error: float | None,
    ) -> float:
        """Evaluate weighted multi-horizon forecast score in [0.0, 1.0]."""
        actual_severity = zambretti_severity(actual_state)
        predicted_state = record.consensus_state or record.zambretti_state
        predicted_severity = zambretti_severity(predicted_state)
        if (
            actual_state is not None
            and predicted_severity is not None
            and actual_severity is not None
            and abs(predicted_severity - actual_severity) > 1
        ):
            return 0.0

        weighted_hits = 0.0
        total_weight = 0.0

        if record.predicted_p_6h is not None and record.p_6h_observed is not None:
            total_weight += SCORE_WEIGHT_6H
            if abs(record.p_6h_observed - record.predicted_p_6h) <= INTERMEDIATE_HIT_TOLERANCE:
                weighted_hits += SCORE_WEIGHT_6H

        if record.predicted_p_12h is not None and record.p_12h_observed is not None:
            total_weight += SCORE_WEIGHT_12H
            if abs(record.p_12h_observed - record.predicted_p_12h) <= PRESSURE_HIT_TOLERANCE_12H:
                weighted_hits += SCORE_WEIGHT_12H

        if record.predicted_p_24h is not None and pressure_error is not None:
            total_weight += SCORE_WEIGHT_24H
            if cls._evaluate_pressure_hit(record, actual_pressure, pressure_error):
                weighted_hits += SCORE_WEIGHT_24H

        if rain_observed is not None and record.precip_probability is not None:
            total_weight += SCORE_WEIGHT_RAIN
            predicted_rain = record.precip_probability >= 50
            if predicted_rain == rain_observed:
                weighted_hits += SCORE_WEIGHT_RAIN

        if total_weight <= 0.0:
            return 1.0
        return round(weighted_hits / total_weight, 4)

    @classmethod
    def _evaluate_record_hit(
        cls,
        record: LedgerRecord,
        actual_pressure: float,
        actual_state: str | None,
        rain_observed: bool | None,
        pressure_error: float | None,
    ) -> bool:
        """Evaluate overall forecast hit from weighted multi-horizon score."""
        return (
            cls._evaluate_record_score(
                record,
                actual_pressure,
                actual_state,
                rain_observed,
                pressure_error,
            )
            >= HIT_SCORE_THRESHOLD
        )

    async def async_verify(
        self,
        actual_pressure: float | None,
        actual_state: str | None,
        now: datetime.datetime,
        rain: bool | None = None,
    ) -> int:
        """Verify records older than 24 hours.

        Evaluates predicted 24-hour pressure against ``actual_pressure``,
        any observed rain during the 24-hour window (from
        :meth:`async_observe_rain` or ``rain`` at verification time), and
        ``actual_state`` when an explicit observed state is supplied.

        Returns:
            Number of records verified in this call.
        """
        await self.async_load()
        if actual_pressure is None:
            return 0

        verified_count = 0

        for record in self._records:
            if record.verified:
                continue
            issued = self._parse_time(record.issued_at)
            if issued is None or now - issued < VERIFY_AFTER:
                continue

            pressure_error: float | None = None
            if record.predicted_p_24h is not None:
                pressure_error = round(actual_pressure - record.predicted_p_24h, 2)

            observed_rain = record.rain_observed
            if observed_rain is None:
                observed_rain = rain
            if observed_rain is not None:
                record.rain_observed = observed_rain

            score = self._evaluate_record_score(
                record,
                actual_pressure,
                actual_state,
                observed_rain,
                pressure_error,
            )
            record.verified = True
            record.score = score
            record.hit = score >= HIT_SCORE_THRESHOLD
            record.pressure_error = pressure_error
            record.actual_state = actual_state
            verified_count += 1

            self._update_calibration(record, actual_pressure)

        if verified_count:
            self._dirty = True
            await self.async_save()

        return verified_count

    # ── Derived values ───────────────────────────────────────────────────

    @property
    def damping(self) -> float:
        """Return the calibrated damping exponent used for extrapolations."""
        return self._damping

    @property
    def wind_factor(self) -> float:
        """Return the calibrated wind adjustment multiplier."""
        return self._wind_factor

    @property
    def seasonal_factor(self) -> float:
        """Return the calibrated seasonal adjustment multiplier."""
        return self._seasonal_factor

    @property
    def precip_bias(self) -> float:
        """Return the calibrated precipitation probability offset (%)."""
        return self._precip_bias

    @property
    def precip_scale(self) -> float:
        """Return the calibrated precipitation probability scale factor."""
        return self._precip_scale

    @property
    def pressure_bias(self) -> float:
        """Return the calibrated 24-hour pressure offset (hPa)."""
        return self._pressure_bias

    @property
    def calibration_samples(self) -> int:
        """Return the number of verified forecasts usable for trend calibration."""
        return sum(
            1
            for record in self._records
            if record.verified
            and record.predicted_delta_24h is not None
            and abs(record.predicted_delta_24h) >= MIN_CALIBRATION_DELTA
        )

    @property
    def _wind_samples(self) -> int:
        """Return the number of verified forecasts with active wind adjustment and weather truth."""
        return sum(
            1
            for record in self._records
            if record.verified
            and record.wind_adjustment_sign != 0
            and (record.rain_observed is not None or record.actual_state is not None)
        )

    @property
    def _seasonal_samples(self) -> int:
        """Return the number of verified forecasts with active seasonal offset and weather truth."""
        return sum(
            1
            for record in self._records
            if record.verified
            and record.season_sign != 0
            and (record.rain_observed is not None or record.actual_state is not None)
        )

    @property
    def _rain_samples(self) -> int:
        """Return the number of verified forecasts with observed rain status."""
        return sum(
            1
            for record in self._records
            if record.verified
            and record.rain_observed is not None
            and record.precip_probability is not None
        )

    @property
    def station_baseline(self) -> float | None:
        """Return rolling station mean pressure (hPa) over recent records."""
        recent = self._records[-MAX_ACCURACY_ENTRIES:]
        if len(recent) < 4:
            return None
        return round(sum(record.p_now for record in recent) / len(recent), 1)

    @property
    def mae_6h(self) -> float | None:
        """Return mean absolute 6h pressure error (hPa) over recent verified records."""
        verified = [
            record
            for record in self._records
            if record.verified
            and record.predicted_p_6h is not None
            and record.p_6h_observed is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        errs = [abs(r.p_6h_observed - r.predicted_p_6h) for r in verified]  # type: ignore[operator]
        return round(sum(errs) / len(errs), 2)

    @property
    def mae_12h(self) -> float | None:
        """Return mean absolute 12h pressure error (hPa) over recent verified records."""
        verified = [
            record
            for record in self._records
            if record.verified
            and record.predicted_p_12h is not None
            and record.p_12h_observed is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        errs = [abs(r.p_12h_observed - r.predicted_p_12h) for r in verified]  # type: ignore[operator]
        return round(sum(errs) / len(errs), 2)

    @property
    def mae_24h(self) -> float | None:
        """Return mean absolute 24h pressure error (hPa) over recent verified records."""
        verified = [
            record
            for record in self._records
            if record.verified and record.pressure_error is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        errs = [abs(r.pressure_error) for r in verified if r.pressure_error is not None]
        return round(sum(errs) / len(errs), 2)

    @property
    def persistence_mae_24h(self) -> float | None:
        """Return mean absolute 24h persistence baseline error (hPa)."""
        verified = [
            record
            for record in self._records
            if record.verified
            and record.predicted_p_24h is not None
            and record.pressure_error is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        errs = [
            abs((r.predicted_p_24h + r.pressure_error) - r.p_now)  # type: ignore[operator]
            for r in verified
        ]
        return round(sum(errs) / len(errs), 2)

    @property
    def skill_score_24h(self) -> float | None:
        """Return 24h pressure MAE skill score (%) relative to persistence."""
        mae = self.mae_24h
        pers_mae = self.persistence_mae_24h
        if mae is None or pers_mae is None or pers_mae <= 0.0:
            return None
        return round((1.0 - mae / pers_mae) * 100.0, 1)

    @property
    def rain_accuracy(self) -> int | None:
        """Return verified precipitation hit rate (0-100%)."""
        verified = [
            record
            for record in self._records
            if record.verified
            and record.rain_observed is not None
            and record.precip_probability is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        hits = sum(
            1
            for r in verified
            if (r.precip_probability >= 50) == r.rain_observed  # type: ignore[operator]
        )
        return int(round(hits / len(verified) * 100))

    @property
    def rain_brier_score(self) -> float | None:
        """Return verified precipitation Brier score (0-1, lower is better)."""
        verified = [
            record
            for record in self._records
            if record.verified
            and record.rain_observed is not None
            and record.precip_probability is not None
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        scores = [
            ((r.precip_probability / 100.0) - (1.0 if r.rain_observed else 0.0)) ** 2  # type: ignore[operator]
            for r in verified
        ]
        return round(sum(scores) / len(scores), 3)

    def _recent_rain_verified(self) -> list[LedgerRecord]:
        """Return recent verified records that have both probability and rain truth."""
        return [
            record
            for record in self._records
            if record.verified
            and record.rain_observed is not None
            and record.precip_probability is not None
        ][-MAX_ACCURACY_ENTRIES:]

    @property
    def rain_climatology_rate(self) -> float | None:
        """Return empirical fraction (0.0-1.0) of recent verified windows with rain."""
        verified = self._recent_rain_verified()
        if not verified:
            return None
        positives = sum(1 for r in verified if r.rain_observed is True)
        return round(positives / len(verified), 3)

    @property
    def rain_brier_skill_score(self) -> float | None:
        """Return precipitation Brier Skill Score (1 - BS / BS_clim)."""
        verified = self._recent_rain_verified()
        if not verified:
            return None
        bs = sum(
            ((r.precip_probability / 100.0) - (1.0 if r.rain_observed else 0.0)) ** 2  # type: ignore[operator]
            for r in verified
        ) / len(verified)
        p_bar = sum(1.0 if r.rain_observed else 0.0 for r in verified) / len(verified)
        bs_clim = p_bar * (1.0 - p_bar)
        if bs_clim <= 1e-6:
            return None
        return round(1.0 - bs / bs_clim, 3)

    @property
    def rain_roc_auc(self) -> float | None:
        """Return exact Mann-Whitney U ROC AUC for rain probability forecasts."""
        verified = self._recent_rain_verified()
        pos = [r.precip_probability for r in verified if r.rain_observed is True]
        neg = [r.precip_probability for r in verified if r.rain_observed is False]
        if not pos or not neg:
            return None
        wins = 0.0
        for p_val in pos:
            for n_val in neg:
                if p_val > n_val:  # type: ignore[operator]
                    wins += 1.0
                elif p_val == n_val:
                    wins += 0.5
        return round(wins / (len(pos) * len(neg)), 3)

    def _storm_counts(self) -> tuple[int, int, int]:
        """Return (tp, fp, fn) for storm predictions against observed precipitation."""
        verified = [
            record
            for record in self._records
            if record.verified and record.rain_observed is not None
        ][-MAX_ACCURACY_ENTRIES:]
        tp = fp = fn = 0
        for r in verified:
            sev = zambretti_severity(r.consensus_state or r.zambretti_state) or 0
            pred_storm = (r.precip_probability is not None and r.precip_probability >= 75) or (
                sev >= 4
            )
            actual_wet = r.rain_observed is True
            if pred_storm and actual_wet:
                tp += 1
            elif pred_storm and not actual_wet:
                fp += 1
            elif not pred_storm and actual_wet:
                fn += 1
        return tp, fp, fn

    @property
    def storm_csi(self) -> float | None:
        """Return Critical Success Index (Threat Score) for storm events."""
        tp, fp, fn = self._storm_counts()
        denom = tp + fp + fn
        if denom == 0:
            return None
        return round(tp / denom, 3)

    @property
    def storm_f1(self) -> float | None:
        """Return F1 score for storm events."""
        tp, fp, fn = self._storm_counts()
        denom = 2 * tp + fp + fn
        if denom == 0:
            return None
        return round((2 * tp) / denom, 3)

    def _accuracy_for_subset(self, morning: bool) -> int | None:
        """Return weighted accuracy (0-100%) split by morning solar window."""
        verified = [
            record
            for record in self._records
            if record.verified
            and bool(record.is_morning_solar) == morning
            and (record.score is not None or record.hit is not None)
        ][-MAX_ACCURACY_ENTRIES:]
        if not verified:
            return None
        scores = [
            record.score if record.score is not None else (1.0 if record.hit else 0.0)
            for record in verified
        ]
        return int(round(sum(scores) / len(scores) * 100))

    @property
    def morning_accuracy(self) -> int | None:
        """Return weighted accuracy (0-100%) for ~09:00 local solar forecasts."""
        return self._accuracy_for_subset(morning=True)

    @property
    def non_morning_accuracy(self) -> int | None:
        """Return weighted accuracy (0-100%) for forecasts outside the morning window."""
        return self._accuracy_for_subset(morning=False)

    @property
    def accuracy(self) -> int | None:
        """Return the weighted accuracy (0-100%) over recent verified forecasts."""
        verified = [
            record
            for record in self._records
            if record.verified and (record.score is not None or record.hit is not None)
        ]
        if not verified:
            return None
        recent = verified[-MAX_ACCURACY_ENTRIES:]
        scores = [
            record.score if record.score is not None else (1.0 if record.hit else 0.0)
            for record in recent
        ]
        return int(round(sum(scores) / len(scores) * 100))

    @property
    def last_hit(self) -> str | None:
        """Return "hit" or "miss" for the most recently verified forecast."""
        for record in reversed(self._records):
            if record.verified and record.hit is not None:
                return "hit" if record.hit else "miss"
        return None

    @property
    def verified_count(self) -> int:
        """Return the total number of verified forecasts."""
        return sum(1 for record in self._records if record.verified)

    def summary(self) -> dict[str, Any]:
        """Return a compact diagnostics-friendly summary."""
        return {
            "records": len(self._records),
            "verified": self.verified_count,
            "accuracy": self.accuracy,
            "last_hit": self.last_hit,
            "calibration_samples": self.calibration_samples,
            "damping": self.damping,
            "wind_factor": self.wind_factor,
            "seasonal_factor": self.seasonal_factor,
            "precip_bias": self.precip_bias,
            "precip_scale": self.precip_scale,
            "pressure_bias": self.pressure_bias,
            "station_baseline": self.station_baseline,
            "mae_6h": self.mae_6h,
            "mae_12h": self.mae_12h,
            "mae_24h": self.mae_24h,
            "skill_score_24h": self.skill_score_24h,
            "rain_accuracy": self.rain_accuracy,
            "rain_brier_score": self.rain_brier_score,
            "rain_climatology_rate": self.rain_climatology_rate,
            "rain_brier_skill_score": self.rain_brier_skill_score,
            "rain_roc_auc": self.rain_roc_auc,
            "storm_csi": self.storm_csi,
            "storm_f1": self.storm_f1,
            "morning_accuracy": self.morning_accuracy,
            "non_morning_accuracy": self.non_morning_accuracy,
        }

    def export_data(
        self,
        export_format: str = "json",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Export verification ledger records and specification metadata as JSON or CSV."""
        meta = metadata or {}
        summary = self.summary()
        rows = [asdict(record) for record in self._records]
        if export_format == "csv":
            buf = io.StringIO()
            for key, value in meta.items():
                buf.write(f"# {key}: {value}\n")
            fieldnames = [field.name for field in fields(LedgerRecord)]
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
            return {
                "format": "csv",
                "metadata": meta,
                "summary": summary,
                "csv_content": buf.getvalue(),
            }
        return {
            "format": "json",
            "metadata": meta,
            "summary": summary,
            "records": rows,
        }

    # ── Internals ────────────────────────────────────────────────────────

    @staticmethod
    def _nudge_signed_factor(
        current: float,
        sign: int,
        missed_wet: bool,
        false_wet: bool,
        state_worse: bool,
        state_finer: bool,
        step: float,
        low: float,
        high: float,
    ) -> float:
        """Adjust a directional bias multiplier (+1 fair, -1 unsettled) from weather truth."""
        stronger_bad = missed_wet or state_worse
        stronger_good = false_wet or state_finer

        if sign < 0:
            if stronger_bad:
                return _clamp(current + step, low, high)
            if stronger_good:
                return _clamp(current - step, low, high)
        elif sign > 0:
            if stronger_bad:
                return _clamp(current - step, low, high)
            if stronger_good:
                return _clamp(current + step, low, high)
        return current

    @staticmethod
    def _damping_loss(records: list[LedgerRecord], candidate_damping: float) -> float:
        """Compute weighted pressure RMSE across verified records for ``candidate_damping``."""
        f24_new = extrapolation_decay_factor(24, candidate_damping)
        f6_new = extrapolation_decay_factor(6, candidate_damping)
        weighted_sq_err = 0.0
        total_weight = 0.0

        for record in records:
            if (
                not record.verified
                or record.predicted_p_24h is None
                or record.predicted_delta_24h is None
                or record.pressure_error is None
                or abs(record.predicted_delta_24h) < MIN_CALIBRATION_DELTA
            ):
                continue

            old_damping = (
                record.damping_used if record.damping_used is not None else DAMPING_EXPONENT
            )
            f24_old = extrapolation_decay_factor(24, old_damping)
            if f24_old <= 0:
                continue

            actual_delta_24 = (record.predicted_p_24h + record.pressure_error) - record.p_now
            scaled_delta_24 = record.predicted_delta_24h * (f24_new / f24_old)
            weighted_sq_err += (actual_delta_24 - scaled_delta_24) ** 2
            total_weight += 1.0

            if record.predicted_p_6h is not None and record.p_6h_observed is not None:
                f6_old = extrapolation_decay_factor(6, old_damping)
                if f6_old > 0:
                    pred_delta_6 = record.predicted_p_6h - record.p_now
                    actual_delta_6 = record.p_6h_observed - record.p_now
                    scaled_delta_6 = pred_delta_6 * (f6_new / f6_old)
                    weighted_sq_err += 0.5 * ((actual_delta_6 - scaled_delta_6) ** 2)
                    total_weight += 0.5

        if total_weight <= 0.0:
            return float("inf")
        return math.sqrt(weighted_sq_err / total_weight)

    @staticmethod
    def _brier_loss(
        records: list[LedgerRecord],
        candidate_scale: float,
        candidate_bias: float,
    ) -> float:
        """Compute mean Brier loss over verified rain records for candidate scale & bias."""
        total = 0.0
        count = 0
        for record in records:
            if (
                not record.verified
                or record.rain_observed is None
                or record.precip_probability is None
            ):
                continue
            old_scale = record.precip_scale_used or PRECIP_SCALE_DEFAULT
            old_bias = record.precip_bias_used or PRECIP_BIAS_DEFAULT
            p_raw = 50.0 + ((record.precip_probability - old_bias) - 50.0) / old_scale
            p_cand = (
                max(
                    0.0,
                    min(100.0, 50.0 + (p_raw - 50.0) * candidate_scale + candidate_bias),
                )
                / 100.0
            )
            y = 1.0 if record.rain_observed else 0.0
            total += (p_cand - y) ** 2
            count += 1
        if count == 0:
            return float("inf")
        return total / count

    def _update_calibration(self, record: LedgerRecord, actual_pressure: float) -> None:
        """Update damping, wind/seasonal multipliers, and rain bias from verified outcomes."""
        # 1. Trend damping via RMSE minimization over recent verified records
        if (
            self.calibration_samples >= CALIBRATION_MIN_SAMPLES
            and record.predicted_delta_24h is not None
            and abs(record.predicted_delta_24h) >= MIN_CALIBRATION_DELTA
        ):
            cal_records = [
                r
                for r in self._records
                if r.verified
                and r.predicted_p_24h is not None
                and r.predicted_delta_24h is not None
                and r.pressure_error is not None
                and abs(r.predicted_delta_24h) >= MIN_CALIBRATION_DELTA
            ][-MAX_ACCURACY_ENTRIES:]
            curr = self._damping
            curr_loss = self._damping_loss(cal_records, curr)
            best_damping = curr
            best_loss = curr_loss
            for candidate in (
                self._clamp_damping(curr + DAMPING_STEP),
                self._clamp_damping(curr - DAMPING_STEP),
            ):
                if candidate == curr:
                    continue
                cand_loss = self._damping_loss(cal_records, candidate)
                if cand_loss + 1e-3 < best_loss:
                    best_loss = cand_loss
                    best_damping = candidate
            self._damping = best_damping

        missed_wet = (
            record.rain_observed is True
            and record.precip_probability is not None
            and record.precip_probability < 50
        )
        false_wet = (
            record.rain_observed is False
            and record.precip_probability is not None
            and record.precip_probability >= 50
        )
        state_worse = False
        state_finer = False
        if record.actual_state is not None:
            actual_sev = zambretti_severity(record.actual_state)
            pred_sev = zambretti_severity(record.consensus_state or record.zambretti_state)
            if actual_sev is not None and pred_sev is not None:
                state_worse = actual_sev - pred_sev >= 2
                state_finer = pred_sev - actual_sev >= 2

        has_weather_truth = record.rain_observed is not None or record.actual_state is not None
        pressure_diff = (
            actual_pressure - record.predicted_p_24h if record.predicted_p_24h is not None else None
        )

        # 2. Wind adjustment multiplier (closed-loop: only updated from observed rain/state)
        if (
            has_weather_truth
            and record.wind_adjustment_sign != 0
            and self._wind_samples >= CALIBRATION_MIN_SAMPLES
        ):
            self._wind_factor = self._nudge_signed_factor(
                self._wind_factor,
                record.wind_adjustment_sign,
                missed_wet,
                false_wet,
                state_worse,
                state_finer,
                WIND_FACTOR_STEP,
                WIND_FACTOR_MIN,
                WIND_FACTOR_MAX,
            )

        # 3. Seasonal offset multiplier (closed-loop: only updated from observed rain/state)
        if (
            has_weather_truth
            and record.season_sign != 0
            and self._seasonal_samples >= CALIBRATION_MIN_SAMPLES
        ):
            self._seasonal_factor = self._nudge_signed_factor(
                self._seasonal_factor,
                record.season_sign,
                missed_wet,
                false_wet,
                state_worse,
                state_finer,
                SEASONAL_FACTOR_STEP,
                SEASONAL_FACTOR_MIN,
                SEASONAL_FACTOR_MAX,
            )

        # 4. Precipitation probability bias & online Platt-style scale (Brier loss)
        if (
            record.rain_observed is not None
            and record.precip_probability is not None
            and self._rain_samples >= CALIBRATION_MIN_SAMPLES
        ):
            if missed_wet:
                self._precip_bias = _clamp(
                    self._precip_bias + PRECIP_BIAS_STEP, PRECIP_BIAS_MIN, PRECIP_BIAS_MAX, 1
                )
            elif false_wet:
                self._precip_bias = _clamp(
                    self._precip_bias - PRECIP_BIAS_STEP, PRECIP_BIAS_MIN, PRECIP_BIAS_MAX, 1
                )

            rain_records = self._recent_rain_verified()
            curr_scale = self._precip_scale
            curr_brier = self._brier_loss(rain_records, curr_scale, self._precip_bias)
            best_scale = curr_scale
            best_brier = curr_brier
            for cand_scale in (
                _clamp(curr_scale + PRECIP_SCALE_STEP, PRECIP_SCALE_MIN, PRECIP_SCALE_MAX, 3),
                _clamp(curr_scale - PRECIP_SCALE_STEP, PRECIP_SCALE_MIN, PRECIP_SCALE_MAX, 3),
            ):
                if cand_scale == curr_scale:
                    continue
                cand_brier = self._brier_loss(rain_records, cand_scale, self._precip_bias)
                if cand_brier + 1e-4 < best_brier:
                    best_brier = cand_brier
                    best_scale = cand_scale
            self._precip_scale = best_scale

        # 5. Systematic 24h pressure bias (slow adaptation with gentle mean reversion)
        if self.calibration_samples >= CALIBRATION_MIN_SAMPLES and pressure_diff is not None:
            if pressure_diff > CALIBRATION_PRESSURE_TOLERANCE:
                self._pressure_bias = _clamp(
                    self._pressure_bias + PRESSURE_BIAS_STEP,
                    PRESSURE_BIAS_MIN,
                    PRESSURE_BIAS_MAX,
                    2,
                )
            elif pressure_diff < -CALIBRATION_PRESSURE_TOLERANCE:
                self._pressure_bias = _clamp(
                    self._pressure_bias - PRESSURE_BIAS_STEP,
                    PRESSURE_BIAS_MIN,
                    PRESSURE_BIAS_MAX,
                    2,
                )
            elif self._pressure_bias != 0.0:
                decay = min(abs(self._pressure_bias), PRESSURE_BIAS_STEP)
                self._pressure_bias = _clamp(
                    self._pressure_bias - math.copysign(decay, self._pressure_bias),
                    PRESSURE_BIAS_MIN,
                    PRESSURE_BIAS_MAX,
                    2,
                )

    @staticmethod
    def _clamp_damping(value: float) -> float:
        """Clamp the damping exponent to a safe physical range."""
        return _clamp(value, DAMPING_MIN, DAMPING_MAX)

    @staticmethod
    def _parse_time(value: str) -> datetime.datetime | None:
        """Parse an ISO timestamp, tolerating malformed ledger entries."""
        try:
            parsed = datetime.datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.UTC)
        return parsed
