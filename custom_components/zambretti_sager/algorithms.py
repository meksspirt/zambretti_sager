"""Algorithmic functions for Zambretti, Sager, and weather forecasting."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import datetime
import math
from typing import Final

# Zambretti algorithm mapping: pressure trend index (1–32) → translation key
# The original Zambretti algorithm has 32 forecast states grouped by
# pressure trend: Falling (1-9), Steady (10-19), Rising (20-32)
ZAMBRETTI_MAPPING: Final[dict[int, str]] = {
    # Falling pressure (worsening weather)
    1: "settled_fine",
    2: "fine_weather",
    3: "fine_becoming_less_settled",
    4: "fairly_fine_showery_later",
    5: "showery_becoming_more_unsettled",
    6: "unsettled_rain_later",
    7: "rain_at_times_worse_later",
    8: "rain_at_times_becoming_very_unsettled",
    9: "stormy_much_rain",
    # Steady pressure
    10: "settled_fine",
    11: "fine_weather",
    12: "fine_possibly_showers",
    13: "fairly_fine_showers_likely",
    14: "showery_bright_intervals",
    15: "changeable_some_rain",
    16: "unsettled_rain_at_times",
    17: "rain_at_frequent_intervals",
    18: "very_unsettled_rain",
    19: "stormy_much_rain",
    # Rising pressure (improving weather)
    20: "settled_fine",
    21: "fine_weather",
    22: "becoming_fine",
    23: "fairly_fine_improving",
    24: "fairly_fine_possibly_showers_early",
    25: "showery_early_improving",
    26: "changeable_mending",
    27: "rather_unsettled_clearing_later",
    28: "unsettled_probably_improving",
    29: "unsettled_short_fine_intervals",
    30: "very_unsettled_finer_at_times",
    31: "stormy_possibly_improving",
    32: "stormy_much_rain",
}

# Synoptic damping exponent for multi-hour barometric trend decay
DAMPING_EXPONENT: Final[float] = 0.65
MIN_PHYSICAL_PRESSURE: Final[float] = 950.0
MAX_PHYSICAL_PRESSURE: Final[float] = 1060.0


def _clamp_pressure(pressure: float) -> float:
    """Clamp pressure within physical atmospheric limits at sea level."""
    return max(MIN_PHYSICAL_PRESSURE, min(MAX_PHYSICAL_PRESSURE, pressure))


# Sager algorithm pressure trend thresholds (hPa over ~3 hours)
SAGER_TREND_RAPID: Final[float] = 1.4
SAGER_TREND_SLOW: Final[float] = 0.7

# 8-point wind compass directions
WIND_COMPASS: Final[tuple[str, ...]] = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")

# Wind direction quadrants for Sager algorithm refinement
WIND_QUADRANTS: Final[dict[str, str]] = {
    "N": "northerly",
    "NE": "northerly",
    "E": "easterly",
    "SE": "easterly",
    "S": "southerly",
    "SW": "southerly",
    "W": "westerly",
    "NW": "westerly",
}

# Sager wind-enhanced forecast table.
# First key = pressure zone ("fair", "unsettled", "changeable")
# Second key = trend from classify_pressure_trend()
# Third key = wind modifier or None (backward compatible fallback)
_SAGER_WIND_TABLE: Final[dict[str, dict[str, dict[str | None, str]]]] = {
    "fair": {
        "rising_rapidly": {
            None: "sager_fair_improving",
            "northerly": "sager_fair_improving",
            "easterly": "sager_fair_improving",
            "southerly": "sager_fair_tending_to_deteriorate",
            "westerly": "sager_variable_slowly_improving",
        },
        "rising_slowly": {
            None: "sager_fair_improving",
            "northerly": "sager_fair_improving",
            "easterly": "sager_fair_improving",
            "southerly": "sager_fair_tending_to_deteriorate",
            "westerly": "sager_variable_slowly_improving",
        },
        "falling_rapidly": {
            None: "sager_fair_tending_to_deteriorate",
            "northerly": "sager_fair_tending_to_deteriorate",
            "easterly": "sager_variable_slowly_deteriorating",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_changeable_becoming_more_unsettled",
        },
        "falling_slowly": {
            None: "sager_fair_tending_to_deteriorate",
            "northerly": "sager_fair_tending_to_deteriorate",
            "easterly": "sager_variable_slowly_deteriorating",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_changeable_becoming_more_unsettled",
        },
        "steady": {
            None: "sager_fair_no_change",
            "northerly": "sager_fair_no_change",
            "easterly": "sager_variable_some_change",
            "southerly": "sager_fair_tending_to_deteriorate",
            "westerly": "sager_variable_some_change",
        },
    },
    "unsettled": {
        "rising_rapidly": {
            None: "sager_unsettled_probably_improving",
            "northerly": "sager_unsettled_probably_improving",
            "easterly": "sager_unsettled_probably_improving",
            "southerly": "sager_unsettled_rain_at_times",
            "westerly": "sager_variable_slowly_improving",
        },
        "rising_slowly": {
            None: "sager_unsettled_probably_improving",
            "northerly": "sager_unsettled_probably_improving",
            "easterly": "sager_unsettled_probably_improving",
            "southerly": "sager_unsettled_rain_at_times",
            "westerly": "sager_variable_slowly_improving",
        },
        "falling_rapidly": {
            None: "sager_unsettled_rain_likely",
            "northerly": "sager_unsettled_rain_at_times",
            "easterly": "sager_unsettled_rain_at_times",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_unsettled_rain_likely",
        },
        "falling_slowly": {
            None: "sager_unsettled_rain_likely",
            "northerly": "sager_unsettled_rain_at_times",
            "easterly": "sager_unsettled_rain_at_times",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_unsettled_rain_likely",
        },
        "steady": {
            None: "sager_unsettled_rain_at_times",
            "northerly": "sager_unsettled_rain_at_times",
            "easterly": "sager_variable_some_change",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_changeable_becoming_more_unsettled",
        },
    },
    "changeable": {
        "rising_rapidly": {
            None: "sager_changeable_becoming_fairer",
            "northerly": "sager_changeable_becoming_fairer",
            "easterly": "sager_changeable_becoming_fairer",
            "southerly": "sager_variable_slowly_improving",
            "westerly": "sager_variable_slowly_improving",
        },
        "falling_rapidly": {
            None: "sager_changeable_becoming_more_unsettled",
            "northerly": "sager_changeable_becoming_more_unsettled",
            "easterly": "sager_variable_slowly_deteriorating",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_changeable_becoming_more_unsettled",
        },
        "rising_slowly": {
            None: "sager_variable_slowly_improving",
            "northerly": "sager_variable_slowly_improving",
            "easterly": "sager_variable_some_change",
            "southerly": "sager_fair_tending_to_deteriorate",
            "westerly": "sager_variable_some_change",
        },
        "falling_slowly": {
            None: "sager_variable_slowly_deteriorating",
            "northerly": "sager_variable_slowly_deteriorating",
            "easterly": "sager_variable_some_change",
            "southerly": "sager_unsettled_rain_likely",
            "westerly": "sager_unsettled_rain_at_times",
        },
        "steady": {
            None: "sager_variable_some_change",
            "northerly": "sager_fair_no_change",
            "easterly": "sager_variable_some_change",
            "southerly": "sager_fair_tending_to_deteriorate",
            "westerly": "sager_changeable_becoming_more_unsettled",
        },
    },
}

# Exhaustive list of valid Zambretti forecast string states (for SensorDeviceClass.ENUM)
ZAMBRETTI_OPTIONS: Final[list[str]] = list(
    dict.fromkeys(list(ZAMBRETTI_MAPPING.values()) + ["stable"])
)

# Exhaustive list of valid Sager forecast string states (for SensorDeviceClass.ENUM)
SAGER_OPTIONS: Final[list[str]] = list(
    dict.fromkeys(
        val
        for trend_map in _SAGER_WIND_TABLE.values()
        for wind_map in trend_map.values()
        for val in wind_map.values()
    )
)

# Coarse condition severity (0 = settled/fine, 5 = stormy) used by the
# confidence score, the consensus model and forecast verification.
ZAMBRETTI_SEVERITY: Final[dict[str, int]] = {
    "settled_fine": 0,
    "fine_weather": 0,
    "stable": 0,
    "fine_becoming_less_settled": 1,
    "fine_possibly_showers": 1,
    "fairly_fine_improving": 1,
    "fairly_fine_possibly_showers_early": 1,
    "becoming_fine": 1,
    "fairly_fine_showery_later": 2,
    "fairly_fine_showers_likely": 2,
    "showery_bright_intervals": 2,
    "changeable_mending": 2,
    "showery_early_improving": 2,
    "unsettled_short_fine_intervals": 2,
    "changeable_some_rain": 2,
    "showery_becoming_more_unsettled": 3,
    "unsettled_rain_later": 3,
    "unsettled_rain_at_times": 3,
    "rather_unsettled_clearing_later": 3,
    "unsettled_probably_improving": 3,
    "very_unsettled_finer_at_times": 3,
    "rain_at_times_worse_later": 3,
    "rain_at_frequent_intervals": 3,
    "rain_at_times_becoming_very_unsettled": 4,
    "very_unsettled_rain": 4,
    "stormy_possibly_improving": 4,
    "stormy_much_rain": 5,
}

SAGER_SEVERITY: Final[dict[str, int]] = {
    "sager_fair_improving": 0,
    "sager_fair_no_change": 0,
    "sager_fair_tending_to_deteriorate": 1,
    "sager_variable_slowly_improving": 1,
    "sager_variable_some_change": 1,
    "sager_changeable_becoming_fairer": 1,
    "sager_variable_slowly_deteriorating": 2,
    "sager_unsettled_probably_improving": 2,
    "sager_changeable_becoming_more_unsettled": 3,
    "sager_unsettled_rain_at_times": 3,
    "sager_unsettled_rain_likely": 4,
}

# WMO 3-hour pressure tendency codes (WMO Manual on Codes, code table 0200).
WMO_TENDENCY_DESCRIPTIONS: Final[dict[int, str]] = {
    0: "Increasing, then decreasing; pressure same or lower than 3 hours ago",
    1: "Increasing, then steady; or increasing, then increasing more slowly",
    2: "Increasing steadily or unsteadily",
    3: "Falling or steady, then increasing; or increasing then increasing more rapidly",
    4: "Steady",
    5: "Decreasing, then increasing; pressure same or higher than 3 hours ago",
    6: "Decreasing, then steady; or decreasing, then decreasing more slowly",
    7: "Decreasing steadily or unsteadily",
    8: "Steady or increasing, then decreasing; or decreasing then decreasing more rapidly",
}

WMO_STEADY_EPSILON: Final[float] = 0.3


def zambretti_severity(state: str | None) -> int | None:
    """Return the coarse severity (0-5) of a Zambretti state."""
    if state is None:
        return None
    return ZAMBRETTI_SEVERITY.get(state)


def sager_severity(state: str | None) -> int | None:
    """Return the coarse severity (0-5) of a Sager state."""
    if state is None:
        return None
    return SAGER_SEVERITY.get(state)


def classify_wmo_pressure_tendency(
    p_3h: float | None,
    p_1_5h: float | None = None,
    p_now: float | None = None,
) -> int | None:
    """Classify the 3-hour pressure tendency using the WMO 0-8 code table.

    Uses the net 3-hour change and, when available, the pressure 1.5 hours ago
    to distinguish accelerating, decelerating and reversible tendencies.

    Args:
        p_3h: Pressure 3 hours ago (hPa).
        p_1_5h: Optional pressure 1.5 hours ago (hPa).
        p_now: Current pressure (hPa).

    Returns:
        WMO tendency code 0-8, or None when data is insufficient.
    """
    if p_3h is None or p_now is None:
        return None

    net = p_now - p_3h
    eps = WMO_STEADY_EPSILON

    if p_1_5h is None:
        if net > eps:
            return 2
        if net < -eps:
            return 7
        return 4

    first = p_1_5h - p_3h
    second = p_now - p_1_5h

    if net > eps:
        if first < -eps and second > eps:
            return 3
        if second >= -eps and second < first:
            return 1
        return 2

    if net < -eps:
        if first > eps and second < -eps:
            return 8
        if second <= eps and second > first:
            return 6
        return 7

    # Net change is within the steady band: shape decides between 0, 4 and 5.
    if first > eps and second < -eps:
        return 0
    if first < -eps and second > eps:
        return 5
    return 4


def calculate_dew_point(temperature: float | None, humidity: float | None) -> float | None:
    """Return the dew point in °C using the Magnus formula."""
    if temperature is None or humidity is None:
        return None
    humidity = max(1.0, min(100.0, humidity))
    a, b = 17.62, 243.12
    gamma = math.log(humidity / 100.0) + (a * temperature) / (b + temperature)
    denominator = a - gamma
    if denominator == 0:
        return None
    return round((b * gamma) / denominator, 2)


def calculate_snow_probability(
    precipitation_probability: int | None,
    temperature: float | None,
) -> int | None:
    """Estimate the chance that precipitation falls as snow (0-100%)."""
    if precipitation_probability is None or temperature is None:
        return None
    if temperature <= 1.0:
        return int(max(0, min(100, precipitation_probability)))
    if temperature >= 3.5:
        return 0
    factor = (3.5 - temperature) / 2.5
    return int(round(max(0.0, min(100.0, precipitation_probability * factor))))


def calculate_fog_probability(
    temperature: float | None,
    humidity: float | None,
    wind_speed: float | None = None,
    is_night: bool = False,
) -> int | None:
    """Estimate fog probability (0-100%) from humidity, dew point spread, wind, and night."""
    if temperature is None or humidity is None:
        return None

    dew_point = calculate_dew_point(temperature, humidity)
    if dew_point is None:
        return None
    spread = temperature - dew_point

    score = 0
    if humidity >= 98:
        score += 50
    elif humidity >= 95:
        score += 38
    elif humidity >= 90:
        score += 22
    elif humidity >= 85:
        score += 10

    if spread <= 0.5:
        score += 40
    elif spread <= 1.5:
        score += 25
    elif spread <= 3.0:
        score += 12
    elif spread >= 6.0:
        score -= 10

    if is_night:
        score += 10

    if wind_speed is not None:
        if wind_speed < 1.0:
            score += 15
        elif wind_speed < 3.0:
            score += 5
        elif wind_speed > 6.0:
            score -= 20

    return int(round(max(0.0, min(100.0, float(score)))))


def calculate_apparent_temperature(
    temperature: float | None,
    humidity: float | None = None,
    wind_speed: float | None = None,
) -> float | None:
    """Calculate apparent ("feels like") temperature in °C.

    Uses the Environment Canada / NOAA Wind Chill formula when T <= 10 °C and
    wind >= 4.8 km/h (1.33 m/s), and the Rothfusz Heat Index regression when
    T >= 26.7 °C and humidity >= 40%. Returns the dry-bulb temperature otherwise.
    """
    if temperature is None:
        return None

    if temperature <= 10.0 and wind_speed is not None:
        wind_kmh = wind_speed * 3.6
        if wind_kmh >= 4.8:
            v16 = wind_kmh**0.16
            chill = 13.12 + 0.6215 * temperature - 11.37 * v16 + 0.3965 * temperature * v16
            return round(chill, 1)

    if temperature >= 26.7 and humidity is not None and humidity >= 40.0:
        tf = temperature * 9.0 / 5.0 + 32.0
        rh = max(0.0, min(100.0, humidity))
        hi = (
            -42.379
            + 2.04901523 * tf
            + 10.14333127 * rh
            - 0.22475541 * tf * rh
            - 0.00683783 * tf * tf
            - 0.05481717 * rh * rh
            + 0.00122874 * tf * tf * rh
            + 0.00085282 * tf * rh * rh
            - 0.00000199 * tf * tf * rh * rh
        )
        return round((hi - 32.0) * 5.0 / 9.0, 1)

    return round(temperature, 1)


def calculate_cloud_base(
    temperature: float | None,
    dew_point: float | None,
) -> int | None:
    """Estimate cumulus cloud base height (LCL) in meters via Espy's formula."""
    if temperature is None or dew_point is None:
        return None
    spread = max(0.0, temperature - dew_point)
    return int(round(125.0 * spread))


