"""The web page's server side: five small JSON endpoints and nothing kept between requests.

Each endpoint is a function from the request's JSON body to (HTTP status, JSON answer). `api/*.py` puts each one
behind its own Vercel Function, and `serve.py` puts them all behind one local server for development.

Nothing is kept: every request gets its own `nist.Session`, which is gone when the answer is sent. Spectra travel
to the browser, which keeps them in the page's memory and sends them back to be drawn; uploads are read from the
request body in memory. Every answer says `Cache-Control: no-store`. The only thing shared between requests on one
server instance is `nist.PACER`, which holds the time of the last request to NIST, so requests stay 5 seconds apart.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import html
import json
import math
import os
from collections.abc import Callable
from datetime import date
from http.server import BaseHTTPRequestHandler

import numpy as np

from . import jcamp, nist, notes
from .figure import BACKGROUND_COLOURS, RANGE_MICRONS, figure
from .jcamp import InfraredError, Spectrum

FETCH_SETTING = "INFRARED_COMPARE_NIST"
WIDEST_MICRONS = (0.5, 25.0)  # the widest range a person can ask to see
AXES = ("wavelength", "wavenumber")
MOST_GASES = 9  # the most gases drawn as lines on one plot, one colour each
# Each background gas keeps its own colour whichever of them is shown.
BACKGROUND_COLOUR = dict(zip((gas.cas for gas in nist.BACKGROUND), BACKGROUND_COLOURS, strict=True))
MAX_BODY_BYTES = 4_000_000  # under Vercel's 4.5 MB request limit; NIST's JCAMP-DX files are well under 1 MB
MAX_POINTS = 500_000  # far more than any infrared spectrum NIST serves
MAX_TEXT = 1_000  # the longest header value kept from a spectrum (name, units, state, source)
WEBBOOK_PAGES = f"{nist.WEBBOOK}?"

WHAT_TO_LOOK_FOR = (
    "A peak in one of your gases' lines at a wavelength where the shaded carbon dioxide and water areas are low. "
    "There that gas absorbs light that carbon dioxide and water let through, so its feature can stand out, for "
    "example in the air of a planet seen through a telescope. Hover over a curve to read its wavelength; drag "
    "across the plot to zoom in, and double-click to zoom out."
)

NIST_OFF = "This copy of the tool does not ask NIST. Upload JCAMP-DX files instead."
TOO_BIG = "That is too much to read at once. A JCAMP-DX infrared file is well under 1 MB."
NOT_JSON = "The page sent something this tool cannot read. Reload the page and try again."
UNKNOWN_SPECTRA = "The spectra to draw are not in a form this tool reads. Reload the page and try again."

Answer = tuple[int, dict]
OK = 200
BAD_REQUEST = 400
NOT_FOUND = 404
TOO_LARGE = 413
BAD_GATEWAY = 502
UNAVAILABLE = 503


class BadRequestError(ValueError):
    """The request is not one the page sends. The message is one plain line."""


def nist_on() -> bool:
    """False when this copy of the tool is set never to ask NIST."""
    return os.environ.get(FETCH_SETTING, "on").strip().lower() != "off"


# ---------------------------------------------------------------------------------------------
# Spectra to and from JSON


def _array(values: np.ndarray) -> str:
    """An array as base64 of little-endian float64: exact, and a third the size of the numbers written out."""
    return base64.b64encode(np.asarray(values, dtype="<f8").tobytes()).decode("ascii")


def _from_array(encoded: object) -> np.ndarray:
    if not isinstance(encoded, str) or len(encoded) > MAX_POINTS * 12:
        raise BadRequestError(UNKNOWN_SPECTRA)
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise BadRequestError(UNKNOWN_SPECTRA) from error
    if not raw or len(raw) % 8:
        raise BadRequestError(UNKNOWN_SPECTRA)
    return np.frombuffer(raw, dtype="<f8").astype(float)


def spectrum_json(found: Spectrum, retrieved: date | None = None) -> dict:
    """A spectrum as the page holds it. `retrieved` is the day it came from NIST, for the credit and citation."""
    return {
        "name": found.name,
        "cas": found.cas,
        "wavelength_um": _array(found.wavelength_um),
        "absorbance": _array(found.absorbance),
        "measured_as": found.measured_as,
        "x_units": found.x_units,
        "state": found.state,
        "source": found.source,
        "collection": found.collection,
        "page": found.page,
        "covers_um": list(found.covers_um),
        "retrieved": retrieved.isoformat() if retrieved else "",
    }


def _text(sent: dict, key: str) -> str:
    value = sent.get(key, "")
    if not isinstance(value, str):
        raise BadRequestError(UNKNOWN_SPECTRA)
    return value[:MAX_TEXT]


def spectrum_from_json(sent: object) -> Spectrum:
    """A spectrum the page sent back, checked: equal numbers of points, all finite, wavelengths positive and rising.

    A NIST page link is kept only when it points at the NIST Chemistry WebBook."""
    if not isinstance(sent, dict):
        raise BadRequestError(UNKNOWN_SPECTRA)
    wavelength_um = _from_array(sent.get("wavelength_um"))
    absorbance = _from_array(sent.get("absorbance"))
    if wavelength_um.size != absorbance.size or wavelength_um.size > MAX_POINTS:
        raise BadRequestError(UNKNOWN_SPECTRA)
    if not (np.isfinite(wavelength_um).all() and np.isfinite(absorbance).all()):
        raise BadRequestError(UNKNOWN_SPECTRA)
    if (wavelength_um <= 0).any() or (np.diff(wavelength_um) < 0).any():
        raise BadRequestError(UNKNOWN_SPECTRA)
    page = _text(sent, "page")
    return Spectrum(
        name=_text(sent, "name"),
        cas=_text(sent, "cas"),
        wavelength_um=wavelength_um,
        absorbance=absorbance,
        measured_as=_text(sent, "measured_as"),
        x_units=_text(sent, "x_units"),
        state=_text(sent, "state"),
        source=_text(sent, "source"),
        collection=_text(sent, "collection"),
        page=page if page.startswith(WEBBOOK_PAGES) else "",
    )


def _retrieved(sent: object) -> date | None:
    try:
        return date.fromisoformat(sent.get("retrieved", "")) if isinstance(sent, dict) else None
    except (TypeError, ValueError):
        return None


def gas_json(gas: nist.Gas) -> dict:
    return {"name": gas.name, "cas": gas.cas, "formula": gas.formula, "label": gas.label}


def _gas_from_json(sent: object) -> nist.Gas:
    if not isinstance(sent, dict):
        raise BadRequestError(NOT_JSON)
    name, cas, formula = (sent.get(key, "") for key in ("name", "cas", "formula"))
    if not all(isinstance(value, str) for value in (name, cas, formula)) or not nist.CAS_NUMBER.fullmatch(cas):
        raise BadRequestError(NOT_JSON)
    return nist.Gas(name[:MAX_TEXT], cas, formula[:MAX_TEXT])


def _have(body: dict) -> set[str]:
    """The CAS numbers of the background gases the page already holds, so they are not fetched again."""
    have = body.get("have", [])
    if not isinstance(have, list):
        raise BadRequestError(NOT_JSON)
    return {cas for cas in have if isinstance(cas, str)}


# ---------------------------------------------------------------------------------------------
# The endpoints


def settings(_body: dict) -> Answer:
    """What the page needs before it draws itself: whether it may offer a NIST search."""
    return OK, {"nist": nist_on(), "background": [gas_json(gas) for gas in nist.BACKGROUND]}


def _fetch(session: nist.Session, gas: nist.Gas, have: set[str]) -> list[dict]:
    """The gas's spectrum, then carbon dioxide's and water's unless the page holds them already."""
    today = date.today()
    spectra = [{"role": "gas", "gas": gas_json(gas), "spectrum": spectrum_json(session.spectrum(gas), today)}]
    for other in nist.BACKGROUND:
        if other.cas not in have:
            found = session.spectrum(other)
            spectra.append({"role": "background", "gas": gas_json(other), "spectrum": spectrum_json(found, today)})
    return spectra


