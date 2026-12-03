"""Okno pomiarowe Calacirya."""

import locale
import math
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event
from tkinter import messagebox, ttk

from argyll_backend import ARGYLL_ILLUMINANTS, Argyll
from color_plots import ColorPlots, chromaticity
from sample_comparison import SampleComparison
from eye_one import AMBIENT, MODE_NAMES, OBSERVERS, REFLECTANCE, WHITE_XY, EyeOne
from light_quality import light_quality
from release_updates import check_for_update
from spectrum_plot import TRACE_COLORS, SpectrumPlot


OUTPUTS = ("Widmo", "XYZ", "Lab")
APP_NAME = "Calacirya"
BACKENDS = {"ArgyllCMS": Argyll, "X-Rite SDK": EyeOne}
WAITING_STATUS = "Czekam na naciśnięcie przycisku na głowicy iOne."


def measurement_details(mode, observer, illuminant, white_y):
    header = f"{MODE_NAMES[mode]} • obserwator {observer}"
    if mode == REFLECTANCE:
        header += f" • iluminant {illuminant}"
    elif white_y is not None:
        formatted_y = locale.format_string("%g", white_y)
        header += f" • biel Lab {illuminant}, Yₙ = {formatted_y} (w skali Y)"
    return header


def format_result(outputs, data):
    labels = {"Widmo": "Widmo:", "XYZ": "XYZ:", "Lab": "L a b:"}
    decimal = locale.localeconv()["decimal_point"]
    return "\n".join(
        "\t".join((labels[name], *(f"{value:.9g}".replace(".", decimal) for value in data[name])))
        for name in OUTPUTS
        if name in outputs and name in data
    )


