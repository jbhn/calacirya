"""Interfejs C biblioteki Eye-One SDK 3.4.3."""

import ctypes as ct
import math
import sys
from pathlib import Path


REFLECTANCE = "SingleReflectance"
AMBIENT = "SingleAmbientLight"
MODE_NAMES = {
    REFLECTANCE: "Światło odbite",
    AMBIENT: "Światło padające",
}
OBSERVERS = {"2°": "TwoDegree", "10°": "TenDegree"}
WAVELENGTHS = range(380, 731, 10)

# Chromatyczność bieli (x, y), kolejno dla 2° i 10°.
# Źródło: UC San Diego, CSE 252A, Lecture 17, „Standard Illuminants”.
WHITE_XY = {
    "A": ((0.44757, 0.40745), (0.45117, 0.40594)),
    "B": ((0.34842, 0.35161), (0.34980, 0.35270)),
    "C": ((0.31006, 0.31616), (0.31039, 0.31905)),
    "D50": ((0.34567, 0.35850), (0.34773, 0.35952)),
    "D55": ((0.33242, 0.34743), (0.33411, 0.34877)),
    "D65": ((0.31271, 0.32902), (0.31382, 0.33100)),
    "D75": ((0.29902, 0.31485), (0.29968, 0.31740)),
    "F2": ((0.37208, 0.37529), (0.37925, 0.36733)),
    "F7": ((0.31292, 0.32933), (0.31569, 0.32960)),
    "F11": ((0.38052, 0.37713), (0.38541, 0.37123)),
}
ILLUMINATION = "Colorimetric.Illumination"
COLOR_SPACE = "ColorSpaceDescription.Type"
KEY_NOT_PRESSED = 4

SDK_ERRORS = {
    1: "Urządzenie nie jest gotowe.",
    2: "SDK nie wykrywa urządzenia. Sprawdź połączenie USB i sterownik.",
    3: "Skalibruj urządzenie w wybranym trybie i powtórz pomiar.",
    6: "Operacja jest niedostępna w tym trybie.",
    8: "SDK nie zwróciło danych z pomiaru.",
    9: "Wewnętrzny błąd SDK.",
    10: "SDK odrzuciło argument.",
    12: "Urządzenie nie obsługuje tej operacji.",
}


class SDKError(RuntimeError):
    pass


def xyz_to_lab(xyz, illuminant, observer, white_y):
    """Przelicza XYZ względem zadanego bodźca białego."""
    index = tuple(OBSERVERS).index(observer)
    x, y = WHITE_XY[illuminant][index]
    white_ratios = (x / y, 1, (1 - x - y) / y)
    ratios = tuple((value / ratio) / white_y for value, ratio in zip(xyz, white_ratios))
    if not all(map(math.isfinite, ratios)):
        raise SDKError("Lab — Yₙ bieli odniesienia jest zbyt małe dla zmierzonego XYZ.")
    delta = 6 / 29

    def transform(ratio):
        if ratio > delta ** 3:
            return ratio ** (1 / 3)
        return ratio / (3 * delta ** 2) + 4 / 29

    fx, fy, fz = map(transform, ratios)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