def _nist_answer(work: Callable[[nist.Session], dict]) -> Answer:
    """Run one person's questions to NIST in a session of their own, and turn what goes wrong into one line."""
    if not nist_on():
        return UNAVAILABLE, {"error": NIST_OFF}
    try:
        return OK, work(nist.Session())
    except nist.NoNetworkError as problem:
        return BAD_GATEWAY, {"error": str(problem)}
    except InfraredError as problem:
        return NOT_FOUND, {"error": str(problem)}


def search(body: dict) -> Answer:
    """What NIST lists for what was typed. When it lists one gas, that gas's spectra come back too."""
    typed = body.get("typed", "")
    if not isinstance(typed, str):
        raise BadRequestError(NOT_JSON)
    have = _have(body)

    def work(session: nist.Session) -> dict:
        matches, more = session.search(typed[:MAX_TEXT])
        answer = {"matches": [gas_json(gas) for gas in matches], "more": more}
        if len(matches) == 1:
            answer["spectra"] = _fetch(session, matches[0], have)
        return answer

    return _nist_answer(work)


def spectra(body: dict) -> Answer:
    """The spectra for a gas picked from NIST's list, and the background gases the page does not hold yet."""
    gas = _gas_from_json(body.get("gas"))
    have = _have(body)
    return _nist_answer(lambda session: {"spectra": _fetch(session, gas, have)})


def read(body: dict) -> Answer:
    """An uploaded JCAMP-DX file, read in memory, as a spectrum the page can hold."""
    name, text = body.get("name", ""), body.get("text", "")
    if not isinstance(name, str) or not isinstance(text, str):
        raise BadRequestError(NOT_JSON)
    try:
        found = jcamp.parse(text)
    except InfraredError as problem:
        return BAD_REQUEST, {"error": f"{name[:200]}: {problem}"}
    found = dataclasses.replace(found, name=found.name or name[:MAX_TEXT])
    return OK, {"spectrum": spectrum_json(found)}


