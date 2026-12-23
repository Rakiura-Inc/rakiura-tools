"""Reading JCAMP-DX files: both kinds of y, both kinds of x, NIST's quirks, and plain lines for what it cannot read."""

import numpy as np
import pytest

from infrared_compare import jcamp

from .synthetic import CARBON_DIOXIDE, SYNTHETIC, synthetic_jcamp


def _peak_um(found):
    return float(found.wavelength_um[np.argmax(found.absorbance)])


def test_an_absorbance_file_in_wavenumbers_lands_on_wavelength_in_microns():
    found = jcamp.parse(synthetic_jcamp())
    assert (found.name, found.cas, found.state) == ("Ammonia", "7664-41-7", "gas")
    assert found.source == SYNTHETIC  # the second line of OWNER did not leak into another field
    assert found.measured_as == "ABSORBANCE" and found.x_units == "1/CM"
    assert np.all(np.diff(found.wavelength_um) > 0)  # short wavelengths first
    assert found.covers_um == pytest.approx((2.5, 20.0))
    assert _peak_um(found) == pytest.approx(10.4, abs=0.06)
    assert found.absorbance.max() == pytest.approx(1.0, abs=0.01)
    assert jcamp.is_gas(found.state) and not found.from_transmittance


@pytest.mark.parametrize("y_units", ["TRANSMITTANCE", "% TRANSMITTANCE"])
def test_a_transmittance_file_becomes_the_same_absorbance(y_units):
    as_absorbance = jcamp.parse(synthetic_jcamp())
    as_transmittance = jcamp.parse(synthetic_jcamp(y_units=y_units, y_factor=0.00001))
    assert as_transmittance.measured_as == y_units and as_transmittance.from_transmittance
    assert as_transmittance.absorbance == pytest.approx(as_absorbance.absorbance, abs=0.002)
    assert _peak_um(as_transmittance) == _peak_um(as_absorbance)


def test_percent_transmittance_is_recognised_by_its_values_when_the_units_do_not_say():
    assert jcamp.absorbance(np.array([100.0, 50.0, 10.0]), "TRANSMITTANCE") == pytest.approx([0.0, 0.30103, 1.0])
    shares = np.array([1.02, 0.5, 0.1])  # a digitised share a little over 1 is still a share
    assert jcamp.absorbance(shares, "TRANSMITTANCE") == pytest.approx([-0.0086, 0.30103, 1.0], abs=1e-4)


def test_no_light_getting_through_is_cut_off_at_absorbance_3():
    assert jcamp.absorbance(np.array([0.0, -0.01, 1.0]), "TRANSMITTANCE") == pytest.approx([3.0, 3.0, 0.0])


@pytest.mark.parametrize("x_units", ["1/CM", "MICROMETERS"])
def test_both_kinds_of_x_axis_put_the_band_at_the_same_wavelength(x_units):
    found = jcamp.parse(synthetic_jcamp(x_units=x_units))
    assert found.x_units == x_units
    assert _peak_um(found) == pytest.approx(10.4, abs=0.06)
    assert found.covers_um == pytest.approx((2.5, 20.0))
    assert np.all(np.diff(found.wavelength_um) > 0)


def test_the_files_factors_and_comments_are_honoured():
    text = """##TITLE=Made up
##STATE=gas
##XUNITS=MICROMETERS
##YUNITS=ABSORBANCE
##XFACTOR=0.001  $$ x is written in thousandths of a micron
##YFACTOR=0.5
##DELTAX=1.0
##XYDATA=(X++(Y..Y))
2000 0 2 4 $$ three points from 2 microns
5000 6 8
##END=
"""
    found = jcamp.parse(text)
    assert found.wavelength_um == pytest.approx([2.0, 3.0, 4.0, 5.0, 6.0])
    assert found.absorbance == pytest.approx([0.0, 1.0, 2.0, 3.0, 4.0])


