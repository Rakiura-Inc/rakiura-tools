"""The Streamlit app, run headless with Streamlit's own test runner, against the stand-in for NIST."""

import urllib.error
from pathlib import Path

from streamlit.testing.v1 import AppTest

from infrared_compare import nist

from .synthetic import AMMONIA, results_page, synthetic_jcamp

APP = str(Path(__file__).resolve().parent.parent / "app.py")
TIMEOUT_S = 30


def started():
    app = AppTest.from_file(APP, default_timeout=TIMEOUT_S)
    return app.run()


def searched(typed):
    app = started()
    app.text_input[0].input(typed)
    app.button[0].click()
    return app.run()


def markdown(app):
    return "\n".join(element.value for element in [*app.markdown, *app.caption])


def test_the_page_opens_without_asking_nist(fake_nist):
    app = started()
    assert not app.exception
    assert app.title[0].value == "Infrared compare"
    assert fake_nist.asked == []  # nothing is fetched until a person asks
    assert "NIST Standard Reference Database 69" in markdown(app)
    assert "https://www.nist.gov/srd/public-law" in markdown(app)


def test_one_gas_found_is_drawn_with_carbon_dioxide_and_water(fake_nist):
    app = searched("ammonia")
    assert not app.exception and not app.error
    (chart,) = app.get("plotly_chart")
    assert chart is not None
    assert [fields.get("JCAMP") for fields in fake_nist.spectrum_requests()] == ["C7664417", "C124389", "C7732185"]
    text = markdown(app)
    assert "What to look for" in text
    assert "Carbon dioxide (CO2)" in text and "Water (H2O)" in text
    assert "[Open this spectrum on NIST](https://webbook.nist.gov/cgi/cbook.cgi?ID=C7664417" in text
    assert "Cite as" in text


def test_several_matches_are_offered_and_nothing_is_fetched_until_one_is_picked(fake_nist):
    hydrogen_fluoride = ("Hydrogen fluoride", "7664-39-3", AMMONIA[2])
    fake_nist.add(hydrogen_fluoride, synthetic_jcamp(hydrogen_fluoride))
    fake_nist.pages["Name", "hydrogen fluoride"] = results_page(
        ("C7664393", "Hydrogen fluoride", "FH"), ("C74835828", "Hydrogen fluoride heptamer", "F7H7")
    )
    app = searched("hydrogen fluoride")
    (picker,) = app.selectbox
    assert picker.options == [
        "Hydrogen fluoride (FH, CAS 7664-39-3)",
        "Hydrogen fluoride heptamer (F7H7, CAS 74835-82-8)",
    ]
    assert fake_nist.spectrum_requests() == []
    app = picker.select_index(0).run()
    assert not app.exception and not app.error
    assert fake_nist.spectrum_requests()[0]["JCAMP"] == "C7664393"
    assert len(app.get("plotly_chart")) == 1


def test_a_gas_nist_does_not_list_is_one_plain_line(fake_nist):
    app = searched("amonia")
    (error,) = app.error
    assert error.value.startswith('NIST does not list a gas called "amonia"')
    assert app.get("plotly_chart") == []


def test_no_network_is_one_plain_line_not_a_crash(monkeypatch):
    def unreachable(*_args, **_kwargs):
        reason = "no route to host"
        raise urllib.error.URLError(reason)

    monkeypatch.setattr(nist.urllib.request, "urlopen", unreachable)
    app = searched("ammonia")
    assert not app.exception
    (error,) = app.error
    assert error.value.startswith("Could not reach NIST")


def test_switching_to_wavenumber_keeps_the_plot(fake_nist):
    app = searched("ammonia")
    app.radio[0].set_value("wavenumber")
    app = app.run()
    assert not app.exception
    assert len(fake_nist.asked) == 4  # the answers are kept for the session: nothing asked again


def test_with_nist_off_the_app_never_asks_nist_and_offers_uploads(fake_nist, monkeypatch):
    monkeypatch.setenv("INFRARED_COMPARE_NIST", "off")
    app = started()
    assert not app.exception
    assert app.get("text_input") == [] and app.button == []  # no search to show
    assert len(app.get("file_uploader")) == 3
    assert fake_nist.asked == []
