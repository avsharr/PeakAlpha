"""Interactive window for IAF detection, hemisphere checks, and session export."""

import csv
import json
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import numpy as np

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from iaf.detect import (
    IAF,
    Search,
    detect_iaf,
    find_candidates,
    iaf_at,
    move_peak,
    peak_ratio,
    snap_to_peak,
    split_half_diff,
)
from iaf.guide import GUIDE
from iaf.load import (
    WIN_SEC,
    cut_condition,
    is_occipital,
    list_eeg,
    load_eeg,
    mean_psd,
    n_windows,
    occipital_channels,
    recording_names,
    spectrum,
)
from iaf.plot import ACCEPTED, LEFT, RIGHT, SELECTED, draw, draw_group

# macOS Tk crashes if several extensions sit in one string, or if you pass "*.*".
OPEN_TYPES = [
    ("EEGLAB SET", ".set"),
    ("BrainVision", ".vhdr"),
    ("EDF", ".edf"),
    ("BDF", ".bdf"),
    ("FIF", ".fif"),
    ("All files", "*"),
]
OCCIPITAL_BG = "#d1fae5"
WHOLE_FOLDER = "Process the whole folder"
PAGE = "#f4f6f8"
CARD = "#ffffff"
MUTED = "#475569"
OK = "#3f6212"
WARN = "#9a3412"
# A second reject this wide, used only if the first one still returns the same bump.
REJECT_RETRY_HZ = 1.75


