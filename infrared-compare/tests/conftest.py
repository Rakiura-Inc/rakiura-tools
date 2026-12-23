import pytest

from infrared_compare import nist

from .synthetic import GASES, FakeNist, synthetic_jcamp


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test reaches NIST or waits for it: `urlopen` itself is blocked, and the pacing gap is 0."""

    def blocked(*_args, **_kwargs):
        message = "a test tried to reach the network"
        raise AssertionError(message)

    monkeypatch.setattr(nist.urllib.request, "urlopen", blocked)
    monkeypatch.setattr(nist, "MIN_INTERVAL_S", 0.0)
    monkeypatch.delenv("INFRARED_COMPARE_NIST", raising=False)


@pytest.fixture
def fake_nist(monkeypatch):
    """A stand-in NIST that lists the three synthetic gases, one gas-phase spectrum each, behind `http_get`."""
    fake = FakeNist()
    for gas in GASES:
        fake.add(gas, synthetic_jcamp(gas))
    monkeypatch.setattr(nist, "http_get", fake.get)
    return fake


@pytest.fixture
def session(fake_nist):
    return nist.Session(fake_nist.get)
