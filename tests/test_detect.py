"""Checks peak finding, Left/Right search, and occipital naming."""

import numpy as np

from iaf.detect import detect_iaf, snap_to_peak
from iaf.load import hemisphere, is_occipital, occipital_channels


def _spectrum(peaks: list[tuple[float, float]]):
    """Fake spectrum with Gaussian bumps at the given (Hz, height) pairs."""
    freqs = np.arange(2.0, 30.25, 0.25)
    psd = np.ones_like(freqs)
    for hz, height in peaks:
        psd = psd + height * np.exp(-0.5 * ((freqs - hz) / 0.4) ** 2)
    return freqs, psd


def test_finds_known_peak():
    freqs, psd = _spectrum([(10.0, 8.0)])
    result = detect_iaf(freqs, psd, method="peak")
    assert result.value is not None
    assert abs(result.value - 10.0) < 0.3


def test_no_peak_in_alpha():
    freqs = np.arange(2.0, 30.25, 0.25)
    result = detect_iaf(freqs, np.ones_like(freqs))
    assert result.value is None


def test_click_snaps_to_peak():
    freqs, psd = _spectrum([(10.25, 8.0)])
    assert abs(snap_to_peak(freqs, psd, 10.0) - 10.25) < 0.3


def test_left_feedback_searches_lower_peak():
    freqs, psd = _spectrum([(9.0, 4.0), (12.5, 8.0)])
    first = detect_iaf(freqs, psd, method="peak")
    assert abs(first.peak - 12.5) < 0.4
    lower = detect_iaf(freqs, psd, method="peak", search=(7.0, first.value - 0.5))
    assert lower.peak is not None
    assert abs(lower.peak - 9.0) < 0.4


def test_right_feedback_searches_higher_peak():
    freqs, psd = _spectrum([(9.0, 8.0), (12.5, 4.0)])
    first = detect_iaf(freqs, psd, method="peak")
    assert abs(first.peak - 9.0) < 0.4
    higher = detect_iaf(freqs, psd, method="peak", search=(first.value + 0.5, 14.0))
    assert higher.peak is not None
    assert abs(higher.peak - 12.5) < 0.4


def test_occipital_names():
    names = ["O1", "Oz", "O2", "C3", "PO7", "Fz"]
    assert is_occipital("O1") and is_occipital("PO7")
    assert not is_occipital("C3")
    assert hemisphere("O1") == "left"
    assert hemisphere("O2") == "right"
    assert occipital_channels(names) == ["O1", "Oz", "O2", "PO7"]
