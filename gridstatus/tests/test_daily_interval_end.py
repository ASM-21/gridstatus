"""Daily rows end at the next local midnight, also on DST change days.

These tests need no network: each one feeds a method the rows it would get
from its source and checks the `Interval End` it builds.
"""

from unittest.mock import Mock

import pandas as pd
import pytest

from gridstatus.aeso.aeso import AESO
from gridstatus.caiso.caiso import CAISO
from gridstatus.caiso.caiso_constants import get_dataframe_config_for_renewables_report
from gridstatus.isone_api.isone_api import ISONEAPI
from gridstatus.nyiso import NYISO
from gridstatus.pjm import PJM

# Spring forward (23 hour day), an ordinary day, and fall back (25 hour day)
DST_DAYS = ["2025-03-09", "2025-06-15", "2025-11-02"]


def _next_local_midnight(day: str, tz: str) -> pd.Timestamp:
    return pd.Timestamp(day, tz=tz) + pd.DateOffset(days=1)


def _assert_daily_intervals(df: pd.DataFrame, tz: str) -> None:
    starts = df["Interval Start"].sort_values().reset_index(drop=True)
    ends = df["Interval End"].sort_values().reset_index(drop=True)

    expected_starts = [pd.Timestamp(day, tz=tz) for day in DST_DAYS]
    expected_ends = [_next_local_midnight(day, tz) for day in DST_DAYS]

    assert starts.tolist() == expected_starts
    assert ends.tolist() == expected_ends
    # Every interval ends at local midnight, so the 23 and 25 hour days
    # keep their length instead of ending at 1 AM or 11 PM
    assert (ends.dt.hour == 0).all()
    assert (ends - starts).tolist() == [
        pd.Timedelta(hours=23),
        pd.Timedelta(hours=24),
        pd.Timedelta(hours=25),
    ]


def test_aeso_daily_average_pool_price_interval_end_on_dst_days(monkeypatch):
    tz = AESO.default_timezone

    def fake_pool_price(self, start_date, end_date=None, actual_or_forecast="actual"):
        starts = pd.DatetimeIndex(
            [],
            dtype=f"datetime64[ns, {tz}]",
        )
        for day in DST_DAYS:
            starts = starts.append(
                pd.date_range(
                    pd.Timestamp(day, tz=tz),
                    _next_local_midnight(day, tz),
                    freq="h",
                    inclusive="left",
                ),
            )
        return pd.DataFrame(
            {
                "Interval Start": starts,
                "Interval End": starts + pd.Timedelta(hours=1),
                "Pool Price": 50.0,
                "Rolling 30 Day Average Pool Price": 60.0,
            },
        )

    monkeypatch.setattr(AESO, "_get_pool_price_data", fake_pool_price)

    df = AESO(api_key="test").get_daily_average_pool_price(
        date=DST_DAYS[0],
        end=_next_local_midnight(DST_DAYS[-1], tz),
    )

    _assert_daily_intervals(df, tz)
    assert (df["Daily Average"] == 50.0).all()


def test_nyiso_generation_outages_forecast_interval_end_on_dst_days(monkeypatch):
    csv = "Date,Forecasted Generation Outage (MW)\n" + "".join(
        f"{pd.Timestamp(day):%m/%d/%Y},1000\n" for day in DST_DAYS
    )
    response = Mock(
        content=csv.encode(),
        headers={"Last-Modified": "Sun, 02 Nov 2025 12:00:00 GMT"},
    )
    response.raise_for_status = Mock()
    monkeypatch.setattr("gridstatus.nyiso.requests.get", Mock(return_value=response))

    df = NYISO().get_generation_outages_forecast("latest")

    _assert_daily_intervals(df, NYISO.default_timezone)


