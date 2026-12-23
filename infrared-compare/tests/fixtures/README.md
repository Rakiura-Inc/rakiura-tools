# Synthetic infrared files

The three `.jdx` files here are made up. `synthetic_jcamp` in `tests/synthetic.py` wrote them
(`uv run python -m tests.synthetic`): a few Gaussian bands on a flat baseline, laid out the way NIST lays out a
JCAMP-DX infrared file, and named by CAS number (ammonia, carbon dioxide, water). They are not NIST data and
not measurements of anything. A test checks that each file is exactly what `synthetic_jcamp` writes.

Use them to try the app without the network: upload them under "Or use JCAMP-DX files you downloaded".

Never put a spectrum downloaded from NIST in this repository. The NIST Chemistry WebBook is copyrighted
Standard Reference Data. The app fetches a spectrum only when a person asks for it.
