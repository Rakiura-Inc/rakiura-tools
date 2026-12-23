// Infrared compare: pick a gas or upload a spectrum, and see it next to carbon dioxide and water.
// Spectra live in this page's memory only, and are sent back to be drawn when the axis or range changes.

import {
  DEFAULT_RANGE,
  MAX_FILE_BYTES,
  PAUSE_MS,
  fetchingLine,
  nistLink,
  readRange,
  themedLayout,
  waitLine,
} from "./lib.js";

const $ = (id) => document.getElementById(id);

const state = {
  mode: "nist",
  nistOn: true,
  backgroundGases: [], // carbon dioxide and water, as the server names them
  background: new Map(), // CAS number -> spectrum, once fetched
  fetched: new Map(), // CAS number -> spectrum of a gas a person asked for
  matches: [],
  shown: { nist: null, upload: null }, // the spectra each mode is showing
  uploads: { gas: null, co2: null, water: null },
  axis: "wavelength",
  range: [...DEFAULT_RANGE],
  readyAt: 0, // when the page may ask NIST again
  plotRequest: 0,
};

// ---------------------------------------------------------------------------------------------
// Talking to the server

async function call(path, body) {
  let response;
  try {
    response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new Error("Could not connect. Check your internet connection and try again.");
  }
  let answer = {};
  try {
    answer = await response.json();
  } catch {
    answer = {};
  }
  if (!response.ok) {
    throw new Error(answer.error || "Something went wrong. Wait a minute and try again.");
  }
  return answer;
}

// ---------------------------------------------------------------------------------------------
// What the page says while it works

function showProblem(text) {
  $("problem").textContent = text;
  $("problem").hidden = !text;
}

function showBusy(text) {
  $("busy-text").textContent = text;
  $("busy").hidden = !text;
}

let waitTimer = 0;

function refreshButtons() {
  const busy = !$("busy").hidden;
  const msLeft = state.readyAt - Date.now();
  const waiting = msLeft > 0;
  $("search-button").disabled = busy || waiting;
  $("show-button").disabled = busy || waiting;
  $("wait").textContent = waiting && !busy && state.mode === "nist" ? waitLine(msLeft) : "";
  $("wait").hidden = !$("wait").textContent;
  clearTimeout(waitTimer);
  if (waiting) waitTimer = setTimeout(refreshButtons, Math.min(msLeft, 1000));
}

async function askNist(busyText, work) {
  showProblem("");
  showBusy(busyText);
  refreshButtons();
  try {
    await work();
  } catch (problem) {
    showProblem(problem.message);
  } finally {
    state.readyAt = Date.now() + PAUSE_MS;
    showBusy("");
    refreshButtons();
  }
}

// ---------------------------------------------------------------------------------------------
// Pick a gas

function backgroundName(gas) {
  return gas.formula ? `${gas.name} (${gas.formula})` : gas.name;
}

function keep(spectra) {
  for (const { role, gas, spectrum } of spectra) {
    if (role === "background") {
      state.background.set(gas.cas, { ...spectrum, name: backgroundName(gas) });
    } else {
      state.fetched.set(gas.cas, spectrum);
    }
  }
}

function showGas(gas) {
  const spectrum = state.fetched.get(gas.cas);
  const background = state.backgroundGases.map((other) => state.background.get(other.cas)).filter(Boolean);
  state.shown.nist = [spectrum, ...background];
  draw();
}

function haveBackground() {
  return [...state.background.keys()];
}

function needsBackground() {
  return state.backgroundGases.some((gas) => !state.background.has(gas.cas));
}

function showMatches(matches, more) {
  state.matches = matches;
  const select = $("match-select");
  select.replaceChildren(
    new Option("Pick a molecule", "", true, true),
    ...matches.map((gas, index) => new Option(gas.label, String(index))),
  );
  select.options[0].disabled = true;
  $("matches").hidden = matches.length < 2;
  $("more").textContent = more ? `NIST lists ${more} more. Type a fuller name to narrow the list.` : "";
  $("more").hidden = !more || matches.length < 2;
}

async function search(event) {
  event.preventDefault();
  if (Date.now() < state.readyAt || !$("busy").hidden) return;
  const typed = $("typed").value.trim();
  if (!typed) {
    showProblem('Type the name of a gas, for example "methane", its formula or its CAS number.');
    return;
  }
  showMatches([], 0);
  state.shown.nist = null;
  draw();
  await askNist("Asking NIST. When it lists one gas, its spectra follow, which takes about 20 seconds.", async () => {
    const answer = await call("/api/search", { typed, have: haveBackground() });
    showMatches(answer.matches, answer.more);
    if (answer.spectra) {
      keep(answer.spectra);
      showGas(answer.matches[0]);
    }
  });
}

async function showPicked() {
  if (Date.now() < state.readyAt || !$("busy").hidden) return;
  const gas = state.matches[Number.parseInt($("match-select").value, 10)];
  if (!gas) {
    showProblem("Pick a molecule from the list first.");
    return;
  }
  if (state.fetched.has(gas.cas) && !needsBackground()) {
    showProblem("");
    showGas(gas);
    return;
  }
  await askNist(fetchingLine(gas.name, needsBackground()), async () => {
    const answer = await call("/api/spectra", { gas, have: haveBackground() });
    keep(answer.spectra);
    showGas(gas);
  });
}

// ---------------------------------------------------------------------------------------------
// Upload a spectrum

async function readFile(input, slot, name) {
  const file = input.files[0];
  state.uploads[slot] = null;
  if (!file) return;
  if (file.size > MAX_FILE_BYTES) {
    throw new Error(`${file.name}: this file is too large to be a JCAMP-DX infrared spectrum.`);
  }
  const answer = await call("/api/read", { name: file.name, text: await file.text() });
  state.uploads[slot] = name ? { ...answer.spectrum, name } : answer.spectrum;
}

