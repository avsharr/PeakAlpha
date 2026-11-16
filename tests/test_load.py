"""Load a sample file without edge trimming."""

from pathlib import Path

import numpy as np

from iaf.load import WIN_SEC, cut_condition, list_eeg, load_eeg, mean_psd, n_windows, recording_names


def test_names_come_from_the_file_or_the_folder():
    one = recording_names("Dataset_Rest/SUB03_rest.vhdr.set")
    assert one["participant"] == "SUB03"
    assert one["session"] == "rest"
    assert one["display"] == "SUB03_rest"
    folder = recording_names("/data/SUB08/rest.set", "/data/SUB08")
    assert folder["participant"] == "SUB08"
    assert folder["session"] == "rest"
    assert folder["display"] == "SUB08 / rest"


def test_folder_lists_every_participant():
    files = list_eeg(str(SAMPLE.parent))
    assert len(files) == 5


def test_mean_of_one_curve_is_that_curve():
    freqs = np.arange(4.0)
    curve = np.array([1.0, 2.0, 4.0, 1.0])
    mean = mean_psd(freqs, [(freqs, curve)])
    assert np.allclose(mean, curve)

SAMPLE = Path(__file__).resolve().parents[1] / "Dataset_Rest" / "SUB03_rest.vhdr.set"


def test_closed_eyes_is_not_trimmed():
    if not SAMPLE.exists():
        return
    raw = load_eeg(str(SAMPLE))
    closed = cut_condition(raw, "closed")
    onsets = [
        float(a["onset"])
        for a in raw.annotations
        if "closed" in str(a["description"]).lower()
    ]
    assert onsets
    expected = float(raw.times[-1]) - onsets[0]
    duration = float(closed.times[-1] - closed.times[0])
    # No extra seconds are cut from the start or the end of the marker segment.
    assert abs(duration - expected) < 1.0
    assert duration > WIN_SEC
    assert n_windows(closed) > 20
