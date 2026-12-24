"""The web page's server side, against the stand-in for NIST and the made-up files in tests/fixtures/.

The endpoints are called as functions, through the local server over HTTP, and through the files in api/ that
Vercel runs. No test reaches NIST.
"""

import base64
import http.client
import importlib.util
import json
import re
import threading
import urllib.error
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from gas_spectra import figure, nist, serve, web

from .synthetic import AMMONIA, CARBON_DIOXIDE, GASES, WATER, fixture_path, results_page, synthetic_jcamp

FOLDER = Path(__file__).resolve().parent.parent
BACKGROUND_CAS = [CARBON_DIOXIDE[1], WATER[1]]


def fixture_text(gas):
    return fixture_path(gas).read_text(encoding="utf-8")


def ok(answer):
    status, body = answer
    assert status == web.OK, body
    return body


def uploaded(gas):
    return ok(web.read({"name": f"{gas[1]}.jdx", "text": fixture_text(gas)}))["spectrum"]


def fetched(fake_nist, typed="ammonia"):
    return ok(web.search({"typed": typed}))["spectra"]


# --- settings ---------------------------------------------------------------------------------


def test_settings_offer_nist_and_name_the_background_gases(fake_nist):
    body = ok(web.settings({}))
    assert body["nist"] is True
    assert [gas["label"] for gas in body["background"]] == [
        "Carbon dioxide (CO2, CAS 124-38-9)",
        "Water (H2O, CAS 7732-18-5)",
    ]
    assert fake_nist.asked == []  # nothing is fetched until a person asks


def test_with_nist_off_nothing_asks_nist_and_uploads_still_work(fake_nist, monkeypatch):
    monkeypatch.setenv("GAS_SPECTRA_NIST", "off")
    assert ok(web.settings({}))["nist"] is False
    status, body = web.search({"typed": "ammonia"})
    assert (status, body) == (web.UNAVAILABLE, {"error": web.NIST_OFF})
    status, _ = web.spectra({"gas": {"name": "Ammonia", "cas": "7664-41-7"}})
    assert status == web.UNAVAILABLE
    assert fake_nist.asked == []
    assert uploaded(AMMONIA)["name"] == "Ammonia"


# --- picking a gas ------------------------------------------------------------------------------


def test_one_gas_found_comes_back_with_carbon_dioxide_and_water(fake_nist):
    body = ok(web.search({"typed": "ammonia"}))
    assert [gas["label"] for gas in body["matches"]] == ["Ammonia (CAS 7664-41-7)"]
    assert [(one["role"], one["gas"]["name"]) for one in body["spectra"]] == [
        ("gas", "Ammonia"),
        ("background", "Carbon dioxide"),
        ("background", "Water"),
    ]
    assert [fields.get("JCAMP") for fields in fake_nist.spectrum_requests()] == ["C7664417", "C124389", "C7732185"]
    gas = body["spectra"][0]["spectrum"]
    assert gas["page"].startswith("https://webbook.nist.gov/cgi/cbook.cgi?ID=C7664417")
    assert gas["retrieved"] == date.today().isoformat()


def test_background_gases_the_page_holds_are_not_fetched_again(fake_nist):
    body = ok(web.search({"typed": "ammonia", "have": BACKGROUND_CAS}))
    assert [one["role"] for one in body["spectra"]] == ["gas"]
    assert [fields.get("JCAMP") for fields in fake_nist.spectrum_requests()] == ["C7664417"]


