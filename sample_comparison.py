"""Tabele serii i wykres a*–b* dla porównywania próbek."""

import locale
import math
import tkinter as tk
from tkinter import messagebox, ttk


def parse_references(text, count):
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            lab = tuple(float(value.replace(",", ".")) for value in line.split())
            if len(lab) != 3 or not all(map(math.isfinite, lab)):
                raise ValueError
        except ValueError:
            raise ValueError(f"Wiersz {line_number} musi zawierać trzy liczby L* a* b*.") from None
        rows.append(lab)
    if not 1 <= len(rows) <= count:
        raise ValueError(f"Wklej od 1 do {count} wierszy wzorca.")
    return rows


def lab_color(lab):
    # Przybliżenie sRGB z bielą D65. Kolory spoza gamutu są obcinane.
    light, a, b = lab
    fy = (min(100, max(0, light)) + 16) / 116
    fx = fy + min(200, max(-200, a)) / 500
    fz = fy - min(200, max(-200, b)) / 200
    x, y, z = (
        white * (f ** 3 if f > 6 / 29 else 3 * (6 / 29) ** 2 * (f - 4 / 29))
        for f, white in zip((fx, fy, fz), (0.95047, 1, 1.08883))
    )
    rgb = (
        3.2404542 * x - 1.5371385 * y - 0.4985314 * z,
        -0.9692660 * x + 1.8760108 * y + 0.0415560 * z,
        0.0556434 * x - 0.2040259 * y + 1.0572252 * z,
    )
    channels = []
    for value in rgb:
        value = min(1, max(0, value))
        encoded = 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
        channels.append(f"{round(255 * encoded):02x}")
    return "#" + "".join(channels)


