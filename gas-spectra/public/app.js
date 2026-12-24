// Infrared Gas Spectra Viewer: pick gases or upload a spectrum, and see them next to carbon dioxide and water.
// Spectra live in this page's memory only, and are sent back to be drawn when the axis or range changes.

import {
  COMMON_GASES,
  DEFAULT_RANGE,
  MAX_FILE_BYTES,
  MOST_GASES,
  PAUSE_MS,
  gettingLine,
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
  listed: [...COMMON_GASES], // the gases in the picker, with any a person added by searching
  picked: [], // the gases a person picked, in the order they picked them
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
  $("add-button").disabled = busy || waiting;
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
// Pick gases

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

function haveBackground() {
  return [...state.background.keys()];
}

function needsBackground() {
  return state.backgroundGases.some((gas) => !state.background.has(gas.cas));
}

const wait = (ms) => new Promise((done) => setTimeout(done, Math.max(0, ms)));

function isPicked(gas) {
  return state.picked.some((one) => one.cas === gas.cas);
}

/** The picker's list, filtered by what is typed in its search box. */
function renderPicker() {
  const find = $("picker-find").value.trim().toLowerCase();
  const shown = state.listed.filter((gas) =>
    [gas.name, gas.formula, gas.cas].some((text) => text.toLowerCase().includes(find)),
  );
  $("picker-list").replaceChildren(
    ...shown.map((gas) => {
      const label = document.createElement("label");
      label.className = "check";
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = gas.cas;
      box.addEventListener("change", () => togglePicked(gas, box.checked));
      const formula = document.createElement("span");
      formula.className = "formula";
      formula.textContent = gas.formula;
      label.append(box, `${gas.name} `, formula);
      return label;
    }),
  );
  $("picker-none").hidden = shown.length > 0;
  updatePicker();
}

/** Ticks, the summary and the limit line, without rebuilding the list (so focus stays where it is). */
function updatePicker() {
  const full = state.picked.length >= MOST_GASES;
  for (const box of $("picker-list").querySelectorAll("input")) {
    box.checked = state.picked.some((gas) => gas.cas === box.value);
    box.disabled = full && !box.checked;
  }
  $("picker-summary").textContent = state.picked.length
    ? state.picked.map((gas) => gas.name).join(", ")
    : "Pick one or more gases";
  $("picker-limit").textContent = full ? `You can show up to ${MOST_GASES} gases at once.` : "";
  $("picker-limit").hidden = !full;
  refreshButtons();
}

function togglePicked(gas, on) {
  const others = state.picked.filter((one) => one.cas !== gas.cas);
  state.picked = on ? [...others, gas] : others;
  updatePicker();
  draw(); // gases already fetched show at once; new ones wait for "Show these gases"
}

function addGas(gas) {
  if (!state.listed.some((one) => one.cas === gas.cas)) state.listed.push(gas);
  if (!isPicked(gas) && state.picked.length < MOST_GASES) state.picked.push(gas);
  renderPicker();
}

/** Fetch every picked gas not fetched yet, one at a time, and draw each as it arrives. */
async function fetchPicked() {
  const missing = state.picked.filter((gas) => !state.fetched.has(gas.cas));
  if (!missing.length) {
    draw();
    return;
  }
  showProblem("");
  const problems = [];
  for (const [index, gas] of missing.entries()) {
    showBusy(gettingLine(gas.name, index + 1, missing.length, needsBackground()));
    refreshButtons();
    await wait(state.readyAt - Date.now());
    try {
      keep((await call("/api/spectra", { gas, have: haveBackground() })).spectra);
    } catch (problem) {
      problems.push(problem.message);
      state.picked = state.picked.filter((one) => one.cas !== gas.cas);
    } finally {
      state.readyAt = Date.now() + PAUSE_MS;
    }
    updatePicker();
    draw();
  }
  showBusy("");
  showProblem(problems.join(" "));
  refreshButtons();
}

async function showPicked() {
  if (Date.now() < state.readyAt || !$("busy").hidden) return;
  $("picker").open = false;
  if (!state.picked.length) {
    showProblem("Pick one or more gases first.");
    return;
  }
  await fetchPicked();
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
    showProblem('Type the name of a gas, for example "propane", its formula or its CAS number.');
    return;
  }
  showMatches([], 0);
  await askNist("Asking NIST. When it lists one gas, its spectrum follows, which takes a few seconds.", async () => {
    const answer = await call("/api/search", { typed, have: haveBackground() });
    showMatches(answer.matches, answer.more);
    if (answer.spectra) {
      keep(answer.spectra);
      addGas(answer.matches[0]);
      $("typed").value = "";
      draw();
    }
  });
}

async function addPicked() {
  if (Date.now() < state.readyAt || !$("busy").hidden) return;
  const gas = state.matches[Number.parseInt($("match-select").value, 10)];
  if (!gas) {
    showProblem("Pick a molecule from the list first.");
    return;
  }
  addGas(gas);
  showMatches([], 0);
  $("typed").value = "";
  await fetchPicked();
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

/** What to draw in the current mode: the person's gases, then the background gases ticked to show. */
function toDraw() {
  const [co2, water] = state.backgroundGases.map((gas) => gas.cas);
  let gases;
  let background;
  if (state.mode === "nist") {
    gases = state.picked.map((gas) => state.fetched.get(gas.cas)).filter(Boolean);
    background = [co2, water].map((cas) => [cas, state.background.get(cas)]);
  } else {
    gases = state.uploads.gas ? [state.uploads.gas] : [];
    background = [
      [co2, state.uploads.co2],
      [water, state.uploads.water],
    ];
  }
  const shown = { [co2]: $("show-co2").checked, [water]: $("show-water").checked };
  background = background.filter(([cas, spectrum]) => spectrum && shown[cas]);
  return {
    spectra: [...gases, ...background.map(([, spectrum]) => spectrum)],
    lines: gases.length,
    background: background.map(([cas]) => cas),
  };
}

function draw() {
  clearTimeout(drawTimer);
  const wanted = toDraw();
  $("result").hidden = !wanted.lines;
  if (!wanted.lines) {
    lastAnswer = null;
    return;
  }
  drawTimer = setTimeout(async () => {
    const request = ++state.plotRequest;
    try {
      const answer = await call("/api/plot", { ...wanted, axis: state.axis, microns: state.range });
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
  $("add-button").addEventListener("click", addPicked);
  $("picker-find").addEventListener("input", renderPicker);
  $("show-co2").addEventListener("change", draw);
  $("show-water").addEventListener("change", draw);
  document.addEventListener("click", (event) => {
    if (!$("picker").contains(event.target)) $("picker").open = false;
  });
  renderPicker();
  $("tab-nist").addEventListener("click", () => setMode("nist"));
  $("tab-upload").addEventListener("click", () => setMode("upload"));
  for (const button of $("axis").querySelectorAll("button")) {
    button.addEventListener("click", () => setAxis(button.dataset.axis));
  }
  $("from").addEventListener("input", rangeChanged);
  $("to").addEventListener("input", rangeChanged);
  window.matchMedia("(max-width: 599.98px)").addEventListener("change", render);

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