def test_isone_capacity_forecast_interval_end_on_dst_days(monkeypatch):
    monkeypatch.setenv("ISONE_API_USERNAME", "test")
    monkeypatch.setenv("ISONE_API_PASSWORD", "test")
    tz = ISONEAPI.default_timezone

    fields = [
        "TotAvailGenMw",
        "CsoMw",
        "ColdWeatherOutagesMw",
        "OtherGenOutagesMw",
        "DelistMw",
        "PeakImportMw",
        "TotAvailGenImportMw",
        "PeakLoadMw",
        "ReplReserveReqMw",
        "ReqdReserveMw",
        "ReqdReserveInclReplMw",
        "TotLoadPlusReqdReserveMw",
        "SurplusDeficiencyMw",
        "DrrMw",
        "PowerWatch",
        "PowerWarn",
        "ColdWeatherWatch",
        "ColdWeatherWarn",
        "ColdWeatherEvent",
    ]
    market_days = [
        {
            # The API sends each market day as local midnight with its offset
            "MarketDate": pd.Timestamp(day, tz=tz).isoformat(),
            "Weather": {
                "CityWeather": [
                    {"CityName": "Boston", "HighTempF": 50, "DewPointF": 40},
                    {"CityName": "Hartford", "HighTempF": 48, "DewPointF": 38},
                ],
            },
            **dict.fromkeys(fields, 0),
        }
        for day in DST_DAYS
    ]
    response = {
        "SevenDayForecasts": {
            "SevenDayForecast": [
                {
                    "CreationDate": "2025-03-08T10:00:00.000-05:00",
                    "MarketDay": market_days,
                },
            ],
        },
    }
    monkeypatch.setattr(ISONEAPI, "make_api_call", Mock(return_value=response))

    df = ISONEAPI()._handle_capacity_forecast("https://example.invalid")

    _assert_daily_intervals(df, tz)


@pytest.mark.parametrize("peak_hour", [0, 18])
def test_pjm_projected_peak_tie_flow_interval_end_on_dst_days(
    monkeypatch,
    peak_hour,
):
    tz = PJM.default_timezone
    peak_times = [
        (pd.Timestamp(day, tz=tz) + pd.Timedelta(hours=peak_hour)).tz_convert("UTC")
        for day in DST_DAYS
    ]
    raw = pd.DataFrame(
        {
            "projected_peak_datetime_utc": [
                t.strftime("%Y-%m-%dT%H:%M:%S") for t in peak_times
            ],
            "generated_at_ept": ["2025-03-08T08:00:00"] * 3,
            "interface": ["NYIS"] * 3,
            "scheduled_tie_flow": [100.0] * 3,
        },
    )
    monkeypatch.setattr(PJM, "_get_pjm_json", Mock(return_value=raw))

    df = PJM(api_key="test").get_projected_peak_tie_flow(
        date=DST_DAYS[0],
        end=_next_local_midnight(DST_DAYS[-1], tz),
    )

    _assert_daily_intervals(df, tz)


@pytest.mark.parametrize(
    "report_date, dst_day_hours",
    [("2025-03-10", 23), ("2025-11-03", 25)],
)
def test_caiso_renewables_report_daily_interval_end_on_dst_days(
    monkeypatch,
    report_date,
    dst_day_hours,
):
    tz = CAISO.default_timezone
    date = pd.Timestamp(report_date, tz=tz)

    # One JavaScript array per chart variable, each with as many values as the
    # report has slots
    arrays = []
    for _, timestamps, _, _, columns in get_dataframe_config_for_renewables_report(
        date,
        tz,
    ):
        for var_name in columns.values():
            arrays.append(f"{var_name} = [{', '.join(['1'] * len(timestamps))}];")
    html = "<script>" + "\n".join(arrays) + "</script>"

    response = Mock(status_code=200, content=html.encode("utf-8"))
    monkeypatch.setattr(
        "gridstatus.caiso.caiso.requests.get",
        lambda *args, **kwargs: response,
    )

    dataframes = CAISO().get_caiso_renewables_report(date)
    df = dataframes["ver_generation_curtailment_energy_daily"]

    # The 15 days end on the report date and include the DST change the day before
    assert len(df) == 15
    assert (df["Interval Start"].dt.hour == 0).all()
    assert (df["Interval End"].dt.hour == 0).all()
    assert (df["Interval End"] == df["Interval Start"] + pd.DateOffset(days=1)).all()
    durations = (df["Interval End"] - df["Interval Start"]).tolist()
    assert durations.count(pd.Timedelta(hours=dst_day_hours)) == 1
    assert durations.count(pd.Timedelta(hours=24)) == 14
