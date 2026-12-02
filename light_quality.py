"""CCT i ogólny wskaźnik oddawania barw z widma światła padającego."""

import math

from eye_one import WAVELENGTHS


def light_quality(spectrum):
    if len(spectrum) != len(WAVELENGTHS) or not all(map(math.isfinite, spectrum)):
        raise ValueError("Niepełne lub niepoprawne widmo do obliczenia CCT i CRI.")
    peak = max(spectrum)
    if peak <= 0:
        raise ValueError("Widmo bez dodatniego sygnału do obliczenia CCT i CRI.")

    import colour
    from colour.temperature import uv_to_CCT_Robertson1968

    # Ujemne próbki po korekcji tła nie opisują mocy promieniowania.
    sd = colour.SpectralDistribution(
        [max(0.0, value) / peak for value in spectrum], WAVELENGTHS
    )
    sd.align(
        colour.SpectralShape(360, 780, 1),
        interpolator=colour.LinearInterpolator,
        extrapolator_kwargs={"method": "Constant", "left": 0, "right": 0},
    )
    cmfs = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"]

    def chromaticity_uv(distribution):
        x, y, z = colour.sd_to_XYZ(distribution, cmfs)
        total = x + 15 * y + 3 * z
        return 4 * x / total, 6 * y / total

    uv = chromaticity_uv(sd)
    cct, duv = uv_to_CCT_Robertson1968(uv)
    if not math.isfinite(cct) or not math.isfinite(duv) or abs(duv) > 0.05 or cct <= 0:
        raise ValueError("Chromatyczność poza zakresem obliczania CCT i CRI.")

    ra = None
    if cct < 5000:
        reference = colour.sd_blackbody(cct, sd.shape)
    elif cct <= 25000:
        reference = colour.sd_CIE_illuminant_D_series(colour.temperature.CCT_to_xy_CIE_D(cct))
    else:
        reference = None
    if reference is not None and math.dist(uv, chromaticity_uv(reference)) <= 0.0054:
        value = float(colour.colour_rendering_index(sd, method="CIE 1995"))
        if math.isfinite(value):
            ra = value
    return float(cct), ra
