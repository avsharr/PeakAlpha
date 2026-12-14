"""Interactive window for IAF detection, hemisphere checks, and session export."""

import csv
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
from scipy.io import savemat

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
    channel_spectra,
    list_eeg,
    load_eeg,
    n_windows,
    occipital_channels,
    recording_names,
    spectrum,
)
from iaf.plot import ACCEPTED, IAF_COLOR, LEFT, RIGHT, SELECTED, draw, draw_named, series_color

# macOS Tk crashes if several extensions sit in one string, or if you pass "*.*".
OPEN_TYPES = [
    ("EEGLAB SET", ".set"),
    ("BrainVision", ".vhdr"),
    ("EDF", ".edf"),
    ("BDF", ".bdf"),
    ("FIF", ".fif"),
    ("All files", "*"),
]
WHOLE_FOLDER = "Group statistics"
PAGE = "#f4f6f8"
CARD = "#ffffff"
MUTED = "#475569"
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
        self._people: list[dict] = []
        self._mean_item = ""
        self._channel_curves: dict[str, np.ndarray] = {}
        self._channel_names: list[str] = []
        self._chosen: set[str] = set()
        self._line_channels: list[str] = []
        self.channel_view = tk.StringVar(value="together")
        self._hover_lines: list = []
        self._hover_note = None
        self._hover_active = None
        self.override_peak: float | None = None
        self.accepted = False
        self._hold_table = False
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
        ttk.Button(top, text="Save", command=self.save_data).pack(side="right", padx=(0, 6))
        self.help_mark = tk.Canvas(top, width=28, height=28, bg=PAGE, highlightthickness=0, cursor="hand2")
        self.help_mark.pack(side="right", padx=(0, 10))
        self._help_dot = self.help_mark.create_oval(2, 2, 26, 26, fill=SELECTED, outline=SELECTED)
        self.help_mark.create_text(14, 14, text="?", fill="white", font=("TkDefaultFont", 14, "bold"))
        self.help_mark.bind("<Button-1>", lambda _e: self.show_help())
        self.help_mark.bind("<Enter>", lambda _e: self.help_mark.itemconfigure(self._help_dot, fill="#16324f"))
        self.help_mark.bind("<Leave>", lambda _e: self.help_mark.itemconfigure(self._help_dot, fill=SELECTED))

        meta = ttk.Frame(self.root, padding=(16, 10, 16, 12))
        meta.pack(fill="x")
        self._who_label = ttk.Label(meta, text="Participant", style="PageMuted.TLabel")
        self._who_label.pack(side="left")
        self.participant = ttk.Entry(meta, width=28)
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
        ttk.Radiobutton(meta, text="Peak", variable=self.method, value="peak", command=self._on_method).pack(side="left")
        ttk.Radiobutton(
            meta, text="CoG", variable=self.method, value="cog", command=self._on_method
        ).pack(side="left", padx=(8, 0))

        body = ttk.Frame(self.root, padding=(16, 0, 16, 8))
        body.pack(fill="both", expand=True)

        shell = tk.Frame(body, bg=CARD, highlightbackground="#e6e8ec", highlightthickness=1)
        shell.pack(side="left", fill="y")
        left = ttk.Frame(shell, style="Card.TFrame", padding=(16, 16, 16, 14))
        left.pack(fill="both", expand=True)

        ttk.Label(left, text="IAF", style="Caption.TLabel").pack(anchor="w")
        self.iaf_label = ttk.Label(left, text="—", style="IAF.TLabel", cursor="hand2")
        self.iaf_label.pack(anchor="w", pady=(0, 12))
        self.iaf_label.bind("<Button-1>", self._iaf_menu)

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

        self._channels_title = ttk.Label(left, text="Channels", style="Section.TLabel", cursor="hand2")
        self._channels_title.pack(anchor="w", pady=(16, 0))
        self._channels_title.bind("<Button-1>", self._channels_menu)
        ttk.Label(left, text="Click + to add, − to remove", style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        ch = ttk.Frame(left, style="Card.TFrame")
        ch.pack(fill="x")
        self._channel_canvas = tk.Canvas(ch, bg=CARD, height=168, width=210, highlightthickness=0)
        ch_bar = ttk.Scrollbar(ch, command=self._channel_canvas.yview)
        self._channel_canvas.configure(yscrollcommand=ch_bar.set)
        ch_bar.pack(side="right", fill="y")
        self._channel_canvas.pack(side="left", fill="both", expand=True)
        self._channel_body = ttk.Frame(self._channel_canvas, style="Card.TFrame")
        self._channel_window = self._channel_canvas.create_window((0, 0), window=self._channel_body, anchor="nw")
        self._channel_body.bind("<Configure>", lambda _e: self._channel_canvas.configure(
            scrollregion=self._channel_canvas.bbox("all")
        ))
        self._channel_canvas.bind(
            "<Configure>", lambda e: self._channel_canvas.itemconfigure(self._channel_window, width=e.width)
        )
        view = ttk.Frame(left, style="Card.TFrame")
        view.pack(fill="x", pady=(8, 0))
        ttk.Radiobutton(
            view, text="Together", style="Card.TRadiobutton",
            variable=self.channel_view, value="together", command=self._on_view,
        ).pack(side="left")
        ttk.Radiobutton(
            view, text="Each channel", style="Card.TRadiobutton",
            variable=self.channel_view, value="each", command=self._on_view,
        ).pack(side="left", padx=(10, 0))
        ttk.Button(left, text="Occipital", command=self.select_occipital).pack(fill="x", pady=(8, 0))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        plot_row = tk.Frame(right, bg=PAGE)
        plot_row.pack(fill="both", expand=True)
        plot_shell = tk.Frame(plot_row, bg=CARD, highlightbackground="#e6e8ec", highlightthickness=1)
        plot_shell.pack(side="left", fill="both", expand=True)
        fig = Figure(figsize=(7.2, 4.2), dpi=100, facecolor="white")
        self.ax = fig.add_subplot(111)
        fig.subplots_adjust(left=0.08, right=0.98, top=0.96, bottom=0.13)
        self.canvas = FigureCanvasTkAgg(fig, master=plot_shell)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas.mpl_connect("button_press_event", self.on_click)
        self.canvas.mpl_connect("motion_notify_event", self._hover)
        self.canvas.mpl_connect("axes_leave_event", lambda _e: self._clear_hover())
        self._build_legend(plot_row)

        self.table = ttk.Treeview(
            right,
            height=4,
            columns=("participant", "session", "condition", "iaf", "channels"),
            show="headings",
        )
        self.table.tag_configure("out", foreground="#94a3b8")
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
        self.table.bind("<Button-1>", self._table_menu)
        self.table.bind("<Double-1>", self._open_table_row)

        self.status = ttk.Label(self.root, text="", style="PageMuted.TLabel", padding=(16, 14))
        self.status.pack(fill="x", side="bottom")
        self._set_review_enabled(False)

    def _field(self, parent: ttk.Frame, text: str) -> None:
        ttk.Label(parent, text=text, style="PageMuted.TLabel").pack(side="left")

    def _build_legend(self, parent: tk.Frame) -> None:
        """Colour key beside the plot. Group rows get Remove and Restore."""
        shell = tk.Frame(parent, bg=CARD, width=248, highlightbackground="#e6e8ec", highlightthickness=1)
        shell.pack(side="right", fill="y", padx=(8, 0))
        shell.pack_propagate(False)
        ttk.Label(shell, text="Lines", style="Section.TLabel").pack(anchor="w", padx=12, pady=(12, 2))
        ttk.Label(shell, text="Click a line", style="Muted.TLabel").pack(
            anchor="w", padx=12, pady=(0, 8)
        )
        self._legend_canvas = tk.Canvas(shell, bg=CARD, highlightthickness=0, width=230)
        bar = ttk.Scrollbar(shell, command=self._legend_canvas.yview)
        self._legend_canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self._legend_canvas.pack(side="left", fill="both", expand=True)
        self._legend_body = ttk.Frame(self._legend_canvas, style="Card.TFrame")
        self._legend_window = self._legend_canvas.create_window((0, 0), window=self._legend_body, anchor="nw")
        self._legend_body.bind("<Configure>", self._legend_scroll)
        self._legend_canvas.bind("<Configure>", self._legend_width)

    def _legend_scroll(self, _event=None) -> None:
        self._legend_canvas.configure(scrollregion=self._legend_canvas.bbox("all"))

    def _legend_width(self, event) -> None:
        self._legend_canvas.itemconfigure(self._legend_window, width=event.width)

    def _swatch(self, color: str) -> str:
        """A pale version of a line colour, used after a person is removed."""
        red = int(color[1:3], 16)
        green = int(color[3:5], 16)
        blue = int(color[5:7], 16)
        mix = lambda channel: int(channel * 0.35 + 255 * 0.65)
        return f"#{mix(red):02x}{mix(green):02x}{mix(blue):02x}"

    def _line_color(self, name: str, on: bool) -> str:
        """Stable colour for a channel. A removed channel keeps the colour, paler."""
        index = self._line_channels.index(name) if name in self._line_channels else 0
        color = series_color(index)
        return color if on else self._swatch(color)

    def _table_values(self, row: dict) -> tuple:
        return (row["participant"], row["session"], row["condition"], row["iaf"], row["channels"])

    def _on_view(self) -> None:
        """Redraw one recording as a mean or as separate channels."""
        if self._group:
            self._fill_group_table()
            return
        if self.raw is None:
            return
        self.recompute()

    def _on_method(self) -> None:
        """Peak or CoG. A group run keeps the same participants and updates the mean."""
        if self._group:
            self._paint_group()
            return
        self.recompute()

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
        self._can_review = enabled
        state = "normal" if enabled else "disabled"
        for button in (self.lower_btn, self.higher_btn, self.reject_btn):
            button.config(state=state)
        self.accept_btn.config(state="normal" if enabled and not self._group else "disabled")

    def _menu(self, event, items: list[tuple[str, object]]) -> None:
        """Native menu at the click. Empty labels are separators."""
        menu = tk.Menu(self.root, tearoff=0)
        for label, command in items:
            if not label:
                menu.add_separator()
            else:
                menu.add_command(label=label, command=command)
        menu.tk_popup(event.x_root, event.y_root)

    def _iaf_menu(self, event) -> None:
        """Find, move, reject, or keep the large number."""
        items: list[tuple[str, object]] = [
            ("Find IAF", lambda: self.find_iaf(False)),
            ("Lower", self.feedback_left),
            ("Higher", self.feedback_right),
            ("Reject", self.feedback_reject),
        ]
        if not self._group:
            items.append(("", None))
            items.append(("Accept", self.confirm))
        self._menu(event, items)

    def _channels_menu(self, event) -> None:
        self._menu(event, [("Occipital", self.select_occipital)])

    def _table_menu(self, event) -> None:
        """Open, remove, or restore the row under the pointer."""
        item = self.table.identify_row(event.y)
        if not item:
            return
        self.table.selection_set(item)
        person = next(
            (p for p in self._people if item == p.get("item") or item in p.get("items", [])),
            None,
        )
        items: list[tuple[str, object]] = []
        path = self._table_paths.get(item, "")
        if path:
            items.append(("Open", lambda p=path: self.open_path(p)))
        if person is not None:
            if person["excluded"]:
                items.append(("Restore", lambda p=person: self._set_person(p, False)))
            else:
                items.append(("Remove", lambda p=person: self._set_person(p, True)))
        if items:
            self._menu(event, items)

    def _pick(self, kind: str, title: str) -> str:
        """Open a file or a folder.

        Windows and Linux use the system dialog. On this Mac that dialog's
        system service exits immediately, so Tk shows the file list instead.
        """
        start = self.folder_path or str(Path.home())
        if sys.platform != "darwin":
            if kind == "folder":
                return filedialog.askdirectory(parent=self.root, title=title, initialdir=start) or ""
            types = [
                (name, "*.*" if pattern == "*" else f"*{pattern}" if pattern.startswith(".") else pattern)
                for name, pattern in OPEN_TYPES
            ]
            return filedialog.askopenfilename(
                parent=self.root, title=title, initialdir=start, filetypes=types
            ) or ""
        types = [
            (name, "*" if pattern == "*" else f"*{pattern}" if pattern.startswith(".") else pattern)
            for name, pattern in OPEN_TYPES
        ]
        try:
            if kind == "folder":
                chosen = self.root.tk.call(
                    "::tk::dialog::file::chooseDir::",
                    "-title", title, "-initialdir", start, "-parent", self.root, "-mustexist", True,
                )
            else:
                chosen = self.root.tk.call(
                    "::tk::dialog::file::", "open",
                    "-title", title, "-initialdir", start, "-parent", self.root, "-filetypes", types,
                )
        except tk.TclError:
            return ""
        # tk.call returns a Tcl object. Path and MNE only accept a real string,
        # so a click closed the dialog and then the file was never loaded.
        if isinstance(chosen, (tuple, list)):
            chosen = chosen[0] if chosen else ""
        return str(chosen) if chosen else ""

    def choose_file(self) -> None:
        """Open one EEG file."""
        path = self._pick("file", "EEG file")
        if path:
            self.folder_path = str(Path(path).parent)
            files = list_eeg(self.folder_path) or [path]
            self.recording_paths = files
            self._set_file_choices(files, selected=path)
            self.open_path(path)

    def choose_folder(self) -> None:
        """Open a folder of recordings (one participant, several sessions)."""
        folder = self._pick("folder", "EEG folder")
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

    def _set_person(self, person: dict, excluded: bool) -> None:
        """Drop a participant from the graph and the save, or put them back."""
        if excluded:
            sure = messagebox.askyesno(
                "Remove participant",
                f"Remove {person['participant']} from the graph and the saved table?",
                parent=self.root,
            )
            if not sure:
                return
        person["excluded"] = excluded
        person["row"]["excluded"] = excluded
        for item in person.get("items") or ([person["item"]] if person.get("item") else []):
            self.table.item(item, tags=("out",) if excluded else ())
        self._clear_edit()
        self.search.reset()
        self._paint_group()

    def analyze_all(self) -> None:
        """IAF for every recording in the folder, then the mean across participants."""
        folder = self.folder_path or (str(Path(self.file_path).parent) if self.file_path else "")
        files = list_eeg(folder) if folder else []
        if not files:
            self._status("Open a folder")
            return
        self.folder_path = folder
        self.recording_paths = files
        self._people = []
        condition = self.condition.get()
        method = self.method.get()
        rows = []
        freqs = None
        for index, path in enumerate(files, start=1):
            self._status(f"{index}/{len(files)}")
            self.root.update_idletasks()
            raw_full = load_eeg(path)
            raw = cut_condition(raw_full, condition)
            info = recording_names(path, folder)
            names = list(raw.ch_names)
            if not self._channel_names:
                self.raw_full = raw_full
                self._fill_channels()
            wanted = self.selected_channels()
            channels = [name for name in wanted if name in names]
            if not channels:
                continue
            file_freqs, by_channel = channel_spectra(raw, channels)
            curve = np.mean(list(by_channel.values()), axis=0)
            if freqs is None:
                freqs = file_freqs
            result = detect_iaf(file_freqs, curve, method)
            left_names = occipital_channels(names, "left")
            right_names = occipital_channels(names, "right")
            left_hz = right_hz = None
            left_freqs = left_curve = right_freqs = right_curve = None
            if left_names:
                left_freqs, left_curve = spectrum(raw, left_names)
                left_hz = detect_iaf(left_freqs, left_curve, method).value
            if right_names:
                right_freqs, right_curve = spectrum(raw, right_names)
                right_hz = detect_iaf(right_freqs, right_curve, method).value
            ratio = None if result.peak_ratio is None else round(result.peak_ratio, 2)
            row = {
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
                "excluded": False,
            }
            rows.append(row)
            self._people.append({
                "participant": info["participant"],
                "freqs": file_freqs,
                "curve": curve,
                "by_channel": by_channel,
                "left": left_curve,
                "left_freqs": left_freqs,
                "right": right_curve,
                "right_freqs": right_freqs,
                "row": row,
                "excluded": False,
                "item": "",
            })
        if freqs is None or not self._people:
            self._status("No EEG files")
            return
        self.freqs = freqs
        for index, person in enumerate(self._people):
            person["curve"] = self._align(freqs, person["freqs"], person["curve"])
            person["left"] = self._align(freqs, person["left_freqs"], person["left"])
            person["right"] = self._align(freqs, person["right_freqs"], person["right"])
            person["by_channel"] = {
                name: self._align(freqs, person["freqs"], curve)
                for name, curve in person.get("by_channel", {}).items()
            }
            person["color"] = series_color(index)
        self.accepted = False
        self.override_peak = None
        self.last_rejected = None
        self._group = True
        mean_row = {
            "file": folder,
            "participant": "Group statistics",
            "session": "",
            "condition": condition,
            "method": method,
            "iaf": None,
            "channels": "mean",
            "peak": None,
            "peak_ratio": None,
            "split_half_hz": None,
            "n_windows": sum(row["n_windows"] for row in rows),
            "left_occipital_iaf": None,
            "left_channels": "",
            "right_occipital_iaf": None,
            "right_channels": "",
            "affected": self.affected.get(),
            "status": "group",
            "excluded": False,
        }
        self.rows = [mean_row, *rows]
        self._fill_group_table()
        self._paint_group()
        self._set_file_choices(files, selected=None)
        self.file_label.config(text=Path(folder).name)
        self.root.title(f"IAF — {Path(folder).name}")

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
        self._sync_identity()
        self._fill_channels()
        self.apply_condition()

    def _fill_channels(self) -> None:
        """List every channel. Occipital ones start in the calculation."""
        self._channel_names = list(self.raw_full.ch_names) if self.raw_full is not None else []
        self._line_channels = []
        self.select_occipital(compute=False)

    def select_occipital(self, compute: bool = True) -> None:
        """Use every occipital channel that exists in this recording."""
        names = self._channel_names
        if not names and self.raw_full is not None:
            names = list(self.raw_full.ch_names)
            self._channel_names = names
        chosen = occipital_channels(names) or names
        self._line_channels = []
        self._chosen = set(chosen)
        self._render_channels()
        if not compute:
            return
        self._clear_edit()
        self.search.reset()
        if self._group:
            self._refresh_group_curves()
        elif self.raw is not None:
            self.find_iaf(automatic=True)

    def selected_channels(self) -> list[str]:
        """Channels currently included in the plot, the table, and the IAF."""
        return [name for name in self._channel_names if name in self._chosen]

    def _toggle_channel(self, name: str) -> None:
        """Plus adds a channel. Minus takes it back out."""
        if name in self._chosen:
            self._chosen.discard(name)
        else:
            self._chosen.add(name)
        self._apply_channel_choice()

    def _apply_channel_choice(self) -> None:
        """Redraw after a channel is added, removed, or opened on its own."""
        self._render_channels()
        self._clear_edit()
        self.search.reset()
        if self._group:
            self._refresh_group_curves()
        elif self.raw is not None:
            self.find_iaf(automatic=True)

    def _set_channel(self, name: str, included: bool) -> None:
        """Remove a channel from the plot and the table, or put it back."""
        if included:
            self._chosen.add(name)
        else:
            if name in self._chosen and sum(channel in self._chosen for channel in self._line_channels) <= 1:
                self._status("Keep one channel")
                return
            self._chosen.discard(name)
        self._apply_channel_choice()

    def _only_channel(self, name: str) -> None:
        """Leave this channel on the plot and take the others out."""
        if name not in self._line_channels:
            self._line_channels.append(name)
        self._chosen = {name}
        self._apply_channel_choice()

    def _render_channels(self) -> None:
        """One row per channel, with a plus or a minus."""
        for child in self._channel_body.winfo_children():
            child.destroy()
        if not self._channel_names:
            ttk.Label(self._channel_body, text="Open a file", style="Muted.TLabel").pack(anchor="w", pady=4)
            return
        for name in self._channel_names:
            on = name in self._chosen
            row = tk.Frame(self._channel_body, bg=CARD, cursor="hand2")
            row.pack(fill="x", pady=1)
            mark = tk.Canvas(row, width=22, height=22, bg=CARD, highlightthickness=0, cursor="hand2")
            mark.create_oval(2, 2, 20, 20, fill="#dc2626" if on else "#16a34a", outline="")
            mark.create_text(11, 11, text="−" if on else "+", fill="white", font=("TkDefaultFont", 12, "bold"))
            mark.pack(side="left", padx=(0, 8), pady=2)
            fg = "#166534" if on and is_occipital(name) else ("#0f172a" if on else "#94a3b8")
            label = tk.Label(row, text=name, bg=CARD, fg=fg, font=("TkDefaultFont", 12), cursor="hand2")
            label.pack(side="left")
            for widget in (row, mark, label):
                widget.bind("<Button-1>", lambda _e, channel=name: self._toggle_channel(channel))

    def _sync_identity(self) -> None:
        """In a group run the participant field lists who is still included."""
        if self._group:
            self._who_label.config(text="Group statistics")
            self.table.heading("participant", text="Group statistics")
            ids = [person["participant"] for person in self._people if not person["excluded"]]
            self.participant.delete(0, "end")
            self.participant.insert(0, ", ".join(ids))
            if self.rows:
                self.rows[0]["participant"] = "Group statistics"
            return
        self._who_label.config(text="Participant")
        self.table.heading("participant", text="Participant")

    def apply_condition(self) -> None:
        """Cut eyes-closed / eyes-open / whole file, then find IAF."""
        self._clear_edit()
        self.search.reset()
        if self._group:
            self._refresh_group_curves()
            return
        if self.raw_full is None:
            return
        self.raw = cut_condition(self.raw_full, self.condition.get())
        self.recompute()
        self._announce(automatic=True)

    def find_iaf(self, automatic: bool = False) -> None:
        """New search in 7–14 Hz. A group uses the mean of people still included."""
        self._clear_edit()
        self.search.reset()
        if self._group:
            self._paint_group()
            self._announce(automatic)
            return
        if self.raw is None:
            return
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

    def _detect(self, freqs: np.ndarray, curve: np.ndarray, fallback: str = "none") -> IAF:
        """IAF on one curve, including a peak the user placed by hand."""
        search = self.search.range()
        excluded = list(self.search.excluded)
        if self.override_peak is not None:
            peak = float(self.override_peak)
            value = iaf_at(freqs, curve, peak, self.method.get())
            candidates = find_candidates(freqs, curve, search, excluded)
            return IAF(value, peak, candidates, peak_ratio(freqs, curve, peak), search)
        return detect_iaf(freqs, curve, self.method.get(), search, excluded, fallback=fallback)

    def recompute(self) -> None:
        """Compute PSD and IAF with the current search limits."""
        if self._group:
            self._paint_group()
            return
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
        self.freqs, self._channel_curves = channel_spectra(self.raw, channels)
        self.curve = np.mean(list(self._channel_curves.values()), axis=0)
        self.result = self._detect(self.freqs, self.curve, fallback)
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
        if hz is None or self.freqs is None or self.curve is None:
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
        if hz is None or self.freqs is None or self.curve is None:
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
        if event.inaxes is not self.ax or event.xdata is None or self.curve is None:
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

    def _align(self, freqs: np.ndarray, other, curve) -> np.ndarray | None:
        """Put one spectrum onto the shared frequency grid."""
        if other is None or curve is None:
            return None
        curve = np.asarray(curve, float)
        other = np.asarray(other, float)
        if len(other) == len(freqs) and np.allclose(other, freqs):
            return curve
        return np.interp(freqs, other, curve)

    def _fill_group_table(self) -> None:
        """Together: one row per person. Each channel: one row per person per channel."""
        if not self.rows:
            return
        for person in self._people:
            person["items"] = []
        each = self.channel_view.get() == "each"
        mean = self.rows[0]
        leading = [mean]
        if each and self.freqs is not None:
            names: list[str] = []
            for person in self._people:
                for name in person.get("by_channel", {}):
                    if name not in names:
                        names.append(name)
            included = [person for person in self._people if not person["excluded"]]
            for name in names:
                curves = [
                    person["by_channel"][name]
                    for person in included
                    if person.get("by_channel", {}).get(name) is not None
                ]
                if curves:
                    leading.append(self._group_channel_row(mean, name, np.mean(curves, axis=0)))
        body: list[tuple[dict, dict]] = []
        for person in self._people:
            if each and person.get("by_channel"):
                rows = [
                    self._person_channel_row(person, name, curve)
                    for name, curve in person["by_channel"].items()
                    if curve is not None
                ]
            else:
                rows = [person["row"]]
            for row in rows:
                body.append((person, row))
        self.rows = [*leading, *[row for _person, row in body]]
        self._table_paths = {}
        self.table.delete(*self.table.get_children())
        self._mean_item = ""
        for row in leading:
            item = self.table.insert("", "end", values=self._table_values(row))
            self._table_paths[item] = ""
            if row is mean:
                self._mean_item = item
        for person, row in body:
            item = self.table.insert(
                "", "end",
                values=self._table_values(row),
                tags=("out",) if person["excluded"] else (),
            )
            person.setdefault("items", []).append(item)
            self._table_paths[item] = row["file"]
        for person in self._people:
            person["item"] = person.get("items", [""])[0] if person.get("items") else ""

    def _paint_group(self) -> None:
        """Redraw the group from the participants who are still included."""
        if not self._group or self.freqs is None:
            return
        included = [person for person in self._people if not person["excluded"]]
        method = self.method.get()
        self._hover_note = None
        self._hover_active = None
        if included:
            mean = np.mean([person["curve"] for person in included], axis=0)
            group = self._detect(self.freqs, mean)
            lefts = [person["left"] for person in included if person["left"] is not None]
            rights = [person["right"] for person in included if person["right"] is not None]
            self.left_psd = np.mean(lefts, axis=0) if lefts else None
            self.right_psd = np.mean(rights, axis=0) if rights else None
            self.left_hz = None if self.left_psd is None else detect_iaf(self.freqs, self.left_psd, method).value
            self.right_hz = None if self.right_psd is None else detect_iaf(self.freqs, self.right_psd, method).value
            named = [(person["participant"], person["curve"], person["color"]) for person in included]
            self._hover_lines = draw_named(self.ax, self.freqs, named, mean, group)
        else:
            mean = None
            group = None
            self.left_psd = self.right_psd = None
            self.left_hz = self.right_hz = None
            self.ax.clear()
            self._hover_lines = []
        self.curve = mean
        self.result = group
        self._fill_legend(self._group_legend())
        self.canvas.draw_idle()
        row = self.rows[0]
        ratio = None if group is None or group.peak_ratio is None else round(group.peak_ratio, 2)
        row["iaf"] = None if group is None or group.value is None else round(group.value, 3)
        row["peak"] = None if group is None or group.peak is None else round(group.peak, 3)
        row["peak_ratio"] = ratio
        row["method"] = method
        row["left_occipital_iaf"] = None if self.left_hz is None else round(self.left_hz, 3)
        row["right_occipital_iaf"] = None if self.right_hz is None else round(self.right_hz, 3)
        row["n_windows"] = sum(person["row"]["n_windows"] for person in included)
        row["channels"] = ", ".join(self.selected_channels()) or "mean"
        row["participant"] = "Group statistics"
        self._sync_identity()
        self._fill_group_table()
        if row["iaf"] is not None:
            self.iaf_label.config(text=f"{row['iaf']:.2f}", foreground="#0f172a")
        else:
            self.iaf_label.config(text="—", foreground="#0f172a")
        self._set_review_enabled(row["iaf"] is not None)
        self.left_hemi.config(text=self._hemi_line("left", self.left_hz))
        self.right_hemi.config(text=self._hemi_line("right", self.right_hz))
        self._status(f"{len(included)} participants")

    def _group_legend(self) -> list[dict]:
        """One colour row per participant, then the mean and the IAF line."""
        rows = []
        for person in self._people:
            rows.append({
                "label": person["participant"],
                "color": self._swatch(person["color"]) if person["excluded"] else person["color"],
                "muted": person["excluded"],
                "person": person,
            })
        if any(not person["excluded"] for person in self._people):
            rows.append({"label": "Mean", "color": SELECTED, "muted": False, "person": None})
            if self.result is not None and self.result.value is not None:
                rows.append({"label": "IAF", "color": IAF_COLOR, "muted": False, "person": None})
        return rows

    def _fill_legend(self, rows: list[dict]) -> None:
        """Rebuild the colour list. A person can be removed and restored from here."""
        for child in self._legend_body.winfo_children():
            child.destroy()
        if not rows:
            ttk.Label(self._legend_body, text="No lines yet", style="Muted.TLabel").pack(
                anchor="w", padx=12, pady=4
            )
            return
        for row in rows:
            line = ttk.Frame(self._legend_body, style="Card.TFrame")
            line.pack(fill="x", padx=8, pady=3)
            tk.Label(line, text="    ", bg=row["color"], width=2).pack(side="left", padx=(4, 8), pady=4)
            ttk.Label(
                line,
                text=row["label"],
                style="Muted.TLabel" if row["muted"] else "Card.TLabel",
                cursor="hand2",
            ).pack(side="left")
            person = row.get("person")
            channel = row.get("channel")
            if person is None and not channel:
                continue
            ttk.Label(line, text="›", style="Muted.TLabel").pack(side="right", padx=(6, 8))
            line.configure(cursor="hand2")
            if channel:
                handler = lambda event, name=channel: self._channel_menu(event, name)
            else:
                handler = lambda event, who=person: self._person_menu(event, who)
            for widget in (line, *line.winfo_children()):
                widget.bind("<Button-1>", handler)

    def _channel_menu(self, event, name: str) -> None:
        """Remove, restore, or keep only the channel that was clicked."""
        if name in self._chosen:
            items: list[tuple[str, object]] = [("Remove", lambda n=name: self._set_channel(n, False))]
        else:
            items = [("Restore", lambda n=name: self._set_channel(n, True))]
        items.append(("Open only this channel", lambda n=name: self._only_channel(n)))
        self._menu(event, items)

    def _person_menu(self, event, person: dict) -> None:
        """Remove or restore the participant whose line was clicked."""
        if person["excluded"]:
            self._menu(event, [("Restore", lambda p=person: self._set_person(p, False))])
        else:
            self._menu(event, [("Remove", lambda p=person: self._set_person(p, True))])

    def _refresh_group_curves(self) -> None:
        """Rebuild every participant from the channels that are still included."""
        if not self._group or not self._people:
            return
        condition = self.condition.get()
        method = self.method.get()
        wanted = self.selected_channels()
        freqs = None
        for index, person in enumerate(self._people, start=1):
            self._status(f"{index}/{len(self._people)}")
            self.root.update_idletasks()
            raw = cut_condition(load_eeg(person["row"]["file"]), condition)
            names = list(raw.ch_names)
            channels = [name for name in wanted if name in names]
            if not channels:
                continue
            file_freqs, by_channel = channel_spectra(raw, channels)
            curve = np.mean(list(by_channel.values()), axis=0)
            person["by_channel"] = by_channel
            left_names = occipital_channels(names, "left")
            right_names = occipital_channels(names, "right")
            left_hz = right_hz = None
            left_freqs = left_curve = right_freqs = right_curve = None
            if left_names:
                left_freqs, left_curve = spectrum(raw, left_names)
                left_hz = detect_iaf(left_freqs, left_curve, method).value
            if right_names:
                right_freqs, right_curve = spectrum(raw, right_names)
                right_hz = detect_iaf(right_freqs, right_curve, method).value
            result = detect_iaf(file_freqs, curve, method)
            person["freqs"] = file_freqs
            person["curve"] = curve
            person["left"] = left_curve
            person["left_freqs"] = left_freqs
            person["right"] = right_curve
            person["right_freqs"] = right_freqs
            ratio = None if result.peak_ratio is None else round(result.peak_ratio, 2)
            row = person["row"]
            row["condition"] = condition
            row["method"] = method
            row["channels"] = ", ".join(channels)
            row["iaf"] = None if result.value is None else round(result.value, 3)
            row["peak"] = None if result.peak is None else round(result.peak, 3)
            row["peak_ratio"] = ratio
            row["n_windows"] = n_windows(raw)
            row["left_occipital_iaf"] = None if left_hz is None else round(left_hz, 3)
            row["right_occipital_iaf"] = None if right_hz is None else round(right_hz, 3)
            if freqs is None:
                freqs = file_freqs
        if freqs is None:
            self._status("Select a channel")
            return
        self.freqs = freqs
        for person in self._people:
            person["curve"] = self._align(freqs, person["freqs"], person["curve"])
            person["left"] = self._align(freqs, person["left_freqs"], person["left"])
            person["right"] = self._align(freqs, person["right_freqs"], person["right"])
            person["by_channel"] = {
                name: self._align(freqs, person["freqs"], curve)
                for name, curve in person.get("by_channel", {}).items()
            }
        self._paint_group()

    def _hover(self, event) -> None:
        """Thicken the line under the pointer and show its name."""
        if event.inaxes is not self.ax or not self._hover_lines or event.x is None:
            self._clear_hover()
            return
        best = None
        best_d = 14.0
        best_xy = None
        for line in self._hover_lines:
            xs, ys = line.get_data()
            disp = self.ax.transData.transform(np.column_stack([xs, ys]))
            dist = np.hypot(disp[:, 0] - event.x, disp[:, 1] - event.y)
            index = int(dist.argmin())
            if dist[index] < best_d:
                best_d = float(dist[index])
                best = line
                best_xy = (xs[index], ys[index])
        if best is None or best_xy is None:
            self._clear_hover()
            return
        if best is self._hover_active:
            return
        for line in self._hover_lines:
            line.set_linewidth(1.15)
            line.set_alpha(0.35)
        best.set_linewidth(2.8)
        best.set_alpha(1.0)
        best.set_zorder(5)
        self._hover_active = best
        if self._hover_note is not None:
            self._hover_note.remove()
        self._hover_note = self.ax.annotate(
            best.get_label(),
            xy=best_xy,
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
            color="#0f172a",
            bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "#e2e8f0"},
            zorder=6,
        )
        self.canvas.draw_idle()

    def _clear_hover(self) -> None:
        """Restore line weights. The frequency axis stays as it is."""
        if self._hover_active is None and self._hover_note is None:
            return
        for line in self._hover_lines:
            line.set_linewidth(1.5)
            line.set_alpha(1.0)
        if self._hover_note is not None:
            self._hover_note.remove()
            self._hover_note = None
        self._hover_active = None
        self.canvas.draw_idle()

    def confirm(self) -> None:
        """Keep this IAF in the session table."""
        if self._group or self.result is None or self.result.value is None:
            self._status("No peak")
            return
        self.accepted = True
        kept = False
        for row in self.rows:
            if row.get("status") == "current":
                row["status"] = "accepted"
                kept = True
        if not kept:
            self.rows.extend(self._stat_rows("accepted"))
            self._render_rows(self.rows)
        self._hold_table = True
        self._show()
        self._status("Saved")

    def _stat_rows(self, status: str) -> list[dict]:
        """Together is one row. Each channel is one row per channel, with its own IAF."""
        separate = self.channel_view.get() == "each" and len(self._channel_curves) > 1
        if not separate:
            return [self._row(status)]
        return [
            self._curve_row(status, name, curve)
            for name, curve in self._channel_curves.items()
        ]

    def _curve_row(self, status: str, channel: str, curve: np.ndarray) -> dict:
        """Statistics for one channel, not for the mean of the others."""
        result = detect_iaf(
            self.freqs, curve, self.method.get(), self.search.range(), list(self.search.excluded)
        )
        diff = self._split_half([channel])
        row = self._row(status)
        row["channels"] = channel
        row["iaf"] = None if result.value is None else round(result.value, 3)
        row["peak"] = None if result.peak is None else round(result.peak, 3)
        row["peak_ratio"] = None if result.peak_ratio is None else round(result.peak_ratio, 2)
        row["split_half_hz"] = None if diff is None else round(diff, 3)
        return row

    def _person_channel_row(self, person: dict, channel: str, curve: np.ndarray) -> dict:
        result = detect_iaf(self.freqs, curve, self.method.get())
        row = dict(person["row"])
        ratio = None if result.peak_ratio is None else round(result.peak_ratio, 2)
        row["channels"] = channel
        row["iaf"] = None if result.value is None else round(result.value, 3)
        row["peak"] = None if result.peak is None else round(result.peak, 3)
        row["peak_ratio"] = ratio
        row["excluded"] = person["excluded"]
        return row

    def _group_channel_row(self, mean: dict, channel: str, curve: np.ndarray) -> dict:
        result = detect_iaf(self.freqs, curve, self.method.get())
        row = dict(mean)
        ratio = None if result.peak_ratio is None else round(result.peak_ratio, 2)
        row["channels"] = channel
        row["iaf"] = None if result.value is None else round(result.value, 3)
        row["peak"] = None if result.peak is None else round(result.peak, 3)
        row["peak_ratio"] = ratio
        row["status"] = "group"
        row["excluded"] = False
        return row

    def _replace_current(self, rows: list[dict]) -> None:
        """Swap the live statistics. Accepted rows stay."""
        self.rows = [row for row in self.rows if row.get("status") != "current"]
        self.rows.extend(rows)
        self._render_rows(self.rows)

    def _render_rows(self, rows: list[dict]) -> None:
        self._table_paths = {}
        self.table.delete(*self.table.get_children())
        for row in rows:
            item = self.table.insert(
                "", "end",
                values=self._table_values(row),
                tags=("out",) if row.get("excluded") else (),
            )
            self._table_paths[item] = "" if row.get("status") == "group" else row.get("file", "")

    def _split_half(self, channels: list[str] | None = None) -> float | None:
        if self.raw is None:
            return None
        t0 = float(self.raw.times[0])
        t1 = float(self.raw.times[-1])
        if t1 - t0 < 2 * WIN_SEC:
            return None
        mid = 0.5 * (t0 + t1)
        channels = self.selected_channels() if channels is None else channels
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
        self._hover_note = None
        self._hover_active = None
        each = self.channel_view.get() == "each" and bool(self._channel_curves)
        iaf_color = ACCEPTED if self.accepted else IAF_COLOR
        if each:
            for name in self._channel_curves:
                if name not in self._line_channels:
                    self._line_channels.append(name)
            named = [
                (name, curve, self._line_color(name, True))
                for name, curve in self._channel_curves.items()
            ]
            self._hover_lines = draw_named(self.ax, self.freqs, named, self.curve, self.result)
            rows = [
                {
                    "label": name,
                    "color": self._line_color(name, name in self._chosen),
                    "muted": name not in self._chosen,
                    "person": None,
                    "channel": name,
                }
                for name in self._line_channels
            ]
            if len(self._channel_curves) > 1:
                rows.append({"label": "Mean", "color": SELECTED, "muted": False, "person": None})
        else:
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
            self._hover_lines = []
            rows = [{"label": "Selected", "color": SELECTED, "muted": False, "person": None}]
            if self.left_psd is not None:
                rows.append({"label": "Left", "color": LEFT, "muted": False, "person": None})
            if self.right_psd is not None:
                rows.append({"label": "Right", "color": RIGHT, "muted": False, "person": None})
        if self.result is not None and self.result.value is not None:
            rows.append({"label": "IAF", "color": iaf_color, "muted": False, "person": None})
        self._fill_legend(rows)
        self.canvas.draw_idle()
        if self._hold_table:
            self._hold_table = False
        elif not self._group:
            self._replace_current(self._stat_rows("current"))
        has_peak = self.result is not None and self.result.value is not None
        self._set_review_enabled(has_peak)
        if has_peak:
            self.iaf_label.config(
                text=f"{self.result.value:.2f}",
                foreground=ACCEPTED if self.accepted else "#0f172a",
            )
        else:
            self.iaf_label.config(text="—", foreground="#0f172a")
        self.left_hemi.config(text=self._hemi_line("left", self.left_hz))
        self.right_hemi.config(text=self._hemi_line("right", self.right_hz))

    def _row(self, status: str) -> dict:
        left = self.left_hz
        right = self.right_hz
        iaf = None if self.result is None or self.result.value is None else round(self.result.value, 3)
        ratio = None if self.result is None or self.result.peak_ratio is None else round(self.result.peak_ratio, 2)
        diff = self._split_half()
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
        }

    def _safe_name(self, name: str, used: set[str]) -> str:
        """A unique name that NumPy and MATLAB can store."""
        cleaned = "".join(ch if ch.isalnum() else "_" for ch in name).strip("_")
        if not cleaned or cleaned[0].isdigit():
            cleaned = "ch_" + cleaned
        key = cleaned
        number = 2
        while key in used:
            key = f"{cleaned}_{number}"
            number += 1
        used.add(key)
        return key

    def _series(self) -> dict[str, np.ndarray]:
        """Curves that belong in a saved file. Excluded participants are omitted."""
        used: set[str] = {"freqs", "iaf"}
        series: dict[str, np.ndarray] = {}
        if self._group:
            for person in self._people:
                if person["excluded"] or person["curve"] is None:
                    continue
                series[self._safe_name(person["participant"], used)] = person["curve"]
        elif self.channel_view.get() == "each":
            for name, curve in self._channel_curves.items():
                series[self._safe_name(name, used)] = curve
        if self.curve is not None:
            series[self._safe_name("mean", used)] = self.curve
        return series

    def _stem(self) -> str:
        if self._group:
            return Path(self.folder_path).name or "participants"
        return (self.info.get("display") or "iaf").replace(" / ", "_").replace("/", "_")

    def save_data(self) -> None:
        """Ask which formats to write. Several can be chosen at once."""
        if self.freqs is None or not self._series():
            self._status("No data")
            return
        win = tk.Toplevel(self.root)
        win.title("Save")
        win.transient(self.root)
        win.resizable(False, False)
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both")
        ttk.Label(frame, text="Save as", style="HelpTitle.TLabel").pack(anchor="w", pady=(0, 8))
        flags = {}
        for key, label in (
            ("npy", "NumPy array"),
            ("mat", "MATLAB .mat"),
            ("csv", "CSV"),
            ("png", "Image"),
        ):
            flags[key] = tk.BooleanVar(value=False)
            ttk.Checkbutton(frame, text=label, variable=flags[key]).pack(anchor="w", pady=2)

        def go() -> None:
            chosen = [key for key, var in flags.items() if var.get()]
            if not chosen:
                return
            win.destroy()
            self.root.update_idletasks()
            folder = self._pick("folder", "Save folder")
            if not folder:
                return
            self._write_formats(Path(folder), chosen)
            self._status("Saved")

        ttk.Button(frame, text="Save", style="Primary.TButton", command=go).pack(anchor="e", pady=(12, 0))

    def _write_formats(self, folder: Path, chosen: list[str]) -> None:
        """Write every selected format into ``folder``."""
        stem = self._stem()
        series = self._series()
        iaf = np.nan if self.result is None or self.result.value is None else float(self.result.value)
        if "npy" in chosen:
            np.savez(folder / f"{stem}_spectra.npz", freqs=self.freqs, iaf=iaf, **series)
        if "mat" in chosen:
            savemat(folder / f"{stem}_spectra.mat", {"freqs": np.asarray(self.freqs), "iaf": iaf, **series})
        if "png" in chosen:
            self.canvas.figure.savefig(folder / f"{stem}.png", dpi=150)
        if "csv" in chosen:
            with (folder / f"{stem}_spectra.csv").open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                names = list(series)
                writer.writerow(["Frequency_Hz", *names])
                for index, freq in enumerate(self.freqs):
                    writer.writerow([freq, *[series[name][index] for name in names]])
            rows = [row for row in self.rows if not row.get("excluded")] if self.rows else [self._row("current")]
            with (folder / f"{stem}.csv").open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)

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
