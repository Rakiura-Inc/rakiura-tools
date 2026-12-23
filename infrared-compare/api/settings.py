"""/api/settings: whether the page may offer a NIST search. See `infrared_compare.web.settings`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # infrared_compare sits one folder up

from infrared_compare import web


class handler(web.JsonHandler):  # noqa: N801 (the name Vercel looks for)
    route = staticmethod(web.settings)
