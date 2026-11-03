"""IAF tool: load resting EEG, estimate the alpha peak, inspect it in a GUI."""

from iaf.detect import detect_iaf
from iaf.load import load_eeg, spectrum

__all__ = ["detect_iaf", "load_eeg", "spectrum"]
