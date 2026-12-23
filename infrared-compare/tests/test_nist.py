"""Looking gases up on NIST and fetching their spectra, against a stand-in for NIST. Nothing reaches the network."""

import urllib.error
import urllib.parse
from types import SimpleNamespace

import pytest

from infrared_compare import nist

from .synthetic import AMMONIA, CARBON_DIOXIDE, NOT_FOUND_PAGE, results_page, species_page, synthetic_jcamp

AMMONIA_GAS = nist.Gas("Ammonia", "7664-41-7")


# --- finding the gas: name, CAS number, formula, several matches ---------------------------


def test_a_common_name_finds_the_gas(session, fake_nist):
    assert session.search(" ammonia ") == ([AMMONIA_GAS], 0)
    assert fake_nist.asked == [{"Name": "ammonia", "Units": "SI"}]


def test_a_cas_number_finds_the_gas(session, fake_nist):
    assert session.search("7664-41-7") == ([AMMONIA_GAS], 0)
    assert fake_nist.asked == [{"ID": "7664-41-7", "Units": "SI"}]


def test_the_formula_on_the_page_is_read_as_plain_text(session, fake_nist):
    fake_nist.pages["Name", "ammonia"] = species_page("Ammonia", "7664-41-7", "H<sub>3</sub>N")
    (gas,), _ = session.search("ammonia")
    assert gas.formula == "H3N"
    assert gas.label == "Ammonia (H3N, CAS 7664-41-7)"


def test_a_formula_is_tried_as_a_name_first_then_as_a_formula(session, fake_nist):
    fake_nist.pages["Formula", "nh3"] = species_page("Ammonia", "7664-41-7")
    assert session.search("NH3")[0][0].name == "Ammonia"
    assert fake_nist.asked[1] == {"Formula": "NH3", "NoIon": "on", "Units": "SI"}


def test_several_molecules_are_offered_to_pick_from_with_formula_and_cas_number(session, fake_nist):
    fake_nist.pages["Formula", "c2h6o"] = results_page(
        ("C64175", "Ethanol", "C<sub>2</sub>H<sub>6</sub>O"),
        ("C115106", "Dimethyl ether", "C2H6O"),
        ("B6010117", "Made-up entry with no CAS number", ""),
        ("C80568", "&alpha;-Pinene", ""),
    )
    matches, more = session.search("C2H6O")
    assert [gas.label for gas in matches] == [
        "Ethanol (C2H6O, CAS 64-17-5)",
        "Dimethyl ether (C2H6O, CAS 115-10-6)",
        "\u03b1-Pinene (CAS 80-56-8)",  # an entry with no CAS number has no spectrum to fetch, so is not offered
    ]
    assert more == 0


def test_a_long_list_is_cut_and_says_how_many_more(session, fake_nist):
    entries = [(f"C{100000 + n}", f"Molecule {n}", "") for n in range(nist.MOST_MATCHES + 5)]
    fake_nist.pages["Name", "molecule"] = results_page(*entries)
    matches, more = session.search("molecule")
    assert (len(matches), more) == (nist.MOST_MATCHES, 5)


def test_one_molecule_found_as_a_formula_wins_over_a_list_found_as_a_name(session, fake_nist):
    """NIST reads "NO" as a name two ways (the molecule and its ion). As a formula, ions left out, it is one gas."""
    fake_nist.pages["Name", "no"] = results_page(
        ("C10102439", "Nitric oxide", ""), ("C14967783", "Nitric oxide anion", "")
    )
    fake_nist.pages["Formula", "no"] = species_page("Nitric oxide", "10102-43-9")
    assert session.search("NO") == ([nist.Gas("Nitric oxide", "10102-43-9")], 0)


def test_a_list_with_no_cas_numbers_says_there_is_nothing_to_fetch(session, fake_nist):
    fake_nist.pages["Name", "radical"] = results_page(("B1", "Radical one", ""), ("B2", "Radical two", ""))
    with pytest.raises(nist.GasNotFoundError, match="none has a CAS number"):
        session.search("radical")


def test_a_molecule_nist_gives_no_cas_number_says_so(session, fake_nist):
    fake_nist.pages["Name", "13co2"] = '<html><h1 id="Top">(CO2)13 radical anion</h1><ul><li>Formula</li></ul></html>'
    with pytest.raises(nist.GasNotFoundError) as stopped:
        session.search("13CO2")
    assert str(stopped.value) == (
        'NIST reads "13CO2" as (CO2)13 radical anion, which has no CAS number, so there is no spectrum to fetch '
        "for it. Type another name for your gas."
    )


def test_a_page_that_is_no_kind_of_search_answer_is_not_read_as_not_listed(session, fake_nist):
    """A changed or blocked page must never say NIST does not list the gas."""
    fake_nist.pages["Name", "ammonia"] = "<html><h1>Just a moment...</h1></html>"
    with pytest.raises(nist.NoNetworkError, match="not with a page this tool can read"):
        session.search("ammonia")