def calculate_barometric_stress(
    delta_3h: float | None,
    pressure_change_24h: float | None = None,
    trend_r2: float | None = None,
) -> int | None:
    """Estimate biometeorological barometric stress index (0-100%).

    Combines 3-hour pressure change rate, 24-hour pressure swing, and
    regression instability (1 - R²) when a measurable trend is present.
    """
    if delta_3h is None:
        return None

    score = min(55.0, abs(delta_3h) * 14.0)
    if pressure_change_24h is not None:
        score += min(30.0, abs(pressure_change_24h) * 2.0)
    if trend_r2 is not None and abs(delta_3h) >= 0.5:
        score += (1.0 - max(0.0, min(1.0, trend_r2))) * 15.0

    return int(round(max(0.0, min(100.0, score))))


def _sample_resampled_pressure(
    entries: Sequence[tuple[datetime.datetime, float]],
    target: datetime.datetime,
    max_gap: datetime.timedelta = datetime.timedelta(hours=8),
) -> float | None:
    """Interpolate pressure at ``target`` from chronologically sorted ``entries``."""
    if not entries:
        return None
    import bisect

    idx = bisect.bisect_left(entries, target, key=lambda x: x[0])
    if idx < len(entries) and entries[idx][0] == target:
        return entries[idx][1]
    if 0 < idx < len(entries):
        t0, p0 = entries[idx - 1]
        t1, p1 = entries[idx]
        gap = t1 - t0
        if gap <= max_gap and gap.total_seconds() > 0:
            frac = (target - t0).total_seconds() / gap.total_seconds()
            return p0 + frac * (p1 - p0)
    return None


