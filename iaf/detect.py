"""Find the individual alpha frequency (IAF) on one power spectrum.

The search can be narrowed when the user says the peak is too far left or
too far right. Quality of the peak is a simple ratio: peak power divided by
the power of the nearby background.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks, savgol_filter

# Wide enough for slow alpha after stroke; see README.
ALPHA_BAND = (7.0, 14.0)
# Centre of gravity is taken in a window of +/- 2 Hz around the peak.
COG_HALFWIDTH = 2.0
SMOOTH_HZ = 1.0
# After Left / Right, stop this far from the rejected peak so it is not picked again.
GUARD_HZ = 0.5
# After Reject, skip this band around the old peak.
EXCLUDE_HZ = 0.75


@dataclass
class IAF:
    """One IAF estimate.

    value: frequency we report (Hz), or None if nothing was found.
    peak: spectral peak that the estimate is based on (Hz).
    candidates: other peaks in the current search range, strongest first.
    peak_ratio: peak power / background power. Below ~1.5 the peak is weak.
    search: (low, high) Hz actually searched after user feedback.
    """

    value: float | None
    peak: float | None
    candidates: list[float]
    peak_ratio: float | None = None
    search: tuple[float, float] = ALPHA_BAND


@dataclass
class Search:
    """Current search limits. Left / Right / Reject update this object."""

    low: float = ALPHA_BAND[0]
    high: float = ALPHA_BAND[1]
    excluded: list[tuple[float, float]] = field(default_factory=list)

    def range(self) -> tuple[float, float]:
        return self.low, self.high

    def reset(self) -> None:
        self.low, self.high = ALPHA_BAND
        self.excluded = []

    def go_left(self, iaf: float) -> None:
        """Keep only frequencies below the current IAF."""
        self.high = min(self.high, iaf - GUARD_HZ)

    def go_right(self, iaf: float) -> None:
        """Keep only frequencies above the current IAF."""
        self.low = max(self.low, iaf + GUARD_HZ)

    def reject(self, iaf: float) -> None:
        """Do not pick this peak again."""
        self.excluded.append((iaf - EXCLUDE_HZ, iaf + EXCLUDE_HZ))


def smooth_psd(freqs: np.ndarray, psd: np.ndarray) -> np.ndarray:
    """Slightly smooth the spectrum (about 1 Hz wide) so tiny bumps are ignored."""
    df = float(np.median(np.diff(freqs)))
    win = int(round(SMOOTH_HZ / df))
    if win % 2 == 0:
        win += 1
    win = max(win, 5)
    if win >= len(psd):
        return np.maximum(psd, 1e-30)
    return np.maximum(savgol_filter(psd, win, 3), 1e-30)


def _peak_hz(freqs: np.ndarray, log_psd: np.ndarray, i: int) -> float:
    """Refine a peak frequency using the two neighbouring bins."""
    if i <= 0 or i >= len(log_psd) - 1:
        return float(freqs[i])
    denom = log_psd[i - 1] - 2 * log_psd[i] + log_psd[i + 1]
    if denom == 0:
        return float(freqs[i])
    shift = 0.5 * (log_psd[i - 1] - log_psd[i + 1]) / denom
    return float(freqs[i] + np.clip(shift, -0.5, 0.5) * (freqs[1] - freqs[0]))


def _center_of_gravity(
    freqs: np.ndarray,
    psd: np.ndarray,
    centre: float,
    clip: tuple[float, float] | None = None,
) -> float:
    """Power-weighted mean frequency around ``centre``, after removing a linear baseline."""
    lo = centre - COG_HALFWIDTH
    hi = centre + COG_HALFWIDTH
    if clip is not None:
        lo = max(lo, clip[0])
        hi = min(hi, clip[1])
    mask = (freqs >= lo) & (freqs <= hi)
    if mask.sum() < 3:
        return centre
    f = freqs[mask]
    y = psd[mask]
    baseline = np.interp(f, [f[0], f[-1]], [y[0], y[-1]])
    w = np.clip(y - baseline, 0, None)
    if w.sum() <= 0:
        return centre
    return float(np.sum(f * w) / np.sum(w))


def _background(freqs: np.ndarray, psd: np.ndarray, peak: float) -> float:
    """Median power 2–6 Hz away from the peak (both sides)."""
    dist = np.abs(freqs - peak)
    mask = (dist > 2.0) & (dist <= 6.0)
    if mask.sum() < 3:
        return float(np.median(psd))
    return float(np.median(psd[mask]))


def find_candidates(
    freqs: np.ndarray,
    psd: np.ndarray,
    search: tuple[float, float] = ALPHA_BAND,
    excluded: list[tuple[float, float]] | None = None,
) -> list[float]:
    """Alpha-band peak frequencies inside ``search``, strongest first."""
    excluded = excluded or []
    smooth = smooth_psd(freqs, psd)
    log_psd = np.log10(smooth)
    idx, props = find_peaks(log_psd, prominence=0)
    lo, hi = search
    peaks = []
    for i, prom in zip(idx, props["prominences"]):
        f = _peak_hz(freqs, log_psd, int(i))
        if not (lo <= f <= hi):
            continue
        if any(a <= f <= b for a, b in excluded):
            continue
        peaks.append((prom, f))
    peaks.sort(reverse=True)
    return [f for _, f in peaks]


def detect_iaf(
    freqs: np.ndarray,
    psd: np.ndarray,
    method: str = "cog",
    search: tuple[float, float] = ALPHA_BAND,
    excluded: list[tuple[float, float]] | None = None,
) -> IAF:
    """Find IAF on one spectrum.

    ``method="peak"`` is the frequency of the strongest peak.
    ``method="cog"`` is the centre of gravity around that peak.
    ``search`` and ``excluded`` come from user feedback (Left / Right / Reject).
    """
    excluded = excluded or []
    candidates = find_candidates(freqs, psd, search, excluded)
    if not candidates:
        return IAF(None, None, [], None, search)
    peak = candidates[0]
    value = peak if method == "peak" else _center_of_gravity(freqs, psd, peak, search)
    ratio = float(np.interp(peak, freqs, smooth_psd(freqs, psd)) / _background(freqs, psd, peak))
    return IAF(value, peak, candidates, ratio, search)


def iaf_at(freqs: np.ndarray, psd: np.ndarray, peak: float, method: str = "cog") -> float:
    """IAF for a peak the user already chose (a click on the plot)."""
    if method == "peak":
        return peak
    return _center_of_gravity(freqs, psd, peak)


def snap_to_peak(freqs: np.ndarray, psd: np.ndarray, freq: float, window: float = 0.5) -> float:
    """Move a clicked frequency to the nearest local maximum within ``window`` Hz."""
    smooth = smooth_psd(freqs, psd)
    mask = (freqs >= freq - window) & (freqs <= freq + window)
    if not np.any(mask):
        i = int(np.argmin(np.abs(freqs - freq)))
        return float(freqs[i])
    i = int(np.where(mask)[0][np.argmax(smooth[mask])])
    return _peak_hz(freqs, np.log10(smooth), i)


def split_half_diff(
    freqs_a, psd_a, freqs_b, psd_b, method: str, search: tuple[float, float]
) -> float | None:
    """Absolute IAF difference between two halves of the same recording (Hz)."""
    a = detect_iaf(freqs_a, psd_a, method, search)
    b = detect_iaf(freqs_b, psd_b, method, search)
    if a.value is None or b.value is None:
        return None
    return abs(a.value - b.value)
