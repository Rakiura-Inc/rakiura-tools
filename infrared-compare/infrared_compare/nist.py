"""Look a gas up on the NIST Chemistry WebBook and fetch its gas-phase infrared spectrum.

Only when a person asks: nothing here runs on its own. Answers are kept in memory by one `Session` (one request
from the page; see `web.py`) and nowhere else: not on disk, and not shared between people. Requests from one
running copy of the tool, all sessions together, are at least 5 seconds apart, the Crawl-delay in
https://webbook.nist.gov/robots.txt, and say which tool sent them.
"""

from __future__ import annotations

import dataclasses
import http.client
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from html import unescape

from . import __version__, jcamp
from .jcamp import InfraredError, Spectrum, UnreadableSpectrumError

WEBBOOK = "https://webbook.nist.gov/cgi/cbook.cgi"
REPOSITORY = "https://github.com/Rakiura-Inc/rakiura-tools"
USER_AGENT = f"rakiura-tools-infrared-compare/{__version__} (+{REPOSITORY})"
MIN_INTERVAL_S = 5.0  # seconds between requests: the Crawl-delay in https://webbook.nist.gov/robots.txt
TIMEOUT_S = 30.0
NOT_FOUND = 404  # NIST answers a spectrum it does not have with this status
MAX_SPECTRA_PER_GAS = 6  # how many of NIST's spectra for one gas to look through for one measured on the gas
MOST_MATCHES = 30  # the most molecules offered to pick from when NIST lists many for what was typed

NOTHING_TYPED = 'Type the name of a gas, for example "methane", its formula or its CAS number.'
BY_EYE = "compare the spectra by eye on the NIST website"
NOT_AS_EXPECTED = f"NIST answered, but not with a page this tool can read. Wait a minute and try again, or {BY_EYE}."
UNREADABLE_SPECTRUM = "a spectrum in a form this tool does not read"
NO_SUCH_SPECTRUM = "##TITLE=Spectrum not found"  # how NIST answers past the last spectrum it has for a gas

CAS_NUMBER = re.compile(r"\d{2,7}-\d\d-\d")
FORMULA = re.compile(r"(?:[A-Z][a-z]?\d*)+")
_PAGE_NAME = re.compile(r'<h1 id="Top">(.*?)</h1>', re.DOTALL)
_PAGE_CAS = re.compile(r"CAS Registry Number:</strong>\s*(\d{2,7}-\d\d-\d)")
_PAGE_FORMULA = re.compile(r"Formula</a>:</strong>\s*(.*?)</li>", re.DOTALL)
# One line of NIST's list of matches: its ID for the molecule, the name, and the formula in brackets after it.
_SEARCH_RESULT = re.compile(
    r'<li><a href="/cgi/cbook\.cgi\?ID=([A-Z0-9]+)&amp;Units=SI">(.*?)</a>(?:\s*\(((?:[^()<]|<[^>]+>)+)\))?',
    re.DOTALL,
)
_NOT_LISTED = re.compile(r"<h1>[^<]*Not Found</h1>")  # "Name Not Found", "Registry Number Not Found"
_ID_WITH_CAS = re.compile(r"C(\d+)(\d\d)(\d)")  # NIST's ID for a molecule with a CAS number: C7664417
_TAG = re.compile(r"<[^>]+>")


class GasNotFoundError(InfraredError):
    """NIST does not list the gas, or lists nothing this tool can fetch a spectrum for."""


class NoSpectrumError(InfraredError):
    """NIST lists the gas but has no infrared spectrum measured on the gas that this tool can draw."""


class NoNetworkError(InfraredError):
    """NIST could not be reached, or did not answer with something this tool can read."""


@dataclass(frozen=True)
class Gas:
    """A molecule as NIST lists it. Only one with a CAS number has spectra to fetch."""

    name: str
    cas: str
    formula: str = ""

    @property
    def label(self) -> str:
        """How the molecule is offered in a list: its name, formula and CAS number."""
        details = ", ".join(part for part in (self.formula, f"CAS {self.cas}") if part)
        return f"{self.name} ({details})"

    @property
    def page(self) -> str:
        """The molecule's infrared spectra on NIST."""
        return f"{WEBBOOK}?ID=C{self.cas.replace('-', '')}&Units=SI&Type=IR-SPEC#IR-SPEC"


CARBON_DIOXIDE = Gas("Carbon dioxide", "124-38-9", "CO2")
WATER = Gas("Water", "7732-18-5", "H2O")
BACKGROUND = (CARBON_DIOXIDE, WATER)


# ---------------------------------------------------------------------------------------------
# The one door to NIST: paced for the whole app, named, never cached here