async function uploadChanged(input, slot, name) {
  showProblem("");
  showBusy("Reading the file.");
  try {
    await readFile(input, slot, name);
  } catch (problem) {
    input.value = "";
    showProblem(problem.message);
  } finally {
    showBusy("");
  }
  const { gas, co2, water } = state.uploads;
  state.shown.upload = gas ? [gas, co2, water].filter(Boolean) : null;
  draw();
}

// ---------------------------------------------------------------------------------------------
// The plot and what goes under it

function colours() {
  const style = getComputedStyle(document.documentElement);
  const read = (name) => style.getPropertyValue(name).trim();
  return {
    text: read("--rk-text-primary"),
    muted: read("--rk-text-muted"),
    grid: read("--rk-border-subtle"),
    gap: read("--plot-gap"),
    font: read("--rk-font-family"),
  };
}

function narrow() {
  return window.matchMedia("(max-width: 599.98px)").matches;
}

function listItem(text) {
  const item = document.createElement("li");
  item.textContent = text;
  return item;
}

function link(href, text) {
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.target = "_blank";
  anchor.rel = "noopener";
  anchor.textContent = text;
  return anchor;
}

function writeNotes(answer) {
  $("look-for").textContent = answer.look_for;
  $("heights").textContent = answer.heights;
  const about = answer.about.map((gas) => {
    const block = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = gas.cas ? `${gas.name} (CAS ${gas.cas})` : gas.name;
    const lines = document.createElement("ul");
    lines.append(...gas.lines.map(listItem));
    const page = nistLink(gas.page);
    if (page) {
      const item = document.createElement("li");
      item.append(link(page, "Open this spectrum on NIST"));
      lines.append(item);
    }
    block.append(title, lines);
    return block;
  });
  if (answer.citations.length) {
    const block = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = "Cite as";
    const lines = document.createElement("ul");
    lines.append(...answer.citations.map(listItem));
    const guide = document.createElement("p");
    guide.className = "hint";
    guide.append("NIST's ", link(nistLink(answer.citation_guide), "citation guide"), " gives the full form.");
    block.append(title, lines, guide);
    about.push(block);
  }
  $("about").replaceChildren(...about);
}

let lastAnswer = null;

function render() {
  if (!lastAnswer || !window.Plotly) return;
  const { figure } = lastAnswer;
  window.Plotly.react($("plot"), figure.data, themedLayout(figure.layout, colours(), narrow()), {
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d", "toImage"],
  });
}

let drawTimer = 0;

function draw() {
  clearTimeout(drawTimer);
  const spectra = state.shown[state.mode];
  $("result").hidden = !spectra;
  if (!spectra) {
    lastAnswer = null;
    return;
  }
  drawTimer = setTimeout(async () => {
    const request = ++state.plotRequest;
    try {
      const answer = await call("/api/plot", { spectra, axis: state.axis, microns: state.range });
      if (request !== state.plotRequest) return; // a newer plot was asked for meanwhile
      lastAnswer = answer;
      writeNotes(answer);
      render();
    } catch (problem) {
      if (request === state.plotRequest) showProblem(problem.message);
    }
  }, 150);
}

// ---------------------------------------------------------------------------------------------
// Controls

function setMode(mode) {
  state.mode = mode;
  for (const [name, tab] of [
    ["nist", $("tab-nist")],
    ["upload", $("tab-upload")],
  ]) {
    tab.setAttribute("aria-selected", String(name === mode));
    $(name).hidden = name !== mode;
  }
  showProblem("");
  refreshButtons();
  draw();
}

function setAxis(axis) {
  state.axis = axis;
  for (const button of $("axis").querySelectorAll("button")) {
    button.setAttribute("aria-checked", String(button.dataset.axis === axis));
  }
  draw();
}

function rangeChanged() {
  const range = readRange($("from").value, $("to").value);
  if (!range) return; // half typed: keep the last plot until the range makes sense
  state.range = range;
  draw();
}

async function start() {
  $("year").textContent = String(new Date().getFullYear());
  $("search-form").addEventListener("submit", search);
  $("show-button").addEventListener("click", showPicked);
  $("tab-nist").addEventListener("click", () => setMode("nist"));
  $("tab-upload").addEventListener("click", () => setMode("upload"));
  for (const button of $("axis").querySelectorAll("button")) {
    button.addEventListener("click", () => setAxis(button.dataset.axis));
  }
  $("from").addEventListener("input", rangeChanged);
  $("to").addEventListener("input", rangeChanged);
  window.matchMedia("(max-width: 599.98px)").addEventListener("change", render);
  window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", render);

  try {
    const settings = await call("/api/settings");
    state.nistOn = settings.nist;
    state.backgroundGases = settings.background;
  } catch (problem) {
    showProblem(problem.message);
  }
  const [co2, water] = state.backgroundGases;
  $("file-gas").addEventListener("change", (event) => uploadChanged(event.target, "gas", ""));
  $("file-co2").addEventListener("change", (event) =>
    uploadChanged(event.target, "co2", co2 ? backgroundName(co2) : ""),
  );
  $("file-water").addEventListener("change", (event) =>
    uploadChanged(event.target, "water", water ? backgroundName(water) : ""),
  );
  if (!state.nistOn) {
    $("modes").hidden = true;
    setMode("upload");
  }
  // Plotly loads with `defer`; draw anything that arrived before it did.
  if (!window.Plotly) window.addEventListener("load", render, { once: true });
}

start();
