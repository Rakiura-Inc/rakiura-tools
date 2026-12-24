# Infrared Gas Spectra Viewer

Compare the infrared (IR) absorption spectra of gases, from the NIST Chemistry WebBook, on one interactive plot: any gas next to carbon dioxide and water, from 1 to 12 microns.

Live at: [tools.rakiura.co](https://tools.rakiura.co)

Pick one or more gases from the list (methane, ammonia, ozone and others people often compare), or add any gas
by name ("propane"), formula ("C3H8") or CAS number ("74-98-6"). If NIST lists several molecules for what you
typed, pick the one you mean. The page fetches each gas's gas-phase infrared spectrum, and carbon dioxide's and
water's, from the [NIST Chemistry WebBook](https://webbook.nist.gov/chemistry/) and draws them all on one
interactive plot, each gas in its own colour; tick or untick carbon dioxide and water to show or hide them: hover to read a wavelength, drag to zoom, double-click to zoom out. You can switch the
axis between wavelength (microns) and wavenumber (1/cm) and widen or narrow the range. Or upload JCAMP-DX files
you downloaded from NIST yourself, under "Upload a spectrum".

## What to look for

A peak in your gas's line at a wavelength where the carbon dioxide and water areas are low. There your gas absorbs
light that carbon dioxide and water let through, so its feature can stand out, for example in the air of a planet
seen through a telescope.

What the plot does not claim: how strongly one gas absorbs compared with another. NIST's spectra were measured
with different or unstated amounts of gas, so each curve is scaled to its own strongest feature between 1 and 12
microns. A narrower range is a closer look at the same curves; their heights do not change. Where a gas has no
data, the plot is greyed out and says so. Under the plot, each gas's units, state, the range its data cover and a
link to the spectrum on NIST.

Which spectrum: NIST often has several for one gas. The tool takes the first one measured on the gas (not a
liquid or a solid), filed under that gas's CAS number and in a form it reads, looking through the first six.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/) 22 or
newer. From the top of the repository:

```sh
cd gas-spectra
npm ci
npm run build
uv run python -m gas_spectra.serve
```

Then open http://localhost:8000. `npm run build` copies Plotly.js and the Inter font into `public/vendor/`; it
needs doing once, and again after either is updated.

To try it without the network, choose "Upload a spectrum" and upload the made-up files in
[tests/fixtures](tests/fixtures/).

Tests, from this folder, one line each:

```sh
uv run pytest
npm test
```

They use made-up spectra and a stand-in for NIST, and never reach the network.

## Where the spectra come from

The NIST Chemistry WebBook is NIST Standard Reference Database 69, copyright the U.S. Secretary of Commerce on
behalf of the United States of America, all rights reserved
([NIST's terms](https://www.nist.gov/srd/public-law)). So the tool:

- fetches a spectrum only when someone asks for it. The server sends it to that person's page and keeps nothing:
  no database, no files, no cache, and every answer says `Cache-Control: no-store`. The page holds the spectra in
  memory while it is open. Uploaded files are read in memory and never written anywhere. No NIST data is in this
  repository;
- keeps its requests to NIST at least 5 seconds apart, as [NIST's robots.txt](https://webbook.nist.gov/robots.txt)
  asks: each server instance spaces its own requests, and the page waits 5 seconds after each answer before it
  lets the person ask again. Every request names the tool and this repository;
- credits NIST on every plot and under it, links each spectrum's page on NIST, and gives NIST's recommended
  citation with a link to [NIST's citation guide](https://webbook.nist.gov/cgi/cbook.cgi?Contrib=).

The plots are for your own use: do not publish them. To cite a spectrum, use the citation the tool gives.

Set the environment variable `GAS_SPECTRA_NIST=off` and the tool never asks NIST. The page then offers only
the upload of JCAMP-DX files that a person downloaded from NIST.

This tool is not affiliated with or endorsed by NIST.

## How it runs

A static page and five small Python functions, hosted on [Vercel](https://vercel.com). The page (`public/`) is
plain HTML, CSS and JavaScript with Plotly.js; it looks like the Rakiura labs platform. NIST sends no CORS
headers, so a browser cannot ask it directly: the functions in `api/` ask NIST on the page's behalf, read the
JCAMP-DX files, and draw the plot with the same Python code the tests check (`gas_spectra/`).

| Function | What it does |
|---|---|
| `GET /api/settings` | whether this copy may ask NIST, and the two background gases |
| `POST /api/search` | what NIST lists for what was typed; with one match, its spectra too |
| `POST /api/spectra` | the spectra for a gas picked from NIST's list |
| `POST /api/read` | an uploaded JCAMP-DX file, read in memory |
| `POST /api/plot` | the Plotly figure and the notes under it, for spectra the page sends back |

To deploy: a Vercel project with this folder, `gas-spectra`, as its root directory. `vercel.json` sets the
rest (install and build commands, `public/` as the output, the functions' time limit and the headers). Python
comes from `.python-version` and packages from `uv.lock`.

## Files

| File | What it is |
|---|---|
| `public/index.html`, `public/styles.css`, `public/app.js`, `public/lib.js` | the page |
| `api/*.py` | one Vercel Function per endpoint, each a thin wrapper around `gas_spectra/web.py` |
| `gas_spectra/web.py` | the endpoints: JSON in, JSON out, nothing kept |
| `gas_spectra/serve.py` | the page and the endpoints on one local server, for running on your computer |
| `gas_spectra/jcamp.py` | reads JCAMP-DX infrared files onto one axis: absorbance against wavelength in microns |
| `gas_spectra/nist.py` | looks gases up on NIST and fetches their spectra, paced and in memory only |
| `gas_spectra/figure.py` | the interactive plot |
| `gas_spectra/notes.py` | what goes under the plot: units, ranges, links, credit and citation |
| `scripts/vendor.mjs` | copies Plotly.js and the Inter font from `node_modules` into `public/vendor/` |
| `tests/` | the tests, and three made-up JCAMP-DX files in `tests/fixtures/` |