class App:
    def __init__(self, root):
        self.root = root
        self.sdk = None
        self.sdk_name = None
        self.chart_history = {}
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.cancel_measurement = None
        self.waiting_for_button = Event()
        self.series_results = SimpleQueue()
        self.result_notice = ""
        self.measurement_counts = dict.fromkeys(MODE_NAMES, 0)
        root.title(APP_NAME)
        root.minsize(780, 480)
        root.geometry("940x620")
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.mode = tk.StringVar(value=MODE_NAMES[REFLECTANCE])
        self.backend = tk.StringVar(value="ArgyllCMS")
        self.observer = tk.StringVar(value="2°")
        self.illuminant = tk.StringVar(value="D50")
        self.white_y = tk.StringVar(value="100")
        self.outputs = {name: tk.BooleanVar(value=True) for name in OUTPUTS}
        self.status = tk.StringVar(value="Podłącz Eye-One i sprawdź połączenie.")

        images = Path(__file__).with_name("images")
        if root.tk.call("tk", "windowingsystem") == "win32":
            root.iconbitmap(default=str(images / "calacirya.ico"))
        else:
            icon = tk.PhotoImage(master=root, file=str(images / "calacirya-ikona-32.png"))
            root.iconphoto(True, icon)

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True)
        page = ttk.Frame(tabs, padding=12)
        comparison_page = ttk.Frame(tabs, padding=12)
        tabs.add(page, text="Pojedynczy pomiar")
        tabs.add(comparison_page, text="Porównywanie próbek")
        page.columnconfigure(1, weight=1)
        page.rowconfigure(1, weight=1)

        self.controls = []
        self.illuminant_boxes = []
        self.white_frames = []
        self.measure_buttons = []
        self.build_settings(page)
        comparison_settings = self.build_settings(comparison_page, comparison=True)
        self.comparison = SampleComparison(comparison_page, comparison_settings)
        self.controls.extend((widget, "normal") for widget in self.comparison.controls)

        result_section = ttk.LabelFrame(page, text="Wynik pomiaru", padding=8)
        result_section.grid(row=0, column=1, sticky="nsew", pady=(0, 8))
        result_section.columnconfigure(0, weight=1)
        formats = ttk.Frame(result_section)
        formats.grid(row=0, column=0, sticky="ew")
        for name, enabled in self.outputs.items():
            check = ttk.Checkbutton(
                formats, text=name, variable=enabled, command=self.refresh_options
            )
            check.pack(side="left", padx=(0, 12))
            self.controls.append((check, "normal"))
        ttk.Button(formats, text="Kopiuj wynik", command=self.copy_result).pack(side="right")

        self.details = ttk.Label(result_section, justify="left")
        self.details.grid(row=2, column=0, sticky="w", pady=(3, 0))
        result_section.bind(
            "<Configure>", lambda event: self.details.configure(wraplength=max(1, event.width - 18))
        )
        result_panel = ttk.Frame(result_section)
        result_panel.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        result_panel.columnconfigure(0, weight=1)
        self.result = tk.Text(
            result_panel, state="disabled", wrap="none", font="TkFixedFont",
            width=32, height=3, tabs=(104,),
        )
        self.result.grid(row=0, column=0, sticky="ew")
        scroll = ttk.Scrollbar(result_panel, orient="horizontal", command=self.result.xview)
        scroll.grid(row=1, column=0, sticky="ew")
        self.result.configure(xscrollcommand=scroll.set)

        self.charts = ttk.Notebook(page)
        self.charts.grid(row=1, column=0, columnspan=2, sticky="nsew")
        mode, observer = self.selected_mode(), self.observer.get()
        self.plot = SpectrumPlot(self.charts, mode, observer)
        self.color_plots = ColorPlots(self.charts, mode, observer, self.plot.cmf)
        self.charts.add(self.plot, text="Widmo")
        self.charts.add(self.color_plots, text="x–y i a*–b*")
        self.mode.trace_add("write", self.refresh_options)
        self.observer.trace_add("write", self.refresh_options)
        self.backend.trace_add("write", self.refresh_options)
        self.refresh_options()

        footer = ttk.Frame(root, padding=(12, 0, 12, 8))
        footer.pack(fill="x")
        copyright_label = ttk.Label(footer, text="© 2026 jbhn.pl")
        copyright_label.pack(side="right", anchor="se", padx=(12, 0))
        status_label = ttk.Label(footer, textvariable=self.status, justify="left")
        status_label.pack(side="left", fill="x", expand=True)
        footer.bind(
            "<Configure>",
            lambda event: status_label.configure(
                wraplength=max(1, event.width - copyright_label.winfo_reqwidth() - 36)
            ),
        )

    def build_settings(self, page, *, comparison=False):
        settings = ttk.LabelFrame(page, text="Ustawienia pomiaru", padding=8)
        settings.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 8))
        fields = (
            ("Tryb", self.mode, tuple(MODE_NAMES.values()), 22),
            ("Obserwator", self.observer, tuple(OBSERVERS), 9),
            ("Iluminant", self.illuminant, tuple(WHITE_XY), 10),
            ("Obsługa urządzenia", self.backend, tuple(BACKENDS), 14),
        )
        for index, (label, variable, values, width) in enumerate(fields):
            row, column = divmod(index, 2)
            settings.columnconfigure(column, weight=1)
            ttk.Label(settings, text=label).grid(row=2 * row, column=column, sticky="w")
            combo = ttk.Combobox(
                settings, textvariable=variable, values=values, width=width, state="readonly"
            )
            combo.grid(row=2 * row + 1, column=column, padx=(0, 8), pady=(0, 4), sticky="ew")
            self.controls.append((combo, "readonly"))
            if variable is self.illuminant:
                self.illuminant_boxes.append(combo)

        white_frame = ttk.Frame(settings)
        white_frame.grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.white_frames.append(white_frame)
        ttk.Label(white_frame, text="Yₙ bieli Lab (w skali Y)").pack(side="left")
        white_entry = ttk.Entry(white_frame, textvariable=self.white_y, width=9)
        white_entry.pack(side="left", padx=(8, 0))
        self.controls.append((white_entry, "normal"))

        actions = ttk.Frame(settings)
        actions.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        for label, command in (
            ("Sprawdź połączenie", self.connect),
            ("Kalibruj", self.calibrate),
        ):
            button = ttk.Button(actions, text=label, command=command)
            button.pack(side="left", padx=(0, 8))
            self.controls.append((button, "normal"))
        button = ttk.Button(
            actions, text="Mierz", command=lambda: self.toggle_measurement(comparison)
        )
        button.pack(side="left")
        self.measure_buttons.append(button)
        return settings

    def selected_mode(self):
        return AMBIENT if self.mode.get() == MODE_NAMES[AMBIENT] else REFLECTANCE

    def refresh_options(self, *_):
        mode = self.selected_mode()
        backend = self.backend.get()
        argyll = backend == "ArgyllCMS"
        illuminants = ARGYLL_ILLUMINANTS if argyll and mode == REFLECTANCE else tuple(WHITE_XY)
        for box in self.illuminant_boxes:
            box.configure(values=illuminants)
        if self.illuminant.get() not in illuminants:
            self.illuminant.set("D50")
        if backend not in self.chart_history:
            self.chart_history[backend] = (
                {key: [] for key in MODE_NAMES},
                {key: [] for key in MODE_NAMES},
                dict.fromkeys(MODE_NAMES, 0),
            )
        self.plot.traces, self.color_plots.points, self.measurement_counts = self.chart_history[backend]
        self.plot.value_label = (
            ("Odbicie [%]" if mode == REFLECTANCE else "Natężenie widmowe [mW/(m²·nm)]")
            if argyll else "Wartość SDK"
        )
        for frame in self.white_frames:
            if mode == AMBIENT:
                frame.grid()
            else:
                frame.grid_remove()
        self.plot.show_context(mode, self.observer.get())
        self.color_plots.show_context(mode, self.observer.get())

    def run(self, action, callback, status, *, on_result=None):
        for widget, _ in self.controls:
            widget.configure(state="disabled")
        self.status.set(status)
        for button in self.measure_buttons:
            if on_result is None:
                button.configure(state="disabled")
            else:
                button.configure(text="Zatrzymaj pomiary")
        self.pending = self.worker.submit(self.call_sdk, action, self.backend.get())
        self.root.after(40, self.finish, callback, on_result)

    def call_sdk(self, action, backend):
        if self.sdk is None or self.sdk_name != backend:
            self.sdk = BACKENDS[backend]()
            self.sdk_name = backend
        return action(self.sdk)

    def finish(self, callback, on_result):
        done = self.pending.done()
        if on_result is not None:
            while True:
                try:
                    result = self.series_results.get_nowait()
                except Empty:
                    break
                on_result(result)
        if not done:
            if self.cancel_measurement is not None and not self.cancel_measurement.is_set():
                note = f"\n{self.result_notice}" if self.result_notice else ""
                if self.waiting_for_button.is_set():
                    self.status.set(WAITING_STATUS + note)
                elif self.status.get().startswith(WAITING_STATUS):
                    self.status.set("Pomiar…" + note)
            self.root.after(40, self.finish, callback, on_result)
            return
        future, self.pending = self.pending, None
        self.cancel_measurement = None
        for button in self.measure_buttons:
            button.configure(text="Mierz", state="normal")
        for widget, state in self.controls:
            widget.configure(state=state)
        try:
            result = future.result()
        except Exception as exc:
            self.status.set("Operacja zakończona błędem.")
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
        else:
            callback(result)

    def connect(self):
        backend = self.backend.get()

        def show_info(info):
            serial, version, supported = info
            if backend == "ArgyllCMS":
                self.status.set(f"ArgyllCMS {version} • połączono z {serial}")
                return
            device = f"Eye-One • nr seryjny {serial or '—'} • SDK {version or '—'}"
            modes = ", ".join(label.lower() for key, label in MODE_NAMES.items() if key in supported)
            self.status.set(f"{device}\nDostępne tryby: {modes or 'brak na liście SDK'}")

        self.run(lambda sdk: sdk.device_info(), show_info, "Sprawdzanie połączenia…")

    def calibrate(self):
        mode = self.selected_mode()
        self.run(
            lambda sdk: sdk.calibrate(mode),
            lambda _: self.status.set(f"Kalibracja zakończona • {MODE_NAMES[mode]}"),
            "Kalibracja…",
        )

    def toggle_measurement(self, comparison=False):
        if self.cancel_measurement is not None:
            self.stop_measurement()
        else:
            self.measure(comparison)

    def measure(self, comparison=False):
        mode = self.selected_mode()
        observer = self.observer.get()
        illuminant = self.illuminant.get()
        backend = self.backend.get()
        outputs = tuple(name for name, enabled in self.outputs.items() if enabled.get())

        white_y = None
        if mode == AMBIENT:
            try:
                white_y = float(self.white_y.get().replace(",", "."))
                if not math.isfinite(white_y) or white_y <= 0:
                    raise ValueError
            except ValueError:
                self.status.set("Wpisz dodatnią, skończoną wartość Yₙ dla bieli odniesienia Lab.")
                return

        if comparison:
            self.measure_comparison(mode, observer, illuminant, white_y)
            return

        def show_result(measurement):
            data, errors = measurement
            text = format_result(outputs, data)
            if mode == AMBIENT:
                cct, ra = data.get("CCT/CRI", (None, None))
                cct_text = "—" if cct is None else locale.format_string("%.0f K", cct)
                ra_text = "—" if ra is None else locale.format_string("%.1f", ra)
                text = "\n".join(filter(None, (text, f"CCT:\t{cct_text}\tCRI (Ra):\t{ra_text}")))
            self.result.configure(height=4 if mode == AMBIENT else 3)
            details = f"{backend} • {measurement_details(mode, observer, illuminant, white_y)}"
            self.details.configure(text=details)
            self.result.configure(state="normal")
            self.result.delete("1.0", "end")
            self.result.insert("1.0", text)
            self.result.configure(state="disabled")
            self.result.xview_moveto(0)
            xyz, lab = data.get("XYZ"), data.get("Lab")
            xy = chromaticity(xyz) if xyz is not None else None
            if xyz is not None and xy is None:
                errors["x–y"] = "Brak x–y dla zerowej sumy XYZ lub ujemnej składowej."
            self.measurement_counts[mode] += 1
            number = self.measurement_counts[mode]
            color = TRACE_COLORS[(number - 1) % len(TRACE_COLORS)]
            if "Widmo" in data:
                self.plot.add_trace(mode, data["Widmo"], color, lab, observer, illuminant)
            self.color_plots.add_measurement(mode, number, color, xy, lab, details)
            self.result_notice = "\n".join(dict.fromkeys(errors.values()))

        def publish(measurement):
            data, errors = measurement
            if mode == AMBIENT and "Widmo" in data:
                try:
                    data["CCT/CRI"] = light_quality(data["Widmo"])
                    if data["CCT/CRI"][1] is None:
                        errors["CRI"] = "CRI (Ra) poza zakresem stosowalności."
                except ImportError:
                    errors["CCT/CRI"] = "Do obliczeń CCT i CRI zainstaluj colour-science."
                except (ValueError, ArithmeticError) as exc:
                    errors["CCT/CRI"] = str(exc)
            self.series_results.put(measurement)

        cancel = self.cancel_measurement = Event()
        self.result_notice = ""
        self.run(
            lambda sdk: sdk.measure_series(
                mode, observer, illuminant, white_y, OUTPUTS,
                cancel=cancel, waiting=self.waiting_for_button, on_result=publish,
            ),
            lambda _: self.status.set("Pomiary zatrzymane."),
            "Przygotowywanie pomiaru…",
            on_result=show_result,
        )

    def measure_comparison(self, mode, observer, illuminant, white_y):
        comparison = self.comparison
        try:
            count = comparison.sample_count()
        except ValueError as exc:
            self.status.set(str(exc))
            return
        reference = comparison.role.get() == "reference"
        cancel = self.cancel_measurement = Event()
        received = 0
        series = None
        reference_count = 0
        self.result_notice = ""

        def publish(measurement):
            nonlocal received
            if cancel.is_set():
                return
            data, errors = measurement
            lab = data.get("Lab")
            if lab is not None and len(lab) == 3 and all(map(math.isfinite, lab)):
                received += 1
                self.series_results.put((lab, ""))
                if received == count:
                    cancel.set()
            else:
                self.series_results.put((None, errors.get("Lab", "Brak poprawnego wyniku Lab.")))

        def show_result(result):
            nonlocal series, reference_count
            lab, error = result
            if lab is None:
                self.result_notice = error
                return
            if reference:
                comparison.add_reference(reference_count, lab)
                reference_count += 1
                self.result_notice = f"Wzorce w serii: {reference_count}/{count}."
            else:
                if series is None:
                    series = comparison.new_series(count)
                number = comparison.add_sample(series, lab)
                self.result_notice = f"Próbki w serii: {number}/{count}."

        def finish(_):
            if reference:
                if reference_count == count:
                    comparison.role.set("sample")
                self.status.set(f"Zapisano {reference_count} z {count} wzorców.")
            else:
                self.status.set(f"Zapisano {received} z {count} próbek.")

        self.run(
            lambda sdk: sdk.measure_series(
                mode, observer, illuminant, white_y, ("Lab",),
                cancel=cancel, waiting=self.waiting_for_button, on_result=publish,
            ),
            finish, "Przygotowywanie pomiaru…", on_result=show_result,
        )

    def stop_measurement(self):
        self.cancel_measurement.set()
        for button in self.measure_buttons:
            button.configure(state="disabled")
        self.status.set("Zatrzymywanie pomiarów…")

    def copy_result(self):
        text = self.result.get("1.0", "end-1c")
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            if self.pending is None:
                self.status.set("Wynik skopiowany.")

    def close(self):
        if self.pending is not None:
            if self.cancel_measurement is not None:
                self.stop_measurement()
            self.root.after(100, self.close)
            return
        self.worker.shutdown(wait=False)
        self.root.destroy()


if __name__ == "__main__":
    locale.setlocale(locale.LC_NUMERIC, "")
    window = tk.Tk()
    smoke_test = sys.argv[1:] == ["--smoke-test"]
    if smoke_test:
        window.withdraw()
    app = App(window)
    if smoke_test:
        import subprocess
        import colour
        from argyll_backend import find_spotread
        from eye_one import WAVELENGTHS

        executable = find_spotread()
        if not executable:
            raise RuntimeError("Brak spotread w pakiecie.")
        help_result = subprocess.run(
            [executable, "-?"], stdin=subprocess.DEVNULL, capture_output=True,
            timeout=15, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if b"Measure spot values" not in help_result.stdout + help_result.stderr:
            raise RuntimeError("Nie udało się uruchomić spotread.")
        d65 = colour.SDS_ILLUMINANTS["D65"]
        cct, ra = light_quality([d65[wavelength] for wavelength in WAVELENGTHS])
        if not 6450 < cct < 6550 or ra is None or ra < 98:
            raise RuntimeError("Nie udało się obliczyć CCT i CRI.")
        app.close()
    else:
        check_for_update(window)
        window.mainloop()