def test_a_name_nist_does_not_list_says_what_to_try(session, fake_nist):
    with pytest.raises(nist.GasNotFoundError) as stopped:
        session.search("amonia")
    assert str(stopped.value).startswith('NIST does not list a gas called "amonia". Check the spelling')
    assert [next(iter(fields)) for fields in fake_nist.asked] == ["Name"]  # a word is not tried as a formula


def test_nothing_typed_asks_for_a_name_without_asking_nist(session, fake_nist):
    with pytest.raises(nist.GasNotFoundError, match="Type the name of a gas"):
        session.search("  ")
    assert fake_nist.asked == []


# --- the spectrum: the first one measured on the gas, or a plain line -------------------------


def test_the_spectrum_comes_back_under_nists_name_with_its_page(session, fake_nist):
    found = session.spectrum(AMMONIA_GAS)
    assert (found.name, found.cas) == ("Ammonia", "7664-41-7")
    assert found.page == "https://webbook.nist.gov/cgi/cbook.cgi?ID=C7664417&Units=SI&Type=IR-SPEC&Index=0#IR-SPEC"
    assert fake_nist.asked == [{"JCAMP": "C7664417", "Index": "0", "Type": "IR"}]


def test_the_first_spectrum_measured_on_the_gas_is_the_one_used(session, fake_nist):
    liquid = synthetic_jcamp(state="LIQUID (NEAT)", y_units="KUBELKA-MUNK")
    vapour = synthetic_jcamp(state="VAPOR (10 mmHg, N2 ADDED)", y_units="TRANSMITTANCE", y_factor=0.00001)
    fake_nist.add(AMMONIA, liquid, vapour)
    found = session.spectrum(AMMONIA_GAS)
    assert found.state == "VAPOR (10 mmHg, N2 ADDED)" and found.page.endswith("Index=1#IR-SPEC")


def test_a_gas_with_no_infrared_spectrum_says_pick_another_gas(session, fake_nist):
    fake_nist.add(("Xenon", "7440-63-3", ()))
    with pytest.raises(nist.NoSpectrumError) as stopped:
        session.spectrum(nist.Gas("Xenon", "7440-63-3"))
    assert str(stopped.value) == "NIST has no infrared spectrum for Xenon. Pick another gas."


def test_a_molecule_never_measured_as_a_gas_says_what_nist_has_instead(session, fake_nist):
    scanned = "##TITLE=Glycine\n##NPOINTS=0\n##END=\n"
    fake_nist.add(("Glycine", "56-40-6", ()), scanned, synthetic_jcamp(state="SOLID (KBr PELLET)"))
    with pytest.raises(nist.NoSpectrumError) as stopped:
        session.spectrum(nist.Gas("Glycine", "56-40-6"))
    assert str(stopped.value) == (
        "NIST has no infrared spectrum of Glycine measured as a gas. What it has: a scanned image only; "
        "SOLID (KBr PELLET). Pick another gas."
    )


def test_a_gas_spectrum_it_cannot_read_is_passed_over_for_nists_next_one(session, fake_nist):
    fake_nist.add(AMMONIA, synthetic_jcamp(y_units="KUBELKA-MUNK"), synthetic_jcamp())
    assert session.spectrum(AMMONIA_GAS).page.endswith("Index=1#IR-SPEC")


def test_only_gas_spectra_it_cannot_read_says_compare_by_eye(session, fake_nist):
    fake_nist.add(AMMONIA, synthetic_jcamp(y_units="KUBELKA-MUNK"))
    with pytest.raises(nist.NoSpectrumError, match=r"that this tool can draw\. .*Compare by eye"):
        session.spectrum(AMMONIA_GAS)


def test_a_file_filed_under_another_molecule_is_never_drawn(session, fake_nist):
    fake_nist.add(AMMONIA, synthetic_jcamp(CARBON_DIOXIDE))
    with pytest.raises(nist.NoSpectrumError, match="a spectrum filed under another CAS number"):
        session.spectrum(AMMONIA_GAS)


def test_it_looks_through_six_spectra_at_most_and_says_so(session, fake_nist):
    fake_nist.add(AMMONIA, *[synthetic_jcamp(state="LIQUID")] * 7, synthetic_jcamp())
    with pytest.raises(nist.NoSpectrumError, match="The first 6 infrared spectra NIST lists for Ammonia"):
        session.spectrum(AMMONIA_GAS)
    assert [fields["Index"] for fields in fake_nist.spectrum_requests()] == ["0", "1", "2", "3", "4", "5"]


def test_an_answer_that_is_not_a_spectrum_file_is_not_read_as_no_spectrum(session, fake_nist):
    fake_nist.spectra["C7664417", 0] = "<html>Just a moment...</html>"
    with pytest.raises(nist.NoNetworkError, match="not with a page this tool can read"):
        session.spectrum(AMMONIA_GAS)


# --- memory: per session only ---------------------------------------------------------------


