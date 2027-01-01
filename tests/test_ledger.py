"""Unit tests for the persistent forecast verification ledger."""

from __future__ import annotations

import datetime
from typing import Any

import pytest

from custom_components.zambretti_sager.forecast_engine import ForecastData
from custom_components.zambretti_sager.ledger import (
    CALIBRATION_MIN_SAMPLES,
    DAMPING_MAX,
    DAMPING_STEP,
    MAX_RECORDS,
    MIN_CALIBRATION_DELTA,
    PRECIP_BIAS_STEP,
    PRESSURE_BIAS_MAX,
    PRESSURE_BIAS_STEP,
    RAIN_VERIFY_WINDOW,
    SEASONAL_FACTOR_STEP,
    WIND_FACTOR_STEP,
    ForecastLedger,
)


class FakeStore:
    """Minimal async store used instead of Home Assistant's Store."""

    def __init__(self, payload: dict[str, Any] | None = None) -> None:
        self.payload = payload or {}
        self.saved: dict[str, Any] | None = None

    async def async_load(self) -> dict[str, Any]:
        return self.payload

    async def async_save(self, payload: dict[str, Any]) -> None:
        self.saved = payload


def _forecast(
    issued_pressure: float = 1010.0,
    predicted_24h: float = 1020.0,
    *,
    state: str = "fine_weather",
    precip: int = 20,
) -> ForecastData:
    """Build a ForecastData snapshot suitable for the ledger."""
    return ForecastData(
        available=True,
        p_now=issued_pressure,
        zambretti_state=state,
        consensus_state=state,
        precip_probability=precip,
        predicted_p_24h=predicted_24h,
        delta_3h=-1.0,
        temperature=10.0,
        temperature_available=True,
    )


@pytest.mark.asyncio
async def test_ledger_records_at_most_once_per_six_hours():
    """Test the six-hour sampling window."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    await ledger.async_record(_forecast(), now)
    assert len(ledger._records) == 1
    assert store.saved is not None

    await ledger.async_record(_forecast(), now + datetime.timedelta(hours=1))
    assert len(ledger._records) == 1

    await ledger.async_record(_forecast(), now + datetime.timedelta(hours=7))
    assert len(ledger._records) == 2


@pytest.mark.asyncio
async def test_ledger_verifies_after_24_hours_and_reports_accuracy():
    """Test verification hit/miss scoring and reported accuracy."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    await ledger.async_record(_forecast(predicted_24h=1020.0), now)

    # Too early: nothing is verified.
    assert (
        await ledger.async_verify(1019.0, "fine_weather", now + datetime.timedelta(hours=23)) == 0
    )
    assert ledger.accuracy is None
    assert ledger.last_hit is None

    verified = await ledger.async_verify(
        1019.5,
        "fine_weather",
        now + datetime.timedelta(hours=25),
        rain=False,
    )
    assert verified == 1
    assert ledger.accuracy == 100
    assert ledger.last_hit == "hit"
    assert ledger.verified_count == 1

    # Re-verification is idempotent.
    assert (
        await ledger.async_verify(1019.5, "fine_weather", now + datetime.timedelta(hours=30)) == 0
    )

    summary = ledger.summary()
    assert summary["records"] == 1
    assert summary["verified"] == 1
    assert summary["accuracy"] == 100


