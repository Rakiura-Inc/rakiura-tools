# Rakiura tools

Small, open tools for research labs, made by [Rakiura](https://rakiura.co). Each one does one job a lab
does often, runs on a laptop with one command, and comes with its tests. Use them, change them, and tell us
what else would help.

## The tools

| Tool | What it does |
|---|---|
| [infrared-compare](infrared-compare/) | Type a gas and see its infrared spectrum next to carbon dioxide's and water's, 1 to 12 microns, on an interactive plot. Spectra come from the NIST Chemistry WebBook when you ask for them. |

## Running a tool

Every tool lives in its own folder with its own `pyproject.toml` and `uv.lock`. You need
[uv](https://docs.astral.sh/uv/getting-started/installation/). From the top of this repository:

```sh
uv run --project infrared-compare streamlit run infrared-compare/app.py
```

Your browser opens the app. Each tool's README says more, including how to run its tests.

## Working on the tools

- Each tool's tests: `uv run --project <tool> pytest` from the top of the repository, or `uv run pytest` inside
  the tool's folder. No test reaches the network.
- Lint and formatting: [prek](https://prek.j178.dev/) runs every git hook, `prek run --all-files`.
- Python 3.11 to 3.15 are supported. CI tests every tool on each of them.
- Renovate keeps dependencies and pinned GitHub Actions up to date.

## Licence

The code is [MIT](LICENSE). Data a tool fetches or reads is not covered by that licence and stays its owner's,
under its owner's terms. Each tool's README says whose data it uses.
