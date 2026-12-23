"""Compare a gas's infrared spectrum with carbon dioxide's and water's, 1 to 12 microns.

`jcamp` reads JCAMP-DX infrared files, `nist` looks gases up on the NIST Chemistry WebBook and fetches their
spectra, `figure` draws them on one axis and `notes` writes what goes under the plot. `web` puts them behind the
web page's endpoints (`api/` on Vercel, `serve` on your computer).
"""

__version__ = "0.1.0"