def linear_pressure_trend(
    entries: Sequence[tuple[datetime.datetime, float]],
    now: datetime.datetime,
    hours: int = 6,
    step_minutes: int = 15,
) -> tuple[float | None, float | None]:
    """Fit a recency-weighted least-squares line on a uniformly resampled grid.

    Resamples irregular state-change samples onto an even ``step_minutes`` grid
    so sensor bursts do not bias the slope or amplify 1-hPa quantization noise.

    Args:
        entries: Chronologically sorted (timestamp, pressure) pairs.
        now: Reference time.
        hours: Look-back window in hours.
        step_minutes: Uniform resampling grid spacing in minutes.

    Returns:
        Tuple of (slope in hPa per 3 hours, R²). Both are None when fewer than
        three points or less than one hour of data is available.
    """
    cutoff = now - datetime.timedelta(hours=hours)
    in_window = [(t, p) for t, p in entries if cutoff <= t <= now]
    if len(in_window) < 3:
        return None, None

    span_hours = (in_window[-1][0] - in_window[0][0]).total_seconds() / 3600.0
    if span_hours < 1.0:
        return None, None

    grid_end = in_window[-1][0]
    grid_start = max(cutoff, entries[0][0])
    if (grid_end - grid_start).total_seconds() < 3600.0:
        grid_start = in_window[0][0]

    step = datetime.timedelta(minutes=max(1, step_minutes))
    grid: list[tuple[datetime.datetime, float]] = []
    cur = grid_start
    while cur < grid_end:
        sampled = _sample_resampled_pressure(entries, cur)
        if sampled is not None:
            grid.append((cur, sampled))
        cur += step
    grid.append((grid_end, in_window[-1][1]))

    points = (
        grid
        if len(grid) >= 3 and (grid[-1][0] - grid[0][0]).total_seconds() >= 3600.0
        else in_window
    )

    first_ts = points[0][0]
    gspan_hours = (points[-1][0] - first_ts).total_seconds() / 3600.0
    if gspan_hours < 1.0:
        return None, None

    xs = [(t - first_ts).total_seconds() / 3600.0 for t, _ in points]
    ys = [p for _, p in points]
    # Mild recency weighting on the uniform grid detects inflections without
    # letting a single tail step dominate the regression.
    weights = [1.0 + 0.8 * ((x / gspan_hours) ** 2) for x in xs]
    sum_w = sum(weights)
    sum_x = sum(w * x for w, x in zip(weights, xs, strict=True))
    sum_y = sum(w * y for w, y in zip(weights, ys, strict=True))
    sum_xx = sum(w * x * x for w, x in zip(weights, xs, strict=True))
    sum_xy = sum(w * x * y for w, x, y in zip(weights, xs, ys, strict=True))
    denominator = sum_w * sum_xx - sum_x * sum_x
    if denominator == 0:
        return None, None

    slope = (sum_w * sum_xy - sum_x * sum_y) / denominator
    intercept = (sum_y - slope * sum_x) / sum_w

    mean_y = sum_y / sum_w
    ss_tot = sum(w * (y - mean_y) ** 2 for w, y in zip(weights, ys, strict=True))
    ss_res = sum(
        w * (y - (slope * x + intercept)) ** 2 for w, x, y in zip(weights, xs, ys, strict=True)
    )
    r_squared = 1.0 if ss_tot <= 1e-9 else max(0.0, min(1.0, 1.0 - ss_res / ss_tot))

    return round(slope * 3.0, 3), round(r_squared, 2)


