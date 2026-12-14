# IAF

A small window for the **individual alpha frequency** in resting EEG. Open a recording, see the alpha peak, check the two hemispheres, and keep the value for later sessions.

It is meant for stroke rehabilitation work, where the peak is often slower than 10 Hz and the two sides can differ. The sample files in `Dataset_Rest/` are only for trying the tool.

![The IAF window on SUB03, eyes closed. The peak is 10.09 Hz.](docs/app.png)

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

Press **?** in the top bar for the same guide in English or Portuguese.

## One recording

1. **Open file** or **Open folder**. `SUB03_rest` becomes participant `SUB03` and session `rest`. If the file name has no id, the folder name is used as the participant.
2. Leave **Condition** on `closed`. `open` and `all` are there when you want them. A marker cuts the file at the marker, with nothing extra removed from the ends.
3. Green channels in the list are occipital. By default all three are selected: O1, Oz and O2. Change the selection and the large number updates. **Together** uses their mean. **Each channel** draws every selected channel in its own colour.
4. Read the large number. **Lower** and **Higher** move the peak. **Reject** skips it. A click on the curve places it by hand.
5. **Accept** adds a row. **Save** writes a NumPy array, a MATLAB file, a CSV, and an image. Pick one or several. **Export** still writes the figure, a JSON file, and a CSV. The CSV names the channels used for the large number, and the left and right channels separately.

**Side** marks the affected hemisphere. That row then shows the word *affected*.

## How to read the graph

![Occipital spectrum for SUB03. The red line is the alpha peak at 10.09 Hz.](docs/spectrum.png)

| Colour | What it is |
|---|---|
| Dark line | Mean of the channels you selected |
| Blue | Left occipital spectrum |
| Orange | Right occipital spectrum |
| Red line | Current IAF. It turns green after Accept |
| Grey dots | Other peaks in the 7–14 Hz search |

On this recording the three curves meet at the same peak. The left side is a little higher in power, and its own IAF is 10.10 Hz against 10.07 Hz on the right.

## A whole folder

The file list starts with **Group statistics**. That runs every recording in the folder and draws each person in its own colour, the mean spectrum in dark, and the group peak in red. Hover a line to read the participant and zoom in.

The table then starts with a row called **All**, followed by one row per participant. The red minus on a row asks before that person drops out of the graph and the saved table. The row stays, in a pale colour. Double-click a person to open only that file.

**Export** after a folder run writes three files named from the folder:

- `Folder_group.png` — the mean figure
- `Folder_participants.csv` — every person, the mean, and the channels
- `Folder_group.json` — the same table

![IAF for each sample recording. The axis starts at 7 Hz so the spread is easy to see. The red line is the average of these five peaks, 10.03 Hz.](docs/participants.png)

These five eyes-closed peaks sit between 9.57 and 10.85 Hz. That spread is why a fixed 8–12 Hz band is a poor stand-in for one person’s alpha.

## What is calculated

The spectrum is a Welch PSD: 4 s Hamming windows, 50% overlap, averaged, shown from 2 to 30 Hz. Four seconds gives 0.25 Hz bins, which is enough to see a shift of a few tenths of a hertz.

The search itself stays inside **7–14 Hz**. Classic alpha is 8–12 Hz. After stroke the peak often sits lower, and 14 Hz keeps the search out of beta. A 1 Hz smooth removes bin-to-bin noise before the peak is chosen.

**Peak**, the default, is the strongest peak in that band. **CoG** is the balance point of the power within ±2 Hz of that peak, after a straight baseline is removed. Use CoG when the bump is wide or flat.

**Lower** and **Higher** jump to the nearest peak on that side. If there is only one bump, the line steps by 0.5 Hz and can step back. **Reject** skips about ±1 Hz around the current peak and takes the next one.

## Project files

| File | Role |
|---|---|
| `iaf/load.py` | Read EEG, cut a condition, Welch spectrum |
| `iaf/detect.py` | Peak, CoG, and the quality checks |
| `iaf/plot.py` | Spectrum and the group figure |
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