def test_a_file_without_deltax_spaces_its_points_evenly_from_first_to_last():
    text = synthetic_jcamp().replace("##DELTAX=10.0\n", "")
    assert jcamp.parse(text).wavelength_um == pytest.approx(jcamp.parse(synthetic_jcamp()).wavelength_um)


def test_a_file_that_runs_from_high_x_to_low_keeps_its_points_in_order():
    """Some of NIST's files run from 4000 down to 625 1/cm and still give DELTAX=1, with no minus sign."""
    text = """##TITLE=Made up
##STATE=gas
##XUNITS=1/CM
##YUNITS=ABSORBANCE
##DELTAX=1
##FIRSTX=2005
##LASTX=2000
##NPOINTS=6
##XYDATA=(X++(Y..Y))
2005 1 2 3
2002 4 5 6
##END=
"""
    found = jcamp.parse(text)
    assert 1e4 / found.wavelength_um == pytest.approx([2005, 2004, 2003, 2002, 2001, 2000])
    assert found.absorbance == pytest.approx([1, 2, 3, 4, 5, 6])


def test_a_minus_sign_on_deltax_is_kept_when_the_file_gives_no_first_and_last_x():
    text = "##TITLE=Made up\n##XUNITS=MICROMETERS\n##YUNITS=ABSORBANCE\n##DELTAX=-0.5\n##XYDATA=(X++(Y..Y))\n3 1 2 3\n"
    found = jcamp.parse(text)
    assert found.wavelength_um == pytest.approx([2.0, 2.5, 3.0])
    assert found.absorbance == pytest.approx([3, 2, 1])


def test_nists_quantitative_files_are_read_as_absorbance_against_wavenumber():
    """They write the wavenumber unit as cm-1 and give absorbance for a set amount of gas."""
    usual = jcamp.parse(synthetic_jcamp())
    quantitative = synthetic_jcamp().replace("##XUNITS=1/CM", "##XUNITS=cm-1")
    quantitative = quantitative.replace("##YUNITS=ABSORBANCE", "##YUNITS=(micromol/mol)-1m-1 (base 10)")
    found = jcamp.parse(quantitative)
    assert found.wavelength_um == pytest.approx(usual.wavelength_um)
    assert found.absorbance == pytest.approx(usual.absorbance)


def test_a_file_holding_two_spectra_gives_the_first_never_a_mix_of_both():
    found = jcamp.parse(synthetic_jcamp() + synthetic_jcamp(CARBON_DIOXIDE))
    alone = jcamp.parse(synthetic_jcamp())
    assert (found.name, found.cas) == ("Ammonia", "7664-41-7")
    assert found.absorbance == pytest.approx(alone.absorbance)


def test_a_file_that_nests_spectra_is_not_read():
    nested = "##TITLE=Two spectra\n##BLOCKS=2\n" + synthetic_jcamp() + synthetic_jcamp(CARBON_DIOXIDE) + "##END=\n"
    with pytest.raises(jcamp.UnreadableSpectrumError, match="nests several spectra"):
        jcamp.parse(nested)


@pytest.mark.parametrize(
    ("change", "says"),
    [
        (("##YUNITS=ABSORBANCE", "##YUNITS=KUBELKA-MUNK"), 'y axis is in "KUBELKA-MUNK"'),
        (("##XUNITS=1/CM", "##XUNITS=SECONDS"), 'x axis is in "SECONDS"'),
        (("500.0 ", "500.0 @A1b "), "packed form"),
    ],
)
def test_units_it_does_not_know_stop_with_a_plain_line_not_a_wrong_plot(change, says):
    with pytest.raises(jcamp.UnreadableSpectrumError, match=says):
        jcamp.parse(synthetic_jcamp().replace(*change))


@pytest.mark.parametrize("text", ["##TITLE=Glycine\n##NPOINTS=0\n##END=\n", "not a spectrum at all", ""])
def test_a_file_with_no_spectrum_in_it_says_so(text):
    with pytest.raises(jcamp.UnreadableSpectrumError, match="holds no spectrum"):
        jcamp.parse(text)