@pytest.mark.asyncio
async def test_ledger_marks_miss_on_large_pressure_error():
    """Test a large pressure error produces a miss."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    await ledger.async_record(_forecast(predicted_24h=1020.0), now)
    await ledger.async_verify(1030.0, "fine_weather", now + datetime.timedelta(hours=25))
    assert ledger.accuracy == 0
    assert ledger.last_hit == "miss"


@pytest.mark.asyncio
async def test_ledger_adaptive_calibration_moves_damping():
    """Test damping waits for CALIBRATION_MIN_SAMPLES and minimizes pressure RMSE."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    initial = ledger.damping

    # First two samples warm up the minimum sample gate without moving damping.
    for idx in range(CALIBRATION_MIN_SAMPLES - 1):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1014.0), t)
        await ledger.async_verify(1025.0, "fine_weather", t + datetime.timedelta(hours=25))
        assert ledger.damping == pytest.approx(initial)

    # Third sample unlocks calibration: actual overshoot (+15 vs +4) raises damping.
    t3 = now + datetime.timedelta(days=4)
    await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1014.0), t3)
    await ledger.async_verify(1025.0, "fine_weather", t3 + datetime.timedelta(hours=25))
    assert ledger.calibration_samples == 3
    assert ledger.damping == pytest.approx(initial + DAMPING_STEP)

    # Multiple samples where actual moved much less than predicted -> RMSE minimization lowers damping.
    for idx in range(4):
        t_over = now + datetime.timedelta(days=6 + idx * 2)
        await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1025.0), t_over)
        await ledger.async_verify(1010.5, "fine_weather", t_over + datetime.timedelta(hours=25))
    assert ledger.damping < initial + DAMPING_STEP


@pytest.mark.asyncio
async def test_ledger_ignores_small_trends_for_calibration():
    """Test calibration samples ignore nearly flat predicted trends."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    small_delta = MIN_CALIBRATION_DELTA / 2

    await ledger.async_record(
        _forecast(issued_pressure=1010.0, predicted_24h=1010.0 + small_delta), now
    )
    await ledger.async_verify(1030.0, "fine_weather", now + datetime.timedelta(hours=25))
    assert ledger.calibration_samples == 0
    assert ledger.damping == pytest.approx(0.65)


@pytest.mark.asyncio
async def test_ledger_persists_and_reloads_state():
    """Test records and calibrated factors survive a restart."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    for idx in range(CALIBRATION_MIN_SAMPLES):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(
            _forecast(predicted_24h=1014.0, precip=30),
            t,
            wind_adjustment_sign=-1,
            season_sign=-1,
        )
        await ledger.async_verify(
            1025.0,
            "fine_weather",
            t + datetime.timedelta(hours=25),
            rain=True,
        )

    assert store.saved is not None
    reloaded = ForecastLedger(None, "entry", store=FakeStore(store.saved))
    await reloaded.async_load()
    assert reloaded.verified_count == CALIBRATION_MIN_SAMPLES
    assert reloaded.damping == pytest.approx(0.65 + DAMPING_STEP)
    assert reloaded.damping <= DAMPING_MAX
    assert reloaded.wind_factor == pytest.approx(1.0 + WIND_FACTOR_STEP)
    assert reloaded.seasonal_factor == pytest.approx(1.0 + SEASONAL_FACTOR_STEP)
    assert reloaded.precip_bias == pytest.approx(PRECIP_BIAS_STEP)