class App:
    """Main window."""

    def __init__(self, path: str | None = None):
        self.root = tk.Tk()
        self.root.title("IAF")
        self.root.geometry("1120x720")
        self.root.minsize(980, 640)
        self.root.configure(background=PAGE)

        self.raw_full = None
        self.raw = None
        self.freqs = None
        self.curve = None
        self.left_psd = None
        self.right_psd = None
        self.left_hz: float | None = None
        self.right_hz: float | None = None
        self.result: IAF | None = None
        self.search = Search()
        self.file_path = ""
        self.folder_path = ""
        self.info = {}
        self._help_lang = "en"
        self._help = None
        self.rows: list[dict] = []
        self.recording_paths: list[str] = []
        self._table_paths: dict[str, str] = {}
        self._group = False
        self._listing = False
        self.override_peak: float | None = None
        self.accepted = False
        self.last_rejected: float | None = None
        self._fallback = "none"
        self._loading = False

        self._style()
        self._build()
        self._bind_keys()
        if path:
            p = Path(path)
            if p.is_dir():
                self.open_folder(str(p))
            else:
                self.open_path(str(p))

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=PAGE, foreground="#0f172a", font=("TkDefaultFont", 12))
        style.configure("TFrame", background=PAGE)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=PAGE, foreground="#0f172a")
        style.configure("Card.TLabel", background=CARD, foreground="#0f172a")
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=("TkDefaultFont", 11))
        style.configure("PageMuted.TLabel", background=PAGE, foreground=MUTED)
        style.configure("Caption.TLabel", background=CARD, foreground=MUTED, font=("TkDefaultFont", 11))
        style.configure("IAF.TLabel", background=CARD, font=("TkDefaultFont", 28, "bold"))
        style.configure("Section.TLabel", background=CARD, foreground=MUTED, font=("TkDefaultFont", 11))
        style.configure("HelpTitle.TLabel", background=PAGE, font=("TkDefaultFont", 16, "bold"))
        style.configure("TLabelframe", background=CARD, relief="flat", borderwidth=0)
        style.configure("TLabelframe.Label", background=CARD, font=("TkDefaultFont", 12, "bold"))
        style.configure("TButton", padding=(10, 6))
        style.configure("Primary.TButton", background=SELECTED, foreground="white", padding=(10, 8))
        style.map(
            "Primary.TButton",
            background=[("active", "#16324f"), ("disabled", "#94a3b8")],
            foreground=[("disabled", "white")],
        )
        style.configure("TRadiobutton", background=PAGE)
        style.configure("Card.TRadiobutton", background=CARD)
        style.configure("Treeview", rowheight=24, font=("TkDefaultFont", 11))
        style.configure("Treeview.Heading", font=("TkDefaultFont", 11, "bold"))

    def _build(self) -> None:
        """Toolbar, result card, spectrum, and the saved-session table."""
        top = ttk.Frame(self.root, padding=(16, 12, 16, 0))
        top.pack(fill="x")
        ttk.Button(top, text="Open file", command=self.choose_file).pack(side="left")
        ttk.Button(top, text="Open folder", command=self.choose_folder).pack(side="left", padx=(6, 0))
        self.file_label = ttk.Label(top, text="")
        self.recordings = ttk.Combobox(top, width=36, state="readonly")
        self.recordings.pack(side="left", padx=(12, 0))
        self.recordings.bind("<<ComboboxSelected>>", self._pick_recording)
        ttk.Button(top, text="Export", command=self.export).pack(side="right")
        self.help_mark = tk.Canvas(top, width=28, height=28, bg=PAGE, highlightthickness=0, cursor="hand2")
        self.help_mark.pack(side="right", padx=(0, 10))
        self._help_dot = self.help_mark.create_oval(2, 2, 26, 26, fill=SELECTED, outline=SELECTED)
        self.help_mark.create_text(14, 14, text="?", fill="white", font=("TkDefaultFont", 14, "bold"))
        self.help_mark.bind("<Button-1>", lambda _e: self.show_help())
        self.help_mark.bind("<Enter>", lambda _e: self.help_mark.itemconfigure(self._help_dot, fill="#16324f"))
        self.help_mark.bind("<Leave>", lambda _e: self.help_mark.itemconfigure(self._help_dot, fill=SELECTED))

        meta = ttk.Frame(self.root, padding=(16, 10, 16, 12))
        meta.pack(fill="x")
        self._field(meta, "Participant")
        self.participant = ttk.Entry(meta, width=12)
        self.participant.pack(side="left", padx=(6, 16))
        self._field(meta, "Session")
        self.session = ttk.Entry(meta, width=10)
        self.session.pack(side="left", padx=(6, 16))
        self._field(meta, "Condition")
        self.condition = ttk.Combobox(meta, width=9, state="readonly", values=("closed", "open", "all"))
        self.condition.set("closed")
        self.condition.pack(side="left", padx=(6, 16))
        self.condition.bind("<<ComboboxSelected>>", lambda _e: self.apply_condition())
        self._field(meta, "Side")
        self.affected = ttk.Combobox(meta, width=8, state="readonly", values=("none", "left", "right"))
        self.affected.set("none")
        self.affected.pack(side="left", padx=(6, 16))
        self.affected.bind("<<ComboboxSelected>>", lambda _e: self._refresh_labels())
        self.method = tk.StringVar(value="peak")
        ttk.Radiobutton(meta, text="Peak", variable=self.method, value="peak", command=self.recompute).pack(side="left")
        ttk.Radiobutton(
            meta, text="CoG", variable=self.method, value="cog", command=self.recompute
        ).pack(side="left", padx=(8, 0))

        body = ttk.Frame(self.root, padding=(16, 0, 16, 8))
        body.pack(fill="both", expand=True)

        shell = tk.Frame(body, bg=CARD, highlightbackground="#e6e8ec", highlightthickness=1)
        shell.pack(side="left", fill="y")
        left = ttk.Frame(shell, style="Card.TFrame", padding=(16, 16, 16, 14))
        left.pack(fill="both", expand=True)

        ttk.Label(left, text="IAF", style="Caption.TLabel").pack(anchor="w")
        self.iaf_label = ttk.Label(left, text="—", style="IAF.TLabel")
        self.iaf_label.pack(anchor="w")
        self.verdict = ttk.Label(left, text="", style="Caption.TLabel")
        self.verdict.pack(anchor="w", pady=(0, 12))

        hemi = ttk.Frame(left, style="Card.TFrame")
        hemi.pack(fill="x", pady=(0, 14))
        left_row = ttk.Frame(hemi, style="Card.TFrame")
        left_row.pack(fill="x")
        tk.Label(left_row, text="  ", bg=LEFT, width=1).pack(side="left", pady=3)
        self.left_hemi = ttk.Label(left_row, text="Left  —", style="Card.TLabel")
        self.left_hemi.pack(side="left", padx=(8, 0))
        right_row = ttk.Frame(hemi, style="Card.TFrame")
        right_row.pack(fill="x", pady=(6, 0))
        tk.Label(right_row, text="  ", bg=RIGHT, width=1).pack(side="left", pady=3)
        self.right_hemi = ttk.Label(right_row, text="Right  —", style="Card.TLabel")
        self.right_hemi.pack(side="left", padx=(8, 0))

        move = ttk.Frame(left, style="Card.TFrame")
        move.pack(fill="x", pady=(4, 0))
        self.lower_btn = ttk.Button(move, text="Lower", command=self.feedback_left)
        self.lower_btn.pack(side="left", expand=True, fill="x")
        self.higher_btn = ttk.Button(move, text="Higher", command=self.feedback_right)
        self.higher_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))
        self.reject_btn = ttk.Button(left, text="Reject", command=self.feedback_reject)
        self.reject_btn.pack(fill="x", pady=(6, 0))
        self.accept_btn = ttk.Button(left, text="Accept", style="Primary.TButton", command=self.confirm)
        self.accept_btn.pack(fill="x", pady=(6, 0))
        self.find_btn = ttk.Button(left, text="Find IAF", command=self.find_iaf)
        self.find_btn.pack(fill="x", pady=(12, 0))

        ttk.Label(left, text="Channels", style="Section.TLabel").pack(anchor="w", pady=(16, 6))
        ch = ttk.Frame(left, style="Card.TFrame")
        ch.pack(fill="x")
        self.channel_list = tk.Listbox(
            ch,
            height=7,
            width=22,
            selectmode="extended",
            exportselection=False,
            activestyle="none",
            bg="white",
            fg="#0f172a",
            selectbackground=SELECTED,
            selectforeground="white",
            highlightthickness=1,
            highlightbackground="#e2e8f0",
            relief="flat",
            font=("TkDefaultFont", 12),
        )
        scroll = ttk.Scrollbar(ch, command=self.channel_list.yview)
        self.channel_list.configure(yscrollcommand=scroll.set)
        self.channel_list.pack(side="left", fill="y")
        scroll.pack(side="left", fill="y")
        self.channel_list.bind("<<ListboxSelect>>", self._on_channels)
        ttk.Button(left, text="Occipital", command=self.select_occipital).pack(fill="x", pady=(8, 0))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        plot_shell = tk.Frame(right, bg=CARD, highlightbackground="#e6e8ec", highlightthickness=1)
        plot_shell.pack(fill="both", expand=True)
        fig = Figure(figsize=(7.2, 4.2), dpi=100, facecolor="white")
        self.ax = fig.add_subplot(111)
        fig.subplots_adjust(left=0.08, right=0.98, top=0.96, bottom=0.13)
        self.canvas = FigureCanvasTkAgg(fig, master=plot_shell)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas.mpl_connect("button_press_event", self.on_click)

        self.table = ttk.Treeview(
            right,
            height=4,
            columns=("participant", "session", "condition", "iaf", "channels"),
            show="headings",
        )
        headings = (
            ("participant", "Participant", 120),
            ("session", "Session", 90),
            ("condition", "Condition", 90),
            ("iaf", "IAF", 70),
            ("channels", "Channels", 160),
        )
        for col, title, width in headings:
            self.table.heading(col, text=title)
            self.table.column(col, width=width, anchor="w")
        self.table.pack(fill="x", pady=(10, 0))
        self.table.bind("<Double-1>", self._open_table_row)

        self.status = ttk.Label(self.root, text="", style="PageMuted.TLabel", padding=(16, 14))
        self.status.pack(fill="x", side="bottom")
        self._set_review_enabled(False)

    def _field(self, parent: ttk.Frame, text: str) -> None:
        ttk.Label(parent, text=text, style="PageMuted.TLabel").pack(side="left")

    def _bind_keys(self) -> None:
        self.root.bind("<Left>", self._key_left)
        self.root.bind("<Right>", self._key_right)
        self.root.bind("<BackSpace>", self._key_reject)

    def _typing(self) -> bool:
        widget = self.root.focus_get()
        if widget is None:
            return False
        return widget.winfo_class() in {"TEntry", "Entry", "TCombobox", "Text"}

    def _key_left(self, _event=None):
        if not self._typing():
            self.feedback_left()
            return "break"

    def _key_right(self, _event=None):
        if not self._typing():
            self.feedback_right()
            return "break"

    def _key_reject(self, _event=None):
        if not self._typing():
            self.feedback_reject()
            return "break"

    def _status(self, text: str) -> None:
        self.status.config(text=text)

    def _set_review_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for button in (self.lower_btn, self.higher_btn, self.reject_btn, self.accept_btn):
            button.config(state=state)

    def choose_file(self) -> None:
        """Open one EEG file."""
        path = filedialog.askopenfilename(parent=self.root, title="EEG file", filetypes=OPEN_TYPES)
        if path:
            self.folder_path = str(Path(path).parent)
            files = list_eeg(self.folder_path) or [path]
            self.recording_paths = files
            self._set_file_choices(files, selected=path)
            self.open_path(path)

    def choose_folder(self) -> None:
        """Open a folder of recordings (one participant, several sessions)."""
        folder = filedialog.askdirectory(parent=self.root, title="EEG folder")
        if folder:
            self.folder_path = folder
            self.open_folder(folder)

    def open_folder(self, folder: str) -> None:
        """List EEG files in ``folder`` and load the first one."""
        files = list_eeg(folder)
        self.folder_path = folder
        self.recording_paths = files
        self._set_file_choices(files, selected=files[0] if files else None)
        if files:
            self.open_path(files[0])
        else:
            self.file_label.config(text=Path(folder).name)
            self.root.title(f"IAF — {Path(folder).name}")
            self._status("No EEG files")

    def _set_file_choices(self, files: list[str], selected: str | None) -> None:
        """Fill the file list. The first row always processes the whole folder."""
        self._listing = True
        values = [WHOLE_FOLDER, *[Path(path).name for path in files]]
        self.recordings["values"] = values
        if selected is None:
            self.recordings.current(0)
        else:
            name = Path(selected).name
            self.recordings.current(values.index(name) if name in values else 0)
        self._listing = False

    def _pick_recording(self, _event=None) -> None:
        if self._listing:
            return
        index = self.recordings.current()
        if index <= 0:
            self.analyze_all()
            return
        file_index = index - 1
        if file_index >= len(self.recording_paths):
            return
        self.open_path(self.recording_paths[file_index])

    def _open_table_row(self, _event=None) -> None:
        selected = self.table.selection()
        if not selected:
            return
        path = self._table_paths.get(selected[0], "")
        if path:
            self.open_path(path)

    def analyze_all(self) -> None:
        """IAF for every recording in the folder, then the mean across participants."""
        folder = self.folder_path or (str(Path(self.file_path).parent) if self.file_path else "")
        files = list_eeg(folder) if folder else []
        if not files:
            self._status("Open a folder")
            return
        self.folder_path = folder
        self.recording_paths = files
        condition = self.condition.get()
        method = self.method.get()
        wanted = self.selected_channels()
        curves = []
        left_series = []
        right_series = []
        rows = []
        freqs = None
        for index, path in enumerate(files, start=1):
            self._status(f"{index}/{len(files)}")
            self.root.update_idletasks()
            raw_full = load_eeg(path)
            raw = cut_condition(raw_full, condition)
            info = recording_names(path, folder)
            names = list(raw.ch_names)
            channels = [name for name in wanted if name in names] or occipital_channels(names)
            if not channels:
                continue
            file_freqs, curve = spectrum(raw, channels)
            if freqs is None:
                freqs = file_freqs
            result = detect_iaf(file_freqs, curve, method)
            left_names = occipital_channels(names, "left")
            right_names = occipital_channels(names, "right")
            left_hz = right_hz = None
            if left_names:
                left_freqs, left_curve = spectrum(raw, left_names)
                left_series.append((left_freqs, left_curve))
                left_hz = detect_iaf(left_freqs, left_curve, method).value
            if right_names:
                right_freqs, right_curve = spectrum(raw, right_names)
                right_series.append((right_freqs, right_curve))
                right_hz = detect_iaf(right_freqs, right_curve, method).value
            ratio = None if result.peak_ratio is None else round(result.peak_ratio, 2)
            qc = "No peak" if result.value is None else ("Weak" if ratio is not None and ratio < 1.5 else "Clear")
            curves.append((file_freqs, curve))
            rows.append({
                "file": path,
                "participant": info["participant"],
                "session": info["session"],
                "condition": condition,
                "method": method,
                "iaf": None if result.value is None else round(result.value, 3),
                "channels": ", ".join(channels),
                "peak": None if result.peak is None else round(result.peak, 3),
                "peak_ratio": ratio,
                "split_half_hz": None,
                "n_windows": n_windows(raw),
                "left_occipital_iaf": None if left_hz is None else round(left_hz, 3),
                "left_channels": ", ".join(left_names),
                "right_occipital_iaf": None if right_hz is None else round(right_hz, 3),
                "right_channels": ", ".join(right_names),
                "affected": self.affected.get(),
                "status": "participant",
                "qc": qc,
            })
        if freqs is None or not curves:
            self._status("No EEG files")
            return
        mean = mean_psd(freqs, curves)
        group = detect_iaf(freqs, mean, method)
        aligned = [
            curve if len(other) == len(freqs) and np.allclose(other, freqs) else np.interp(freqs, other, curve)
            for other, curve in curves
        ]
        left_mean = mean_psd(freqs, left_series)
        right_mean = mean_psd(freqs, right_series)
        self.freqs = freqs
        self.curve = mean
        self.result = group
        self.left_psd = left_mean
        self.right_psd = right_mean
        self.left_hz = None if left_mean is None else detect_iaf(freqs, left_mean, method).value
        self.right_hz = None if right_mean is None else detect_iaf(freqs, right_mean, method).value
        self.accepted = False
        self.override_peak = None
        self.last_rejected = None
        self._group = True
        ratio = None if group.peak_ratio is None else round(group.peak_ratio, 2)
        mean_row = {
            "file": folder,
            "participant": "All",
            "session": "",
            "condition": condition,
            "method": method,
            "iaf": None if group.value is None else round(group.value, 3),
            "channels": "mean",
            "peak": None if group.peak is None else round(group.peak, 3),
            "peak_ratio": ratio,
            "split_half_hz": None,
            "n_windows": sum(row["n_windows"] for row in rows),
            "left_occipital_iaf": None if self.left_hz is None else round(self.left_hz, 3),
            "left_channels": "",
            "right_occipital_iaf": None if self.right_hz is None else round(self.right_hz, 3),
            "right_channels": "",
            "affected": self.affected.get(),
            "status": "group",
            "qc": "No peak" if group.value is None else ("Weak" if ratio is not None and ratio < 1.5 else "Clear"),
        }
        self.rows = [mean_row, *rows]
        self._table_paths = {}
        self.table.delete(*self.table.get_children())
        for row in self.rows:
            item = self.table.insert("", "end", values=(
                row["participant"], row["session"], row["condition"], row["iaf"], row["channels"],
            ))
            self._table_paths[item] = "" if row["participant"] == "All" else row["file"]
        draw_group(self.ax, freqs, aligned, mean, group)
        self.canvas.draw_idle()
        if group.value is not None:
            self.iaf_label.config(text=f"{group.value:.2f}", foreground="#0f172a")
        else:
            self.iaf_label.config(text="—", foreground="#0f172a")
        self.verdict.config(text=mean_row["qc"], foreground=OK if mean_row["qc"] == "Clear" else WARN)
        self.left_hemi.config(text=self._hemi_line("left", self.left_hz))
        self.right_hemi.config(text=self._hemi_line("right", self.right_hz))
        self._set_review_enabled(False)
        self._set_file_choices(files, selected=None)
        self.file_label.config(text=Path(folder).name)
        self.root.title(f"IAF — {Path(folder).name}")
        self._status(f"{len(rows)} participants")

    def open_path(self, path: str) -> None:
        """Load EEG from ``path`` and fill participant / session / channels."""
        self._group = False
        self.raw_full = load_eeg(path)
        self.file_path = path
        self.info = recording_names(path, self.folder_path or None)
        self.file_label.config(text=self.info["display"])
        self.root.title(f"IAF — {self.info['display']}")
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
        self.select_occipital(compute=False)

    def select_occipital(self, compute: bool = True) -> None:
        """Select every occipital channel that exists in this file."""
        self._loading = True
        try:
            self.channel_list.selection_clear(0, "end")
            names = list(self.raw_full.ch_names) if self.raw_full is not None else []
            chosen = occipital_channels(names) or names
            for i, name in enumerate(names):
                if name in chosen:
                    self.channel_list.selection_set(i)
        finally:
            self._loading = False
        if compute and self.raw is not None:
            self.find_iaf(automatic=True)

    def selected_channels(self) -> list[str]:
        """Names currently highlighted in the channel list."""
        return [self.channel_list.get(i) for i in self.channel_list.curselection()]

    def _on_channels(self, _event=None) -> None:
        if self._loading or self.raw is None:
            return
        self.find_iaf(automatic=True)

    def apply_condition(self) -> None:
        """Cut eyes-closed / eyes-open / whole file, then find IAF."""
        if self.raw_full is None:
            return
        self.raw = cut_condition(self.raw_full, self.condition.get())
        self._clear_edit()
        self.search.reset()
        self.recompute()
        self._announce(automatic=True)

    def find_iaf(self, automatic: bool = False) -> None:
        """New search in 7–14 Hz with the channels currently selected."""
        if self.raw is None:
            return
        self._clear_edit()
        self.search.reset()
        self.recompute()
        self._announce(automatic)

    def _clear_edit(self) -> None:
        self.override_peak = None
        self.last_rejected = None
        self.accepted = False

    def _announce(self, automatic: bool) -> None:
        if not self.selected_channels():
            return
        if self.result is None or self.result.value is None:
            self._status("No peak")
        else:
            self._status("")

    def recompute(self) -> None:
        """Compute PSD and IAF with the current search limits."""
        if self.raw is None:
            return
        channels = self.selected_channels()
        if not channels:
            self._status("Select a channel")
            self._set_review_enabled(False)
            return
        self._group = False
        self.accepted = False
        fallback = self._fallback
        self._fallback = "none"
        self.freqs, self.curve = spectrum(self.raw, channels)
        search = self.search.range()
        excluded = list(self.search.excluded)
        if self.override_peak is not None:
            peak = float(self.override_peak)
            value = iaf_at(self.freqs, self.curve, peak, self.method.get())
            candidates = find_candidates(self.freqs, self.curve, search, excluded)
            self.result = IAF(value, peak, candidates, peak_ratio(self.freqs, self.curve, peak), search)
        else:
            self.result = detect_iaf(
                self.freqs, self.curve, self.method.get(), search, excluded, fallback=fallback
            )
        names = list(self.raw.ch_names)
        left = occipital_channels(names, "left")
        right = occipital_channels(names, "right")
        self.left_psd = spectrum(self.raw, left)[1] if left else None
        self.right_psd = spectrum(self.raw, right)[1] if right else None
        self.left_hz = self._hemi_iaf("left")
        self.right_hz = self._hemi_iaf("right")
        self._show()

    def _anchor(self) -> float | None:
        """Frequency Lower / Higher / Reject must move away from."""
        if self.override_peak is not None:
            return self.override_peak
        if self.result is None:
            return None
        if self.result.peak is not None:
            return self.result.peak
        return self.result.value

    def feedback_left(self) -> None:
        """The real peak is lower. Search again only below the current peak."""
        self._move("left")

    def feedback_right(self) -> None:
        """The real peak is higher. Search again only above the current peak."""
        self._move("right")

    def _move(self, direction: str) -> None:
        hz = self._anchor()
        if self._group or hz is None or self.freqs is None or self.curve is None:
            self._status("No peak")
            return
        nxt, kind = move_peak(
            self.freqs, self.curve, hz, direction, self.search.range(), self.search.excluded
        )
        if nxt is None:
            self._status("Band edge")
            return
        self.override_peak = nxt
        self.accepted = False
        self.recompute()
        self._status("" if kind == "peak" else "No other peak")

    def feedback_reject(self) -> None:
        """This peak is wrong. Exclude it and take the next peak, if there is one."""
        hz = self._anchor()
        if self._group or hz is None:
            self._status("No peak")
            return
        self.search.reject(hz)
        self.last_rejected = hz
        self.override_peak = None
        self.accepted = False
        self._fallback = "none"
        self.recompute()
        moved = self._anchor()
        if moved is not None and abs(moved - hz) < 0.45:
            self.search.reject(hz, REJECT_RETRY_HZ)
            self.recompute()
            moved = self._anchor()
        if moved is None or abs(moved - hz) < 0.45:
            self.result = IAF(None, None, [], None, self.search.range())
            self._show()
            self._status("No other peak")
            return
        self._status("")

    def feedback_reset(self) -> None:
        """Forget Lower / Higher / Reject and search 7–14 Hz again."""
        self.find_iaf(automatic=False)

    def on_click(self, event) -> None:
        """Set IAF from a click on the spectrum."""
        if self._group or event.inaxes is not self.ax or event.xdata is None or self.curve is None:
            return
        clicked = float(event.xdata)
        peak = self._clicked_peak(clicked)
        self.override_peak = peak
        self.accepted = False
        self.recompute()
        self._status("")

    def _clicked_peak(self, clicked: float) -> float:
        candidates = self.result.candidates if self.result else []
        if candidates:
            nearest = min(candidates, key=lambda freq: abs(freq - clicked))
            if abs(nearest - clicked) <= 0.8:
                return nearest
        return snap_to_peak(self.freqs, self.curve, clicked)

    def confirm(self) -> None:
        """Keep this IAF in the session table."""
        if self._group or self.result is None or self.result.value is None:
            self._status("No peak")
            return
        self.accepted = True
        row = self._row("accepted")
        self.rows.append(row)
        item = self.table.insert(
            "",
            "end",
            values=(
                row["participant"], row["session"], row["condition"],
                row["iaf"], row["channels"],
            ),
        )
        self.table.selection_set(item)
        self.table.see(item)
        self._show()
        self._status("Saved")

    def _qc_parts(self) -> tuple[str, bool]:
        """Plain-language check of the peak that is on screen now."""
        if self.result is None or self.result.value is None or self.raw is None:
            return "No peak", False
        notes = []
        if n_windows(self.raw) < 5:
            notes.append("Short")
        if self.result.peak_ratio is not None and self.result.peak_ratio < 1.5:
            notes.append("Weak")
        diff = self._split_half()
        if diff is not None and diff > 1.0:
            notes.append("Unstable")
        left, right, iaf = self.left_hz, self.right_hz, self.result.value
        if left is not None and right is not None and abs(left - iaf) > 1.5 and abs(right - iaf) > 1.5:
            notes.append("Mismatch")
        if not notes:
            return "Clear", True
        return " · ".join(notes), False

    def _split_half(self) -> float | None:
        if self.raw is None:
            return None
        t0 = float(self.raw.times[0])
        t1 = float(self.raw.times[-1])
        if t1 - t0 < 2 * WIN_SEC:
            return None
        mid = 0.5 * (t0 + t1)
        channels = self.selected_channels()
        if not channels:
            return None
        first = spectrum(self.raw.copy().crop(t0, mid), channels)
        second = spectrum(self.raw.copy().crop(mid, t1), channels)
        return split_half_diff(
            *first, *second, self.method.get(), self.search.range(), self.search.excluded
        )

    def _hemi_iaf(self, side: str) -> float | None:
        """Occipital IAF on one side, skipping peaks the user already rejected."""
        if self.raw is None:
            return None
        names = occipital_channels(list(self.raw.ch_names), side)
        if not names:
            return None
        freqs, curve = spectrum(self.raw, names)
        return detect_iaf(freqs, curve, self.method.get(), excluded=self.search.excluded).value

    def _hemi_line(self, side: str, hz: float | None) -> str:
        title = "Left" if side == "left" else "Right"
        value = "—" if hz is None else f"{hz:.2f}"
        if self.affected.get() == side:
            return f"{title}  {value}   affected"
        return f"{title}  {value}"

    def _refresh_labels(self) -> None:
        self.left_hemi.config(text=self._hemi_line("left", self.left_hz))
        self.right_hemi.config(text=self._hemi_line("right", self.right_hz))

    def _show(self) -> None:
        """Redraw the plot and the check text."""
        if self.freqs is None or self.curve is None:
            return
        draw(
            self.ax,
            self.freqs,
            self.curve,
            self.result,
            self.left_psd,
            self.right_psd,
            accepted=self.accepted,
            excluded=self.search.excluded,
            rejected=self.last_rejected,
        )
        self.canvas.draw_idle()
        has_peak = self.result is not None and self.result.value is not None
        self._set_review_enabled(has_peak)
        if has_peak:
            self.iaf_label.config(
                text=f"{self.result.value:.2f}",
                foreground=ACCEPTED if self.accepted else "#0f172a",
            )
        else:
            self.iaf_label.config(text="—", foreground="#0f172a")
        verdict, ok = self._qc_parts()
        self.verdict.config(text=verdict, foreground=OK if ok and has_peak else WARN)
        self.left_hemi.config(text=self._hemi_line("left", self.left_hz))
        self.right_hemi.config(text=self._hemi_line("right", self.right_hz))

    def _row(self, status: str) -> dict:
        left = self.left_hz
        right = self.right_hz
        iaf = None if self.result is None or self.result.value is None else round(self.result.value, 3)
        ratio = None if self.result is None or self.result.peak_ratio is None else round(self.result.peak_ratio, 2)
        diff = self._split_half()
        verdict, _ok = self._qc_parts()
        names = list(self.raw.ch_names) if self.raw is not None else []
        return {
            "file": self.file_path,
            "participant": self.participant.get(),
            "session": self.session.get(),
            "condition": self.condition.get(),
            "method": self.method.get(),
            "iaf": iaf,
            "channels": ", ".join(self.selected_channels()),
            "peak": None if self.result is None or self.result.peak is None else round(self.result.peak, 3),
            "peak_ratio": ratio,
            "split_half_hz": None if diff is None else round(diff, 3),
            "n_windows": n_windows(self.raw) if self.raw is not None else 0,
            "left_occipital_iaf": None if left is None else round(left, 3),
            "left_channels": ", ".join(occipital_channels(names, "left")),
            "right_occipital_iaf": None if right is None else round(right, 3),
            "right_channels": ", ".join(occipital_channels(names, "right")),
            "affected": self.affected.get(),
            "status": status,
            "qc": verdict,
        }

    def export(self) -> None:
        """Write the plot, a JSON of the current IAF, and a CSV of accepted rows."""
        folder = filedialog.askdirectory(parent=self.root, title="Export folder")
        if not folder:
            return
        out = Path(folder)
        if self._group and self.rows:
            name = Path(self.folder_path).name or "participants"
            self.canvas.figure.savefig(out / f"{name}_group.png", dpi=150)
            payload = {"mean": self.rows[0], "participants": self.rows[1:]}
            (out / f"{name}_group.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            rows = self.rows
            csv_path = out / f"{name}_participants.csv"
        else:
            name = (self.info.get("display") or "iaf").replace(" / ", "_").replace("/", "_")
            self.canvas.figure.savefig(out / f"{name}_iaf.png", dpi=150)
            current = self._row("current")
            (out / f"{name}_iaf.json").write_text(json.dumps(current, indent=2), encoding="utf-8")
            rows = self.rows or [current]
            csv_path = out / "iaf_sessions.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        self._status("Saved")

    def show_help(self) -> None:
        """Open the short guide. The language switch is at the top of that window."""
        if self._help is not None and self._help.winfo_exists():
            self._help.lift()
            return
        win = tk.Toplevel(self.root)
        win.geometry("520x620")
        win.minsize(420, 480)
        win.configure(background=PAGE)
        self._help = win

        bar = ttk.Frame(win, padding=(16, 12, 16, 0))
        bar.pack(fill="x")
        self._help_heading = ttk.Label(bar, text="", style="HelpTitle.TLabel")
        self._help_heading.pack(side="left")
        switch = ttk.Frame(bar)
        switch.pack(side="right")
        self._lang_en = ttk.Button(switch, text="English", command=lambda: self._set_help_lang("en"))
        self._lang_en.pack(side="left")
        self._lang_pt = ttk.Button(switch, text="Português", command=lambda: self._set_help_lang("pt"))
        self._lang_pt.pack(side="left", padx=(6, 0))

        card = tk.Frame(win, bg=CARD, highlightbackground="#e6e8ec", highlightthickness=1)
        card.pack(fill="both", expand=True, padx=16, pady=12)
        body = tk.Text(
            card,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            bg=CARD,
            fg="#0f172a",
            padx=16,
            pady=14,
            font=("TkDefaultFont", 13),
            cursor="arrow",
        )
        scroll = ttk.Scrollbar(card, command=body.yview)
        body.configure(yscrollcommand=scroll.set)
        body.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        body.tag_configure("h", font=("TkDefaultFont", 15, "bold"), spacing1=8, spacing3=6)
        body.tag_configure("p", spacing3=8)
        body.tag_configure("q", font=("TkDefaultFont", 13, "bold"), spacing1=8, spacing3=2)
        body.tag_configure("a", foreground=MUTED, spacing3=4)
        self._help_text = body
        self._set_help_lang(self._help_lang)

    def _set_help_lang(self, lang: str) -> None:
        self._help_lang = lang
        guide = GUIDE[lang]
        if self._help is not None and self._help.winfo_exists():
            self._help.title(guide["title"])
        self._help_heading.config(text=guide["title"])
        for code, button in (("en", self._lang_en), ("pt", self._lang_pt)):
            button.configure(style="Primary.TButton" if code == lang else "TButton")
        text = self._help_text
        text.configure(state="normal")
        text.delete("1.0", "end")
        for kind, paragraph in guide["blocks"]:
            text.insert("end", paragraph + "\n", kind)
        text.configure(state="disabled")
        text.yview_moveto(0)


def main() -> None:
    """Start the window. Optional argument: EEG file or folder."""
    path = sys.argv[1] if len(sys.argv) > 1 else None
    App(path).root.mainloop()


if __name__ == "__main__":
    main()