def local_solar_hours(
    timestamp: datetime.datetime,
    longitude: float | None = None,
) -> float:
    """Return local mean solar time in decimal hours [0, 24)."""
    utc_dt = timestamp.astimezone(datetime.UTC) if timestamp.tzinfo is not None else timestamp
    utc_hours = utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    return (utc_hours + (longitude or 0.0) / 15.0) % 24.0


def calculate_semidiurnal_tide_hpa(
    timestamp: datetime.datetime | None,
    latitude: float | None,
    longitude: float | None,
) -> float:
    """Estimate the S2 semi-diurnal barometric tide anomaly in hPa.

    Peaks near 10:00 and 22:00 local solar time with latitude-dependent
    amplitude A(phi) = 1.16 * cos^3(phi) hPa.
    """
    if timestamp is None or latitude is None or longitude is None:
        return 0.0
    lat_rad = math.radians(max(-90.0, min(90.0, latitude)))
    amplitude = 1.16 * (math.cos(lat_rad) ** 3)
    solar_h = local_solar_hours(timestamp, longitude)
    return round(amplitude * math.cos(2.0 * math.pi * (solar_h - 10.0) / 12.0), 3)


def calculate_tide_adjusted_delta_3h(
    delta_3h: float,
    timestamp: datetime.datetime | None,
    latitude: float | None,
    longitude: float | None,
) -> float:
    """Remove the estimated S2 semi-diurnal tide contribution from a 3h delta."""
    if timestamp is None or latitude is None or longitude is None:
        return round(delta_3h, 2)
    tide_now = calculate_semidiurnal_tide_hpa(timestamp, latitude, longitude)
    tide_3h = calculate_semidiurnal_tide_hpa(
        timestamp - datetime.timedelta(hours=3), latitude, longitude
    )
    return round(delta_3h - (tide_now - tide_3h), 2)


def is_morning_solar_window(
    timestamp: datetime.datetime | None,
    longitude: float | None = None,
) -> bool:
    """Return True inside the 07:30-10:30 local solar window centered on 09:00."""
    if timestamp is None:
        return False
    solar_h = local_solar_hours(timestamp, longitude)
    return 7.5 <= solar_h <= 10.5


def classify_sky_state(
    *,
    rain: bool | None = None,
    humidity: float | None = None,
    cloud_base: int | None = None,
    fog_probability: int | None = None,
    cloud_coverage: float | None = None,
) -> str | None:
    """Synthesize a Sager sky state from local sensors.

    Returns one of 'clear', 'partly_cloudy', 'mostly_cloudy', 'overcast',
    'precipitation', or None when no relevant inputs are available.
    """
    if rain is True:
        return "precipitation"
    if cloud_coverage is not None:
        if cloud_coverage >= 85.0:
            return "overcast"
        if cloud_coverage >= 60.0:
            return "mostly_cloudy"
        if cloud_coverage >= 25.0:
            return "partly_cloudy"
        return "clear"
    if humidity is not None:
        if (fog_probability is not None and fog_probability >= 70) or (
            humidity >= 90.0 and (cloud_base is None or cloud_base <= 400)
        ):
            return "overcast"
        if humidity >= 80.0 and (cloud_base is None or cloud_base <= 700):
            return "mostly_cloudy"
        if humidity >= 65.0 or (cloud_base is not None and cloud_base <= 1200):
            return "partly_cloudy"
        return "clear"
    return None


def calculate_sager_completeness(
    *,
    wind_degrees: float | None = None,
    wind_evolution: str | None = None,
    sky_state: str | None = None,
) -> float:
    """Return fraction (0.25-1.0) of Sager input dimensions currently available."""
    return (
        0.25
        + (0.25 if wind_degrees is not None else 0.0)
        + (0.25 if wind_evolution is not None else 0.0)
        + (0.25 if sky_state is not None else 0.0)
    )


