// The page's small helpers, with Node's own test runner: `npm test`. No browser and no network.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  COMMON_GASES,
  MOST_GASES,
  gettingLine,
  nistLink,
  readRange,
  themedLayout,
  waitLine,
  wrap,
} from "../../public/lib.js";

test("the wait line counts whole seconds and never says 0", () => {
  assert.equal(waitLine(4200), "You can ask NIST again in 5 seconds.");
  assert.equal(waitLine(900), "You can ask NIST again in 1 second.");
  assert.equal(waitLine(0), "You can ask NIST again in 1 second.");
});

test("the progress line counts the gases and names carbon dioxide and water only when they come too", () => {
  assert.equal(gettingLine("Methane", 1, 1, false), "Getting Methane from NIST.");
  assert.match(gettingLine("Ozone", 2, 3, true), /^Getting Ozone from NIST \(2 of 3\)\. Carbon dioxide and water/);
});

test("the common gases each have a name, a formula and a CAS number, once", () => {
  assert.ok(COMMON_GASES.length >= 10);
  assert.equal(new Set(COMMON_GASES.map((gas) => gas.cas)).size, COMMON_GASES.length);
  for (const gas of COMMON_GASES) {
    assert.match(gas.cas, /^\d{2,7}-\d\d-\d$/);
    assert.ok(gas.name && gas.formula);
  }
  assert.ok(MOST_GASES >= 2);
});

test("a range is read only when it can be drawn, within 0.5 to 25 microns", () => {
  assert.deepEqual(readRange("1", "12"), [1, 12]);
  assert.deepEqual(readRange("0.1", "40"), [0.5, 25]);
  assert.equal(readRange("12", "1"), null);
  assert.equal(readRange("", "12"), null);
});

test("only links to the NIST Chemistry WebBook are kept", () => {
  const page = "https://webbook.nist.gov/cgi/cbook.cgi?ID=C74828&Units=SI&Type=IR-SPEC&Index=0#IR-SPEC";
  assert.equal(nistLink(page), page);
  assert.equal(nistLink("javascript:alert(1)"), "");
  assert.equal(nistLink("https://webbook.nist.gov.example.org/"), "");
  assert.equal(nistLink(undefined), "");
});

test("long lines wrap at spaces and keep their own breaks", () => {
  assert.equal(wrap("one two three<br>four", 8), "one two<br>three<br>four");
});

test("the plot takes the page's colours and fits a phone", () => {
  const colours = { text: "#fff", muted: "#aaa", grid: "#333", gap: "#111", font: "Inter" };
  const layout = {
    xaxis: { title: { text: "wavelength (microns)" } },
    yaxis: { title: { text: "absorbance" } },
    shapes: [{ fillcolor: "#ececec" }],
    annotations: [{ text: "No data here", font: { size: 11 } }, { text: "a b c d e f g h", xref: "paper" }],
    margin: { l: 60, b: 90 },
  };
  const wide = themedLayout(layout, colours, false);
  assert.equal(wide.paper_bgcolor, "rgba(0,0,0,0)");
  assert.equal(wide.shapes[0].fillcolor, "#111");
  assert.equal(wide.yaxis.title.text, "absorbance");
  const phone = themedLayout(layout, colours, true);
  assert.equal(phone.legend.orientation, "h");
  assert.equal(phone.yaxis.title.text, "");
  assert.ok(phone.margin.b >= 130 && wide.margin.b >= 130);
  assert.equal(layout.shapes[0].fillcolor, "#ececec"); // the server's layout is left as it was
});
