# Rakiura tools

Small, open tools for research labs, made by [Rakiura](https://rakiura.co). Each one does one job a lab
does often, runs on a laptop with one command, and comes with its tests. Use them, change them, and tell us
what else would help.

## The tools

| Tool | What it does |
|---|---|
| [infrared-compare](infrared-compare/) | Pick one or more gases and see their infrared spectra next to carbon dioxide's and water's, 1 to 12 microns, on an interactive plot. Spectra come from the NIST Chemistry WebBook when you ask for them. Live at [tools.rakiura.co](https://tools.rakiura.co). |

## Running a tool

Every tool lives in its own folder with its own `pyproject.toml` and `uv.lock`, and its README says how to run
it on your computer and how to run its tests. For infrared-compare you need
[uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/) 22 or newer.
From the top of this repository:

```sh
cd infrared-compare
npm ci
npm run build
uv run python -m infrared_compare.serve
```

Then open http://localhost:8000.

## Working on the tools

- Each tool's tests: `uv run --project <tool> pytest` from the top of the repository, or `uv run pytest` inside
  the tool's folder; infrared-compare's page also has `npm test`. No test reaches the network.
- Lint and formatting: [prek](https://prek.j178.dev/) runs every git hook, `prek run --all-files`.
- Python 3.11 to 3.15 are supported. CI tests every tool on each of them.
- Renovate keeps dependencies and pinned GitHub Actions up to date.

## Licence

The code is [MIT](LICENSE). Data a tool fetches or reads is not covered by that licence and stays its owner's,
under its owner's terms. Each tool's README says whose data it uses.