def get_applicability_warnings(
    latitude: float | None,
    altitude: float | None,
) -> tuple[str, ...]:
    """Return physical applicability warnings for classic mid-latitude barometric methods."""
    warnings: list[str] = []
    if latitude is not None and abs(latitude) < 25.0:
        warnings.append("low_latitude")
    if altitude is not None and altitude > 1000.0:
        warnings.append("high_altitude")
    return tuple(warnings)


def calculate_cyclone_bearing(
    wind_degrees: float | None,
    delta_3h: float | None,
    *,
    latitude: float | None = None,
    wind_speed: float | None = None,
) -> tuple[float | None, str | None]:
    """Estimate bearing toward an approaching low-pressure center via Buys Ballot's law.

    Returns (bearing_degrees, compass_direction) or (None, None) when conditions
    do not support a reliable estimate (rising/steady pressure, calm wind, or equatorial band).
    """
    if (
        wind_degrees is None
        or delta_3h is None
        or delta_3h > -0.7
        or (wind_speed is not None and wind_speed < 1.5)
        or (latitude is not None and abs(latitude) < 10.0)
    ):
        return None, None

    if latitude is not None and latitude < 0:
        bearing = (wind_degrees - 110.0) % 360.0
    else:
        bearing = (wind_degrees + 110.0) % 360.0
    return round(bearing, 1), wind_degrees_to_compass(bearing)


def calculate_forecast_confidence(
    *,
    p_now: float | None,
    p_6h: float | None,
    p_12h: float | None,
    p_24h: float | None,
    wind_degrees: float | None,
    humidity: float | None,
    pressure_age_seconds: float | None,
    zambretti_state: str | None = None,
    sager_state: str | None = None,
    trend_r2: float | None = None,
    model_divergence: int | None = None,
    previous_confidence: int | None = None,
    latitude: float | None = None,
    altitude: float | None = None,
) -> int:
    """Estimate forecast confidence (0-100) from data completeness and agreement."""
    score = 40.0

    if p_now is not None:
        score += 10
    if p_6h is not None:
        score += 10
    if p_12h is not None:
        score += 10
    if p_24h is not None:
        score += 10
    if wind_degrees is not None:
        score += 7
    if humidity is not None:
        score += 5
    if trend_r2 is not None:
        if trend_r2 >= 0.5:
            score += 5
        elif trend_r2 < 0.2:
            score -= 5

    z_sev = zambretti_severity(zambretti_state)
    s_sev = sager_severity(sager_state)
    if z_sev is not None and s_sev is not None:
        difference = abs(z_sev - s_sev)
        if difference == 0:
            score += 5
        elif difference >= 2:
            score -= 10.0 * min(difference, 3)

    if model_divergence is not None:
        score -= min(20.0, model_divergence * 0.2)

    if pressure_age_seconds is not None:
        if pressure_age_seconds > 7200:
            score -= 35
        elif pressure_age_seconds > 1800:
            score -= 20
        elif pressure_age_seconds > 900:
            score -= 10

    if latitude is not None:
        abs_lat = abs(latitude)
        if abs_lat < 15.0:
            score -= 15
        elif abs_lat < 25.0:
            score -= 10

    if altitude is not None:
        if altitude > 2000.0:
            score -= 15
        elif altitude > 1000.0:
            score -= 10

    if p_now is not None and not (MIN_PHYSICAL_PRESSURE <= p_now <= MAX_PHYSICAL_PRESSURE):
        score -= 15

    clamped = max(0.0, min(100.0, score))
    if previous_confidence is not None and abs(clamped - previous_confidence) < 4.0:
        return previous_confidence
    return int(round(clamped / 5.0) * 5)


def calculate_consensus_forecast(
    zambretti_state: str | None,
    sager_state: str | None,
    regression_state: str | None = None,
    *,
    sager_completeness: float | None = None,
) -> tuple[str | None, int | None]:
    """Blend Zambretti, Sager and regression-based forecasts by severity.

    Dynamically adjusts ensemble weights when ``sager_completeness`` is provided.

    Returns:
        Tuple of (consensus Zambretti state, model divergence 0-100).
    """
    if sager_completeness is None:
        w_z, w_s, w_r = 0.4, 0.3, 0.3
    elif sager_completeness >= 0.75:
        w_z, w_s, w_r = 0.30, 0.45, 0.25
    elif sager_completeness >= 0.50:
        w_z, w_s, w_r = 0.35, 0.35, 0.30
    else:
        w_z, w_s, w_r = 0.45, 0.20, 0.35

    candidates: list[tuple[str, int, float, int]] = []
    z_sev = zambretti_severity(zambretti_state)
    s_sev = sager_severity(sager_state)
    r_sev = zambretti_severity(regression_state)

    if zambretti_state is not None and z_sev is not None:
        candidates.append((zambretti_state, z_sev, w_z, 0))
    if sager_state is not None and s_sev is not None:
        candidates.append((sager_state, s_sev, w_s, 1))
    if regression_state is not None and r_sev is not None:
        candidates.append((regression_state, r_sev, w_r, 2))

    if not candidates:
        return None, None

    total_weight = sum(weight for _, _, weight, _ in candidates)
    target = sum(sev * weight for _, sev, weight, _ in candidates) / total_weight
    consensus_state = min(candidates, key=lambda item: (abs(item[1] - target), item[3]))[0]

    severities = [sev for _, sev, _, _ in candidates]
    divergence = int(round((max(severities) - min(severities)) / 5.0 * 100.0))
    return consensus_state, divergence


