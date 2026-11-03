"""Load a sample file without edge trimming."""

from pathlib import Path

from iaf.load import WIN_SEC, cut_condition, load_eeg, n_windows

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
