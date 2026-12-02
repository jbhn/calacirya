"""Kwadratowe wykresy pomiarów na płaszczyznach x–y oraz a*–b*."""

import locale
import math
import tkinter as tk
from tkinter import ttk

from eye_one import MODE_NAMES


def chromaticity(xyz):
    total = sum(xyz)
    if total <= 0 or min(xyz) < 0:
        return None
    return xyz[0] / total, xyz[1] / total


class ColorPlots(ttk.Frame):
    def __init__(self, parent, mode, observer, cmf):
        super().__init__(parent, padding=8)
        self.mode = mode
        self.observer = observer
        self.loci = {
            key: tuple(chromaticity(row[1:]) for row in samples)
            for key, samples in cmf.items()
        }
        self.points = {mode: [] for mode in MODE_NAMES}
        self.summary = ttk.Label(self)
        self.summary.grid(row=0, column=0, sticky="w", pady=(0, 5))
        self.clear_button = ttk.Button(self, text="Wyczyść punkty", command=self.clear)
        self.clear_button.grid(row=0, column=1, sticky="e", pady=(0, 5))
        self.detail = ttk.Label(self)
        self.detail.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.rowconfigure(2, weight=1)

        self.canvases = {}
        for column, (kind, title) in enumerate((
            ("xy", "Chromatyczność x–y"),
            ("ab", "Płaszczyzna a*–b*"),
        )):
            self.columnconfigure(column, weight=1, uniform="plot")
            ttk.Label(self, text=title).grid(row=1, column=column, pady=(0, 4))
            canvas = tk.Canvas(self, width=260, height=235, background="white", highlightthickness=0)
            canvas.grid(row=2, column=column, sticky="nsew", padx=4)
            canvas.bind("<Configure>", self.redraw)
            self.canvases[kind] = canvas

    def show_context(self, mode, observer):
        self.mode = mode
        self.observer = observer
        self.redraw()

    def add_measurement(self, mode, number, color, xy, lab, details):
        ab = lab[1:] if lab is not None and all(map(math.isfinite, lab[1:])) else None
        if xy is not None or ab is not None:
            self.points[mode].append((number, color, xy, ab, details))
            self.redraw()

    def clear(self):
        self.points[self.mode].clear()
        self.redraw()

    def redraw(self, _event=None):
        points = self.points[self.mode]
        self.summary.configure(text=f"{MODE_NAMES[self.mode]} • pomiary: {len(points)}")
        self.clear_button.configure(state="normal" if points else "disabled")
        self.detail.configure(text="Wskaż punkt, aby odczytać współrzędne.")
        ab_max = max((max(map(abs, point[3])) for point in points if point[3]), default=0)
        limit = max(100, 25 * math.ceil(ab_max / 25))
        self.draw_plane("xy", 0, 1, ("x", "y"), points)
        self.draw_plane("ab", -limit, limit, ("a*", "b*"), points)

    def draw_plane(self, kind, low, high, labels, points):
        canvas = self.canvases[kind]
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        size = min(width - 76, height - 52)
        if size <= 0:
            return
        left, top = (width - size + 22) / 2, (height - size - 18) / 2
        right, bottom = left + size, top + size
        scale = size / (high - low)

        def pixel(x, y):
            return left + (x - low) * scale, bottom - (y - low) * scale

        ink = "#304050"
        steps = 4 if kind == "ab" else 5
        for index in range(steps + 1):
            value = low + (high - low) * index / steps
            x, y = pixel(value, value)
            color = "#8695a3" if value == 0 else "#dce2e8"
            canvas.create_line(x, top, x, bottom, fill=color)
            canvas.create_line(left, y, right, y, fill=color)
            text = locale.format_string("%.3g", value)
            canvas.create_text(x, bottom + 12, text=text, fill=ink)
            canvas.create_text(left - 6, y, text=text, fill=ink, anchor="e")
        canvas.create_rectangle(left, top, right, bottom, outline="#aab5bf", tags=("plane",))
        canvas.create_text(right + 12, bottom, text=labels[0], fill=ink)
        canvas.create_text(left, top - 7, text=labels[1], fill=ink)

        if kind == "xy":
            coordinates = [pixel(*xy) for xy in self.loci[self.observer] if xy is not None]
            canvas.create_polygon(*coordinates, fill="", outline="#879cab", width=1.5, tags=("locus",))
            canvas.create_text(
                right - 5, top + 8, text=f"CIE {self.observer}", anchor="ne", fill=ink
            )

        for number, color, xy, ab, details in points:
            point = xy if kind == "xy" else ab
            if point is None:
                continue
            x, y = pixel(*point)
            dot = canvas.create_oval(
                x - 5, y - 5, x + 5, y + 5, fill=color, outline="white", tags=("point",)
            )
            coords = "   ".join(
                f"{label} = {locale.format_string('%.5g', value)}"
                for label, value in zip(labels, point)
            )
            message = f"Pomiar {number} • {coords} • {details}"
            canvas.tag_bind(dot, "<Enter>", lambda _event, text=message: self.detail.configure(text=text))
            canvas.tag_bind(dot, "<Leave>", lambda _event: self.detail.configure(
                text="Wskaż punkt, aby odczytać współrzędne."
            ))
