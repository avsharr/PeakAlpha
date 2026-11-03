# IAF

Interactive tool for **individual alpha frequency (IAF)** in resting EEG. It is built for a VR-BCI stroke rehabilitation internship: estimate each participant’s alpha peak, check whether that peak is reliable, compare hemispheres, and track IAF across sessions.

The sample files in `Dataset_Rest/` are only for trying the pipeline. Channel names, sessions, and which hemisphere is affected come from the study you load.

## Install

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
```

## Run

```bash
python main.py
python main.py path/to/recording.set
python main.py path/to/folder
```

Formats: `.set`, `.vhdr`, `.edf`, `.bdf`, `.fif`.

## How to use

1. **Open file** or **Open folder**. Participant and session are read from the file name (`SUB03_rest` → participant `SUB03`, session `rest`) and can be edited.
2. Choose the **condition**: `closed` (default), `open`, or `all`. If the file has those markers, the cut starts at the marker. Nothing is trimmed from the start or end of the segment.
3. The channel list shows every EEG channel. **Occipital** channels are green (`O1`, `Oz`, `O2`, and PO/I sites when present). They are selected by default because resting alpha is generated in posterior cortex. Change the selection for your montage (for example add `C3`/`C4` if you need sensorimotor mu).
4. Set **Affected hemisphere** when you know the lesion side. The labels then mark left/right occipital IAF as affected vs unaffected.
5. **Find IAF** draws the spectrum of the selected channels (their mean). Thin blue / orange lines are left and right occipital spectra. Grey dots are other peaks in the current search band.
6. Give feedback on the plot:
   - **&lt; Left** — the real peak is lower. The search band is cut at the current IAF and the peak is **computed again**.
   - **Right &gt;** — the real peak is higher; search continues only above the current IAF.
   - **Reject peak** — this peak is wrong; it is excluded and the next best peak is computed.
   - **Reset search** — back to 7–14 Hz.
   - Click the curve to place IAF by hand (snapped to a local maximum).
7. **Confirm** stores the IAF in the session table. **Export** writes the figure (PNG), the current result (JSON), and a CSV of confirmed rows (IAF, quality metrics, both hemispheres).

Quality control on the left:

- number of Welch windows (more windows → more stable spectrum)
- peak / background power (below ~1.5 the peak is weak)
- split-half Δ: IAF from the first vs second half of the recording (small Δ → the peak is stable in time)

## Why these methods and numbers

Resting **alpha** is the dominant rhythm of the closed-eye EEG (Berger). Its peak frequency is not the same in every person. In stroke it is often slower than the textbook 10 Hz, and the two hemispheres can differ. A fixed 8–12 Hz band therefore misses the biomarker. IAF is the frequency that should later define an individual alpha (or mu) band for ERD.

**Eyes closed.** Alpha power is highest with eyes closed, so the peak is easiest to see. Eyes-open is still available for comparison.

**Occipital channels.** Generators of posterior alpha sit in occipital–parietal cortex. `O1` / `Oz` / `O2` (and PO sites) are the usual sensors for IAF. Sensorimotor mu around `C3`/`C4` is a different rhythm; you can select those channels if the question is mu IAF rather than posterior IAF.

**Welch PSD, 4 s Hamming window, 50% overlap.**

- One long FFT on a two-minute recording is noisy and assumes stationarity. Welch splits the data into short windows and averages the spectra (Welch, 1967). That is the standard approach for resting EEG.
- Window length sets frequency resolution: Δf = 1 / T. **4 seconds → 0.25 Hz**. IAF differences of a few tenths of a Hz are already used as individual markers (Grandy et al., 2013; Corcoran et al., 2018). A much shorter window (1 s) only resolves 1 Hz and blurs the peak. A much longer window (10 s) gives 0.1 Hz bins but fewer averages and more sensitivity to slow artefacts.
- **50% overlap** is the usual Welch setting: more windows from the same recording without treating them as fully independent.
- A **Hamming** window reduces spectral leakage from the abrupt edges of each 4 s snippet.

The spectrum is shown from **2 to 30 Hz** so the alpha peak is seen on top of the 1/f background, with theta and low beta as context.

**Search band 7–14 Hz.** Classic alpha is 8–12 Hz. After stroke, in ageing, and in some individuals the peak sits below 8 Hz (Haegens et al., 2014; Klimesch). Starting at 7 Hz avoids cutting those peaks. Stopping at 14 Hz keeps the search out of beta.

**Peak vs centre of gravity (CoG).**

- **Peak** (peak alpha frequency, PAF) is the frequency of the local maximum. It is easy to read on the plot.
- **CoG** is the power-weighted mean around that peak. It is more stable when the peak is broad, flattened, or split — common in clinical EEG (Klimesch; Corcoran et al., 2018). The CoG is **not** taken over the whole 7–14 Hz band, which would be pulled by theta or beta. It uses **±2 Hz around the detected peak**, after subtracting a straight baseline so a sloping 1/f background does not shift the estimate.

**1 Hz Savitzky–Golay smoothing** before peak picking removes bin-to-bin jitter without moving a real alpha peak by a meaningful amount.

**Human feedback (Left / Right / Reject).** Automatic peak picking fails when there are two bumps, a weak bump, or a flat plateau. That is expected in stroke. Left and Right do not “jump to the next label”; they **change the search interval and re-run detection**. Reject excludes a narrow band (±0.75 Hz) around the wrong peak. A 0.5 Hz gap (guard) stops the old peak from being chosen again immediately.

**Quality checks.** Peak / background ≥ 1.5 is a simple flag that the bump stands out; it is a heuristic, not a diagnostic cutoff. Split-half agreement asks whether the first and second half of the resting block give a similar IAF. Both are meant for visual quality control before the value is used as a rehabilitation biomarker.

**Hemispheres.** Odd 10–20 numbers are left (`O1`), even are right (`O2`). Comparing affected vs unaffected occipital IAF is part of the stroke use case (asymmetry, and a check that a peak is not an artefact on one side).

**Sessions.** Confirm stores one row per recording. The CSV is the table for change across rehabilitation sessions.

## Layout

| File | Role |
|---|---|
| `iaf/load.py` | Read EEG, cut a condition, Welch PSD, occipital / hemisphere names |
| `iaf/detect.py` | Peak / CoG, Left–Right search, quality ratio |
| `iaf/plot.py` | Spectrum |
| `iaf/app.py` | Window |
| `main.py` | Starts the window |

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## References

- Corcoran, A. W., et al. (2018). Toward a reliable, automated method of individual alpha frequency (IAF) quantification. *Psychophysiology*. https://doi.org/10.1111/psyp.13064
- Grandy, T. H., et al. (2013). Peak individual alpha frequency qualifies as a stable neurophysiological trait marker in healthy younger and older adults. *Psychophysiology*. https://doi.org/10.1111/psyp.12043
- Haegens, S., et al. (2014). Inter- and intra-individual variability in alpha peak frequency. *NeuroImage*. https://doi.org/10.1016/j.neuroimage.2014.01.049
- Klimesch, W. (1999). EEG alpha and theta oscillations reflecting cognitive and memory performance. *Brain Research Reviews*.
- Welch, P. D. (1967). The use of fast Fourier transform for the estimation of power spectra. *IEEE Trans. Audio Electroacoust.*
