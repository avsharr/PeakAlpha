"""Draw the spectrum, the current search range, and the IAF."""

import numpy as np
from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from iaf.detect import IAF, smooth_psd

SELECTED = "#1e3a5f"
LEFT = "#2563eb"
RIGHT = "#d97706"
IAF_COLOR = "#dc2626"
ACCEPTED = "#15803d"
CANDIDATE = "#64748b"
REJECTED = "#9f1239"
EXCLUDED_BAND = "#fecdd3"
SERIES = (
    "#2563eb", "#ea580c", "#059669", "#7c3aed", "#db2777",
    "#0891b2", "#ca8a04", "#4f46e5", "#be123c", "#0f766e",
    "#65a30d", "#9333ea", "#c2410c", "#0369a1", "#a16207",
)


def series_color(index: int) -> str:
    """A distinct colour for one channel or one participant."""
    return SERIES[index % len(SERIES)]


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
    accepted: bool = False,
    excluded: list[tuple[float, float]] | None = None,
    rejected: float | None = None,
) -> None:
    """Plot the smoothed spectrum and a legend for every colour on it."""
    ax.clear()
    y = _db(smooth_psd(freqs, psd))
    handles = []

    for band in excluded or []:
        ax.axvspan(band[0], band[1], color=EXCLUDED_BAND, lw=0, zorder=1)
    if excluded:
        handles.append(Patch(facecolor=EXCLUDED_BAND, edgecolor="none", label="Rejected"))

    if left_psd is not None:
        ax.plot(freqs, _db(smooth_psd(freqs, left_psd)), color=LEFT, lw=1.3, zorder=2)
        handles.append(Line2D([0], [0], color=LEFT, lw=1.6, label="Left"))
    if right_psd is not None:
        ax.plot(freqs, _db(smooth_psd(freqs, right_psd)), color=RIGHT, lw=1.3, zorder=2)
        handles.append(Line2D([0], [0], color=RIGHT, lw=1.6, label="Right"))

    ax.plot(freqs, y, color=SELECTED, lw=2.4, zorder=3)
    handles.append(Line2D([0], [0], color=SELECTED, lw=2.4, label="Selected"))

    if result is not None:
        shown = 0
        for freq in result.candidates:
            if result.peak is not None and abs(freq - result.peak) < 0.15:
                continue
            ax.plot(freq, np.interp(freq, freqs, y), "o", color=CANDIDATE, ms=5, zorder=4)
            shown += 1
            if shown >= 5:
                break
        if shown:
            handles.append(
                Line2D([0], [0], marker="o", color="none", markerfacecolor=CANDIDATE, ms=5, label="Other")
            )
        if rejected is not None and (result.value is None or abs(rejected - result.value) > 0.2):
            ax.axvline(rejected, color=REJECTED, lw=1.2, ls="--", zorder=4)
            handles.append(Line2D([0], [0], color=REJECTED, lw=1.2, ls="--", label="Rejected"))
        if result.value is not None:
            color = ACCEPTED if accepted else IAF_COLOR
            label = "Accepted" if accepted else "IAF"
            ax.axvline(result.value, color=color, lw=1.8, zorder=5)
            ax.text(
                result.value,
                y.max(),
                f"  {result.value:.2f}",
                color=color,
                va="top",
                fontsize=11,
            )
            handles.append(Line2D([0], [0], color=color, lw=1.8, label=label))

    if handles:
        ax.legend(
            handles=handles,
            loc="upper right",
            frameon=True,
            fancybox=False,
            edgecolor="#e2e8f0",
            fontsize=8,
            borderpad=0.6,
            labelspacing=0.35,
        )
    _finish(ax, freqs)


def draw_named(
    ax: Axes,
    freqs: np.ndarray,
    named: list[tuple[str, np.ndarray, str]],
    mean: np.ndarray | None,
    result: IAF | None,
) -> list:
    """Draw named curves in their own colours, plus an optional mean and the IAF."""
    ax.clear()
    lines = []
    handles = []
    for label, curve, color in named:
        line, = ax.plot(freqs, _db(smooth_psd(freqs, curve)), color=color, lw=1.5, zorder=2)
        line.set_label(label)
        lines.append(line)
        handles.append(Line2D([0], [0], color=color, lw=1.6, label=label))
    y = None
    if mean is not None:
        y = _db(smooth_psd(freqs, mean))
        ax.plot(freqs, y, color=SELECTED, lw=2.4, zorder=3)
        handles.append(Line2D([0], [0], color=SELECTED, lw=2.4, label="Mean"))
    if result is not None and result.value is not None and y is not None:
        ax.axvline(result.value, color=IAF_COLOR, lw=1.8, zorder=4)
        ax.text(result.value, y.max(), f"  {result.value:.2f}", color=IAF_COLOR, va="top", fontsize=11)
        handles.append(Line2D([0], [0], color=IAF_COLOR, lw=1.8, label="IAF"))
    if handles:
        ax.legend(
            handles=handles,
            loc="upper right",
            frameon=True,
            fancybox=False,
            edgecolor="#e2e8f0",
            fontsize=8,
            borderpad=0.6,
            labelspacing=0.35,
        )
    _finish(ax, freqs)
    return lines


def _finish(ax: Axes, freqs: np.ndarray) -> None:
    ax.set_xlim(freqs[0], freqs[-1])
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Power (dB)")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(False)
    ax.set_facecolor("white")