def calculate_precipitation_probability(
    p_now: float,
    delta_hpa: float,
    humidity: float | None = None,
    temperature: float | None = None,
    wind_speed: float | None = None,
    precip_bias: float = 0.0,
    *,
    rain: bool | None = None,
    wind_evolution: str | None = None,
    latitude: float | None = None,
    precip_scale: float = 1.0,
) -> int:
    """Calculate precipitation probability percentage.

    Combines pressure level, 3-hour trend (preserving wet rear-of-cyclone
    conditions when rain persists or moisture remains high without clearing
    winds), relative humidity, dew-point spread, wind speed, active rain
    state, and optional station-calibrated scale and bias (online Platt-style).
    """
    if p_now < 1000:
        base_prob = 90
    elif p_now < 1005:
        base_prob = 70
    elif p_now < 1010:
        base_prob = 50
    elif p_now < 1015:
        base_prob = 30
    elif p_now < 1020:
        base_prob = 15
    else:
        base_prob = 5

    if delta_hpa < -3.0:
        trend_modifier = 30
    elif delta_hpa < -1.6:
        trend_modifier = 15
    elif delta_hpa > 3.0:
        trend_modifier = -35
    elif delta_hpa > 1.6:
        trend_modifier = -25
    elif delta_hpa > 0.7:
        trend_modifier = -10
    else:
        trend_modifier = 0

    is_southern = latitude is not None and latitude < 0
    is_approaching_wind = (wind_evolution == "backing" and not is_southern) or (
        wind_evolution == "veering" and is_southern
    )
    is_clearing_wind = (wind_evolution == "veering" and not is_southern) or (
        wind_evolution == "backing" and is_southern
    )

    if (
        p_now < 1010
        and delta_hpa >= 1.6
        and rain is not True
        and not is_approaching_wind
        and not (humidity is not None and humidity >= 85.0 and not is_clearing_wind)
    ):
        trend_modifier -= 10

    humidity_modifier = 0
    if humidity is not None:
        if humidity >= 90:
            humidity_modifier = 15
        elif humidity >= 80:
            humidity_modifier = 10
        elif humidity >= 70:
            humidity_modifier = 5
        elif humidity <= 30:
            humidity_modifier = -15
        elif humidity <= 40:
            humidity_modifier = -10

    dew_point_modifier = 0
    if temperature is not None and humidity is not None:
        dew_point = calculate_dew_point(temperature, humidity)
        if dew_point is not None:
            spread = temperature - dew_point
            if spread <= 1.0:
                dew_point_modifier = 10
            elif spread <= 3.0:
                dew_point_modifier = 5
            elif spread >= 10.0:
                dew_point_modifier = -10
            elif spread >= 6.0:
                dew_point_modifier = -5

    wind_modifier = 0
    if wind_speed is not None:
        if wind_speed >= 12.0:
            wind_modifier = 10
        elif wind_speed >= 8.0:
            wind_modifier = 5
        elif wind_speed < 1.5 and p_now >= 1015 and delta_hpa >= -1.0:
            wind_modifier = -5

    rain_modifier = 15 if rain is True else 0

    raw_prob = (
        base_prob
        + trend_modifier
        + humidity_modifier
        + dew_point_modifier
        + wind_modifier
        + rain_modifier
    )
    calibrated = 50.0 + (raw_prob - 50.0) * precip_scale + precip_bias
    return round(max(0.0, min(100.0, calibrated)))


def classify_pressure_trend(delta_hpa: float) -> str:
    """Classify pressure trend for the Sager algorithm.

    Args:
        delta_hpa: Pressure change in hPa over the measurement period.

    Returns:
        One of: "rising_rapidly", "rising_slowly", "steady",
                "falling_slowly", "falling_rapidly".
    """
    if delta_hpa >= SAGER_TREND_RAPID:
        return "rising_rapidly"
    if delta_hpa >= SAGER_TREND_SLOW:
        return "rising_slowly"
    if delta_hpa <= -SAGER_TREND_RAPID:
        return "falling_rapidly"
    if delta_hpa <= -SAGER_TREND_SLOW:
        return "falling_slowly"
    return "steady"


def get_trend_label(delta_hpa: float) -> str:
    """Return human-readable trend label for attributes."""
    trend = classify_pressure_trend(delta_hpa)
    return {
        "rising_rapidly": "↑↑ Rising Fast",
        "rising_slowly": "↑ Rising",
        "steady": "→ Steady",
        "falling_slowly": "↓ Falling",
        "falling_rapidly": "↓↓ Falling Fast",
    }.get(trend, "→ Steady")


def get_season_sign(month: int | None, latitude: float | None = None) -> int:
    """Return +1 for summer, -1 for winter, or 0 for transition months/unknown."""
    if month is None:
        return 0
    is_southern = latitude is not None and latitude < 0
    is_summer = month in (6, 7, 8) if not is_southern else month in (12, 1, 2)
    is_winter = month in (12, 1, 2) if not is_southern else month in (6, 7, 8)
    if is_summer:
        return 1
    if is_winter:
        return -1
    return 0


def get_wind_adjustment_sign(
    wind_degrees: float | None,
    latitude: float | None = None,
) -> int:
    """Return +1 for polar/dry wind, -1 for equatorial/moist wind, or 0."""
    if wind_degrees is None:
        return 0
    compass = wind_degrees_to_compass(wind_degrees)
    quadrant = WIND_QUADRANTS.get(compass)
    if not quadrant:
        return 0
    is_southern = latitude is not None and latitude < 0
    if quadrant == "northerly":
        return -1 if is_southern else 1
    if quadrant == "southerly":
        return 1 if is_southern else -1
    return 0


def classify_zambretti_trend(
    delta_hpa: float,
    *,
    delta_6h: float | None = None,
    trend_r2: float | None = None,
    previous_trend: str | None = None,
) -> str:
    """Classify Zambretti trend window with slow-front detection and hysteresis.

    Returns 'falling', 'rising', or 'steady'.
    """
    r2_ok = trend_r2 is None or trend_r2 >= 0.5
    if (
        delta_hpa <= -1.6
        or (previous_trend == "falling" and delta_hpa <= -1.3)
        or (-1.6 < delta_hpa <= -0.8 and delta_6h is not None and delta_6h <= -2.0 and r2_ok)
    ):
        return "falling"
    if (
        delta_hpa >= 1.6
        or (previous_trend == "rising" and delta_hpa >= 1.3)
        or (0.8 <= delta_hpa < 1.6 and delta_6h is not None and delta_6h >= 2.0 and r2_ok)
    ):
        return "rising"
    return "steady"


