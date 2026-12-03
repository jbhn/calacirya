"""Obsługa Eye-One Pro przez spotread z ArgyllCMS 3.5."""

import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

from eye_one import AMBIENT, REFLECTANCE, SDKError, WAVELENGTHS, xyz_to_lab


ARGYLL_ILLUMINANTS = ("A", "C", "D50", "D65")
OBSERVER_OPTIONS = {"2°": "1931_2", "10°": "1964_10"}
PORT_PATTERN = re.compile(r"^\s*(\d+)\s*=\s*'([^\n]*i1\s*Pro[^\n]*)'\s*$", re.I | re.M)
SPECTRUM_PATTERN = re.compile(r"Spectrum from (\S+) to (\S+) nm in (\d+) steps")
RESULT_PATTERN = re.compile(r"Result is XYZ:\s*([^,]+),")
READ_PROMPT = "to take a reading:"
CAL_PROMPT = "or hit esc or q to abort"
OUTPUT_DELIMITER = re.compile(rb"\r?\n|to (?:take a reading|abort|skip|retry):", re.I)
TIMEOUT = 45


def find_spotread():
    root = Path(__file__).resolve().parent
    app_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else root
    name = "spotread.exe" if sys.platform == "win32" else "spotread"
    for folder in (app_dir, app_dir / "argyll" / "bin", root):
        path = folder / name
        if path.is_file():
            return str(path)
    return shutil.which(name)


def parse_reading(line, spectrum):
    match = RESULT_PATTERN.search(line)
    if not match:
        raise SDKError("ArgyllCMS nie zwrócił wyniku XYZ.")
    try:
        xyz = tuple(map(float, match[1].split()))
    except ValueError as exc:
        raise SDKError(f"Nieczytelne dane ArgyllCMS: {line}") from exc
    if len(xyz) != 3 or not all(map(math.isfinite, xyz)):
        raise SDKError(f"Nieprawidłowe XYZ z ArgyllCMS: {line}")
    return {"Widmo": spectrum, "XYZ": xyz}


