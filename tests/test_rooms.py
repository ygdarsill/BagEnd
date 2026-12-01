import pytest

import rooms


@pytest.mark.parametrize("text,expect", [
    ("12'10\"x16'4\"", (12.833, 16.333)),
    ("BEDROOM 12'-0\" X 14'-0\"", (12.0, 14.0)),
    ("11’6” x 13’0”", (11.5, 13.0)),
    ("12' x 16'", (12.0, 16.0)),
    ("3350x3750", (10.991, 12.303)),
    ("3.35M X 4.20M", (10.991, 13.780)),
    ("11.5 x 14", (11.5, 14.0)),
])
def test_parse(text, expect):
    got = rooms.parse(text)
    assert got == pytest.approx(expect, abs=0.01)


def test_rejects_non_rooms():
    assert rooms.parse("2 x 3") is None and rooms.parse("Tower 3, Floor 12") is None


def test_fits_any_orientation():
    assert rooms.fits((11.58, 16.0), (11.25, 12.25))
    assert rooms.fits((16.0, 11.58), (12.25, 11.25))
    assert not rooms.fits((10.0, 14.0), (11.25, 12.25))
