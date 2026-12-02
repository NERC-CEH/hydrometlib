from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from conftest import MODES, assert_allclose, run_case

from hydrometlib import solar

HOURLY_24 = [datetime(2025, 1, 1) + timedelta(hours=h) for h in range(24)]

SOLAR_ZENITH_24 = [
    2.599, 2.564, 2.472, 2.343, 2.198, 2.045, 1.893, 1.749, 1.618, 1.506, 1.419, 1.365,
    1.346, 1.365, 1.419, 1.506, 1.617, 1.749, 1.893, 2.045, 2.197, 2.344, 2.472, 2.564,
]  # fmt: skip


@pytest.mark.parametrize("mode", MODES)
def test_solar_zenith(mode: str) -> None:
    """Test the solar zenith angle calculation, over both daytime and nighttime."""
    got = run_case(solar.solar_zenith, {"time": HOURLY_24}, {"latitude": 54.110665}, mode=mode)
    assert_allclose(got, SOLAR_ZENITH_24, atol=0.001)


# Day/night labels from NOAA's solar calculator, described in the README there
NOAA_FILES = sorted((Path(__file__).parent / "data" / "noaa_solar_calculations").glob("*.csv"))


class TestIsDaylight:
    """Tests for the day/night calculation."""

    @pytest.mark.parametrize("mode", MODES)
    @pytest.mark.parametrize("file", NOAA_FILES, ids=lambda file: file.stem)
    def test_matches_noaa(self, file: Path, mode: str) -> None:
        """Test that each NOAA case gets the same labels as NOAA's spreadsheet."""
        case = pl.read_csv(file, try_parse_dates=True)
        got = run_case(
            solar.is_daylight,
            {name: case[name].to_list() for name in ("time", "latitude", "longitude")},
            mode=mode,
        )
        assert got == case["daylight"].to_list()

    @pytest.mark.parametrize(
        "latitude, longitude, time, expected",
        [
            (61.22, -149.9, datetime(2025, 6, 21, 6), True),
            (61.22, -149.9, datetime(2025, 6, 21, 9), False),
            (61.22, -149.9, datetime(2025, 6, 21, 14), True),
            (-16.92, 145.77, datetime(2025, 12, 21, 7), True),
            (-16.92, 145.77, datetime(2025, 12, 21, 12), False),
            (-16.92, 145.77, datetime(2025, 12, 21, 22), True),
            (-36.8, 174.8, datetime(2025, 12, 21, 6), True),
            (-36.8, 174.8, datetime(2025, 12, 21, 12), False),
            (-36.8, 174.8, datetime(2025, 12, 21, 18), True),
            (40.7, -74.0, datetime(2025, 6, 21, 0, 15), True),
        ],
    )
    def test_day_wraps_round_utc_midnight(
        self, latitude: float, longitude: float, time: datetime, expected: bool
    ) -> None:
        """Test sites where daylight crosses midnight UTC."""
        assert run_case(solar.is_daylight, {"time": [time]}, {"latitude": latitude, "longitude": longitude}) == [
            expected
        ]

    @pytest.mark.parametrize("time_zone", ["UTC", "Europe/London", "America/New_York"])
    def test_time_zone(self, time_zone: str) -> None:
        """Test that the same instants give the same result in any time zone."""
        utc = pl.Series("time", [datetime(2025, 6, 21, 3), datetime(2025, 6, 21, 12), datetime(2025, 6, 21, 20)])
        time = utc.dt.replace_time_zone("UTC").dt.convert_time_zone(time_zone)
        assert solar.is_daylight(time, 51.5, 0.0).to_list() == [False, True, True]

    @pytest.mark.parametrize("missing", [None, float("nan")])
    def test_missing_position(self, missing: float | None) -> None:
        """Test that a missing latitude or longitude gives null."""
        time = pl.Series("time", [datetime(2025, 6, 21, 0), datetime(2025, 6, 21, 12)])
        gap = pl.Series("gap", [missing, missing], dtype=pl.Float64)
        assert solar.is_daylight(time, gap, 0.0).to_list() == [None, None]
        assert solar.is_daylight(time, 51.5, gap).to_list() == [None, None]

    def test_missing_time(self) -> None:
        """Test that a missing time gives null."""
        time = pl.Series("time", [None, datetime(2025, 6, 21, 12)], dtype=pl.Datetime)
        assert solar.is_daylight(time, 51.5, 0.0).to_list() == [None, True]