@pytest.mark.asyncio
async def test_ledger_survives_broken_storage():
    """Test storage failures never break the coordinator update loop."""

    class BrokenStore:
        async def async_load(self):
            raise RuntimeError("boom")

        async def async_save(self, payload):
            raise RuntimeError("boom")

    ledger = ForecastLedger(None, "entry", store=BrokenStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    await ledger.async_load()
    await ledger.async_record(_forecast(), now)
    assert len(ledger._records) == 1
    await ledger.async_save()


@pytest.mark.asyncio
async def test_ledger_tolerates_corrupt_storage_payloads():
    """Test non-dict payloads, invalid records, and bad damping values are ignored."""
    not_a_dict = ForecastLedger(None, "entry", store=FakeStore([1]))
    await not_a_dict.async_load()
    assert not_a_dict.verified_count == 0
    assert not_a_dict.damping == pytest.approx(0.65)

    corrupt = ForecastLedger(
        None,
        "entry",
        store=FakeStore(
            {
                "records": [
                    "not-a-record",
                    {"issued_at": "2026-01-01T00:00:00+00:00"},
                ],
                "damping": "not-a-number",
            }
        ),
    )
    await corrupt.async_load()
    assert corrupt.verified_count == 0
    assert corrupt.damping == pytest.approx(0.65)


def test_ledger_parse_time_handles_invalid_values():
    """Test malformed and naive timestamps."""
    assert ForecastLedger._parse_time("not-a-date") is None
    assert ForecastLedger._parse_time(123) is None

    parsed = ForecastLedger._parse_time("2026-01-01T00:00:00")
    assert parsed is not None
    assert parsed.tzinfo == datetime.UTC


@pytest.mark.asyncio
async def test_ledger_skips_missing_pressure_and_caps_records():
    """Test pressure-less forecasts are skipped and the record list is bounded."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    await ledger.async_record(ForecastData(available=True), now)
    assert ledger._records == []

    for hours in range(0, MAX_RECORDS * 6 + 12, 6):
        await ledger.async_record(_forecast(), now + datetime.timedelta(hours=hours))

    assert len(ledger._records) == MAX_RECORDS
    assert await ledger.async_verify(None, "fine_weather", now) == 0


@pytest.mark.asyncio
async def test_ledger_observe_rain_tracks_rain_within_12h_window():
    """Test rain observed in the 0-12h window counts and later T+15h/T+25h rain does not overwrite."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    await ledger.async_record(_forecast(predicted_24h=1008.0, precip=80), now)
    await ledger.async_observe_rain(False, now + datetime.timedelta(hours=2))
    await ledger.async_observe_rain(True, now + datetime.timedelta(hours=10))
    await ledger.async_observe_rain(False, now + datetime.timedelta(hours=20))

    # At T+25h it is dry and actual_state is None (as passed by the coordinator),
    # yet the forecast is a hit because pressure matched and rain occurred in the 12h window.
    verified = await ledger.async_verify(
        1008.5,
        None,
        now + datetime.timedelta(hours=25),
        rain=False,
    )
    assert verified == 1
    assert ledger.last_hit == "hit"
    assert ledger._records[0].rain_observed is True
    assert ledger._records[0].actual_state is None

    # Second record stays dry during 0-12h; rain at T+15h and T+25h must NOT overwrite rain_observed=False.
    t2 = now + datetime.timedelta(days=2)
    await ledger.async_record(_forecast(predicted_24h=1024.0, precip=10), t2)
    await ledger.async_observe_rain(False, t2 + datetime.timedelta(hours=2))
    await ledger.async_observe_rain(True, t2 + RAIN_VERIFY_WINDOW + datetime.timedelta(hours=3))
    assert ledger._records[1].rain_observed is False

    await ledger.async_verify(
        1024.0,
        None,
        t2 + datetime.timedelta(hours=25),
        rain=True,
    )
    assert ledger._records[1].rain_observed is False
    assert ledger.last_hit == "hit"


@pytest.mark.asyncio
async def test_ledger_calibrates_wind_seasonal_and_precip_bias():
    """Test wind_factor, seasonal_factor, and precip_bias adapt in both directions."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 7, 1, 12, 0, tzinfo=datetime.UTC)

    # Polar/summer fair bias (+1) repeatedly under-predicts rain -> lower multipliers & raise bias.
    for idx in range(CALIBRATION_MIN_SAMPLES):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(
            _forecast(predicted_24h=1015.0, precip=20),
            t,
            wind_adjustment_sign=1,
            season_sign=1,
        )
        await ledger.async_verify(1014.0, None, t + datetime.timedelta(hours=25), rain=True)

    assert ledger.wind_factor == pytest.approx(1.0 - WIND_FACTOR_STEP)
    assert ledger.seasonal_factor == pytest.approx(1.0 - SEASONAL_FACTOR_STEP)
    assert ledger.precip_bias == pytest.approx(PRECIP_BIAS_STEP)

    # False wet alarms with high pressure overshoot raise +1 multipliers and lower precip_bias.
    t_dry = now + datetime.timedelta(days=10)
    await ledger.async_record(
        _forecast(predicted_24h=1010.0, precip=75),
        t_dry,
        wind_adjustment_sign=1,
        season_sign=1,
    )
    await ledger.async_verify(1015.0, None, t_dry + datetime.timedelta(hours=25), rain=False)
    assert ledger.wind_factor == pytest.approx(1.0)
    assert ledger.seasonal_factor == pytest.approx(1.0)
    assert ledger.precip_bias == pytest.approx(0.0)

    # Moist/winter (-1) over-predicting wet when actually dry lowers -1 multipliers.
    t_w = now + datetime.timedelta(days=12)
    for idx in range(CALIBRATION_MIN_SAMPLES):
        t = t_w + datetime.timedelta(days=idx * 2)
        await ledger.async_record(
            _forecast(predicted_24h=1005.0, precip=70),
            t,
            wind_adjustment_sign=-1,
            season_sign=-1,
        )
        await ledger.async_verify(1010.0, None, t + datetime.timedelta(hours=25), rain=False)

    assert ledger.wind_factor < 1.0
    assert ledger.seasonal_factor < 1.0
    assert ledger.precip_bias < 0.0

    # Reset clears records and restores all default calibration parameters
    await ledger.async_reset()
    assert ledger._records == []
    assert ledger.damping == pytest.approx(0.65)
    assert ledger.wind_factor == pytest.approx(1.0)
    assert ledger.seasonal_factor == pytest.approx(1.0)
    assert ledger.precip_bias == pytest.approx(0.0)
    assert ledger.pressure_bias == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_ledger_intermediate_checkpoints_and_weighted_scoring():
    """Test intermediate 6h/12h MAE tracking and weighted multi-horizon scoring."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    # 1. 6h + 12h hit and 24h misses (no rain) -> score = (0.30 + 0.30) / 0.80 = 0.75 -> hit
    f1 = ForecastData(
        available=True,
        p_now=1000.0,
        zambretti_state="unsettled_rain_later",
        consensus_state="unsettled_rain_later",
        precip_probability=60,
        predicted_p_6h=997.0,
        predicted_p_12h=995.0,
        predicted_p_24h=993.0,
        delta_3h=-1.5,
    )
    await ledger.async_record(f1, now)
    await ledger.async_observe_pressure(997.5, now + datetime.timedelta(hours=6))
    await ledger.async_observe_pressure(995.5, now + datetime.timedelta(hours=12))
    assert ledger._records[0].p_6h_observed == 997.5
    assert ledger._records[0].p_12h_observed == 995.5

    # Wave rebounds to 1000.5 (+7.5 error vs 993.0): 24h misses, but 6h & 12h hit -> 75%
    await ledger.async_verify(1000.5, None, now + datetime.timedelta(hours=25))
    assert ledger._records[0].score == pytest.approx(0.75)
    assert ledger.accuracy == 75
    assert ledger.last_hit == "hit"
    assert ledger.mae_6h == pytest.approx(0.5)
    assert ledger.mae_12h == pytest.approx(0.5)
    assert ledger.mae_24h == pytest.approx(7.5)

    # 2. Only 6h hits while 12h + 24h miss (no rain) -> score = 0.30 / 0.80 = 0.375 -> miss
    t_partial = now + datetime.timedelta(days=2)
    f_partial = ForecastData(
        available=True,
        p_now=1010.0,
        zambretti_state="fine_weather",
        consensus_state="fine_weather",
        precip_probability=20,
        predicted_p_6h=1011.0,
        predicted_p_12h=1012.0,
        predicted_p_24h=1014.0,
        delta_3h=0.5,
    )
    await ledger.async_record(f_partial, t_partial)
    await ledger.async_observe_pressure(1011.5, t_partial + datetime.timedelta(hours=6))
    await ledger.async_observe_pressure(1018.0, t_partial + datetime.timedelta(hours=12))
    await ledger.async_verify(1022.0, None, t_partial + datetime.timedelta(hours=25))
    assert ledger._records[1].score == pytest.approx(0.375)
    assert ledger.last_hit == "miss"

    # 3. All horizons miss -> score = 0.0 -> miss
    t_zero = now + datetime.timedelta(days=4)
    await ledger.async_record(f_partial, t_zero)
    await ledger.async_observe_pressure(1020.0, t_zero + datetime.timedelta(hours=6))
    await ledger.async_observe_pressure(1020.0, t_zero + datetime.timedelta(hours=12))
    await ledger.async_verify(1022.0, None, t_zero + datetime.timedelta(hours=25))
    assert ledger._records[2].score == pytest.approx(0.0)
    assert ledger.last_hit == "miss"

    # 4. 24h-only hit within 4.0 hPa counts as a hit
    t2 = now + datetime.timedelta(days=6)
    f2 = _forecast(issued_pressure=1005.0, predicted_24h=1001.0)
    await ledger.async_record(f2, t2)
    await ledger.async_verify(998.0, None, t2 + datetime.timedelta(hours=25))
    assert ledger.last_hit == "hit"

    # 5. Volatility-scaled tolerance allows up to 5.0 hPa during large 16+ hPa swings
    t3 = now + datetime.timedelta(days=8)
    f3 = _forecast(issued_pressure=1005.0, predicted_24h=1016.0)
    await ledger.async_record(f3, t3)
    await ledger.async_verify(1020.8, None, t3 + datetime.timedelta(hours=25))
    assert ledger.last_hit == "hit"
    assert ledger.skill_score_24h is not None


@pytest.mark.asyncio
async def test_ledger_wind_seasonal_do_not_drift_without_weather_truth():
    """Test wind_factor and seasonal_factor stay fixed when rain_observed and actual_state are None."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    for idx in range(10):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(
            _forecast(issued_pressure=1020.0, predicted_24h=1016.0, precip=20),
            t,
            wind_adjustment_sign=1,
            season_sign=1,
        )
        await ledger.async_verify(1023.0, None, t + datetime.timedelta(hours=25), rain=None)

    assert ledger.wind_factor == pytest.approx(1.0)
    assert ledger.seasonal_factor == pytest.approx(1.0)
    assert ledger.rain_accuracy is None
    assert ledger.rain_brier_score is None


@pytest.mark.asyncio
async def test_ledger_rain_accuracy_brier_and_station_baseline():
    """Test separated rain_accuracy, rain_brier_score, and station_baseline properties."""
    ledger = ForecastLedger(None, "entry", store=FakeStore())
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    samples = [
        (1020.0, 20, False),  # hit: (0.2 - 0)^2 = 0.04
        (1024.0, 80, True),  # hit: (0.8 - 1)^2 = 0.04
        (1026.0, 10, False),  # hit: (0.1 - 0)^2 = 0.01
        (1030.0, 70, False),  # miss: (0.7 - 0)^2 = 0.49
    ]
    for idx, (p, prob, rained) in enumerate(samples):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(_forecast(issued_pressure=p, predicted_24h=p, precip=prob), t)
        await ledger.async_verify(p, None, t + datetime.timedelta(hours=25), rain=rained)

    assert ledger.station_baseline == pytest.approx(1025.0)
    assert ledger.rain_accuracy == 75
    assert ledger.rain_brier_score == pytest.approx(0.145)


@pytest.mark.asyncio
async def test_ledger_retroactive_rescore_on_load():
    """Test persisted verified records are re-scored under updated criteria on load."""
    store = FakeStore(
        {
            "damping": 0.51,
            "records": [
                {
                    "issued_at": "2026-11-19T20:11:00+00:00",
                    "zambretti_state": "fairly_fine_showers_likely",
                    "sager_state": "sager_fair_no_change",
                    "consensus_state": "fairly_fine_showers_likely",
                    "precip_probability": 70,
                    "p_now": 1001.0,
                    "predicted_p_24h": 1004.7,
                    "predicted_delta_24h": 3.7,
                    "delta_3h": 0.0,
                    "verified": True,
                    "hit": False,
                    "pressure_error": -3.7,
                },
                {
                    "issued_at": "2026-11-21T20:11:00+00:00",
                    "zambretti_state": "fine_weather",
                    "sager_state": "sager_fair_no_change",
                    "consensus_state": "fine_weather",
                    "precip_probability": 20,
                    "p_now": 1020.0,
                    "predicted_p_6h": 1020.5,
                    "p_6h_observed": 1021.0,
                    "predicted_p_12h": 1021.0,
                    "p_12h_observed": 1022.0,
                    "predicted_p_24h": 1022.0,
                    "predicted_delta_24h": 2.0,
                    "delta_3h": 0.5,
                    "rain_observed": False,
                    "verified": True,
                    "hit": False,
                    "pressure_error": 6.0,
                },
            ],
        }
    )
    ledger = ForecastLedger(None, "entry", store=store)
    await ledger.async_load()
    assert ledger._records[0].score == pytest.approx(1.0)
    assert ledger._records[0].hit is True
    assert ledger._records[1].score == pytest.approx(0.8)
    assert ledger._records[1].hit is True
    assert ledger.accuracy == 90
    assert ledger.last_hit == "hit"
    assert ledger._dirty is True


@pytest.mark.asyncio
async def test_ledger_calibrates_and_resets_pressure_bias():
    """Test slow 24h pressure_bias adaptation, clamping, mean reversion, and reset."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    for idx in range(CALIBRATION_MIN_SAMPLES):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1006.0), t)
        await ledger.async_verify(1012.0, None, t + datetime.timedelta(hours=25))

    assert ledger.pressure_bias == pytest.approx(PRESSURE_BIAS_STEP)

    # Neutral pressure error gently decays pressure_bias back toward 0.0
    t_neutral = now + datetime.timedelta(days=8)
    await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1012.0), t_neutral)
    await ledger.async_verify(1012.5, None, t_neutral + datetime.timedelta(hours=25))
    assert ledger.pressure_bias == pytest.approx(0.0)

    # Persistent overshoot clamps at PRESSURE_BIAS_MAX
    for idx in range(30):
        t_up = now + datetime.timedelta(days=10 + idx * 2)
        await ledger.async_record(_forecast(issued_pressure=1010.0, predicted_24h=1006.0), t_up)
        await ledger.async_verify(1012.0, None, t_up + datetime.timedelta(hours=25))
    assert ledger.pressure_bias == pytest.approx(PRESSURE_BIAS_MAX)

    reloaded = ForecastLedger(None, "entry", store=FakeStore(store.saved))
    await reloaded.async_load()
    assert reloaded.pressure_bias == pytest.approx(PRESSURE_BIAS_MAX)

    await reloaded.async_reset()
    assert reloaded.pressure_bias == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_ledger_scientific_metrics_morning_split_and_export():
    """Test BSS, ROC AUC, storm CSI/F1, precip_scale, morning split, and JSON/CSV export."""
    store = FakeStore()
    ledger = ForecastLedger(None, "entry", store=store)
    now = datetime.datetime(2026, 9, 21, 9, 0, tzinfo=datetime.UTC)

    # 6 samples: wet forecasts correctly score high, dry forecasts score low
    samples = [
        (85, True, True),
        (80, True, False),
        (75, False, True),
        (15, False, False),
        (20, False, True),
        (10, False, False),
    ]
    for idx, (prob, rained, morning) in enumerate(samples):
        t = now + datetime.timedelta(days=idx * 2)
        await ledger.async_record(
            _forecast(issued_pressure=1010.0, predicted_24h=1010.0, precip=prob),
            t,
            is_morning_solar=morning,
        )
        await ledger.async_verify(1010.0, None, t + datetime.timedelta(hours=25), rain=rained)

    assert ledger.rain_climatology_rate == pytest.approx(0.333, abs=0.002)
    assert ledger.rain_brier_skill_score is not None and ledger.rain_brier_skill_score > 0.0
    assert ledger.rain_roc_auc == pytest.approx(1.0)
    assert ledger.storm_csi == pytest.approx(0.667, abs=0.002)
    assert ledger.storm_f1 == pytest.approx(0.8, abs=0.002)
    assert ledger.morning_accuracy is not None
    assert ledger.non_morning_accuracy is not None
    assert 0.55 <= ledger.precip_scale <= 1.25

    json_exp = ledger.export_data("json", metadata={"version": "2.5.2"})
    assert json_exp["format"] == "json"
    assert json_exp["metadata"]["version"] == "2.5.2"
    assert len(json_exp["records"]) == 6

    csv_exp = ledger.export_data("csv", metadata={"version": "2.5.2"})
    assert csv_exp["format"] == "csv"
    assert "# version: 2.5.2" in csv_exp["csv_content"]
    assert "is_morning_solar" in csv_exp["csv_content"]
    assert "precip_scale_used" in csv_exp["csv_content"]
