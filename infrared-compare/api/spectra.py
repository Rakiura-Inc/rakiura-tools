"""/api/spectra: the spectra for a gas a person picked from NIST's list. See `infrared_compare.web.spectra`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # infrared_compare sits one folder up

from infrared_compare import web


class handler(web.JsonHandler):  # noqa: N801 (the name Vercel looks for)
    route = staticmethod(web.spectra)
