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
# After Lower / Higher, stop this far from the current peak so it is not picked again.
GUARD_HZ = 0.5
# After Reject, skip this band around the old peak (wide enough to cover its shoulders).
EXCLUDE_HZ = 1.0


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

    def go_left(self, peak_hz: float) -> None:
        """Keep only frequencies below the current peak."""
        self.high = min(self.high, peak_hz - GUARD_HZ)

    def go_right(self, peak_hz: float) -> None:
        """Keep only frequencies above the current peak."""
        self.low = max(self.low, peak_hz + GUARD_HZ)

    def reject(self, peak_hz: float, half_width: float = EXCLUDE_HZ) -> None:
        """Do not pick this peak, or its shoulders, again."""
        self.excluded.append((peak_hz - half_width, peak_hz + half_width))

    def can_move(self, peak_hz: float, direction: str) -> bool:
        """False when that side of the band is already closed."""
        if direction == "left":
            return min(self.high, peak_hz - GUARD_HZ) > self.low + 0.05
        return max(self.low, peak_hz + GUARD_HZ) < self.high - 0.05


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
    """Alpha-band peak frequencies inside ``search``, highest power first.

    Rank is by smoothed power, not by how sharp the bump is. A small spike
    must not beat the alpha peak the user sees.
    """
    excluded = excluded or []
    smooth = smooth_psd(freqs, psd)
    log_psd = np.log10(smooth)
    idx, props = find_peaks(log_psd, prominence=0)
    lo, hi = search
    peaks = []
    for i, prom in zip(idx, props["prominences"]):
        i = int(i)
        f = _peak_hz(freqs, log_psd, i)
        if not (lo <= f <= hi):
            continue
        if any(a <= f <= b for a, b in excluded):
            continue
        peaks.append((float(smooth[i]), float(prom), f))
    peaks.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [f for _, _, f in peaks]


def _maximum_in_search(
    freqs: np.ndarray,
    psd: np.ndarray,
    search: tuple[float, float],
    excluded: list[tuple[float, float]],
) -> float | None:
    """Highest bin still inside the search window.

    Used when Lower / Higher has cut away the only local maximum. The power
    on that side is then a point on the slope, not a new local peak.
    """
    lo, hi = search
    if hi <= lo:
        return None
    smooth = smooth_psd(freqs, psd)
    mask = (freqs >= lo) & (freqs <= hi)
    for a, b in excluded:
        mask &= ~((freqs >= a) & (freqs <= b))
    if not np.any(mask):
        return None
    chosen = np.flatnonzero(mask)
    return float(freqs[int(chosen[np.argmax(smooth[chosen])])])


def peak_ratio(freqs: np.ndarray, psd: np.ndarray, peak: float) -> float:
    """Peak power divided by the nearby background."""
    power = float(np.interp(peak, freqs, smooth_psd(freqs, psd)))
    return power / _background(freqs, psd, peak)


def detect_iaf(
    freqs: np.ndarray,
    psd: np.ndarray,
    method: str = "peak",
    search: tuple[float, float] = ALPHA_BAND,
    excluded: list[tuple[float, float]] | None = None,
    fallback: str = "none",
) -> IAF:
    """Find IAF on one spectrum.

    ``method="peak"`` is the frequency of the strongest peak (the default).
    ``method="cog"`` is the centre of gravity around that peak.
    ``search`` and ``excluded`` come from Lower / Higher / Reject.
    ``fallback="max"`` is for Lower / Higher when the only local peak was cut
    away: use the highest remaining bin instead of returning nothing.
    """
    excluded = excluded or []
    candidates = find_candidates(freqs, psd, search, excluded)
    if not candidates:
        if fallback != "max":
            return IAF(None, None, [], None, search)
        edge = _maximum_in_search(freqs, psd, search, excluded)
        if edge is None:
            return IAF(None, None, [], None, search)
        candidates = [edge]
    peak = candidates[0]
    value = peak if method == "peak" else _center_of_gravity(freqs, psd, peak, search)
    # CoG is clipped to the search window, but still keep it on the requested side.
    if method != "peak":
        value = float(np.clip(value, search[0], search[1]))
    return IAF(value, peak, candidates, peak_ratio(freqs, psd, peak), search)


def move_peak(
    freqs: np.ndarray,
    psd: np.ndarray,
    current: float,
    direction: str,
    search: tuple[float, float] = ALPHA_BAND,
    excluded: list[tuple[float, float]] | None = None,
    step: float = 0.5,
) -> tuple[float | None, str]:
    """Next frequency toward ``direction``.

    Returns ``(hz, "peak")`` when another local peak is on that side,
    ``(hz, "step")`` when the marker only needs to walk  ``step`` Hz,
    or ``(None, "edge")`` at the end of the search band.
    The nearest peak on that side wins, so a step can be undone.
    """
    excluded = excluded or []
    lo, hi = search
    candidates = find_candidates(freqs, psd, search, excluded)
    if direction == "left":
        options = [freq for freq in candidates if freq < current - 0.3]
        nxt = max(options) if options else current - step
        kind = "peak" if options else "step"
    else:
        options = [freq for freq in candidates if freq > current + 0.3]
        nxt = min(options) if options else current + step
        kind = "peak" if options else "step"
    nxt = float(np.clip(nxt, lo, hi))
    for start, end in excluded:
        if start <= nxt <= end:
            nxt = start - 0.25 if direction == "left" else end + 0.25
    if nxt < lo or nxt > hi or abs(nxt - current) < 0.15:
        return None, "edge"
    return nxt, kind


def iaf_at(freqs: np.ndarray, psd: np.ndarray, peak: float, method: str = "peak") -> float:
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
    freqs_a,
    psd_a,
    freqs_b,
    psd_b,
    method: str,
    search: tuple[float, float],
    excluded: list[tuple[float, float]] | None = None,
) -> float | None:
    """Absolute IAF difference between two halves of the same recording (Hz)."""
    a = detect_iaf(freqs_a, psd_a, method, search, excluded)
    b = detect_iaf(freqs_b, psd_b, method, search, excluded)
    if a.value is None or b.value is None:
        return None
    return abs(a.value - b.value)
