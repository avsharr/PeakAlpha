"""Interactive window for IAF detection, hemisphere checks, and session export."""

import csv
import json
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from iaf.detect import IAF, Search, detect_iaf, iaf_at, snap_to_peak, split_half_diff
from iaf.load import (
    WIN_SEC,
    cut_condition,
    file_info,
    is_occipital,
    load_eeg,
    n_windows,
    occipital_channels,
    spectrum,
)
from iaf.plot import draw

# macOS Tk crashes if several extensions sit in one string, or if you pass "*.*".
OPEN_TYPES = [
    ("EEGLAB SET", ".set"),
    ("BrainVision", ".vhdr"),
    ("EDF", ".edf"),
    ("BDF", ".bdf"),
    ("FIF", ".fif"),
    ("All files", "*"),
]
OCCIPITAL_BG = "#cfe8d5"


class App:
    """Main window."""

    def __init__(self, path: str | None = None):
        self.root = tk.Tk()
        self.root.title("IAF")
        self.root.geometry("1080x620")
        self.root.minsize(900, 540)

        self.raw_full = None
        self.raw = None
        self.freqs = None
        self.curve = None
        self.left_psd = None
        self.right_psd = None
        self.result: IAF | None = None
        self.search = Search()
        self.file_path = ""
        self.info = {}
        self.rows: list[dict] = []

        self._build()
        if path:
            p = Path(path)
            if p.is_dir():
                self.open_folder(str(p))
            else:
                self.open_path(str(p))

    def _build(self) -> None:
        """Place controls, channel list, table, and plot."""
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Button(top, text="Open file", command=self.choose_file).pack(side="left")
        ttk.Button(top, text="Open folder", command=self.choose_folder).pack(side="left", padx=(4, 0))
        self.file_label = ttk.Label(top, text="No file")
        self.file_label.pack(side="left", padx=8)
        self.method = tk.StringVar(value="cog")
        ttk.Radiobutton(top, text="Center of gravity", variable=self.method, value="cog",
                        command=self.recompute).pack(side="right")
        ttk.Radiobutton(top, text="Peak", variable=self.method, value="peak",
                        command=self.recompute).pack(side="right", padx=(0, 8))

        meta = ttk.Frame(self.root, padding=(8, 0, 8, 4))
        meta.pack(fill="x")
        ttk.Label(meta, text="Participant").pack(side="left")
        self.participant = ttk.Entry(meta, width=10)
        self.participant.pack(side="left", padx=(4, 12))
        ttk.Label(meta, text="Session").pack(side="left")
        self.session = ttk.Entry(meta, width=10)
        self.session.pack(side="left", padx=(4, 12))
        ttk.Label(meta, text="Condition").pack(side="left")
        self.condition = ttk.Combobox(meta, width=12, state="readonly",
                                      values=("closed", "open", "all"))
        self.condition.set("closed")
        self.condition.pack(side="left", padx=(4, 12))
        self.condition.bind("<<ComboboxSelected>>", lambda _e: self.apply_condition())
        ttk.Label(meta, text="Affected hemisphere").pack(side="left")
        self.affected = ttk.Combobox(meta, width=8, state="readonly",
                                     values=("none", "left", "right"))
        self.affected.set("none")
        self.affected.pack(side="left", padx=4)
        self.affected.bind("<<ComboboxSelected>>", lambda _e: self.recompute())

        body = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Channels  (occipital in green)").pack(anchor="w")
        self.channel_list = tk.Listbox(left, selectmode="extended", exportselection=False, width=14)
        self.channel_list.pack(fill="y", expand=True)
        ttk.Button(left, text="Select occipital", command=self.select_occipital).pack(fill="x", pady=(6, 2))
        ttk.Button(left, text="Find IAF", command=self.find_iaf).pack(fill="x")

        fb = ttk.Frame(left)
        fb.pack(fill="x", pady=6)
        ttk.Button(fb, text="< Left", command=self.feedback_left).pack(side="left", expand=True, fill="x")
        ttk.Button(fb, text="Right >", command=self.feedback_right).pack(side="left", expand=True, fill="x", padx=4)
        ttk.Button(left, text="Reject peak", command=self.feedback_reject).pack(fill="x")
        ttk.Button(left, text="Confirm", command=self.confirm).pack(fill="x", pady=(4, 0))
        ttk.Button(left, text="Reset search", command=self.feedback_reset).pack(fill="x", pady=2)
        ttk.Button(left, text="Export", command=self.export).pack(fill="x")

        self.iaf_label = ttk.Label(left, text="IAF —", font=("TkDefaultFont", 14))
        self.iaf_label.pack(anchor="w", pady=(10, 0))
        self.qc_label = ttk.Label(left, text="", wraplength=180)
        self.qc_label.pack(anchor="w", pady=(4, 0))
        self.hemi_label = ttk.Label(left, text="", wraplength=180)
        self.hemi_label.pack(anchor="w", pady=(4, 0))
        ttk.Label(left, text="Click the plot to set IAF").pack(anchor="w", pady=(6, 0))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        fig = Figure(figsize=(7, 4.2), dpi=100, facecolor="white")
        self.ax = fig.add_subplot(111)
        fig.subplots_adjust(left=0.1, right=0.97, top=0.96, bottom=0.14)
        self.canvas = FigureCanvasTkAgg(fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.mpl_connect("button_press_event", self.on_click)

        ttk.Label(right, text="Confirmed sessions").pack(anchor="w", pady=(8, 2))
        self.table = ttk.Treeview(
            right, height=4,
            columns=("participant", "session", "condition", "iaf", "qc"),
            show="headings",
        )
        for col, w in (("participant", 90), ("session", 80), ("condition", 80), ("iaf", 70), ("qc", 160)):
            self.table.heading(col, text=col)
            self.table.column(col, width=w)
        self.table.pack(fill="x")

        rec = ttk.Frame(right)
        rec.pack(fill="x", pady=(6, 0))
        ttk.Label(rec, text="Recordings in folder").pack(side="left")
        self.recordings = ttk.Combobox(rec, width=40, state="readonly")
        self.recordings.pack(side="left", padx=6)
        self.recordings.bind("<<ComboboxSelected>>", self._pick_recording)

    def choose_file(self) -> None:
        """Open one EEG file."""
        path = filedialog.askopenfilename(parent=self.root, title="EEG file", filetypes=OPEN_TYPES)
        if path:
            self.open_path(path)

    def choose_folder(self) -> None:
        """Open a folder of recordings (one participant, several sessions)."""
        folder = filedialog.askdirectory(parent=self.root, title="EEG folder")
        if folder:
            self.open_folder(folder)

    def open_folder(self, folder: str) -> None:
        """List EEG files in ``folder`` and load the first one."""
        files = []
        for ext in ("*.set", "*.vhdr", "*.edf", "*.bdf", "*.fif"):
            files.extend(sorted(Path(folder).glob(ext)))
        files = [str(f) for f in files if not str(f).endswith(".fdt")]
        self.recordings["values"] = files
        if files:
            self.recordings.set(files[0])
            self.open_path(files[0])

    def _pick_recording(self, _event=None) -> None:
        path = self.recordings.get()
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        """Load EEG from ``path`` and fill participant / session / channels."""
        self.raw_full = load_eeg(path)
        self.file_path = path
        self.info = file_info(path)
        self.file_label.config(text=Path(path).name)
        self.participant.delete(0, "end")
        self.participant.insert(0, self.info["participant"])
        self.session.delete(0, "end")
        self.session.insert(0, self.info["session"])
        self._fill_channels()
        self.apply_condition()

    def _fill_channels(self) -> None:
        """Show every EEG channel and colour the occipital ones."""
        self.channel_list.delete(0, "end")
        for name in self.raw_full.ch_names:
            self.channel_list.insert("end", name)
            if is_occipital(name):
                idx = self.channel_list.size() - 1
                self.channel_list.itemconfigure(idx, background=OCCIPITAL_BG)
        self.select_occipital()

    def select_occipital(self) -> None:
        """Select every occipital channel that exists in this file."""
        self.channel_list.selection_clear(0, "end")
        names = list(self.raw_full.ch_names) if self.raw_full is not None else []
        chosen = occipital_channels(names) or names
        for i, name in enumerate(names):
            if name in chosen:
                self.channel_list.selection_set(i)

    def selected_channels(self) -> list[str]:
        """Names currently highlighted in the channel list."""
        return [self.channel_list.get(i) for i in self.channel_list.curselection()]

    def apply_condition(self) -> None:
        """Cut eyes-closed / eyes-open / whole file, then find IAF."""
        if self.raw_full is None:
            return
        self.raw = cut_condition(self.raw_full, self.condition.get())
        self.search.reset()
        self.recompute()

    def find_iaf(self) -> None:
        """New search in 7–14 Hz with the channels currently selected."""
        self.search.reset()
        self.recompute()

    def recompute(self) -> None:
        """Compute PSD and IAF with the current search limits."""
        if self.raw is None:
            return
        channels = self.selected_channels()
        if not channels:
            return
        self.freqs, self.curve = spectrum(self.raw, channels)
        self.result = detect_iaf(
            self.freqs, self.curve, self.method.get(),
            self.search.range(), self.search.excluded,
        )
        names = list(self.raw.ch_names)
        left = occipital_channels(names, "left")
        right = occipital_channels(names, "right")
        self.left_psd = spectrum(self.raw, left)[1] if left else None
        self.right_psd = spectrum(self.raw, right)[1] if right else None
        self._show()

    def _current_hz(self) -> float | None:
        if self.result and self.result.value is not None:
            return self.result.value
        return None

    def feedback_left(self) -> None:
        """The real peak is lower. Search again only to the left of the current IAF."""
        hz = self._current_hz()
        if hz is None:
            return
        self.search.go_left(hz)
        self.recompute()

    def feedback_right(self) -> None:
        """The real peak is higher. Search again only to the right of the current IAF."""
        hz = self._current_hz()
        if hz is None:
            return
        self.search.go_right(hz)
        self.recompute()

    def feedback_reject(self) -> None:
        """This peak is wrong. Exclude it and take the next best peak."""
        hz = self._current_hz()
        if hz is None:
            return
        self.search.reject(hz)
        self.recompute()

    def feedback_reset(self) -> None:
        """Forget Left / Right / Reject and search 7–14 Hz again."""
        self.search.reset()
        self.recompute()

    def on_click(self, event) -> None:
        """Set IAF from a click on the spectrum."""
        if event.inaxes is not self.ax or event.xdata is None or self.curve is None:
            return
        peak = snap_to_peak(self.freqs, self.curve, float(event.xdata))
        value = iaf_at(self.freqs, self.curve, peak, self.method.get())
        cands = self.result.candidates if self.result else []
        ratio = self.result.peak_ratio if self.result else None
        search = self.search.range()
        self.result = IAF(value, peak, cands, ratio, search)
        self._show()

    def confirm(self) -> None:
        """Keep this IAF in the session table (for export and session comparison)."""
        row = self._row("confirmed")
        self.rows.append(row)
        self.table.insert("", "end", values=(
            row["participant"], row["session"], row["condition"],
            row["iaf"], row["qc"],
        ))

    def _qc_text(self) -> str:
        if self.result is None or self.raw is None:
            return ""
        parts = [f"{n_windows(self.raw)} Welch windows"]
        if self.result.peak_ratio is not None:
            parts.append(f"peak {self.result.peak_ratio:.1f}× background")
            parts.append("clear" if self.result.peak_ratio >= 1.5 else "weak peak")
        diff = self._split_half()
        if diff is not None:
            parts.append(f"split-half Δ {diff:.2f} Hz")
        return " · ".join(parts)

    def _split_half(self) -> float | None:
        if self.raw is None:
            return None
        t0 = float(self.raw.times[0])
        t1 = float(self.raw.times[-1])
        if t1 - t0 < 2 * WIN_SEC:
            return None
        mid = 0.5 * (t0 + t1)
        channels = self.selected_channels()
        a = spectrum(self.raw.copy().crop(t0, mid), channels)
        b = spectrum(self.raw.copy().crop(mid, t1), channels)
        return split_half_diff(*a, *b, self.method.get(), self.search.range())

    def _hemi_iaf(self, side: str) -> float | None:
        names = occipital_channels(list(self.raw.ch_names), side) if self.raw is not None else []
        if not names:
            return None
        freqs, curve = spectrum(self.raw, names)
        return detect_iaf(freqs, curve, self.method.get()).value

    def _show(self) -> None:
        """Redraw the plot and the quality-control text."""
        draw(self.ax, self.freqs, self.curve, self.result, self.left_psd, self.right_psd)
        self.canvas.draw_idle()
        if self.result and self.result.value is not None:
            self.iaf_label.config(text=f"IAF {self.result.value:.2f} Hz")
        else:
            self.iaf_label.config(text="IAF not found")
        self.qc_label.config(text=self._qc_text())
        left = self._hemi_iaf("left")
        right = self._hemi_iaf("right")
        aff = self.affected.get()
        left_tag = "affected" if aff == "left" else ("unaffected" if aff == "right" else "left")
        right_tag = "affected" if aff == "right" else ("unaffected" if aff == "left" else "right")
        ltxt = "—" if left is None else f"{left:.2f} Hz"
        rtxt = "—" if right is None else f"{right:.2f} Hz"
        self.hemi_label.config(text=f"Occipital {left_tag} {ltxt}   {right_tag} {rtxt}")

    def _row(self, status: str) -> dict:
        left = self._hemi_iaf("left")
        right = self._hemi_iaf("right")
        iaf = None if self.result is None or self.result.value is None else round(self.result.value, 3)
        ratio = None if self.result is None or self.result.peak_ratio is None else round(self.result.peak_ratio, 2)
        diff = self._split_half()
        return {
            "file": self.file_path,
            "participant": self.participant.get(),
            "session": self.session.get(),
            "condition": self.condition.get(),
            "channels": self.selected_channels(),
            "method": self.method.get(),
            "iaf": iaf,
            "peak": None if self.result is None or self.result.peak is None else round(self.result.peak, 3),
            "peak_ratio": ratio,
            "split_half_hz": None if diff is None else round(diff, 3),
            "n_windows": n_windows(self.raw) if self.raw is not None else 0,
            "left_occipital_iaf": None if left is None else round(left, 3),
            "right_occipital_iaf": None if right is None else round(right, 3),
            "affected": self.affected.get(),
            "status": status,
            "qc": self._qc_text(),
        }

    def export(self) -> None:
        """Write the plot, a JSON of the current IAF, and a CSV of confirmed rows."""
        folder = filedialog.askdirectory(parent=self.root, title="Export folder")
        if not folder:
            return
        name = Path(self.file_path).stem if self.file_path else "iaf"
        out = Path(folder)
        self.canvas.figure.savefig(out / f"{name}_iaf.png", dpi=150)
        current = self._row("current")
        (out / f"{name}_iaf.json").write_text(json.dumps(current, indent=2), encoding="utf-8")
        rows = self.rows or [current]
        csv_path = out / "iaf_sessions.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)


def main() -> None:
    """Start the window. Optional argument: EEG file or folder."""
    path = sys.argv[1] if len(sys.argv) > 1 else None
    App(path).root.mainloop()


if __name__ == "__main__":
    main()