def test_several_matches_are_offered_and_nothing_is_fetched_until_one_is_picked(fake_nist):
    hydrogen_fluoride = ("Hydrogen fluoride", "7664-39-3", AMMONIA[2])
    fake_nist.add(hydrogen_fluoride, synthetic_jcamp(hydrogen_fluoride))
    fake_nist.pages["Name", "hydrogen fluoride"] = results_page(
        ("C7664393", "Hydrogen fluoride", "FH"), ("C74835828", "Hydrogen fluoride heptamer", "F7H7")
    )
    body = ok(web.search({"typed": "hydrogen fluoride"}))
    assert [gas["label"] for gas in body["matches"]] == [
        "Hydrogen fluoride (FH, CAS 7664-39-3)",
        "Hydrogen fluoride heptamer (F7H7, CAS 74835-82-8)",
    ]
    assert "spectra" not in body
    assert fake_nist.spectrum_requests() == []
    picked = ok(web.spectra({"gas": body["matches"][0], "have": BACKGROUND_CAS}))
    assert [one["gas"]["cas"] for one in picked["spectra"]] == ["7664-39-3"]


def test_a_gas_nist_does_not_list_is_one_plain_line(fake_nist):
    status, body = web.search({"typed": "amonia"})
    assert status == web.NOT_FOUND
    assert body["error"].startswith('NIST does not list a gas called "amonia"')


def test_no_network_is_one_plain_line_not_a_crash(monkeypatch):
    def unreachable(*_args, **_kwargs):
        reason = "no route to host"
        raise urllib.error.URLError(reason)

    monkeypatch.setattr(nist.urllib.request, "urlopen", unreachable)
    status, body = web.search({"typed": "ammonia"})
    assert status == web.BAD_GATEWAY
    assert body["error"].startswith("Could not reach NIST")


def test_nothing_is_kept_between_requests(fake_nist):
    web.search({"typed": "ammonia"})
    web.search({"typed": "ammonia"})
    assert len(fake_nist.asked) == 8  # every request is its own session: the second asked NIST again


@pytest.mark.parametrize("gas", [None, "ammonia", {"name": "Ammonia"}, {"name": "Ammonia", "cas": "7664-41-7&Type=IR"}])
def test_a_picked_gas_must_be_a_gas_with_a_cas_number(fake_nist, gas):
    with pytest.raises(web.BadRequestError):
        web.spectra({"gas": gas})
    assert fake_nist.asked == []


# --- uploads ------------------------------------------------------------------------------------


