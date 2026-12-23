"""What this folder must never hold or do: NIST's data, a shared or disk cache, or dashes in what people read."""

import re
from pathlib import Path

import pytest

from .synthetic import GASES, SYNTHETIC, fixture_path, synthetic_jcamp

FOLDER = Path(__file__).resolve().parent.parent
REPOSITORY = FOLDER.parent
DASHES = re.compile("[\u2013\u2014]")  # en and em dashes
CODE = [FOLDER / "app.py", *sorted((FOLDER / "infrared_compare").glob("*.py"))]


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
    for shared in ("st.cache_data", "st.cache_resource", "functools.cache", "lru_cache", "@cache"):
        assert shared not in code, f"{path.name} keeps answers where every session sees them ({shared})"
    for disk in (r"(?<![\w.])open\(", r"\.write_text", r"\.write_bytes", r"\btempfile\b", r"\bshelve\b", r"\bpickle\b"):
        assert not re.search(disk, code), f"{path.name} may write to disk ({disk})"


READMES = sorted(path for path in REPOSITORY.glob("**/README.md") if ".venv" not in path.parts)


@pytest.mark.parametrize("path", [*CODE, *READMES], ids=lambda path: str(path.relative_to(REPOSITORY)))
def test_no_dashes_in_text_people_read(path):
    assert not DASHES.search(path.read_text(encoding="utf-8"))
