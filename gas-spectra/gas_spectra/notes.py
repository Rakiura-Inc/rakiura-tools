"""What goes under the plot: for each gas what was measured, the range the data cover and its NIST page; the
credit; NIST's citation for each collection."""

from __future__ import annotations

from datetime import date

from .figure import between, scaled_over
from .jcamp import ABSORBANCE_PER_AMOUNT, CUT_OFF_ABSORBANCE, Spectrum

CITATION_GUIDE = "https://webbook.nist.gov/cgi/cbook.cgi?Contrib="
TERMS = "https://www.nist.gov/srd/public-law"
WEBBOOK_HOME = "https://webbook.nist.gov/chemistry/"
# NIST's recommended citation names the collection a spectrum belongs to (the file's "$NIST SOURCE"). NIST's
# citation guide, linked beside it, gives the full form with the editors.
COLLECTIONS = {
    "MSDC-IR": 'NIST Mass Spectrometry Data Center, "Infrared Spectra"',
    "COBLENTZ": 'Coblentz Society, Inc., "Evaluated Infrared Reference Spectra"',
    "QUANT-IR": 'NIST, "Quantitative Infrared Database"',
}
UNNAMED_COLLECTION = '"Infrared Spectra"'
BOOK = (
    "NIST Chemistry WebBook, NIST Standard Reference Database Number 69, National Institute of Standards and "
    "Technology, Gaithersburg MD, 20899, https://doi.org/10.18434/T4D303"
)


def from_nist(spectra: list[Spectrum]) -> bool:
    """True when every spectrum was fetched from NIST (each has its NIST page)."""
    return all(found.page for found in spectra)


def _retrieved(when: date) -> str:
    return f"retrieved {when:%B} {when.day}, {when.year}"


def credit(spectra: list[Spectrum], retrieved: date | None = None) -> str:
    """The credit line in the plot: NIST's, or the files' when a person uploaded them."""
    if not from_nist(spectra):
        return "Spectra from files you uploaded."
    retrieved = retrieved or date.today()
    return (
        f"Spectra: NIST Chemistry WebBook, NIST Standard Reference Database 69, {_retrieved(retrieved)}.<br>"
        "Copyright U.S. Secretary of Commerce, all rights reserved. For your own use: do not publish this plot."
    )


def _giver(found: Spectrum) -> str:
    return "NIST" if found.page else "The file"


def measured_line(found: Spectrum) -> str:
    """One line on what was measured and how it is shown here."""
    as_measured = found.measured_as.strip().lower() or "units not given"
    against = found.x_units.strip().lower() or "units not given"
    shown = "shown here as absorbance against wavelength"
    if found.from_transmittance:
        shown = "turned into absorbance (minus log10 of the transmittance) against wavelength"
    if as_measured.upper().startswith(ABSORBANCE_PER_AMOUNT):
        as_measured = f"absorbance for a set amount of gas ({as_measured})"
    return f"{_giver(found)} gives {as_measured} against {against}, {shown}."


def cut_off(found: Spectrum, microns: tuple[float, float]) -> bool:
    """True when the curve reaches the cut-off for no light getting through, over the range it is scaled on."""
    inside = between(found, scaled_over(microns))
    return found.from_transmittance and bool((found.absorbance[inside] >= CUT_OFF_ABSORBANCE).any())


def about(found: Spectrum, microns: tuple[float, float]) -> list[str]:
    """Markdown lines about one spectrum: state, units, range covered, source and where to open it on NIST."""
    shortest_um, longest_um = found.covers_um
    state = found.state.rstrip(" ;.") or "not given"
    source = found.source.rstrip(".") or "not given"
    lines = [
        f"{_giver(found)} gives its state as: {state}.",
        measured_line(found),
        f"The data run from {shortest_um:.1f} to {longest_um:.1f} microns. Source: {source}.",
    ]
    if cut_off(found, microns):
        lines.append(
            "No light got through at its strongest feature. The curve is cut off there (at absorbance 3), so that "
            "feature's real height is not known."
        )
    if found.page:
        lines.append(f"[Open this spectrum on NIST]({found.page})")
    return lines


def citations(spectra: list[Spectrum], retrieved: date | None = None) -> list[str]:
    """NIST's recommended citation for each collection the spectra come from."""
    retrieved = retrieved or date.today()
    collections = sorted({COLLECTIONS.get(found.collection, UNNAMED_COLLECTION) for found in spectra})
    return [f"{collection} in {BOOK}, ({_retrieved(retrieved)})." for collection in collections]


def heights_note(microns: tuple[float, float]) -> str:
    """The plain line on why heights cannot be compared between gases."""
    low_um, high_um = scaled_over(microns)
    return (
        "Heights are not comparable between gases. The spectra were measured with different or unstated amounts "
        f"of gas, so each curve is scaled to its own strongest feature between {low_um:g} and {high_um:g} microns. "
        "A low stretch means weak compared with that gas's own strongest feature, not zero."
    )