def calculate_zambretti_index(
    p_now: float,
    delta_hpa: float,
    month: int | None = None,
    wind_degrees: float | None = None,
    latitude: float | None = None,
    seasonal_factor: float = 1.0,
    wind_factor: float = 1.0,
    *,
    delta_6h: float | None = None,
    trend_r2: float | None = None,
    previous_trend: str | None = None,
) -> int:
    """Calculate Zambretti index (1–32) from pressure, trend, season, and wind.

    Accounts for:
      - 3 pressure trend windows: falling (1-9), steady (10-19), rising (20-32)
      - Slow-front detection over 6h and hysteresis near the ±1.6 hPa threshold
      - Severe falling-pressure storm boost (<= -3.5 and <= -5.0 hPa/3h)
      - Seasonal offset: summer tends finer (+1 hPa equiv), winter tends unsettled (-1 hPa equiv),
        with inverted seasons in the Southern Hemisphere (latitude < 0)
      - Wind direction refinement: polar/continental winds boost effective pressure (+1.5 hPa),
        equatorial/oceanic winds reduce effective pressure (-1.5 hPa)
      - Optional station-calibrated multipliers ``seasonal_factor`` and ``wind_factor``.
    """
    p_eff = p_now
    p_eff += get_season_sign(month, latitude) * 1.0 * seasonal_factor
    p_eff += get_wind_adjustment_sign(wind_degrees, latitude) * 1.5 * wind_factor

    trend_group = classify_zambretti_trend(
        delta_hpa,
        delta_6h=delta_6h,
        trend_r2=trend_r2,
        previous_trend=previous_trend,
    )
    if trend_group == "falling":
        z = round(127 - 0.12 * p_eff)
        if delta_hpa <= -5.0:
            z += 2
        elif delta_hpa <= -3.5:
            z += 1
        return max(1, min(z, 9))
    if trend_group == "rising":
        z = round(185 - 0.16 * p_eff)
        return max(20, min(z, 32))
    z = round(144 - 0.13 * p_eff)
    return max(10, min(z, 19))


def wind_degrees_to_compass(degrees: float | None) -> str | None:
    """Convert wind direction in degrees to 8-point compass string (N, NE, E, ...)."""
    if degrees is None:
        return None
    index = round(degrees / 45) % 8
    return WIND_COMPASS[index]


def _get_wind_modifier(wind_degrees: float | None, latitude: float | None = None) -> str | None:
    """Convert wind direction to a Sager wind quadrant modifier, accounting for hemisphere."""
    if wind_degrees is None:
        return None
    compass = wind_degrees_to_compass(wind_degrees)
    quadrant = WIND_QUADRANTS.get(compass)
    if quadrant and latitude is not None and latitude < 0:
        # Invert meridional quadrant for Southern Hemisphere
        if quadrant == "northerly":
            return "southerly"
        if quadrant == "southerly":
            return "northerly"
    return quadrant


def _map_sager_severity_to_state(sev: int, trend: str) -> str:
    """Map adjusted Sager severity (0-4) and trend to an existing Sager state key."""
    if sev <= 0:
        return "sager_fair_improving" if trend.startswith("rising") else "sager_fair_no_change"
    if sev == 1:
        if trend == "rising_rapidly":
            return "sager_changeable_becoming_fairer"
        if trend == "rising_slowly":
            return "sager_variable_slowly_improving"
        if trend.startswith("falling"):
            return "sager_fair_tending_to_deteriorate"
        return "sager_variable_some_change"
    if sev == 2:
        if trend.startswith("rising"):
            return "sager_unsettled_probably_improving"
        if trend.startswith("falling"):
            return "sager_variable_slowly_deteriorating"
        return "sager_variable_some_change"
    if sev == 3:
        if trend == "rising_rapidly":
            return "sager_unsettled_probably_improving"
        if trend.startswith("falling"):
            return "sager_changeable_becoming_more_unsettled"
        return "sager_unsettled_rain_at_times"
    return (
        "sager_unsettled_rain_at_times"
        if trend == "rising_rapidly"
        else "sager_unsettled_rain_likely"
    )


def calculate_sager_forecast(
    pressure_hpa: float,
    delta_hpa: float,
    wind_degrees: float | None = None,
    latitude: float | None = None,
    *,
    wind_evolution: str | None = None,
    sky_state: str | None = None,
    station_baseline: float | None = None,
) -> str:
    """Calculate Sager forecast with wind evolution, sky state, and baseline adaptation.

    Uses pressure zone, 3-hour trend, optional wind direction, and latitude to select
    the base forecast state. When ``wind_evolution``, ``sky_state``, or
    ``station_baseline`` are supplied, applies the full offline Sager refinements
    (backing/veering with Southern Hemisphere inversion, sky/precipitation state,
    fine 5-band pressure adjustments, and bounded baseline offset).
    """
    trend = classify_pressure_trend(delta_hpa)
    modifier = _get_wind_modifier(wind_degrees, latitude=latitude)

    if wind_evolution is None and sky_state is None and station_baseline is None:
        if pressure_hpa > 1020:
            zone = "fair"
        elif pressure_hpa < 1005:
            zone = "unsettled"
        else:
            zone = "changeable"
        row = _SAGER_WIND_TABLE[zone][trend]
        return row.get(modifier, row[None])

    offset = (
        max(-10.0, min(10.0, 1013.25 - station_baseline)) if station_baseline is not None else 0.0
    )
    p_adj = pressure_hpa + offset
    if p_adj > 1020:
        zone = "fair"
    elif p_adj < 1005:
        zone = "unsettled"
    else:
        zone = "changeable"

    row = _SAGER_WIND_TABLE[zone][trend]
    base_state = row.get(modifier, row[None])
    sev = SAGER_SEVERITY.get(base_state, 2)

    if p_adj > 1028.0 and trend != "falling_rapidly":
        sev -= 1
    elif p_adj < 995.0 and trend != "rising_rapidly":
        sev += 1

    is_southern = latitude is not None and latitude < 0
    approaching_wind = (wind_evolution == "backing" and not is_southern) or (
        wind_evolution == "veering" and is_southern
    )
    clearing_wind = (wind_evolution == "veering" and not is_southern) or (
        wind_evolution == "backing" and is_southern
    )
    if approaching_wind:
        sev += 1
    elif clearing_wind and sky_state != "precipitation":
        sev -= 1

    if sky_state == "precipitation":
        sev = max(sev + 1, 2 if trend.startswith("rising") else 3)
    elif sky_state == "overcast" and not trend.startswith("rising"):
        sev += 1
    elif sky_state == "clear" and not trend.startswith("falling"):
        sev -= 1

    sev = max(0, min(4, sev))
    return _map_sager_severity_to_state(sev, trend)


@dataclass(frozen=True)
class ExtrapolatedForecast:
    """Predicted pressure and forecast state for a future time horizon."""

    predicted_pressure: float
    forecast_state: str


def extrapolation_decay_factor(
    hours: float,
    damping: float = DAMPING_EXPONENT,
) -> float:
    """Return the effective 3h-equivalent multiplier for horizon ``hours``."""
    alpha = min(1.0, max(0.3, damping))
    tau = 20.0 * alpha
    return (tau / 3.0) * (1.0 - math.exp(-hours / tau))