@pytest.mark.parametrize("gas", GASES, ids=lambda gas: gas[0])
def test_each_fixture_file_is_read_in_memory(gas, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    spectrum = uploaded(gas)
    assert (spectrum["name"], spectrum["cas"], spectrum["page"]) == (gas[0], gas[1], "")
    assert spectrum["covers_um"] == pytest.approx([2.5, 20.0])
    assert list(tmp_path.iterdir()) == []  # nothing written to disk


def test_a_file_it_cannot_read_says_why_with_the_file_name():
    status, body = web.read({"name": "notes.jdx", "text": "not a spectrum at all"})
    assert status == web.BAD_REQUEST
    assert body["error"].startswith("notes.jdx: This file holds no spectrum")


# --- the plot -----------------------------------------------------------------------------------


def test_uploaded_files_are_drawn_and_never_credited_to_nist():
    spectra = [uploaded(gas) for gas in GASES]
    body = ok(web.plot({"spectra": spectra}))
    assert [trace["name"] for trace in body["figure"]["data"]] == ["Carbon dioxide", "Water", "Ammonia"]
    assert body["from_nist"] is False and body["citations"] == []
    assert any(note["text"] == "Spectra from files you uploaded." for note in body["figure"]["layout"]["annotations"])
    assert "What to look for" not in body["look_for"] and "one of your gases' lines" in body["look_for"]
    assert body["heights"].startswith("Heights are not comparable between gases.")
    assert body["about"][0]["lines"][0].startswith("The file gives its state as: gas.")


def test_spectra_from_nist_carry_the_credit_citation_and_page_links(fake_nist):
    spectra = [one["spectrum"] for one in fetched(fake_nist)]
    spectra[0]["retrieved"] = "2026-12-23"
    body = ok(web.plot({"spectra": spectra}))
    credit = next(note["text"] for note in body["figure"]["layout"]["annotations"] if note.get("xref") == "paper")
    assert credit.startswith("Spectra: NIST Chemistry WebBook, NIST Standard Reference Database 69, retrieved December")
    assert body["from_nist"] is True
    assert body["citations"] and body["citations"][0].endswith("(retrieved December 23, 2026).")
    assert body["about"][0]["page"].startswith("https://webbook.nist.gov/cgi/cbook.cgi?ID=C7664417")
    assert not any(line.startswith("[") for gas in body["about"] for line in gas["lines"])


def test_the_axis_and_range_change_the_plot_not_the_data(fake_nist):
    spectra = [one["spectrum"] for one in fetched(fake_nist)]
    asked = len(fake_nist.asked)
    body = ok(web.plot({"spectra": spectra, "axis": "wavenumber", "microns": [2, 10]}))
    assert body["figure"]["layout"]["xaxis"]["range"] == pytest.approx([5000.0, 1000.0])
    assert body["microns"] == [2.0, 10.0]
    assert len(fake_nist.asked) == asked  # drawing never asks NIST


@pytest.mark.parametrize(
    ("sent", "drawn"), [([0.1, 40], [0.5, 25.0]), ([12, 1], [1.0, 12.0]), ("1-12", [1.0, 12.0]), (None, [1.0, 12.0])]
)
def test_a_range_outside_what_can_be_drawn_falls_back_to_one_that_can(sent, drawn):
    body = ok(web.plot({"spectra": [uploaded(AMMONIA)], "microns": sent}))
    assert body["microns"] == drawn


def _encoded(values):
    return base64.b64encode(np.asarray(values, dtype="<f8").tobytes()).decode()


@pytest.mark.parametrize(
    "change",
    [
        {"absorbance": _encoded([1.0, 2.0])},  # not one height per wavelength
        {"wavelength_um": _encoded([3.0, 2.0, 1.0]), "absorbance": _encoded([1.0, 2.0, 3.0])},  # falling
        {"absorbance": _encoded([float("nan")] * 351)},
        {"wavelength_um": "not base64!"},
        {"name": 7},
    ],
)
def test_spectra_sent_back_are_checked_before_they_are_drawn(change):
    spectrum = uploaded(AMMONIA) | change
    with pytest.raises(web.BadRequestError):
        web.plot({"spectra": [spectrum]})


def test_a_page_link_that_is_not_nists_is_dropped_and_names_are_plain_text():
    spectrum = uploaded(AMMONIA) | {"page": "javascript:alert(1)", "name": "<b>Ammonia</b>"}
    body = ok(web.plot({"spectra": [spectrum]}))
    assert body["about"][0]["page"] == ""
    assert body["figure"]["data"][0]["name"] == "&lt;b&gt;Ammonia&lt;/b&gt;"


# --- over HTTP ----------------------------------------------------------------------------------


@pytest.fixture
def local():
    running = serve.server(port=0)
    thread = threading.Thread(target=running.serve_forever, daemon=True)
    thread.start()
    yield running.server_address[1]
    running.shutdown()
    running.server_close()


def request(port, method, path, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
    connection.request(method, path, body=data, headers=headers or {"Content-Type": "application/json"})
    response = connection.getresponse()
    return response.status, dict(response.getheaders()), response.read()


def test_every_api_answer_says_no_store(local, fake_nist):
    for method, path, body in [
        ("GET", "/api/settings", None),
        ("POST", "/api/search", {"typed": "ammonia"}),
        ("POST", "/api/read", {"name": "a.jdx", "text": fixture_text(AMMONIA)}),
        ("POST", "/api/search", {"typed": "amonia"}),  # an error answer too
    ]:
        _, headers, _ = request(local, method, path, body)
        assert headers["Cache-Control"] == "no-store", path
        assert headers["Content-Type"].startswith("application/json")


def test_the_page_and_its_files_are_served(local):
    status, headers, page = request(local, "GET", "/")
    assert status == web.OK and headers["Content-Type"] == "text/html"
    assert b"<title>Infrared Gas Spectra Viewer: compare IR spectra from NIST | Rakiura Tools</title>" in page
    status, headers, _ = request(local, "GET", "/app.js")
    assert status == web.OK and headers["Content-Type"] == "text/javascript"
    status, _, _ = request(local, "GET", "/../pyproject.toml")
    assert status == web.NOT_FOUND


def test_a_body_too_large_or_not_json_is_one_plain_line(local):
    assert web.answer_body(web.read, b"x" * (web.MAX_BODY_BYTES + 1)) == (web.TOO_LARGE, {"error": web.TOO_BIG})
    status, _, body = request(local, "POST", "/api/read", b"{not json")
    assert status == web.BAD_REQUEST and json.loads(body)["error"] == web.NOT_JSON


@pytest.mark.parametrize("name", list(web.ROUTES))
def test_each_vercel_function_exports_a_handler_for_its_endpoint(name):
    endpoint = name.removeprefix("/api/")
    path = FOLDER / "api" / f"{endpoint}.py"
    spec = importlib.util.spec_from_file_location(f"api_{endpoint}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert issubclass(module.handler, web.JsonHandler)
    assert module.handler.route is web.ROUTES[name]


def test_there_is_one_vercel_function_per_endpoint_and_no_other():
    assert sorted(path.stem for path in (FOLDER / "api").glob("*.py")) == sorted(
        name.removeprefix("/api/") for name in web.ROUTES
    )


def test_every_element_the_script_looks_up_is_on_the_page():
    script = (FOLDER / "public" / "app.js").read_text(encoding="utf-8")
    page = (FOLDER / "public" / "index.html").read_text(encoding="utf-8")
    wanted = set(re.findall(r'\$\("([\w-]+)"\)', script))
    assert wanted, "the script looks nothing up"
    missing = {name for name in wanted if f'id="{name}"' not in page}
    assert not missing, f"the page has no element for {sorted(missing)}"


def test_several_gases_are_drawn_as_lines_each_in_its_own_colour():
    ammonia, water = uploaded(AMMONIA), uploaded(WATER)
    methane = uploaded(AMMONIA) | {"name": "Methane"}
    body = ok(web.plot({"spectra": [ammonia, methane, water], "lines": 2, "background": [WATER[1]]}))
    traces = body["figure"]["data"]
    assert [trace["name"] for trace in traces] == ["Water", "Methane", "Ammonia"]  # the first gas on top
    assert traces[0]["fill"] == "tozeroy" and traces[0]["line"]["color"] == "#00b894"  # water keeps its green
    colours = [trace["line"]["color"] for trace in traces[1:]]
    assert len(set(colours)) == 2 and "fill" not in traces[1]
    assert [gas["name"] for gas in body["about"]] == ["Ammonia", "Methane", "Water"]


def test_gases_alone_without_carbon_dioxide_or_water_are_drawn():
    body = ok(web.plot({"spectra": [uploaded(AMMONIA)], "lines": 1}))
    assert [trace["name"] for trace in body["figure"]["data"]] == ["Ammonia"]


@pytest.mark.parametrize("lines", [0, 4, True, "2", web.MOST_GASES + 1])
def test_the_number_of_gases_drawn_as_lines_is_checked(lines):
    spectra = [uploaded(gas) for gas in GASES]
    with pytest.raises(web.BadRequestError):
        web.plot({"spectra": spectra, "lines": lines})


def test_more_background_gases_than_carbon_dioxide_and_water_are_refused():
    spectra = [uploaded(AMMONIA)] * 4
    with pytest.raises(web.BadRequestError):
        web.plot({"spectra": spectra, "lines": 1})


def test_the_page_and_the_server_agree_on_how_many_gases_fit_on_one_plot():
    script = (FOLDER / "public" / "lib.js").read_text(encoding="utf-8")
    (most,) = re.findall(r"export const MOST_GASES = (\d+);", script)
    assert int(most) == web.MOST_GASES == len(figure.GAS_COLOURS)
