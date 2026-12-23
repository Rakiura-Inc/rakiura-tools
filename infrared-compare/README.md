# Infrared compare

See where a gas absorbs infrared light, next to carbon dioxide and water, from 1 to 12 microns.

Type a gas by name ("ammonia"), formula ("NH3") or CAS number ("7664-41-7"). If NIST lists several molecules
for what you typed, pick the one you mean. The app fetches that gas's gas-phase infrared spectrum, and carbon
dioxide's and water's, from the [NIST Chemistry WebBook](https://webbook.nist.gov/chemistry/) and draws all three
on one interactive plot: hover to read a wavelength, drag to zoom, double-click to zoom out. You can switch the
axis between wavelength (microns) and wavenumber (1/cm) and widen or narrow the range.

## What to look for

A peak in your gas's line at a wavelength where the carbon dioxide and water areas are low. There your gas absorbs
light that carbon dioxide and water let through, so its feature can stand out, for example in the air of a planet
seen through a telescope.

What the plot does not claim: how strongly one gas absorbs compared with another. NIST's spectra were measured
with different or unstated amounts of gas, so each curve is scaled to its own strongest feature between 1 and 12
microns. A narrower range is a closer look at the same curves; their heights do not change. Where a gas has no
data, the plot is greyed out and says so. Under the plot, each gas's units, state, the range its data cover and a
link to the spectrum on NIST.

Which spectrum: NIST often has several for one gas. The app takes the first one measured on the gas (not a
liquid or a solid), filed under that gas's CAS number and in a form it reads, looking through the first six.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). From the top of the repository:

```sh
uv run --project infrared-compare streamlit run infrared-compare/app.py
```

To try it without the network, open "Or use JCAMP-DX files you downloaded" and upload the made-up files in
[tests/fixtures](tests/fixtures/).

Tests, from this folder: `uv run pytest`. They use made-up spectra and a stand-in for NIST, and never reach the
network.

## Where the spectra come from

The NIST Chemistry WebBook is NIST Standard Reference Database 69, copyright the U.S. Secretary of Commerce on
behalf of the United States of America, all rights reserved
([NIST's terms](https://www.nist.gov/srd/public-law)). So the app:

- fetches a spectrum only when someone asks for it, and keeps it only in that person's browser session, in
  memory. Nothing is written to disk or shared between visitors, and no NIST data is in this repository;
- asks NIST at most once every 5 seconds, across all visitors, as
  [NIST's robots.txt](https://webbook.nist.gov/robots.txt) asks, and names itself and this repository in every
  request;
- credits NIST on every plot and under it, links each spectrum's page on NIST, and gives NIST's recommended
  citation with a link to [NIST's citation guide](https://webbook.nist.gov/cgi/cbook.cgi?Contrib=).

The plots are for your own use: do not publish them. To cite a spectrum, use the citation the app gives.

Set `INFRARED_COMPARE_NIST=off` and the app never asks NIST. It then draws only JCAMP-DX files that a person
downloaded from NIST and uploads.

This tool is not affiliated with or endorsed by NIST.

## Deploy

The app is ready for [Streamlit Community Cloud](https://streamlit.io/cloud): it installs from this folder's
`uv.lock`, and Community Cloud reads `.streamlit/config.toml` from the top of the repository.

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with a GitHub account that can see
   `Rakiura-Inc/rakiura-tools`.
2. Choose **Create app**, then **Deploy a public app from GitHub**.
3. Repository `Rakiura-Inc/rakiura-tools`, branch `main`, main file path `infrared-compare/app.py`. Pick the
   app's address.
4. Under **Advanced settings**, pick Python 3.13. To run without asking NIST, add the secret
   `INFRARED_COMPARE_NIST = "off"`.
5. Choose **Deploy**.

## Files

| File | What it is |
|---|---|
| `app.py` | the Streamlit app |
| `infrared_compare/jcamp.py` | reads JCAMP-DX infrared files onto one axis: absorbance against wavelength in microns |
| `infrared_compare/nist.py` | looks gases up on NIST and fetches their spectra, paced and in memory only |
| `infrared_compare/figure.py` | the interactive plot |
| `infrared_compare/notes.py` | what goes under the plot: units, ranges, links, credit and citation |
| `tests/` | the tests, and three made-up JCAMP-DX files in `tests/fixtures/` |