class EyeOne:
    def __init__(self):
        if sys.platform != "win32":
            raise SDKError("Pomiar korzysta z biblioteki SDK dla Windows.")

        dll_name = "EyeOne64.dll" if ct.sizeof(ct.c_void_p) == 8 else "EyeOne.dll"
        path = Path(__file__).resolve().with_name(dll_name)
        if not path.is_file():
            raise SDKError(
                f"Skopiuj lib\\{dll_name} z Eye-One SDK 3.4.3 obok pliku app.py."
            )
        try:
            self.dll = ct.CDLL(str(path))
        except OSError as exc:
            raise SDKError(f"Nie udało się wczytać {dll_name}. {exc}") from exc

        float_buffer = ct.POINTER(ct.c_float)
        signatures = {
            "I1_IsConnected": (ct.c_int, ()),
            "I1_Calibrate": (ct.c_int, ()),
            "I1_KeyPressed": (ct.c_int, ()),
            "I1_TriggerMeasurement": (ct.c_int, ()),
            "I1_SetOption": (ct.c_int, (ct.c_char_p, ct.c_char_p)),
            "I1_GetOption": (ct.c_char_p, (ct.c_char_p,)),
            "I1_GetSpectrum": (ct.c_int, (float_buffer, ct.c_long)),
            "I1_GetTriStimulus": (ct.c_int, (float_buffer, ct.c_long)),
        }
        try:
            for name, (restype, argtypes) in signatures.items():
                function = getattr(self.dll, name)
                function.restype = restype
                function.argtypes = argtypes
        except AttributeError as exc:
            raise SDKError(f"{dll_name} nie udostępnia wymaganej funkcji SDK. {exc}") from exc

    def _get_option(self, key):
        value = self.dll.I1_GetOption(key.encode("ascii"))
        return value.decode("mbcs", errors="replace").strip() if value else ""

    def _check(self, code, operation):
        if code == 0:
            return
        message = SDK_ERRORS.get(code, "Błąd biblioteki.")
        if code in (9, 10):
            details = self._get_option("LastError")
            if details:
                message = f"{message} {details}"
        raise SDKError(f"{operation} [SDK {code}] — {message}")

    def _set_option(self, key, value):
        code = self.dll.I1_SetOption(key.encode("ascii"), value.encode("ascii"))
        self._check(code, f"Ustawienie {key} = {value}")

    def device_info(self):
        self._check(self.dll.I1_IsConnected(), "Połączenie")
        modes = self._get_option("AvailableMeasurementModes").split(";")
        supported = {mode.strip() for mode in modes if mode.strip()}
        serial = self._get_option("SerialNumber")
        version = self._get_option("Version")
        return serial, version, supported

    def _select_mode(self, mode):
        _, _, supported = self.device_info()
        if supported and mode not in supported:
            raise SDKError(f"Urządzenie nie obsługuje trybu „{MODE_NAMES[mode]}”.")
        if self._get_option("MeasurementMode") != mode:
            self._set_option("MeasurementMode", mode)

    def calibrate(self, mode):
        self._select_mode(mode)
        self._check(self.dll.I1_Calibrate(), "Kalibracja")

    def _read_values(self, read, count, label):
        buffer = (ct.c_float * count)()
        self._check(read(buffer, 0), label)
        values = tuple(buffer)
        if not all(map(math.isfinite, values)):
            raise SDKError(f"{label} — SDK zwróciło wartości nieliczbowe lub nieskończone.")
        return values

    def _tristimulus(self, color_space):
        self._set_option(COLOR_SPACE, color_space)
        return self._read_values(self.dll.I1_GetTriStimulus, 3, color_space)

    def _wait_for_button(self, cancel, waiting):
        waiting.set()
        try:
            while not cancel.wait(0.05):
                code = self.dll.I1_KeyPressed()
                if code == KEY_NOT_PRESSED:
                    continue
                self._check(code, "Przycisk głowicy")
                return not cancel.is_set()
            return False
        finally:
            waiting.clear()

    def measure_series(self, mode, observer, illuminant, white_y, outputs, *, cancel, waiting, on_result):
        if cancel.is_set():
            return
        self._select_mode(mode)
        ambient = mode == AMBIENT
        self._set_option(ILLUMINATION, "Emission" if ambient else illuminant)
        self._set_option("Colorimetric.Observer", OBSERVERS[observer])
        if not ambient:
            self._set_option("Colorimetric.WhiteBase", "Absolute")
        if self._get_option("DeviceType") == "EyeOneDisplay":
            raise SDKError("Oczekiwanie na przycisk wymaga głowicy z przyciskiem pomiaru.")
        # A button event from before the start of the series is consumed and discarded.
        code = self.dll.I1_KeyPressed()
        if code != KEY_NOT_PRESSED:
            self._check(code, "Uzbrajanie pomiaru")
        while self._wait_for_button(cancel, waiting) and not cancel.is_set():
            self._check(self.dll.I1_TriggerMeasurement(), "Pomiar")
            on_result(self._read_measurement(ambient, illuminant, observer, white_y, outputs))

    def _read_measurement(self, ambient, illuminant, observer, white_y, outputs):
        data, errors = {}, {}
        if "Widmo" in outputs:
            try:
                data["Widmo"] = self._read_values(
                    self.dll.I1_GetSpectrum, len(WAVELENGTHS), "Widmo"
                )
            except SDKError as exc:
                errors["Widmo"] = str(exc)

        if "XYZ" in outputs or (ambient and "Lab" in outputs):
            try:
                xyz = self._tristimulus("CIEXYZ")
                if "XYZ" in outputs:
                    data["XYZ"] = xyz
            except SDKError as exc:
                for name in ("XYZ", "Lab") if ambient else ("XYZ",):
                    if name in outputs:
                        errors[name] = str(exc)
            else:
                if ambient and "Lab" in outputs:
                    try:
                        data["Lab"] = xyz_to_lab(xyz, illuminant, observer, white_y)
                    except SDKError as exc:
                        errors["Lab"] = str(exc)

        if not ambient and "Lab" in outputs:
            try:
                data["Lab"] = self._tristimulus("CIELab")
            except SDKError as exc:
                errors["Lab"] = str(exc)
        return data, errors