class _Pacer:
    """Keeps requests from every session at least MIN_INTERVAL_S apart. Holds times, never answers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = 0.0  # time.monotonic() of the last request; 0 before the first

    def wait_turn(self, interval_s: float) -> None:
        with self._lock:
            gap = time.monotonic() - self._last
            if self._last and gap < interval_s:
                time.sleep(interval_s - gap)
            self._last = time.monotonic()


PACER = _Pacer()


def http_get(query: str) -> tuple[int, str]:
    """One GET to the WebBook: (HTTP status, text). Waits its turn first."""
    request = urllib.request.Request(f"{WEBBOOK}?{query}", headers={"User-Agent": USER_AGENT})  # noqa: S310 (NIST, https)
    PACER.wait_turn(MIN_INTERVAL_S)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 (as above)
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code == NOT_FOUND:
            return NOT_FOUND, error.read().decode("utf-8", errors="replace")
        message = f"NIST answered with an error ({error.code}). Wait a minute and try again, or {BY_EYE}."
        raise NoNetworkError(message) from error
    except (OSError, http.client.HTTPException) as error:
        message = f"Could not reach NIST (webbook.nist.gov). Check your connection and try again, or {BY_EYE}."
        raise NoNetworkError(message) from error


# ---------------------------------------------------------------------------------------------
# Reading NIST's pages


def _plain(html: str) -> str:
    """A piece of a NIST page as plain text."""
    return " ".join(unescape(_TAG.sub("", html)).split())


def _gas_on_page(html: str) -> Gas | None:
    """The gas a NIST page is about, or None when the page is not about one molecule with a CAS number."""
    name = _PAGE_NAME.search(html)
    cas = _PAGE_CAS.search(html)
    if name is None or cas is None:
        return None
    formula = _PAGE_FORMULA.search(html)
    return Gas(name=_plain(name.group(1)), cas=cas.group(1), formula=_plain(formula.group(1)) if formula else "")


def _listed(html: str) -> list[tuple[str, Gas | None]]:
    """NIST's list of matches as (name, Gas), the Gas None for a molecule NIST gives no CAS number."""
    found = []
    for nist_id, name, formula in _SEARCH_RESULT.findall(html):
        with_cas = _ID_WITH_CAS.fullmatch(nist_id)
        gas = Gas(_plain(name), "-".join(with_cas.groups()), _plain(formula)) if with_cas else None
        found.append((_plain(name), gas))
    return found


def _no_cas(html: str, typed: str) -> GasNotFoundError:
    name = _plain(_PAGE_NAME.search(html).group(1))  # the caller checked the page has a name
    return GasNotFoundError(
        f'NIST reads "{typed}" as {name}, which has no CAS number, so there is no spectrum to fetch for it. '
        "Type another name for your gas."
    )


def _not_listed(typed: str) -> GasNotFoundError:
    return GasNotFoundError(
        f'NIST does not list a gas called "{typed}". Check the spelling, or type its formula (such as "NH3") '
        'or its CAS number (such as "7664-41-7").'
    )


def _without_cas(typed: str, names: list[str]) -> GasNotFoundError:
    shown = ", ".join(dict.fromkeys(names))
    return GasNotFoundError(
        f'NIST lists {shown} for "{typed}", but none has a CAS number, so there is no spectrum to fetch. '
        "Type another name for your gas."
    )


def _why_not(header: dict[str, str], gas: Gas) -> str:
    """Why one of NIST's files is not the spectrum to draw for this gas, in a few words. Empty when it is."""
    if jcamp.number(header, "NPOINTS", 1.0) == 0:
        return "a scanned image only"
    if not jcamp.is_gas(header.get("STATE", "")):
        return header.get("STATE") or "state not given"
    if header.get("CASREGISTRYNO", gas.cas) != gas.cas:
        return "a spectrum filed under another CAS number"
    return ""


def _nothing_to_draw(gas: Gas, instead: list[str]) -> str:
    """The line for a gas with no spectrum to draw. `instead` is what NIST has, in NIST's order."""
    if not instead:
        return f"NIST has no infrared spectrum for {gas.name}. Pick another gas."
    what = "; ".join(dict.fromkeys(instead))  # each kind once
    if len(instead) == MAX_SPECTRA_PER_GAS:  # NIST may list more than this tool looks through
        return (
            f"The first {MAX_SPECTRA_PER_GAS} infrared spectra NIST lists for {gas.name} are not ones this tool "
            f"can draw as a gas ({what}). Compare by eye on the NIST website, or pick another gas."
        )
    if UNREADABLE_SPECTRUM in instead:
        return (
            f"NIST has no infrared spectrum of {gas.name} measured as a gas that this tool can draw. What it has: "
            f"{what}. Compare by eye on the NIST website, or pick another gas."
        )
    return f"NIST has no infrared spectrum of {gas.name} measured as a gas. What it has: {what}. Pick another gas."