def _blend_rates(items: Sequence[tuple[float | None, float]], fallback: float) -> float:
    """Return weighted mean of non-None rate values, or ``fallback`` if all are None."""
    valid = [(val, weight) for val, weight in items if val is not None]
    if not valid:
        return fallback
    total_weight = sum(weight for _, weight in valid)
    if total_weight <= 0:
        return fallback
    return sum(val * weight for val, weight in valid) / total_weight


def calculate_extrapolations(
    p_now: float,
    p_3h: float,
    p_6h: float | None = None,
    p_12h: float | None = None,
    month: int | None = None,
    wind_degrees: float | None = None,
    latitude: float | None = None,
    trend_rate_3h: float | None = None,
    damping: float = DAMPING_EXPONENT,
    seasonal_factor: float = 1.0,
    wind_factor: float = 1.0,
    p_24h: float | None = None,
    trend_r2: float | None = None,
    pressure_bias: float = 0.0,
    station_baseline: float | None = None,
) -> dict[int, ExtrapolatedForecast]:
    """Calculate extrapolated pressure and Zambretti states for 6h, 12h, and 24h horizons.

    Blends longer barometric windows (6h/12h) to suppress 1-hPa quantization noise
    and semi-diurnal tides, applies exponential synoptic decay with timescale
    ``tau = 20 * damping`` hours, R² confidence scaling across all horizons,
    wave exhaustion in deep anomalies, gentle station-baseline reversion, and
    optional calibrated ``pressure_bias``.
    """
    alpha = min(1.0, max(0.3, damping))

    r3 = p_now - p_3h
    r6 = (p_now - p_6h) / 2.0 if p_6h is not None else None
    r12 = (p_now - p_12h) / 4.0 if p_12h is not None else None

    if (
        trend_rate_3h is not None
        and p_6h is None
        and p_12h is None
        and p_24h is None
        and trend_r2 is None
    ):
        rate_6 = trend_rate_3h
        rate_12 = trend_rate_3h
        rate_24 = trend_rate_3h
    else:
        rate_6 = _blend_rates([(r12, 0.40), (r6, 0.35), (trend_rate_3h, 0.15), (r3, 0.10)], r3)
        rate_12 = _blend_rates([(r12, 0.50), (r6, 0.30), (trend_rate_3h, 0.15), (r3, 0.05)], r3)
        rate_24 = _blend_rates([(r12, 0.55), (r6, 0.25), (trend_rate_3h, 0.15), (r3, 0.05)], r3)

    if trend_r2 is not None:
        r2_eff = max(0.0, min(1.0, trend_r2))
        rate_6 *= 0.55 + 0.45 * r2_eff
        rate_12 *= 0.50 + 0.50 * r2_eff
        rate_24 *= 0.45 + 0.55 * r2_eff

    ref_pressure = station_baseline if station_baseline is not None else 1013.25
    anomaly = p_now - ref_pressure

    if trend_r2 is not None or p_12h is not None or p_24h is not None:
        if anomaly * rate_24 > 0 and abs(anomaly) > 12.0:
            rate_24 *= max(0.15, 1.0 - (abs(anomaly) - 12.0) / 14.0)
            rate_12 *= max(0.35, 1.0 - (abs(anomaly) - 12.0) / 20.0)
            rate_6 *= max(0.55, 1.0 - (abs(anomaly) - 12.0) / 28.0)

        if p_12h is not None:
            move_12 = p_now - p_12h
            if move_12 * rate_24 > 0 and abs(move_12) > 6.0:
                rate_24 /= 1.0 + (abs(move_12) - 6.0) / 8.0

    reversion_24 = 0.0
    if (
        (trend_r2 is not None or p_24h is not None)
        and abs(anomaly) > 16.0
        and not (anomaly > 0 and r3 >= -0.3)
    ):
        # Avoid pulling down steady or rising anticyclones above station baseline.
        reversion_24 = max(-4.0, min(4.0, -anomaly * 0.15 * ((abs(anomaly) - 16.0) / 10.0)))

    f6 = extrapolation_decay_factor(6, alpha)
    f12 = extrapolation_decay_factor(12, alpha)
    f24 = extrapolation_decay_factor(24, alpha)

    # 6h extrapolation
    delta_6h = rate_6 * f6
    predicted_p_6h = round(_clamp_pressure(p_now + delta_6h), 1)
    zambretti_6h = ZAMBRETTI_MAPPING.get(
        calculate_zambretti_index(
            predicted_p_6h,
            rate_6,
            month=month,
            wind_degrees=wind_degrees,
            latitude=latitude,
            seasonal_factor=seasonal_factor,
            wind_factor=wind_factor,
            delta_6h=round(2.0 * rate_6, 2),
            trend_r2=trend_r2,
        ),
        "stable",
    )

    # 12h extrapolation
    delta_12h = delta_6h + rate_12 * (f12 - f6) + 0.5 * reversion_24 + 0.5 * pressure_bias
    predicted_p_12h = round(_clamp_pressure(p_now + delta_12h), 1)
    zambretti_12h = ZAMBRETTI_MAPPING.get(
        calculate_zambretti_index(
            predicted_p_12h,
            rate_12,
            month=month,
            wind_degrees=wind_degrees,
            latitude=latitude,
            seasonal_factor=seasonal_factor,
            wind_factor=wind_factor,
            delta_6h=round(2.0 * rate_12, 2),
            trend_r2=trend_r2,
        ),
        "stable",
    )

    # 24h extrapolation
    delta_24h = (
        delta_6h + rate_12 * (f12 - f6) + rate_24 * (f24 - f12) + reversion_24 + pressure_bias
    )
    predicted_p_24h = round(_clamp_pressure(p_now + delta_24h), 1)
    zambretti_24h = ZAMBRETTI_MAPPING.get(
        calculate_zambretti_index(
            predicted_p_24h,
            rate_24,
            month=month,
            wind_degrees=wind_degrees,
            latitude=latitude,
            seasonal_factor=seasonal_factor,
            wind_factor=wind_factor,
            delta_6h=round(2.0 * rate_24, 2),
            trend_r2=trend_r2,
        ),
        "stable",
    )

    return {
        6: ExtrapolatedForecast(predicted_p_6h, zambretti_6h),
        12: ExtrapolatedForecast(predicted_p_12h, zambretti_12h),
        24: ExtrapolatedForecast(predicted_p_24h, zambretti_24h),
    }
