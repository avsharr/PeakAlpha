"""Draw the spectrum, the current search range, and the IAF."""

import numpy as np
from matplotlib.axes import Axes

from iaf.detect import IAF, smooth_psd


def _db(x: np.ndarray) -> np.ndarray:
    """Convert linear power to dB."""
    return 10 * np.log10(np.maximum(x, 1e-30))


def draw(
    ax: Axes,
    freqs: np.ndarray,
    psd: np.ndarray,
    result: IAF | None,
    left_psd: np.ndarray | None = None,
    right_psd: np.ndarray | None = None,
) -> None:
    """Plot the smoothed spectrum.

    Grey band = frequencies still searched after Left / Right feedback.
    Small dots = other peaks in that band.
    Optional thin lines = left and right occipital spectra.
    """
    ax.clear()
    y = _db(smooth_psd(freqs, psd))
    if result:
        ax.axvspan(result.search[0], result.search[1], color="#f2f2f2", lw=0)
    if left_psd is not None:
        ax.plot(freqs, _db(smooth_psd(freqs, left_psd)), color="#6aa6c9", lw=1.1)
    if right_psd is not None:
        ax.plot(freqs, _db(smooth_psd(freqs, right_psd)), color="#d4a06a", lw=1.1)
    ax.plot(freqs, y, color="#1f4e79", lw=2)
    if result:
        for f in result.candidates[1:6]:
            ax.plot(f, np.interp(f, freqs, y), "o", color="#9aa3ad", ms=4)
        if result.value is not None:
            ax.axvline(result.value, color="#c0392b", lw=1.6)
            ax.text(
                result.value, y.max(), f"  {result.value:.2f} Hz",
                color="#c0392b", va="top", fontsize=11,
            )
    ax.set_xlim(freqs[0], freqs[-1])
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Power (dB)")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(False)
    ax.set_facecolor("white")