def _searches(typed: str) -> list[dict[str, str]]:
    """The searches to try for what was typed, in order."""
    if CAS_NUMBER.fullmatch(typed):
        return [{"ID": typed}]
    searches = [{"Name": typed}]
    if FORMULA.fullmatch(typed):
        # Tried as well: "NO" as a name is nitric oxide and its ion; as a formula, ions left out, nitric oxide.
        searches.append({"Formula": typed, "NoIon": "on"})
    return searches


class _Found:
    """What NIST's answers to the searches for one typed name listed, when none was about one gas."""

    def __init__(self) -> None:
        self.listed: dict[str, Gas] = {}  # by CAS number, in NIST's order
        self.names_without_cas: list[str] = []
        self.problem: GasNotFoundError | None = None

    def read(self, html: str, typed: str) -> None:
        matches = _listed(html)
        for name, gas in matches:
            if gas is None:
                self.names_without_cas.append(name)
            else:
                self.listed.setdefault(gas.cas, gas)
        if matches:
            return
        if _PAGE_NAME.search(html):
            self.problem = self.problem or _no_cas(html, typed)
        elif not _NOT_LISTED.search(html):  # a changed or blocked page is never read as "not listed"
            raise NoNetworkError(NOT_AS_EXPECTED)

    def result(self, typed: str) -> tuple[list[Gas], int]:
        if self.listed:
            gases = list(self.listed.values())
            return gases[:MOST_MATCHES], max(len(gases) - MOST_MATCHES, 0)
        if self.names_without_cas:
            raise _without_cas(typed, self.names_without_cas)
        raise self.problem or _not_listed(typed)


# ---------------------------------------------------------------------------------------------
# One person's session


class Session:
    """One person's visit: what they asked NIST, kept in memory for this visit only.

    `get` sends one query to NIST and returns (status, text); the tests give a stand-in. A failed request is not
    kept, so trying again asks again."""

    def __init__(self, get: Callable[[str], tuple[int, str]] | None = None) -> None:
        self._get = get or http_get
        self._answers: dict[str, tuple[int, str]] = {}

    def ask(self, **fields: str | int) -> tuple[int, str]:
        query = urllib.parse.urlencode(fields)
        if query not in self._answers:
            self._answers[query] = self._get(query)
        return self._answers[query]

    def search(self, typed: str) -> tuple[list[Gas], int]:
        """The molecules NIST lists for a common name, formula or CAS number, and how many more it lists.

        One gas when NIST answers with one; otherwise the first MOST_MATCHES with a CAS number, for the person to
        pick from. Never guesses between them. Raises GasNotFoundError with a plain line when there is nothing
        to pick, NoNetworkError when NIST cannot be reached or answers with a page this tool cannot read."""
        typed = typed.strip()
        if not typed:
            raise GasNotFoundError(NOTHING_TYPED)
        found = _Found()
        for search in _searches(typed):
            _, html = self.ask(**search, Units="SI")
            gas = _gas_on_page(html)
            if gas is not None:
                return [gas], 0
            found.read(html, typed)
        return found.result(typed)

    def spectrum(self, gas: Gas) -> Spectrum:
        """The first of NIST's infrared spectra for this gas that was measured on the gas and can be drawn."""
        cas_id = "C" + gas.cas.replace("-", "")
        instead = []  # what NIST has that is not drawn, for the message
        for index in range(MAX_SPECTRA_PER_GAS):
            status, text = self.ask(JCAMP=cas_id, Index=index, Type="IR")
            if status == NOT_FOUND or text.startswith(NO_SUCH_SPECTRUM):
                break
            if not text.startswith("##TITLE="):  # every JCAMP-DX file opens with its title
                raise NoNetworkError(NOT_AS_EXPECTED)
            try:
                header, _ = jcamp.read_header(text)
                reason = _why_not(header, gas)
                if not reason:
                    page = f"{WEBBOOK}?ID={cas_id}&Units=SI&Type=IR-SPEC&Index={index}#IR-SPEC"
                    return dataclasses.replace(jcamp.parse(text), name=gas.name, cas=gas.cas, page=page)
            except UnreadableSpectrumError:  # go on to NIST's next spectrum for this gas
                reason = UNREADABLE_SPECTRUM
            instead.append(reason)
        raise NoSpectrumError(_nothing_to_draw(gas, instead))