def _range(sent: object) -> tuple[float, float]:
    if not isinstance(sent, list) or len(sent) != 2:  # noqa: PLR2004 (from and to)
        return RANGE_MICRONS
    try:
        low_um, high_um = (float(value) for value in sent)
    except (TypeError, ValueError):
        return RANGE_MICRONS
    widest_low, widest_high = WIDEST_MICRONS
    if not (math.isfinite(low_um) and math.isfinite(high_um)):
        return RANGE_MICRONS
    low_um, high_um = max(low_um, widest_low), min(high_um, widest_high)
    return (low_um, high_um) if high_um > low_um else RANGE_MICRONS


def _about(found: Spectrum, microns: tuple[float, float]) -> dict:
    """What goes under the plot for one gas: plain lines, and its NIST page apart so the page makes it a link."""
    lines = [line for line in notes.about(found, microns) if not line.startswith("[Open this spectrum on NIST]")]
    return {"name": found.name, "cas": found.cas, "lines": lines, "page": found.page}


def _lines(body: dict, sent: list) -> int:
    """How many of the spectra sent are the person's gases, drawn as lines; the rest are background gases."""
    lines = body.get("lines", 1)
    if not isinstance(lines, int) or isinstance(lines, bool) or not 1 <= lines <= min(len(sent), MOST_GASES):
        raise BadRequestError(UNKNOWN_SPECTRA)
    if len(sent) - lines > len(nist.BACKGROUND):
        raise BadRequestError(UNKNOWN_SPECTRA)
    return lines


def plot(body: dict) -> Answer:
    """The interactive plot (Plotly JSON) and the notes under it, for spectra the page holds.

    `spectra` is the person's gases, then the background gases to shade; `lines` says how many are the person's, and
    `background` the CAS numbers of the shaded ones, in order."""
    sent = body.get("spectra")
    if not isinstance(sent, list) or not sent:
        raise BadRequestError(UNKNOWN_SPECTRA)
    lines = _lines(body, sent)
    found = [spectrum_from_json(one) for one in sent]
    # Which background gas each shaded spectrum is: as the page says (an uploaded file's own CAS number can be
    # missing), or else by its CAS number.
    which = body.get("background")
    if not (isinstance(which, list) and len(which) == len(found) - lines):
        which = [one.cas for one in found[lines:]]
    shades = tuple(BACKGROUND_COLOUR.get(cas, BACKGROUND_COLOURS[0]) for cas in which)
    microns = _range(body.get("microns"))
    axis = body.get("axis") if body.get("axis") in AXES else "wavelength"
    retrieved = _retrieved(sent[0]) or date.today()
    credit = notes.credit(found, retrieved)
    # Names can come from an uploaded file; Plotly reads a few HTML tags in its text, so they go in as plain text.
    named = [dataclasses.replace(one, name=html.escape(one.name)) for one in found]
    fig = figure(named, microns, axis, credit=credit, lines=lines, background_colours=shades)
    answer = {
        "figure": json.loads(fig.to_json()),
        "microns": list(microns),
        "look_for": WHAT_TO_LOOK_FOR,
        "heights": notes.heights_note(microns),
        "about": [_about(one, microns) for one in found],
        "from_nist": notes.from_nist(found),
        "citations": notes.citations(found, retrieved) if notes.from_nist(found) else [],
        "citation_guide": notes.CITATION_GUIDE,
    }
    return OK, answer


ROUTES: dict[str, Callable[[dict], Answer]] = {
    "/api/settings": settings,
    "/api/search": search,
    "/api/spectra": spectra,
    "/api/read": read,
    "/api/plot": plot,
}


# ---------------------------------------------------------------------------------------------
# HTTP


def answer_body(route: Callable[[dict], Answer], raw: bytes) -> Answer:
    """Run one endpoint on a request body (JSON, or empty for none)."""
    if len(raw) > MAX_BODY_BYTES:
        return TOO_LARGE, {"error": TOO_BIG}
    try:
        body = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        return BAD_REQUEST, {"error": NOT_JSON}
    if not isinstance(body, dict):
        return BAD_REQUEST, {"error": NOT_JSON}
    try:
        return route(body)
    except BadRequestError as problem:
        return BAD_REQUEST, {"error": str(problem)}


class JsonHandler(BaseHTTPRequestHandler):
    """One endpoint over HTTP: GET or POST, a JSON answer, and never a cached one."""

    route: Callable[[dict], Answer] = staticmethod(settings)

    def _read_body(self) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY_BYTES:
            return None
        return self.rfile.read(length) if length > 0 else b""

    def send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def endpoint(self) -> Callable[[dict], Answer] | None:
        """The endpoint this request is for: always this class's `route`; the local server picks by path."""
        return type(self).route

    def do_GET(self) -> None:
        self.answer(b"")

    def do_POST(self) -> None:
        self.answer(self._read_body())

    def answer(self, raw: bytes | None) -> None:
        route = self.endpoint()
        if route is None:
            self.send_json(NOT_FOUND, {"error": "Nothing here."})
        elif raw is None:
            self.send_json(TOO_LARGE, {"error": TOO_BIG})
        else:
            self.send_json(*answer_body(route, raw))

    def log_message(self, *_args: object) -> None:
        """Log nothing: requests can carry what a person typed or uploaded."""
