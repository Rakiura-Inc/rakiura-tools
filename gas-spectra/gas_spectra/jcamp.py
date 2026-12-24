"""Read a JCAMP-DX infrared file as absorbance against wavelength in microns.

NIST's files differ in units (absorbance or transmittance, wavenumber or wavelength). Every file read here ends
up on one axis: absorbance, against wavelength in microns, short wavelengths first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

MICRONS_PER_CM = 1e4  # wavelength in microns = 10,000 / wavenumber in 1/cm
WAVENUMBER_UNITS = ("1/CM", "CM-1")  # NIST writes 1/CM in most files and cm-1 in its quantitative ones
# NIST's quantitative spectra give absorbance for one part per million of gas over one metre of path, as
# "(micromol/mol)-1m-1 (base 10)". That is absorbance for a set amount of gas, so it is drawn as absorbance.
ABSORBANCE_PER_AMOUNT = "(MICROMOL/MOL)-1M-1"
# A transmittance file holds shares of light (0 to 1) or percent (0 to 100). Digitised shares can run a
# little over 1, so only values well above 1 are read as percent.
PERCENT_ABOVE = 2.0
# Where no light got through, absorbance is infinite. The curve is cut off at absorbance 3 (0.1% of the light).
LOWEST_TRANSMITTANCE = 1e-3
CUT_OFF_ABSORBANCE = -np.log10(LOWEST_TRANSMITTANCE)

SEVERAL_SPECTRA = "This file nests several spectra, which this tool does not read."
PACKED = "This spectrum is written in a packed form this tool does not read."
NO_SPECTRUM = "This file holds no spectrum (NIST sometimes has only a scanned image)."

_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?")
_PACKED = re.compile(r"[@%A-DF-Za-df-z]")  # JCAMP's packed number forms write digits as letters
_LABEL_NOISE = re.compile(r"[\s\-/_]")  # JCAMP labels match whatever their spaces, dashes, slashes and underscores


class InfraredError(Exception):
    """Something this tool cannot do. The message is one plain line saying what to do next."""


class UnreadableSpectrumError(InfraredError):
    """The file is not a JCAMP-DX spectrum this tool can put on the shared axis."""


@dataclass(frozen=True, eq=False)
class Spectrum:
    """One infrared spectrum on the shared axis: absorbance against wavelength in microns, short wavelengths first.

    `absorbance` is as measured, or minus log10 of the transmittance; it is not scaled. `measured_as`, `x_units`,
    `state` and `source` are the file's own words (YUNITS, XUNITS, STATE, ORIGIN). `page` is where the spectrum
    can be opened on NIST; it is empty for a file a person uploaded."""

    name: str
    cas: str
    wavelength_um: np.ndarray
    absorbance: np.ndarray
    measured_as: str
    x_units: str
    state: str
    source: str
    collection: str = ""
    page: str = ""

    @property
    def covers_um(self) -> tuple[float, float]:
        """The shortest and longest wavelength measured, in microns."""
        return float(self.wavelength_um.min()), float(self.wavelength_um.max())

    @property
    def from_transmittance(self) -> bool:
        """True when the file gave transmittance, which this tool turned into absorbance."""
        return "TRANSMI" in self.measured_as.upper()


def is_gas(state: str) -> bool:
    """True for a JCAMP STATE such as "gas" or "GAS (50 mmHg, N2 ADDED)" or "VAPOR"."""
    return state.strip().upper().startswith(("GAS", "VAPOR", "VAPOUR"))


def read_header(text: str) -> tuple[dict[str, str], list[str]]:
    """A JCAMP-DX file as its header ({LABEL: value}, labels in capitals with no spaces) and its data lines.

    Some of NIST's files hold two spectra one after the other, each from its own TITLE to its own END. Only the
    first is read, so the points of two spectra never land on one axis. A file that nests spectra inside one
    another is not read at all."""
    header: dict[str, str] = {}
    data_lines: list[str] = []
    label = ""
    for raw_line in text.splitlines():
        line = raw_line.split("$$")[0].rstrip()  # $$ starts a comment
        if line.startswith("##"):
            name, _, value = line[2:].partition("=")
            label = _LABEL_NOISE.sub("", name).upper()
            if label == "END":
                break
            if label in {"TITLE", "XYDATA"} and label in header:
                raise UnreadableSpectrumError(SEVERAL_SPECTRA)
            header[label] = value.strip()
        elif label == "XYDATA":
            data_lines.append(line)
        elif label and line.strip():
            header[label] += " " + line.strip()  # a long value runs over several lines
    return header, data_lines


def number(header: dict[str, str], label: str, default: float) -> float:
    """A header value as a number, or the default when the file leaves it out."""
    found = _NUMBER.search(header.get(label, ""))
    return float(found.group()) if found else default


def _points(header: dict[str, str], data_lines: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """The file's x and y values, in its own units, with its XFACTOR and YFACTOR applied.

    NIST writes infrared data as (X++(Y..Y)): each line is one x, then y values an even step apart."""
    x_factor = number(header, "XFACTOR", 1.0)
    y_factor = number(header, "YFACTOR", 1.0)
    # The gap between y values: DELTAX, or worked out from the first x, the last x and the number of points.
    points = number(header, "NPOINTS", 2.0)
    run = number(header, "LASTX", 0.0) - number(header, "FIRSTX", 0.0)
    step = number(header, "DELTAX", run / max(points - 1, 1))
    if step * run < 0:  # some of NIST's files run from high x to low and give DELTAX without its minus sign
        step = -step
    x_values: list[float] = []
    y_values: list[float] = []
    for line in data_lines:
        if _PACKED.search(line):
            raise UnreadableSpectrumError(PACKED)
        numbers = [float(token) for token in _NUMBER.findall(line)]
        if not numbers:
            continue
        first_x = numbers[0] * x_factor
        x_values += [first_x + position * step for position in range(len(numbers) - 1)]
        y_values += [y * y_factor for y in numbers[1:]]
    return np.array(x_values), np.array(y_values)


def wavelength_um(x: np.ndarray, x_units: str) -> np.ndarray:
    """The file's x values as wavelength in microns. x_units is the file's XUNITS: 1/CM, cm-1 or MICROMETERS."""
    units = x_units.strip().upper()
    if units in WAVENUMBER_UNITS:
        return MICRONS_PER_CM / x
    if units == "MICROMETERS":
        return x
    message = f'This spectrum\'s x axis is in "{x_units}", which this tool does not know.'
    raise UnreadableSpectrumError(message)


def absorbance(y: np.ndarray, y_units: str) -> np.ndarray:
    """The file's y values as absorbance. y_units is the file's YUNITS: ABSORBANCE, TRANSMITTANCE, or the
    absorbance for a set amount of gas that NIST's quantitative spectra give.

    Transmittance T (the share of light that got through, 0 to 1, or in percent) becomes minus log10 of T, cut
    off at absorbance 3 where almost no light got through."""
    units = y_units.strip().upper()
    if units.startswith(("ABSORBANCE", ABSORBANCE_PER_AMOUNT)):
        return y
    if "TRANSMI" in units:  # TRANSMITTANCE or TRANSMISSION, with or without a percent sign
        in_percent = "%" in units or "PERCENT" in units or y.max() > PERCENT_ABOVE
        share = y / 100.0 if in_percent else y
        return -np.log10(np.clip(share, LOWEST_TRANSMITTANCE, None))
    message = f'This spectrum\'s y axis is in "{y_units}", which this tool does not know.'
    raise UnreadableSpectrumError(message)


def parse(text: str) -> Spectrum:
    """A JCAMP-DX infrared file as a Spectrum: absorbance against wavelength in microns."""
    header, data_lines = read_header(text)
    x, y = _points(header, data_lines)
    measured = x > 0  # a wavenumber of 0 has no wavelength
    if not measured.any():
        raise UnreadableSpectrumError(NO_SPECTRUM)
    microns = wavelength_um(x[measured], header.get("XUNITS", ""))
    order = np.argsort(microns)
    return Spectrum(
        name=header.get("TITLE", ""),
        cas=header.get("CASREGISTRYNO", ""),
        wavelength_um=microns[order],
        absorbance=absorbance(y[measured], header.get("YUNITS", ""))[order],
        measured_as=header.get("YUNITS", ""),
        x_units=header.get("XUNITS", ""),
        state=header.get("STATE", ""),
        source=header.get("ORIGIN", ""),
        collection=header.get("$NISTSOURCE", ""),
    )
