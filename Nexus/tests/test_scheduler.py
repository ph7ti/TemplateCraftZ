import datetime

import pytest

from core.scheduler import (
    parse_times,
    parse_holidays,
    is_business_day,
    next_run,
)


def test_parse_times():
    assert parse_times("08:45,13:00,14:20,18:00") == [(8, 45), (13, 0), (14, 20), (18, 0)]
    assert parse_times("") == []
    assert parse_times(None) == []


def test_parse_times_dedup_and_sort():
    assert parse_times("18:00,08:45,18:00") == [(8, 45), (18, 0)]


def test_parse_times_invalid():
    with pytest.raises(ValueError):
        parse_times("08:45, 25:00")
    with pytest.raises(ValueError):
        parse_times("08:45, abc")


def test_parse_holidays():
    assert parse_holidays("2026-01-01, 2026-12-25") == {
        datetime.date(2026, 1, 1),
        datetime.date(2026, 12, 25),
    }
    assert parse_holidays("") == set()


def test_parse_holidays_invalid():
    with pytest.raises(ValueError):
        parse_holidays("2026-01-01, invalido")


def test_is_business_day():
    # quinta-feira 2026-08-13 é dia útil
    assert is_business_day(datetime.datetime(2026, 8, 13)) is True
    # sábado 2026-08-15 não
    assert is_business_day(datetime.datetime(2026, 8, 15)) is False
    # domingo 2026-08-16 não
    assert is_business_day(datetime.datetime(2026, 8, 16)) is False
    # feriado
    assert is_business_day(datetime.datetime(2026, 8, 13), {datetime.date(2026, 8, 13)}) is False


def test_next_run_same_day():
    times = [(8, 45), (13, 0), (14, 20), (18, 0)]
    now = datetime.datetime(2026, 8, 13, 15, 0, 0)  # quinta
    assert next_run(times, now=now) == datetime.datetime(2026, 8, 13, 18, 0, 0)


def test_next_run_skips_weekend():
    times = [(8, 45)]
    # sexta à noite -> segunda de manhã
    now = datetime.datetime(2026, 8, 14, 19, 0, 0)  # sexta
    assert next_run(times, now=now) == datetime.datetime(2026, 8, 17, 8, 45, 0)


def test_next_run_skips_holiday():
    times = [(8, 45)]
    holidays = {datetime.date(2026, 8, 13)}  # quinta-feira feriado
    now = datetime.datetime(2026, 8, 12, 19, 0, 0)  # quarta
    # pula quinta (feriado) -> sexta 08:45
    assert next_run(times, now=now, holidays=holidays) == datetime.datetime(2026, 8, 14, 8, 45, 0)


def test_next_run_empty_times():
    assert next_run([], now=datetime.datetime(2026, 8, 13, 12, 0, 0)) is None