def test_a_session_asks_nist_once_per_question(session, fake_nist):
    session.spectrum(AMMONIA_GAS)
    session.spectrum(AMMONIA_GAS)
    session.search("ammonia")
    session.search("ammonia")
    assert len(fake_nist.asked) == 2


def test_sessions_share_nothing(fake_nist):
    first, second = nist.Session(fake_nist.get), nist.Session(fake_nist.get)
    first.spectrum(AMMONIA_GAS)
    second.spectrum(AMMONIA_GAS)
    assert len(fake_nist.asked) == 2  # the second person's answer was not taken from the first's


def test_nothing_is_written_to_disk(session, fake_nist, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    session.search("ammonia")
    session.spectrum(AMMONIA_GAS)
    assert list(tmp_path.iterdir()) == []


# --- the network ------------------------------------------------------------------------------


class Response:
    """A stand-in for what urlopen gives back."""

    status = 200

    def __init__(self, text):
        self.text = text

    def read(self):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def test_no_network_is_one_plain_line(monkeypatch):
    def unreachable(*_args, **_kwargs):
        reason = "no route to host"
        raise urllib.error.URLError(reason)

    monkeypatch.setattr(nist.urllib.request, "urlopen", unreachable)
    with pytest.raises(nist.NoNetworkError, match=r"Could not reach NIST \(webbook.nist.gov\)"):
        nist.Session().search("ammonia")


def test_a_timeout_is_no_network_too(monkeypatch):
    def slow(*_args, **_kwargs):
        raise TimeoutError

    monkeypatch.setattr(nist.urllib.request, "urlopen", slow)
    with pytest.raises(nist.NoNetworkError, match="Could not reach NIST"):
        nist.Session().search("ammonia")


def test_an_error_from_nist_says_wait_and_is_asked_again_next_time(monkeypatch):
    calls = []

    def busy(request, **_kwargs):
        calls.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 503, "busy", None, None)

    monkeypatch.setattr(nist.urllib.request, "urlopen", busy)
    session = nist.Session()
    for _ in range(2):  # a failure is not kept, so trying again asks again
        with pytest.raises(nist.NoNetworkError, match=r"NIST answered with an error \(503\)\. Wait a minute"):
            session.search("ammonia")
    assert calls == ["https://webbook.nist.gov/cgi/cbook.cgi?Name=ammonia&Units=SI"] * 2


def test_requests_name_the_tool_and_its_repository_and_nobody_else(monkeypatch):
    requests = []

    def answer(request, timeout):
        requests.append((request.full_url, request.get_header("User-agent"), timeout))
        return Response(species_page("Ammonia", "7664-41-7"))

    monkeypatch.setattr(nist.urllib.request, "urlopen", answer)
    nist.Session().search("ammonia")
    assert requests == [("https://webbook.nist.gov/cgi/cbook.cgi?Name=ammonia&Units=SI", nist.USER_AGENT, 30.0)]
    assert nist.USER_AGENT.startswith("rakiura-tools-infrared-compare/")
    assert "(+https://github.com/Rakiura-Inc/rakiura-tools)" in nist.USER_AGENT
    assert "@" not in nist.USER_AGENT


def test_what_is_typed_is_sent_as_one_field_whatever_characters_it_holds(monkeypatch):
    sent = []

    def answer(request, **_kwargs):
        sent.append(request.full_url)
        return Response(NOT_FOUND_PAGE)

    monkeypatch.setattr(nist.urllib.request, "urlopen", answer)
    typed = "ammonia&Units=CAL&Type=IR#top ?x=1\r\nHost: example.org"
    with pytest.raises(nist.GasNotFoundError, match="NIST does not list"):
        nist.Session().search(typed)
    (url,) = sent
    address, query = url.split("?", 1)
    assert address == nist.WEBBOOK
    assert urllib.parse.parse_qs(query) == {"Name": [typed], "Units": ["SI"]}
    assert not set(query) & set(" #\r\n")


def test_requests_from_every_session_keep_the_gap_nist_asks_of_programs(monkeypatch):
    clock = iter([100.0, 100.0, 101.0, 105.0])  # the first request, then one a second later
    slept = []
    monkeypatch.setattr(nist, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=slept.append))
    pacer = nist._Pacer()
    pacer.wait_turn(5.0)
    pacer.wait_turn(5.0)
    assert slept == [4.0]


def test_every_request_waits_its_turn_with_the_one_pacer_for_the_whole_app(monkeypatch):
    waits = []
    monkeypatch.setattr(nist, "PACER", SimpleNamespace(wait_turn=waits.append))
    monkeypatch.setattr(nist, "MIN_INTERVAL_S", 5.0)
    monkeypatch.setattr(nist.urllib.request, "urlopen", lambda *_a, **_k: Response(NOT_FOUND_PAGE))
    first, second = nist.Session(), nist.Session()
    for session in (first, second):
        with pytest.raises(nist.GasNotFoundError):
            session.search("amonia")
    assert waits == [5.0, 5.0]
