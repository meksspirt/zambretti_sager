"""Unit tests for PressureHistoryBuffer and recorder batch queries."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.zambretti_sager.history import (
    BUFFER_MAX_AGE,
    PressureHistoryBuffer,
    async_get_history_pressure_from_recorder,
    async_get_history_pressures_batch_from_recorder,
    async_warm_history_buffer,
)


def test_pressure_history_buffer_append_and_lookup():
    """Test appending points and looking up by target time."""
    buffer = PressureHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)

    buffer.append(now - datetime.timedelta(hours=3), 1012.0)
    buffer.append(now - datetime.timedelta(hours=1), 1014.0)
    buffer.append(now, 1015.0)

    assert len(buffer) == 3

    # Exact lookup
    p_3h = buffer.get_pressure_at(now - datetime.timedelta(hours=3))
    assert p_3h == 1012.0

    # Within the default 20m tolerance (3h 20m ago matches the 3h-old point)
    p_near = buffer.get_pressure_at(now - datetime.timedelta(hours=3, minutes=20))
    assert p_near == 1012.0

    # Outside tolerance
    p_far = buffer.get_pressure_at(now - datetime.timedelta(hours=5))
    assert p_far is None


def test_pressure_history_buffer_out_of_order_appends():
    """Test that out-of-order appends maintain chronological sorting for binary search."""
    buffer = PressureHistoryBuffer()
    t1 = datetime.datetime(2026, 9, 21, 10, 0, tzinfo=datetime.UTC)
    t2 = datetime.datetime(2026, 9, 21, 11, 0, tzinfo=datetime.UTC)
    t3 = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)

    # Append t3, then t1, then t2
    buffer.append(t3, 1020.0)
    buffer.append(t1, 1000.0)
    buffer.append(t2, 1010.0)

    assert len(buffer) == 3
    # Check entries are strictly chronological
    entries = buffer.entries
    assert entries[0] == (t1, 1000.0)
    assert entries[1] == (t2, 1010.0)
    assert entries[2] == (t3, 1020.0)

    # Verify binary search lookup finds the closest
    assert buffer.get_pressure_at(t1) == 1000.0
    assert buffer.get_pressure_at(t2) == 1010.0
    assert buffer.get_pressure_at(t3) == 1020.0


def test_pressure_history_buffer_nearest_neighbor():
    """Test binary search chooses the closer point between predecessor and successor."""
    buffer = PressureHistoryBuffer()
    t_10 = datetime.datetime(2026, 9, 21, 10, 0, tzinfo=datetime.UTC)
    t_11 = datetime.datetime(2026, 9, 21, 11, 0, tzinfo=datetime.UTC)
    buffer.append(t_10, 1000.0)
    buffer.append(t_11, 1010.0)

    # 10:10 is closer to 10:00 (10m) than 11:00 (50m)
    t_10_10 = datetime.datetime(2026, 9, 21, 10, 10, tzinfo=datetime.UTC)
    assert buffer.get_pressure_at(t_10_10) == 1000.0

    # 10:50 is closer to 11:00 (10m) than 10:00 (50m)
    t_10_50 = datetime.datetime(2026, 9, 21, 10, 50, tzinfo=datetime.UTC)
    assert buffer.get_pressure_at(t_10_50) == 1010.0


def test_pressure_history_buffer_prune():
    """Test automatic pruning of entries exceeding max_age."""
    buffer = PressureHistoryBuffer(max_age=datetime.timedelta(hours=2))
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)

    buffer.append(now - datetime.timedelta(hours=3), 1000.0)  # should be pruned on next append
    buffer.append(now - datetime.timedelta(hours=1), 1010.0)
    buffer.append(now, 1020.0)

    assert len(buffer) == 2
    assert buffer.get_pressure_at(now - datetime.timedelta(hours=3)) is None
    assert buffer.get_pressure_at(now - datetime.timedelta(hours=1)) == 1010.0


def test_pressure_history_buffer_clear_and_empty():
    """Test clear method and empty buffer lookup."""
    buffer = PressureHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)

    assert buffer.get_pressure_at(now) is None
    assert len(buffer) == 0

    buffer.append(now, 1013.0)
    assert len(buffer) == 1
    buffer.clear()
    assert len(buffer) == 0
    assert buffer.get_pressure_at(now) is None


def test_pressure_history_buffer_default_max_age():
    """Test buffer uses 25 hours as default max_age."""
    buffer = PressureHistoryBuffer()
    assert buffer.max_age == BUFFER_MAX_AGE


@pytest.mark.asyncio
async def test_async_get_history_pressures_batch_from_recorder_success():
    """Test single batch query retrieves multiple hours in one SQL call."""
    from unittest.mock import patch

    mock_hass = MagicMock()
    mock_recorder = MagicMock()

    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_3h = now - datetime.timedelta(hours=3)
    t_6h = now - datetime.timedelta(hours=6)
    t_12h = now - datetime.timedelta(hours=12)

    s_12h = MagicMock(state="1005.0", last_changed=t_12h, attributes={"unit_of_measurement": "hPa"})
    s_6h = MagicMock(state="1010.0", last_changed=t_6h, attributes={"unit_of_measurement": "hPa"})
    s_3h = MagicMock(state="1015.0", last_changed=t_3h, attributes={"unit_of_measurement": "hPa"})

    mock_recorder.async_add_executor_job = AsyncMock(
        return_value={"sensor.pressure": [s_12h, s_6h, s_3h]}
    )

    buffer = PressureHistoryBuffer()
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        results = await async_get_history_pressures_batch_from_recorder(
            mock_hass,
            "sensor.pressure",
            [3, 6, 12],
            now,
            buffer=buffer,
        )

    # Verify only ONE executor job was scheduled (batch, not N+1)
    assert mock_recorder.async_add_executor_job.call_count == 1
    assert results[3] == 1015.0
    assert results[6] == 1010.0
    assert results[12] == 1005.0

    # Verify buffer was populated
    assert len(buffer) == 3
    assert buffer.get_pressure_at(t_3h) == 1015.0


@pytest.mark.asyncio
async def test_async_get_history_pressures_batch_empty_and_error():
    """Test batch query handling of empty hours and exceptions."""
    from unittest.mock import patch

    mock_hass = MagicMock()

    # Empty list returns empty dict with 0 jobs
    res = await async_get_history_pressures_batch_from_recorder(
        mock_hass, "sensor.pressure", [], datetime.datetime.now(datetime.UTC)
    )
    assert res == {}

    # Recorder failure returns {h: None} gracefully
    mock_recorder = MagicMock()
    mock_recorder.async_add_executor_job = AsyncMock(side_effect=RuntimeError("DB dead"))

    now = datetime.datetime.now(datetime.UTC)
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        res_err = await async_get_history_pressures_batch_from_recorder(
            mock_hass, "sensor.pressure", [3, 6], now
        )
    assert res_err == {3: None, 6: None}


@pytest.mark.asyncio
async def test_async_get_history_pressure_from_recorder_wrapper():
    """Test compatibility wrapper async_get_history_pressure_from_recorder."""
    from unittest.mock import patch

    mock_hass = MagicMock()
    mock_recorder = MagicMock()

    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_3h = now - datetime.timedelta(hours=3)
    s_3h = MagicMock(state="1018.5", last_changed=t_3h, attributes={"unit_of_measurement": "hPa"})

    mock_recorder.async_add_executor_job = AsyncMock(return_value={"sensor.pressure": [s_3h]})

    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        val = await async_get_history_pressure_from_recorder(mock_hass, "sensor.pressure", 3, now)
    assert val == 1018.5


@pytest.mark.asyncio
async def test_async_get_history_pressure_from_recorder_with_corrector():
    """Test compatibility wrapper forwards pressure_corrector."""
    from unittest.mock import patch

    mock_hass = MagicMock()
    mock_recorder = MagicMock()

    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_3h = now - datetime.timedelta(hours=3)
    s_3h = MagicMock(state="1000.0", last_changed=t_3h, attributes={"unit_of_measurement": "hPa"})

    mock_recorder.async_add_executor_job = AsyncMock(return_value={"sensor.pressure": [s_3h]})

    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        val = await async_get_history_pressure_from_recorder(
            mock_hass, "sensor.pressure", 3, now, pressure_corrector=lambda p: p + 15.0
        )
    assert val == 1015.0


@pytest.mark.asyncio
async def test_async_warm_history_buffer():
    """Test warming up buffer from recorder."""
    from unittest.mock import patch

    mock_hass = MagicMock()
    mock_recorder = MagicMock()

    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_1h = now - datetime.timedelta(hours=1)
    s_1h = MagicMock(state="1013.0", last_changed=t_1h, attributes={"unit_of_measurement": "hPa"})

    mock_recorder.async_add_executor_job = AsyncMock(return_value={"sensor.pressure": [s_1h]})

    buffer = PressureHistoryBuffer()
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        loaded = await async_warm_history_buffer(mock_hass, "sensor.pressure", buffer, hours=2)
    assert loaded == 1
    assert len(buffer) == 1
    assert buffer.get_pressure_at(t_1h) == 1013.0

    # Test states with missing timestamp and invalid pressure state
    s_no_time = MagicMock(state="1010.0", last_changed=None, last_updated=None)
    s_inv_val = MagicMock(state="unavailable", last_changed=t_1h)
    mock_recorder.async_add_executor_job = AsyncMock(
        return_value={"sensor.pressure": [s_no_time, s_inv_val]}
    )
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        loaded_empty = await async_warm_history_buffer(
            mock_hass, "sensor.pressure", buffer, hours=2
        )
    assert loaded_empty == 0


def test_pressure_history_buffer_deduplicates_timestamps():
    """Test that re-appending the same instant refreshes instead of duplicating."""
    buffer = PressureHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)

    buffer.append(now, 1013.0)
    buffer.append(now, 1013.5)
    assert len(buffer) == 1
    assert buffer.get_pressure_at(now) == 1013.5

    older = now - datetime.timedelta(hours=1)
    buffer.append(older, 1011.0)
    buffer.append(older, 1011.5)
    assert len(buffer) == 2
    assert buffer.get_pressure_at(older) == 1011.5


def test_pressure_history_buffer_step_hold_and_interpolation():
    """Test bracketed interpolation across quiet gaps (>20m, <=8h) and rejection of blackouts."""
    buffer = PressureHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)

    # 4-hour quiet plateau between 10:00 (1027.0) and 14:00 (1028.0)
    buffer.append(now - datetime.timedelta(hours=4), 1027.0)
    buffer.append(now, 1028.0)

    # 2h ago (12:00) is outside 20m tolerance of both endpoints, but bracketed within 4h <= 8h
    p_mid = buffer.get_pressure_at(now - datetime.timedelta(hours=2))
    assert p_mid == pytest.approx(1027.5)

    # Plateau with identical endpoints returns exact step-hold
    buffer_flat = PressureHistoryBuffer()
    buffer_flat.append(now - datetime.timedelta(hours=5), 1028.0)
    buffer_flat.append(now, 1028.0)
    assert buffer_flat.get_pressure_at(now - datetime.timedelta(hours=2)) == 1028.0

    # Blackout gap > 8h is rejected (returns None)
    buffer_blackout = PressureHistoryBuffer()
    buffer_blackout.append(now - datetime.timedelta(hours=10), 1015.0)
    buffer_blackout.append(now, 1020.0)
    assert buffer_blackout.get_pressure_at(now - datetime.timedelta(hours=5)) is None

    # Unbracketed target before earliest or after latest beyond tolerance returns None
    assert buffer.get_pressure_at(now - datetime.timedelta(hours=6)) is None
    assert buffer.get_pressure_at(now + datetime.timedelta(hours=1)) is None


@pytest.mark.asyncio
async def test_batch_recorder_populates_raw_buffer():
    """Test batch recorder query writes uncompensated readings to raw_buffer."""
    from unittest.mock import patch

    mock_hass = MagicMock()
    mock_recorder = MagicMock()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_3h = now - datetime.timedelta(hours=3)
    s_3h = MagicMock(state="1000.0", last_changed=t_3h, attributes={"unit_of_measurement": "hPa"})
    mock_recorder.async_add_executor_job = AsyncMock(return_value={"sensor.pressure": [s_3h]})

    mslp_buf = PressureHistoryBuffer()
    raw_buf = PressureHistoryBuffer()
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        res = await async_get_history_pressures_batch_from_recorder(
            mock_hass,
            "sensor.pressure",
            [3],
            now,
            pressure_corrector=lambda p: p + 12.0,
            buffer=mslp_buf,
            raw_buffer=raw_buf,
        )

    assert res[3] == 1012.0
    assert mslp_buf.get_pressure_at(t_3h) == 1012.0
    assert raw_buf.get_pressure_at(t_3h) == 1000.0


def test_wind_history_buffer_evolution_and_wraparound():
    """Test backing, veering, steady, calm, wrap-around, and fallback logic."""
    from custom_components.zambretti_sager.history import WindHistoryBuffer

    buf = WindHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    assert buf.classify_evolution(now) is None

    # Calm wind overrides buffer
    assert buf.classify_evolution(now, wind_speed=0.4) == "calm"

    # Veering across North wrap-around: 350 -> 20 (+30 deg)
    buf.append(now - datetime.timedelta(hours=6), 350.0)
    buf.append(now, 20.0)
    assert buf.classify_evolution(now, wind_speed=4.0) == "veering"

    # Backing across North wrap-around: 10 -> 340 (-30 deg)
    buf.clear()
    buf.append(now - datetime.timedelta(hours=6), 10.0)
    buf.append(now, 340.0)
    assert buf.classify_evolution(now, wind_speed=4.0) == "backing"

    # Steady wind (< 22.5 deg change) using min_span fallback (3h ago)
    buf.clear()
    buf.append(now - datetime.timedelta(hours=3), 180.0)
    buf.append(now, 195.0)
    assert buf.classify_evolution(now, wind_speed=3.0) == "steady"

    # Out-of-order and duplicate timestamp handling
    buf.append(now - datetime.timedelta(hours=2), 200.0)
    buf.append(now - datetime.timedelta(hours=2), 210.0)
    assert buf.get_direction_at(now - datetime.timedelta(hours=2)) == 210.0
    assert len(buf.entries) == 3

    # Stale latest sample returns None
    assert buf.classify_evolution(now + datetime.timedelta(hours=2), wind_speed=4.0) is None


def test_temperature_history_buffer_rolling_mean():
    """Test 12-hour rolling mean temperature and pruning."""
    from custom_components.zambretti_sager.history import TemperatureHistoryBuffer

    buf = TemperatureHistoryBuffer()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    assert buf.mean_temperature(now) is None

    buf.append(now - datetime.timedelta(hours=14), 50.0)  # pruned on later append
    buf.append(now - datetime.timedelta(hours=10), 10.0)
    buf.append(now - datetime.timedelta(hours=4), 14.0)
    buf.append(now - datetime.timedelta(hours=4), 16.0)
    buf.append(now, 19.0)
    assert len(buf) == 3
    assert buf.mean_temperature(now) == pytest.approx(15.0)

    buf.clear()
    assert len(buf) == 0


@pytest.mark.asyncio
async def test_async_warm_wind_and_temperature_buffers():
    """Test recorder warming helpers for wind direction and outdoor temperature."""
    from unittest.mock import patch

    from custom_components.zambretti_sager.history import (
        TemperatureHistoryBuffer,
        WindHistoryBuffer,
        _parse_temperature_c_from_state,
        _parse_wind_degrees_from_state,
        async_warm_temperature_buffer,
        async_warm_wind_buffer,
    )

    assert _parse_wind_degrees_from_state(None) is None
    assert _parse_wind_degrees_from_state({"state": "NW"}) == 315.0
    assert (
        _parse_wind_degrees_from_state({"state": "custom", "attributes": {"bearing": 90}}) == 90.0
    )
    assert _parse_wind_degrees_from_state({"state": "unavailable"}) is None
    assert _parse_temperature_c_from_state(None) is None
    assert _parse_temperature_c_from_state({"state": "68", "uom": "°F"}) == pytest.approx(20.0)
    assert _parse_temperature_c_from_state({"state": "293.15", "uom": "K"}) == pytest.approx(20.0)
    assert _parse_temperature_c_from_state({"state": "unavailable"}) is None
    assert _parse_temperature_c_from_state({"state": "bad"}) is None
    assert (
        _parse_temperature_c_from_state(
            {"state": "20.0", "uom": "°C"}, converter=lambda v, u: v + 1.0
        )
        == 21.0
    )
    assert _parse_wind_degrees_from_state(MagicMock(state="90", attributes={})) == 90.0
    assert (
        _parse_wind_degrees_from_state({"state": "bad", "attributes": {"bearing": "nope"}}) is None
    )

    mock_hass = MagicMock()
    mock_recorder = MagicMock()
    now = datetime.datetime(2026, 9, 21, 14, 0, tzinfo=datetime.UTC)
    t_1h = now - datetime.timedelta(hours=1)
    w_state = MagicMock(state="180", last_changed=t_1h, attributes={})
    t_state = MagicMock(state="12.5", last_changed=t_1h, attributes={"unit_of_measurement": "°C"})
    mock_recorder.async_add_executor_job = AsyncMock(
        side_effect=[
            {"sensor.wind": [w_state]},
            {"sensor.temp": [t_state]},
        ]
    )

    w_buf = WindHistoryBuffer()
    t_buf = TemperatureHistoryBuffer()
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        assert await async_warm_wind_buffer(mock_hass, "sensor.wind", w_buf) == 1
        assert await async_warm_temperature_buffer(mock_hass, "sensor.temp", t_buf) == 1
    assert w_buf.get_direction_at(t_1h) == 180.0
    assert t_buf.mean_temperature(now) == 12.5

    # Graceful failure when recorder raises
    mock_recorder.async_add_executor_job = AsyncMock(side_effect=RuntimeError("DB down"))
    with patch(
        "custom_components.zambretti_sager.history.get_instance", return_value=mock_recorder
    ):
        assert await async_warm_wind_buffer(mock_hass, "sensor.wind", WindHistoryBuffer()) == 0
        assert (
            await async_warm_temperature_buffer(
                mock_hass, "sensor.temp", TemperatureHistoryBuffer()
            )
            == 0
        )
