"""What this folder must never hold or do: NIST's data, a shared or disk cache, dashes in what people read, or
notes on how the tool is built in the words on the page."""

import re
from pathlib import Path

import pytest

from infrared_compare import web

from .synthetic import GASES, SYNTHETIC, fixture_path, synthetic_jcamp

FOLDER = Path(__file__).resolve().parent.parent
REPOSITORY = FOLDER.parent
DASHES = re.compile("[\u2013\u2014]")  # en and em dashes
CODE = sorted([*(FOLDER / "infrared_compare").glob("*.py"), *(FOLDER / "api").glob("*.py")])
PAGE = sorted([*(FOLDER / "public").glob("*.html"), *(FOLDER / "public").glob("*.js")])


@pytest.mark.parametrize("gas", GASES, ids=lambda gas: gas[0])
def test_the_committed_files_are_the_synthetic_ones_not_nists(gas):
    assert fixture_path(gas).read_text(encoding="utf-8") == synthetic_jcamp(gas)


def test_every_spectrum_file_in_the_repository_is_synthetic():
    files = [path for suffix in ("jdx", "dx", "jcamp") for path in REPOSITORY.rglob(f"*.{suffix}")]
    files = [path for path in files if ".venv" not in path.parts]
    assert files, "the synthetic files were not found"
    for path in files:
        assert f"##ORIGIN={SYNTHETIC}" in path.read_text(encoding="utf-8"), path


@pytest.mark.parametrize("path", CODE, ids=lambda path: path.name)
def test_nothing_is_cached_across_sessions_or_written_to_disk(path):
    code = path.read_text(encoding="utf-8")
    for shared in ("functools.cache", "lru_cache", "@cache", "localStorage", "sessionStorage", "indexedDB"):
        assert shared not in code, f"{path.name} keeps answers where every session sees them ({shared})"
    for disk in (r"(?<![\w.])open\(", r"\.write_text", r"\.write_bytes", r"\btempfile\b", r"\bshelve\b", r"\bpickle\b"):
        assert not re.search(disk, code), f"{path.name} may write to disk ({disk})"


READMES = sorted(path for path in REPOSITORY.glob("**/README.md") if ".venv" not in path.parts)


@pytest.mark.parametrize("path", [*CODE, *PAGE, *READMES], ids=lambda path: str(path.relative_to(REPOSITORY)))
def test_no_dashes_in_text_people_read(path):
    assert not DASHES.search(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", PAGE, ids=lambda path: path.name)
def test_nothing_on_the_page_keeps_spectra_in_the_browser_past_the_visit(path):
    code = path.read_text(encoding="utf-8")
    for kept in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "caches."):
        assert kept not in code, f"{path.name} keeps something past the visit ({kept})"


# Words about how the tool is built or run, which never belong in what a visitor reads.
BUILT_WITH = re.compile(
    r"\b(cache\w*|caching|vercel|serverless|server|rate.?limit\w*|lambda|function|endpoint|api)\b", re.IGNORECASE
)
SENTENCE = re.compile(r"[\"`]([A-Z][^\"`]*[a-z][^\"`]*[.?])[\"`]")  # quoted text that reads as a sentence


def visible_text(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.DOTALL)
        return re.sub(r"<[^>]+>", " ", text)
    return " ".join(SENTENCE.findall(text))


@pytest.mark.parametrize("path", PAGE, ids=lambda path: path.name)
def test_the_page_says_what_to_do_not_how_it_is_built(path):
    found = BUILT_WITH.findall(visible_text(path))
    assert not found, f"{path.name} tells visitors how the tool is built: {found}"


def test_the_lines_the_server_sends_to_the_page_say_what_to_do_not_how_it_is_built():
    lines = [web.WHAT_TO_LOOK_FOR, web.NIST_OFF, web.TOO_BIG, web.NOT_JSON, web.UNKNOWN_SPECTRA]
    assert not BUILT_WITH.findall(" ".join(lines))
