"""/api/settings: whether the page may offer a NIST search. See `gas_spectra.web.settings`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # gas_spectra sits one folder up

from gas_spectra import web


class handler(web.JsonHandler):  # noqa: N801 (the name Vercel looks for)
    route = staticmethod(web.settings)
