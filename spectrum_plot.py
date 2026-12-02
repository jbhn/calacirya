"""Wykres kolejnych pomiarów widmowych."""

import csv
import locale
import math
import tkinter as tk
from itertools import groupby
from pathlib import Path
from tkinter import ttk

from eye_one import AMBIENT, MODE_NAMES, WAVELENGTHS


TRACE_COLORS = ("#0072b2", "#d55e00", "#009e73", "#a945a0", "#8a6700", "#253553")
CMF_STYLES = (("x̄", "#bc8989"), ("ȳ", "#78a386"), ("z̄", "#888fbd"))
CMF_DISPLAY_MAX = 2.25


def load_cmf(filename):
    path = Path(__file__).with_name("cie") / filename
    with path.open(newline="", encoding="ascii") as source:
        return tuple(
            (int(row[0]), *(float(value) if value != "NaN" else 0.0 for value in row[1:]))
            for row in csv.reader(source)
            if row
        )


class SpectrumPlot(ttk.LabelFrame):
    def __init__(self, parent, mode, observer):
        super().__init__(parent, text="Wykres widma", padding=(8, 6))
        self.mode = mode
        self.observer = observer
        self.value_label = "Wartość SDK"
        self.cmf = {
            "2°": load_cmf("CIE_xyz_1931_2deg.csv"),
            "10°": load_cmf("CIE_xyz_1964_10deg.csv"),
        }
        self.traces = {mode: [] for mode in MODE_NAMES}

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 4))
        self.summary = ttk.Label(toolbar)
        self.summary.pack(side="left")
        self.clear_button = ttk.Button(toolbar, text="Wyczyść wykres", command=self.clear)
        self.clear_button.pack(side="right")
        self.log_scale = tk.BooleanVar(self, value=False)
        self.log_toggle = ttk.Checkbutton(
            toolbar, text="Skala logarytmiczna Y", variable=self.log_scale, command=self.redraw
        )

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        legend_panel = ttk.Frame(body)
        legend_panel.pack(side="right", fill="y", padx=(8, 0))
        self.legend = ttk.Treeview(
            legend_panel, columns=("lab", "settings"), selectmode="none", height=1
        )
        for column, heading, width in (
            ("#0", "Linia", 42),
            ("lab", "L*;a*;b*", 86),
            ("settings", "Obs., iluminant", 102),
        ):
            self.legend.heading(column, text=heading)
            self.legend.column(column, width=width, stretch=False)
        self.legend.pack(side="left", fill="y")
        scroll = ttk.Scrollbar(legend_panel, orient="vertical", command=self.legend.yview)
        scroll.pack(side="right", fill="y")
        self.legend.configure(yscrollcommand=scroll.set)
        self.swatches = {}

        self.canvas = tk.Canvas(body, height=245, background="white", highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", self.redraw)
        self.show_context(mode, observer)

    def show_context(self, mode, observer):
        self.mode = mode
        self.observer = observer
        if mode == AMBIENT:
            self.log_toggle.pack(side="right", padx=(0, 8))
        else:
            self.log_toggle.pack_forget()
        self.refresh_legend()
        self.redraw()

    def add_trace(self, mode, spectrum, color, lab, observer, illuminant):
        trace = (spectrum, color, lab, observer, illuminant)
        self.traces[mode].append(trace)
        if mode == self.mode:
            self.add_legend_row(trace)
        self.redraw()

    def clear(self):
        self.traces[self.mode].clear()
        self.refresh_legend()
        self.redraw()

    def refresh_legend(self):
        self.legend.delete(*self.legend.get_children())
        for trace in self.traces[self.mode]:
            self.add_legend_row(trace)

    def add_legend_row(self, trace):
        _, color, lab, observer, illuminant = trace
        if color not in self.swatches:
            swatch = tk.PhotoImage(master=self, width=16, height=3)
            swatch.put(color, to=(0, 0, 16, 3))
            self.swatches[color] = swatch
        values = (
            "—" if lab is None or not all(map(math.isfinite, lab))
            else ";".join(str(round(value)) for value in lab)
        )
        self.legend.insert(
            "", "end", image=self.swatches[color], values=(values, f"{observer}, {illuminant}")
        )

    def redraw(self, _event=None):
        traces = [(spectrum, color) for spectrum, color, *_ in self.traces[self.mode]]
        logarithmic = self.mode == AMBIENT and self.log_scale.get()
        if logarithmic:
            traces = [
                (
                    tuple(
                        math.log10(value) if value > 0 and math.isfinite(value) else None
                        for value in trace
                    ),
                    color,
                )
                for trace, color in traces
            ]
        summary = f"{MODE_NAMES[self.mode]} • pomiary: {len(traces)}"
        self.summary.configure(text=summary)
        self.clear_button.configure(state="normal" if traces else "disabled")

        canvas = self.canvas
        canvas.delete("all")
        left, top = 84, 25
        right, bottom = canvas.winfo_width() - 60, canvas.winfo_height() - 41
        if right <= left or bottom <= top:
            return

        if logarithmic:
            values = [value for trace, _ in traces for value in trace if value is not None]
            low = math.floor(min(values, default=0))
            high = max(low + 1, math.ceil(max(values, default=1)))
            step = math.ceil((high - low) / 5)
            high = low + step * math.ceil((high - low) / step)
            ticks = range(low, high + 1, step)
        else:
            low = min(0, min((min(trace) for trace, _ in traces), default=0))
            high = max(0, max((max(trace) for trace, _ in traces), default=1))
            if high == low:
                high = 1
            ticks = [low + (high - low) * tick / 4 for tick in range(5)]

        wavelength_min, wavelength_max = WAVELENGTHS[0], WAVELENGTHS[-1]

        def x_pixel(wavelength):
            ratio = (wavelength - wavelength_min) / (wavelength_max - wavelength_min)
            return left + ratio * (right - left)

        def y_pixel(value):
            return bottom - (value - low) / (high - low) * (bottom - top)

        grid, ink = "#dce2e8", "#304050"
        for wavelength in (380, 430, 480, 530, 580, 630, 680, 730):
            x = x_pixel(wavelength)
            canvas.create_line(x, top, x, bottom, fill=grid)
            canvas.create_text(x, bottom + 12, text=str(wavelength), fill=ink)

        for value in ticks:
            y = y_pixel(value)
            canvas.create_line(left, y, right, y, fill=grid)
            label = f"1e{value:+d}" if logarithmic else locale.format_string("%.4g", value)
            canvas.create_text(left - 8, y, text=label, anchor="e", fill=ink)

        canvas.create_line(left, top, left, bottom, right, bottom, fill=ink)
        canvas.create_text(left, 10, text=self.value_label, anchor="w", fill=ink)
        canvas.create_text(
            (left + right) / 2, bottom + 30, text="Długość fali [nm]", fill=ink
        )

        self.draw_cmf(x_pixel, left, top, right, bottom, ink)

        for trace, color in traces:
            samples = zip(WAVELENGTHS, trace)
            for valid, segment in groupby(samples, key=lambda sample: sample[1] is not None):
                if valid:
                    coordinates = [
                        (x_pixel(wavelength), y_pixel(value)) for wavelength, value in segment
                    ]
                    if len(coordinates) == 1:
                        x, y = coordinates[0]
                        canvas.create_oval(
                            x - 2, y - 2, x + 2, y + 2, fill=color, outline="", tags=("spectrum",)
                        )
                    else:
                        canvas.create_line(*coordinates, fill=color, width=2, tags=("spectrum",))

    def draw_cmf(self, x_pixel, left, top, right, bottom, ink):
        canvas = self.canvas

        def y_pixel(value):
            return bottom - value / CMF_DISPLAY_MAX * (bottom - top)

        canvas.create_line(right, top, right, bottom, fill="#818995")
        canvas.create_text(right, 10, text=f"Składowe CIE {self.observer}", anchor="e", fill=ink)
        for value in (0, 0.5, 1, 1.5, 2):
            y = y_pixel(value)
            canvas.create_line(right, y, right + 4, y, fill="#818995")
            canvas.create_text(
                right + 8, y, text=locale.format_string("%g", value), anchor="w", fill=ink
            )

        samples = [
            row for row in self.cmf[self.observer]
            if WAVELENGTHS[0] <= row[0] <= WAVELENGTHS[-1]
        ]
        for column, (label, color) in enumerate(CMF_STYLES, start=1):
            coordinates = [(x_pixel(row[0]), y_pixel(row[column])) for row in samples]
            canvas.create_line(*coordinates, fill=color, width=1, dash=(4, 3), tags=("cmf",))
            legend_x = (left + right) / 2 + (column - 2) * 55 - 18
            canvas.create_line(legend_x, 10, legend_x + 21, 10, fill=color, dash=(4, 3))
            canvas.create_text(legend_x + 25, 10, text=label, anchor="w", fill=ink)