class SampleComparison:
    def __init__(self, page, settings):
        self.page = page
        self.references = {}
        self.series = {}
        self.role = tk.StringVar(page, value="sample")
        self.count = tk.StringVar(page, value="5")
        self.controls = []

        role_bar = ttk.Frame(settings)
        role_bar.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        for label, role in (("Wzorzec", "reference"), ("Próbka", "sample")):
            button = ttk.Radiobutton(role_bar, text=label, variable=self.role, value=role)
            button.pack(side="left", padx=(0, 8))
            self.controls.append(button)

        panel = ttk.LabelFrame(page, text="Ustawienia próbek", padding=8)
        panel.grid(row=0, column=1, sticky="nsew", pady=(0, 8))
        bar = ttk.Frame(panel)
        bar.pack(fill="x")
        ttk.Label(bar, text="Liczba próbek").pack(side="left")
        count = ttk.Spinbox(bar, from_=1, to=1000, width=5, textvariable=self.count)
        count.pack(side="left", padx=6)
        clear = ttk.Button(bar, text="Wyczyść wyniki", command=self.clear)
        clear.pack(side="right")
        ttk.Label(panel, text="Wzorce Lab · jeden wiersz na próbkę").pack(anchor="w", pady=(4, 0))
        paste = ttk.Frame(panel)
        paste.pack(fill="both", expand=True)
        self.input = tk.Text(paste, width=24, height=3, wrap="none")
        self.input.pack(side="left", fill="both", expand=True)
        upload = ttk.Button(paste, text="Wgraj", command=self.upload)
        upload.pack(side="right", padx=(6, 0))
        self.controls.extend((count, self.input, upload, clear))

        page.columnconfigure(1, weight=1)
        page.rowconfigure(1, weight=1)
        body = ttk.Frame(page)
        body.grid(row=1, column=0, columnspan=2, sticky="nsew")
        body.columnconfigure(0, weight=3, uniform="comparison")
        body.columnconfigure(1, weight=2, uniform="comparison")
        body.rowconfigure(0, weight=1)
        self.tabs = ttk.Notebook(body, width=420)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.tabs.bind("<<NotebookTabChanged>>", self.redraw)
        chart = ttk.LabelFrame(body, text="a*–b* · ● wzorzec  ○ próbka", padding=4)
        chart.grid(row=0, column=1, sticky="nsew")
        self.canvas = tk.Canvas(chart, width=280, height=240, background="white", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.redraw)

    def sample_count(self):
        try:
            count = int(self.count.get())
        except ValueError:
            count = 0
        if not 1 <= count <= 1000:
            raise ValueError("Wpisz liczbę próbek od 1 do 1000.")
        return count

    def upload(self):
        try:
            rows = parse_references(self.input.get("1.0", "end-1c"), self.sample_count())
        except ValueError as exc:
            messagebox.showerror("Wzorce Lab", str(exc), parent=self.page)
            return
        self.references = dict(enumerate(rows))
        self.refresh()

    def add_reference(self, index, lab):
        self.references[index] = lab
        text = "\n".join(
            "\t".join(locale.format_string("%.2f", value) for value in self.references[row])
            if row in self.references else ""
            for row in range(max(self.references) + 1)
        )
        state = self.input.cget("state")
        self.input.configure(state="normal")
        self.input.delete("1.0", "end")
        self.input.insert("1.0", text)
        self.input.configure(state=state)
        for entry in self.series.values():
            if index < entry[1]:
                self.update_row(entry, index)
        self.redraw()

    def new_series(self, count):
        frame = ttk.Frame(self.tabs)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        headings = ("L* wz.", "a* wz.", "b* wz.", "L* pr.", "a* pr.", "b* pr.", "ΔL", "Δa", "Δb", "ΔEab")
        tree = ttk.Treeview(frame, columns=headings, height=1, selectmode="none")
        tree.heading("#0", text="Nr / kolor")
        tree.column("#0", width=67, stretch=False)
        for heading in headings:
            tree.heading(heading, text=heading)
            tree.column(heading, width=52, minwidth=45, anchor="e", stretch=False)
        tree.grid(row=0, column=0, sticky="nsew")
        for axis, orient, view, position in (
            ("x", "horizontal", tree.xview, (1, 0, "ew")),
            ("y", "vertical", tree.yview, (0, 1, "ns")),
        ):
            scrollbar = ttk.Scrollbar(frame, orient=orient, command=view)
            row, column, sticky = position
            scrollbar.grid(row=row, column=column, sticky=sticky)
            tree.configure(**{f"{axis}scrollcommand": scrollbar.set})
        samples = []
        self.series[str(frame)] = (tree, count, samples, {})
        self.tabs.add(frame, text=f"Seria {len(self.series)}")
        for index in range(count):
            tree.insert("", "end", iid=str(index), text=str(index + 1))
            self.update_row(self.series[str(frame)], index)
        self.tabs.select(frame)
        return str(frame)

    def add_sample(self, series, lab):
        entry = self.series[series]
        tree, _, samples, _ = entry
        index = len(samples)
        samples.append(lab)
        self.update_row(entry, index)
        tree.see(str(index))
        self.redraw()
        return index + 1

    def update_row(self, entry, index):
        tree, _, samples, swatches = entry
        reference = self.references.get(index)
        sample = samples[index] if index < len(samples) else None
        delta = None
        if sample is not None and reference is not None:
            delta = tuple(value - target for value, target in zip(sample, reference))
        empty = (None,) * 3
        numbers = (
            *(reference or empty), *(sample or empty), *(delta or empty),
            math.hypot(*delta) if delta is not None else None,
        )
        values = tuple("" if value is None else locale.format_string("%.2f", value) for value in numbers)
        lab = sample or reference
        if lab is not None:
            color = lab_color(lab)
            if color not in swatches:
                image = tk.PhotoImage(master=tree, width=20, height=12)
                image.put(color, to=(0, 0, 20, 12))
                swatches[color] = image
            tree.item(str(index), values=values, image=swatches[color])
        else:
            tree.item(str(index), values=values, image="")

    def refresh(self):
        for entry in self.series.values():
            for index in range(entry[1]):
                self.update_row(entry, index)
        self.redraw()

    def clear(self):
        if not self.series and not self.references:
            return
        if not messagebox.askyesno("Wyczyść wyniki", "Usunąć wszystkie serie i wzorce?", parent=self.page):
            return
        for tab in self.tabs.tabs():
            self.tabs.nametowidget(tab).destroy()
        self.series.clear()
        self.references.clear()
        self.role.set("sample")
        self.redraw()

    def redraw(self, _event=None):
        canvas = self.canvas
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        size = min(width - 62, height - 46)
        if size <= 0:
            return
        entry = self.series.get(self.tabs.select())
        references = [(i, lab) for i, lab in self.references.items() if not entry or i < entry[1]]
        samples = list(enumerate(entry[2])) if entry else []
        extent = max((max(abs(lab[1]), abs(lab[2])) for _, lab in references + samples), default=0)
        limit = max(20, 10 * math.ceil(min(extent + 2, 200) / 10))
        left, top = (width - size + 22) / 2, (height - size - 12) / 2
        right, bottom = left + size, top + size
        scale = size / (2 * limit)

        def pixel(a, b):
            a, b = (max(-limit, min(limit, coordinate)) for coordinate in (a, b))
            return left + (a + limit) * scale, bottom - (b + limit) * scale

        label_step = 10 * max(1, math.ceil(22 / (10 * scale)))
        for value in range(-limit, limit + 1, 10):
            x, y = pixel(value, value)
            ink = "#7b8792" if value == 0 else "#dce2e8"
            canvas.create_line(x, top, x, bottom, fill=ink)
            canvas.create_line(left, y, right, y, fill=ink)
            if value % label_step == 0:
                canvas.create_text(x, bottom + 12, text=str(value))
                canvas.create_text(left - 5, y, text=str(value), anchor="e")
        canvas.create_rectangle(left, top, right, bottom, outline="#aab5bf")
        canvas.create_text(right + 12, bottom, text="a*")
        canvas.create_text(left, top - 8, text="b*")
        for points, filled in ((references, True), (samples, False)):
            for index, lab in points:
                x, y = pixel(*lab[1:])
                color = lab_color(lab)
                radius = 4 if filled else 6
                canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                   fill=color if filled else "", outline="#56616b", width=3)
                canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                   outline=color, width=1.5)
                canvas.create_text(x + 8, y - 7, text=str(index + 1), anchor="w", fill="#304050")
