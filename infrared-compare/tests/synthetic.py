"""Made-up infrared files in NIST's JCAMP-DX layout, and a stand-in for NIST that answers with them.

No test uses a NIST spectrum. The three files in tests/fixtures/ were written by `synthetic_jcamp` (see the README
there), and `FakeNist` answers every request a test makes.
"""

import urllib.parse
from pathlib import Path

import numpy as np

SYNTHETIC = "Synthetic test file written for the infrared-compare tests. Not measured data."

# The synthetic gases: (name, CAS number, bands as (wavelength in microns, height)).
AMMONIA = ("Ammonia", "7664-41-7", ((10.4, 1.0), (6.1, 0.3), (3.0, 0.2)))
CARBON_DIOXIDE = ("Carbon dioxide", "124-38-9", ((4.3, 1.0), (15.0, 0.6)))
WATER = ("Water", "7732-18-5", ((2.7, 0.8), (6.3, 1.0)))
GASES = (AMMONIA, CARBON_DIOXIDE, WATER)


def _absorbance_at(microns, bands_um, width_um=0.12):
    """Made-up absorbance: one Gaussian band per (wavelength in microns, height)."""
    total = np.zeros_like(microns)
    for centre_um, height in bands_um:
        total += height * np.exp(-0.5 * ((microns - centre_um) / width_um) ** 2)
    return total


def synthetic_jcamp(gas=AMMONIA, *, x_units="1/CM", y_units="ABSORBANCE", state="gas", y_factor=0.0001, extra=""):
    """A made-up infrared file in NIST's JCAMP-DX layout: ten y values a line after each x."""
    name, cas, bands_um = gas
    x = {
        "1/CM": np.arange(500.0, 4000.1, 10.0),  # 20 down to 2.5 microns
        "MICROMETERS": np.arange(2.5, 20.01, 0.05),
    }[x_units]
    microns = {"1/CM": 1e4 / x, "MICROMETERS": x}[x_units]
    y = _absorbance_at(microns, bands_um)
    if "TRANSMI" in y_units:
        y = 10.0 ** (-y)
    if "%" in y_units:
        y = 100.0 * y
    lines = [
        f"##TITLE={name}",
        "##JCAMP-DX=4.24",
        "##DATA TYPE=INFRARED SPECTRUM",
        f"##ORIGIN={SYNTHETIC}",
        "##OWNER=Rakiura (tests)",
        "Made up for the tests, so nobody's copyright.",  # a value that runs over two lines, as NIST's OWNER does
        f"##CAS REGISTRY NO={cas}",
        f"##STATE={state}",
        f"##XUNITS={x_units}",
        f"##YUNITS={y_units}",
        "##XFACTOR=1.0",
        f"##YFACTOR={y_factor}",
        f"##DELTAX={x[1] - x[0]}",
        f"##FIRSTX={x[0]}",
        f"##LASTX={x[-1]}",
        f"##NPOINTS={x.size}",
        *([extra] if extra else []),
        "##XYDATA=(X++(Y..Y))",
    ]
    for start in range(0, x.size, 10):
        values = " ".join(f"{value / y_factor:.0f}" for value in y[start : start + 10])
        lines.append(f"{x[start]:.1f} {values}")
    return "\n".join([*lines, "##END=", ""])


def species_page(name, cas, formula=""):
    """The parts of a NIST species page the lookup reads: its heading, formula and CAS number."""
    formula_line = f'<li><strong><a title="IUPAC definition">Formula</a>:</strong> {formula}</li>' if formula else ""
    return (
        f'<html><h1 id="Top">{name}</h1><ul>{formula_line}'
        f"<li><strong>CAS Registry Number:</strong> {cas}</li></ul></html>"
    )


def results_page(*entries):
    """NIST's list of matches. Each entry is (NIST id, name, formula or "")."""
    items = "".join(
        f'<li><a href="/cgi/cbook.cgi?ID={nist_id}&amp;Units=SI">{name}</a>' + (f"  ({formula})" if formula else "")
        + "</li>"
        for nist_id, name, formula in entries
    )  # fmt: skip
    return f"<html><h1>Search Results</h1><ol>{items}</ol></html>"


NOT_FOUND_PAGE = "<html><h1>Name Not Found</h1></html>"
SPECTRUM_NOT_FOUND = (404, "##TITLE=Spectrum not found.\n##END=\n")


class FakeNist:
    """Stands in for webbook.nist.gov: answers each request from a table and keeps the requests it got."""

    def __init__(self):
        self.pages = {}  # (field, value in lower case) -> page text, for the searches
        self.spectra = {}  # (CAS id such as "C7664417", index) -> JCAMP-DX text
        self.asked = []

    def add(self, gas, *texts):
        """List a gas under its name and CAS number, with its spectra in NIST's order."""
        name, cas, _ = gas
        self.pages["Name", name.lower()] = self.pages["ID", cas] = species_page(name, cas)
        for index, text in enumerate(texts):
            self.spectra["C" + cas.replace("-", ""), index] = text

    def get(self, query):
        fields = dict(urllib.parse.parse_qsl(query))
        self.asked.append(fields)
        if "JCAMP" in fields:
            text = self.spectra.get((fields["JCAMP"], int(fields["Index"])))
            return (200, text) if text else SPECTRUM_NOT_FOUND
        for field in ("Name", "ID", "Formula"):
            if field in fields:
                return 200, self.pages.get((field, fields[field].lower()), NOT_FOUND_PAGE)
        raise AssertionError(fields)

    def spectrum_requests(self):
        return [fields for fields in self.asked if "JCAMP" in fields]


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture_path(gas):
    return FIXTURES / f"{gas[1]}.jdx"


def write_fixtures():
    """Write the three files in tests/fixtures/: `uv run python -m tests.synthetic`."""
    for gas in GASES:
        fixture_path(gas).write_text(synthetic_jcamp(gas), encoding="utf-8")


if __name__ == "__main__":
    write_fixtures()
