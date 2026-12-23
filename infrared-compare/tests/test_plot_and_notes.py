"""The shared axis, the interactive plot and what is written under it."""

import dataclasses
from datetime import date

import numpy as np
import pytest

from infrared_compare import figure, jcamp, notes

from .synthetic import AMMONIA, CARBON_DIOXIDE, WATER, synthetic_jcamp

PAGE = "https://webbook.nist.gov/cgi/cbook.cgi?ID=C7664417&Units=SI&Type=IR-SPEC&Index=0#IR-SPEC"


def three(*, from_nist=True):
    spectra = [jcamp.parse(synthetic_jcamp(gas)) for gas in (AMMONIA, CARBON_DIOXIDE, WATER)]
    if from_nist:
        spectra = [dataclasses.replace(found, page=PAGE, collection="COBLENTZ") for found in spectra]
    return spectra


def test_each_gas_is_scaled_to_its_own_strongest_feature_between_1_and_12_microns():
    wavelength, share = figure.scaled(jcamp.parse(synthetic_jcamp()))
    assert wavelength.min() >= 2.5 and wavelength.max() <= 12.0
    assert share.min() == 0.0 and share.max() == 1.0


def test_a_closer_look_keeps_the_heights_so_a_quiet_stretch_is_not_stretched_to_full_height():
    found = jcamp.parse(synthetic_jcamp(CARBON_DIOXIDE))  # strongest at 4.3 microns, quiet from 8 to 12
    _, share = figure.scaled(found, (8.0, 12.0))
    assert share.max() < 0.05


@pytest.mark.parametrize(
    ("drawn", "heights_over"), [((1.0, 12.0), (1.0, 12.0)), ((8.0, 12.0), (1.0, 12.0)), ((2.0, 20.0), (1.0, 20.0))]
)
def test_heights_are_measured_over_1_to_12_microns_or_wider_when_more_is_drawn(drawn, heights_over):
    assert figure.scaled_over(drawn) == heights_over


def test_scaling_outside_the_data_or_over_a_flat_stretch_gives_nothing_to_draw():
    found = jcamp.parse(synthetic_jcamp())
    wavelength, share = figure.scaled(found, (0.5, 1.0))
    assert wavelength.size == 0 and share.size == 0
    flat = dataclasses.replace(found, absorbance=np.ones_like(found.absorbance))
    assert not figure.scaled(flat)[1].any()


def test_the_plot_draws_the_gas_as_a_line_and_the_others_as_shaded_areas():
    fig = figure.figure(three(), credit="credit line")
    names = [trace.name for trace in fig.data]
    assert names == ["Carbon dioxide", "Water", "Ammonia"]  # the gas last, so it is drawn on top
    gas = fig.data[-1]
    assert gas.fill is None and gas.line.color == figure.GAS_COLOUR
    assert all(trace.fill == "tozeroy" for trace in fig.data[:-1])
    assert list(fig.layout.xaxis.range) == [1.0, 12.0]
    assert fig.layout.yaxis.showticklabels is False  # scaled per gas, so the numbers would mean nothing
    assert any(note.text == "credit line" for note in fig.layout.annotations)


def test_the_range_where_a_gas_has_no_data_is_greyed_and_labelled():
    fig = figure.figure(three())  # the synthetic files start at 2.5 microns
    (shape,) = fig.layout.shapes
    assert (shape.x0, shape.x1) == pytest.approx((1.0, 2.5))
    assert any("No data here" in note.text for note in fig.layout.annotations)


def test_hover_gives_both_wavelength_and_wavenumber():
    gas = figure.figure(three()).data[-1]
    wavelength, wavenumber = gas.customdata[0]
    assert wavenumber == pytest.approx(1e4 / wavelength)
    assert "microns" in gas.hovertemplate and "1/cm" in gas.hovertemplate


def test_the_wavenumber_axis_keeps_every_feature_where_it_was():
    by_wavelength = figure.figure(three(), (2.0, 10.0))
    by_wavenumber = figure.figure(three(), (2.0, 10.0), axis="wavenumber")
    assert list(by_wavenumber.layout.xaxis.range) == pytest.approx([5000.0, 1000.0])  # high on the left
    assert by_wavenumber.data[-1].x == pytest.approx(1e4 / np.asarray(by_wavelength.data[-1].x))
    assert by_wavenumber.layout.xaxis.title.text == "wavenumber (1/cm)"


def test_spectra_from_nist_carry_nists_credit_and_citation():
    when = date(2026, 12, 23)
    assert notes.credit(three(), when).startswith(
        "Spectra: NIST Chemistry WebBook, NIST Standard Reference Database 69, retrieved December 23, 2026."
    )
    assert "do not publish this plot" in notes.credit(three(), when)
    (citation,) = notes.citations(three(), when)
    assert citation.startswith('Coblentz Society, Inc., "Evaluated Infrared Reference Spectra" in NIST Chemistry')
    assert "https://doi.org/10.18434/T4D303" in citation and citation.endswith("(retrieved December 23, 2026).")


def test_uploaded_files_are_never_credited_to_nist():
    assert notes.credit(three(from_nist=False)) == "Spectra from files you uploaded."
    assert not notes.from_nist(three(from_nist=False))
    lines = notes.about(three(from_nist=False)[0], figure.RANGE_MICRONS)
    assert lines[0].startswith("The file gives") and not any("NIST" in line for line in lines)


def test_under_the_plot_each_gas_says_what_was_measured_and_links_its_nist_page():
    lines = notes.about(three()[0], figure.RANGE_MICRONS)
    assert lines[0] == "NIST gives its state as: gas."
    assert lines[1] == "NIST gives absorbance against 1/cm, shown here as absorbance against wavelength."
    assert lines[2].startswith("The data run from 2.5 to 20.0 microns.")
    assert lines[-1] == f"[Open this spectrum on NIST]({PAGE})"


def test_transmittance_is_said_to_be_turned_into_absorbance_and_a_cut_off_feature_is_named():
    found = jcamp.parse(synthetic_jcamp(y_units="TRANSMITTANCE", y_factor=0.00001))
    assert not notes.cut_off(found, figure.RANGE_MICRONS)
    no_light = 10.0 ** -np.maximum(found.absorbance, 0) * (np.abs(found.wavelength_um - 10.4) > 0.05)
    found = dataclasses.replace(found, absorbance=jcamp.absorbance(no_light, "TRANSMITTANCE"))
    assert "turned into absorbance (minus log10 of the transmittance)" in notes.measured_line(found)
    assert notes.cut_off(found, figure.RANGE_MICRONS)
    assert any("cut off there (at absorbance 3)" in line for line in notes.about(found, figure.RANGE_MICRONS))


def test_the_heights_note_names_the_range_the_curves_are_scaled_over():
    assert "between 1 and 12 microns" in notes.heights_note((8.0, 12.0))
    assert "between 1 and 20 microns" in notes.heights_note((2.0, 20.0))
