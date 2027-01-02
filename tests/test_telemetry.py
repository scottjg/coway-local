import pytest

from custom_components.coway_local.telemetry import decode_report


def test_report_converts_filter_usage_to_remaining():
    report = {"A1020.0001": 0, "A1020.0007": 617, "A1020.0011": 25, "A1020.0012": 100}
    assert decode_report(report) == {
        "A1020.0001": 0,
        "A1020.0007": 617,
        "A1020.0011": 75,
        "A1020.0012": 0,
    }


def test_pm10_is_decoded_for_fans_that_report_it_instead_of_pm25():
    assert decode_report({"A1020.0002": 15, "A1020.0011": 0}) == {
        "A1020.0002": 15,
        "A1020.0011": 100,
    }


def test_absent_and_unknown_fields_are_left_out():
    assert decode_report({"A1020.0001": 2, "A1020.9999": 42}) == {"A1020.0001": 2}


@pytest.mark.parametrize("invalid", [None, True, "1", 1.5, -1, [], {}])
def test_invalid_readings_become_unknown(invalid):
    report = {f"A1020.{code}": invalid for code in ("0001", "0007", "0011", "0012", "0013")}
    assert set(decode_report(report).values()) == {None}


def test_filter_usage_above_100_is_unknown():
    for suffix in ("0011", "0012", "0013"):
        key = f"A1020.{suffix}"
        assert decode_report({key: 101}) == {key: None}
