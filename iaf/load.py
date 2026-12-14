"""Read EEG, cut a condition, and compute a Welch spectrum.

No extra trimming is applied at the edges of a segment. If the file has
eyes-open / eyes-closed markers, the cut is exactly from that marker to the
next marker (or the end of the file).
"""

from pathlib import Path

import mne
import numpy as np

# 10-20 / 10-10 occipital names. These are highlighted in the GUI.
OCCIPITAL = (
    "O1", "Oz", "O2",
    "PO3", "POz", "PO4", "PO7", "PO8", "PO9", "PO10",
    "Iz", "I1", "I2",
)
DROP = ("EMGL", "EMGR", "Temp")
# 4 s Hamming window, 50% overlap. See README for why.
WIN_SEC = 4.0


def file_info(path: str) -> dict:
    """Read participant and session from a file name such as SUB03_rest.set."""
    stem = Path(path).name
    for ext in (".vhdr.set", ".fif.gz", ".set", ".vhdr", ".edf", ".bdf", ".fif"):
        if stem.lower().endswith(ext):
            stem = stem[: -len(ext)]
            break
    parts = stem.split("_")
    return {
        "path": path,
        "label": stem,
        "participant": parts[0],
        "session": parts[1] if len(parts) > 1 else "1",
    }


def recording_names(path: str, folder: str | None = None) -> dict:
    """Names taken from the file, or from the folder when the file has no id.

    ``SUB03_rest.set`` → participant ``SUB03``, session ``rest``.
    A folder ``SUB08`` with a file ``rest.set`` → participant ``SUB08``, session ``rest``.
    """
    info = file_info(path)
    folder_name = Path(folder).name if folder else ""
    participant = info["participant"]
    session = info["session"]
    if folder_name and "_" not in info["label"]:
        participant = folder_name
        session = info["label"]
    display = f"{folder_name} / {info['label']}" if folder_name else info["label"]
    info["participant"] = participant
    info["session"] = session
    info["folder"] = folder_name
    info["display"] = display
    return info


def is_occipital(name: str) -> bool:
    """True if the channel is an occipital 10-20 / 10-10 electrode."""
    return name.split("-")[0] in OCCIPITAL


def hemisphere(name: str) -> str:
    """'left', 'right' or 'mid' from the 10-20 odd/even naming rule."""
    base = name.split("-")[0]
    if base.endswith("z") or base.endswith("Z"):
        return "mid"
    digits = "".join(c for c in base if c.isdigit())
    if not digits:
        return "mid"
    return "left" if int(digits) % 2 == 1 else "right"


def occipital_channels(ch_names: list[str], side: str | None = None) -> list[str]:
    """Occipital channels, optionally only left or right."""
    names = [ch for ch in ch_names if is_occipital(ch)]
    if side:
        names = [ch for ch in names if hemisphere(ch) == side]
    return names


def load_eeg(path: str) -> mne.io.BaseRaw:
    """Load an EEG file and keep EEG channels only."""
    raw = mne.io.read_raw(path, preload=True, verbose="ERROR")
    extra = [ch for ch in DROP if ch in raw.ch_names]
    if extra:
        raw.drop_channels(extra)
    raw.pick("eeg")
    return raw


def cut_condition(raw: mne.io.BaseRaw, condition: str) -> mne.io.BaseRaw:
    """Return the eyes-closed, eyes-open, or full recording.

    ``condition`` is ``closed``, ``open`` or ``all``. If the marker is missing,
    the whole recording is returned. The cut uses the marker times as they are.
    """
    if condition == "all":
        return raw.copy()
    key = "closed" if condition == "closed" else "open"
    onsets = [
        float(ann["onset"])
        for ann in raw.annotations
        if key in str(ann["description"]).lower()
    ]
    if not onsets:
        return raw.copy()
    t0 = onsets[0]
    later = [float(ann["onset"]) for ann in raw.annotations if float(ann["onset"]) > t0]
    t1 = min(later) if later else float(raw.times[-1])
    if t1 - t0 <= WIN_SEC:
        return raw.copy()
    return raw.copy().crop(t0, t1)


def list_eeg(folder: str) -> list[str]:
    """EEG files in ``folder`` and in participant folders directly inside it."""
    root = Path(folder)
    exts = {".set", ".vhdr", ".edf", ".bdf", ".fif"}
    places = [root, *[p for p in sorted(root.iterdir()) if p.is_dir()]] if root.is_dir() else []
    found = []
    for place in places:
        for path in sorted(place.glob("*")):
            if path.is_file() and path.suffix.lower() in exts and not path.name.endswith(".fdt"):
                found.append(str(path))
    return found


def mean_psd(freqs: np.ndarray, series: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray | None:
    """Mean of spectra, resampled onto ``freqs`` when the grids differ."""
    if not series:
        return None
    aligned = []
    for other, curve in series:
        if len(other) == len(freqs) and np.allclose(other, freqs):
            aligned.append(np.asarray(curve, dtype=float))
        else:
            aligned.append(np.interp(freqs, other, curve))
    return np.mean(aligned, axis=0)


def n_windows(raw: mne.io.BaseRaw) -> int:
    """How many Welch windows fit in this recording."""
    n_fft = int(round(WIN_SEC * raw.info["sfreq"]))
    step = n_fft // 2
    n = int(raw.n_times)
    if n < n_fft or step <= 0:
        return 0
    return 1 + (n - n_fft) // step


def _welch(raw: mne.io.BaseRaw, channels: list[str]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Welch PSD of each channel, in uV^2/Hz, plus the frequency grid."""
    picked = raw.copy().pick(channels)
    sfreq = picked.info["sfreq"]
    n_fft = int(round(WIN_SEC * sfreq))
    spec = picked.compute_psd(
        method="welch",
        fmin=2.0,
        fmax=min(30.0, sfreq / 2),
        n_fft=n_fft,
        n_overlap=n_fft // 2,
        window="hamming",
        verbose="ERROR",
    )
    psd, freqs = spec.get_data(return_freqs=True)
    return freqs, psd * 1e12, list(picked.ch_names)


def spectrum(raw: mne.io.BaseRaw, channels: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Mean Welch PSD of ``channels`` in uV^2/Hz."""
    freqs, psd, _names = _welch(raw, channels)
    return freqs, psd.mean(axis=0)


def channel_spectra(raw: mne.io.BaseRaw, channels: list[str]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Welch PSD of each selected channel, in uV^2/Hz."""
    freqs, psd, names = _welch(raw, channels)
    return freqs, {name: psd[i] for i, name in enumerate(names)}