class Argyll:
    def __init__(self):
        self.executable = find_spotread()
        if not self.executable:
            raise SDKError(
                "Brak spotread. Rozpakuj ArgyllCMS do podfolderu argyll obok app.py "
                "lub dodaj jego katalog bin do PATH."
            )
        self.process_options = {
            "env": {**os.environ, "ARGYLL_NOT_INTERACTIVE": "1", "LC_ALL": "C"},
            "creationflags": subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        }

    def _find_device(self):
        try:
            result = subprocess.run(
                [self.executable, "-?"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                timeout=20, **self.process_options,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SDKError(f"Nie udało się uruchomić spotread: {exc}") from exc
        device = PORT_PATTERN.search(result.stdout)
        if not device:
            raise SDKError(
                "ArgyllCMS nie widzi i1 Pro. Sprawdź USB i wybrany sterownik ArgyllCMS "
                "w Menedżerze urządzeń."
            )
        version = re.search(r"Measure spot values, Version ([^\s]+)", result.stdout)
        port, name = device.groups()
        return port, name, version[1] if version else "—"

    def device_info(self):
        port, name, version = self._find_device()
        self._session(port, REFLECTANCE, "2°", "D50", "probe")
        return name, version, set()

    def calibrate(self, mode):
        port, _, _ = self._find_device()
        self._session(port, mode, "2°", "D50", "calibrate")

    def measure_series(self, mode, observer, illuminant, white_y, outputs, *, cancel, waiting, on_result):
        if cancel.is_set():
            return
        port, _, _ = self._find_device()

        def publish(data):
            errors = {}
            if "Lab" in outputs:
                try:
                    reference_y = white_y if mode == AMBIENT else 100.0
                    lab = xyz_to_lab(data["XYZ"], illuminant, observer, reference_y)
                    if not all(map(math.isfinite, lab)):
                        raise SDKError("Lab — sprawdź Yₙ bieli odniesienia.")
                    data["Lab"] = lab
                except SDKError as exc:
                    errors["Lab"] = str(exc)
            on_result(({name: data[name] for name in outputs if name in data}, errors))

        self._session(port, mode, observer, illuminant, "measure", cancel, waiting, publish)

    def _session(self, port, mode, observer, illuminant, operation,
                 cancel=None, waiting=None, publish=None):
        if cancel is not None and cancel.is_set():
            return
        args = [self.executable, "-v", "-c", port]
        if mode == AMBIENT:
            args.append("-a")
        if operation == "measure":
            args.extend(("-N", "-s", "-Q", OBSERVER_OPTIONS[observer]))
            if mode == AMBIENT:
                args.append("-T")
            else:
                # ArgyllCMS 3.5.0 can dereference a null illuminant name with -w.
                args.extend(("-i", illuminant))
        try:
            process = subprocess.Popen(
                args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                **self.process_options,
            )
        except OSError as exc:
            raise SDKError(f"Nie udało się uruchomić spotread: {exc}") from exc

        lines = Queue()

        def read_output():
            pending = b""
            try:
                # spotread flushes some prompts without a trailing newline.
                while chunk := process.stdout.read1(4096):
                    pending += chunk
                    while match := OUTPUT_DELIMITER.search(pending):
                        raw, pending = pending[:match.end()], pending[match.end():]
                        lines.put(raw.decode("utf-8", errors="replace").strip())
                if pending:
                    lines.put(pending.decode("utf-8", errors="replace").strip())
            finally:
                lines.put(None)

        reader = Thread(target=read_output, daemon=True)
        reader.start()
        try:
            self._exchange(process, lines, mode, operation, cancel, waiting, publish)
        finally:
            if waiting is not None:
                waiting.clear()
            if process.poll() is None:
                process.kill()
            process.wait()
            reader.join()
            process.stdout.close()
            process.stdin.close()

    def _exchange(self, process, lines, mode, operation, cancel, waiting, publish):
        recent = deque(maxlen=10)
        diagnostic = ""

        def failure(message, code=None):
            cmd = subprocess.list2cmdline(process.args[1:])
            if code is not None:
                status = str(code) if -255 <= code <= 255 else f"0x{code & 0xFFFFFFFF:08X}"
                message += f" (kod zakończenia: {status})"
            log = diagnostic or "\n".join(recent) or "spotread nie wypisał żadnego komunikatu."
            return SDKError(f"{message}\n\nPolecenie: spotread {cmd}\n\n{log}")

        def send(key):
            try:
                process.stdin.write(key + b"\n")
                process.stdin.flush()
            except OSError as exc:
                raise failure("spotread zamknął wejście podczas wysyłania polecenia.", process.poll()) from exc

        deadline = time.monotonic() + TIMEOUT
        spectrum = None
        read_bands = False
        calibration_requested = False
        calibration_complete = False
        exit_requested = False
        exit_confirmed = False
        initialized = False

        while True:
            stopping = cancel is not None and cancel.is_set()
            if stopping and not exit_requested:
                if not initialized:
                    return
                waiting.clear()
                if process.poll() is None:
                    try:
                        send(b"q")
                    except SDKError:
                        # The child can exit between poll() and writing to its input.
                        return
                exit_requested = True
                deadline = time.monotonic() + 5
            try:
                line = lines.get(timeout=0.1)
            except Empty:
                if deadline is not None and time.monotonic() > deadline:
                    if exit_requested and (stopping or initialized and operation == "probe"
                                           or calibration_complete):
                        # The requested operation succeeded. Close an unresponsive exit prompt.
                        return
                    raise failure("Przekroczono czas oczekiwania na spotread.")
                continue

            if line is None:
                code = process.wait(timeout=3)
                if stopping or code == 0 and (exit_requested or operation == "probe" and initialized):
                    return
                message = "ArgyllCMS zakończył pracę przed potwierdzeniem operacji."
                if operation == "probe" and not initialized:
                    message = "ArgyllCMS nie potwierdził otwarcia głowicy."
                raise failure(message, code)

            if line:
                recent.append(line)
            lower = line.lower()
            if lower.startswith("diagnostic:"):
                diagnostic = line
            if "init instrument success" in lower:
                initialized = True
            if exit_requested:
                if not exit_confirmed and "to retry:" in lower:
                    send(b"q")
                    exit_confirmed = True
                continue
            if "calibration failed" in lower or "to retry:" in lower:
                raise failure("ArgyllCMS zgłosił błąd.")

            if read_bands and line:
                try:
                    spectrum = tuple(float(value.strip()) for value in line.split(","))
                except ValueError as exc:
                    raise SDKError("Nieczytelne widmo z ArgyllCMS.") from exc
                if len(spectrum) != len(WAVELENGTHS) or not all(map(math.isfinite, spectrum)):
                    raise SDKError("ArgyllCMS zwrócił nieprawidłową liczbę próbek lub wartości widma.")
                read_bands = False

            header = SPECTRUM_PATTERN.search(line)
            if header:
                start, end, count = header.groups()
                if (float(start), float(end), int(count)) != (380, 730, len(WAVELENGTHS)):
                    raise SDKError(f"ArgyllCMS zwrócił nieoczekiwany zakres widma: {line}")
                read_bands = True
                deadline = time.monotonic() + TIMEOUT

            if "result is xyz:" in lower:
                if operation != "measure" or spectrum is None:
                    raise SDKError("ArgyllCMS zwrócił wynik poza oczekiwaną sekwencją.")
                publish(parse_reading(line, spectrum))
                spectrum = None
                waiting.clear()

            if "calibration complete" in lower:
                calibration_complete = True

            if CAL_PROMPT in lower:
                if operation == "measure":
                    raise SDKError("ArgyllCMS wymaga kalibracji. Kliknij Kalibruj i ponów pomiar.")
                if operation == "probe":
                    send(b"q")
                    exit_requested = True
                    deadline = time.monotonic() + 5
                else:
                    prompt = " ".join(recent).lower()
                    expected = ("ambient adapter", "place cap") if mode == AMBIENT else (
                        "reflective white reference",
                    )
                    if not any(text in prompt for text in expected):
                        raise SDKError("ArgyllCMS wymaga innego ustawienia do kalibracji. " + prompt)
                    send(b" ")

            if READ_PROMPT in lower:
                if operation == "probe" or calibration_complete:
                    send(b"q")
                    exit_requested = True
                    deadline = time.monotonic() + 5
                elif operation == "calibrate":
                    if calibration_requested:
                        raise SDKError("ArgyllCMS nie potwierdził zakończenia kalibracji.")
                    send(b"k")
                    calibration_requested = True
                else:
                    if "instrument switch" not in lower:
                        raise SDKError("ArgyllCMS nie zgłosił obsługi fizycznego przycisku głowicy.")
                    waiting.set()
                    deadline = None
