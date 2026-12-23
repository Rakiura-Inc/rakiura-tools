// Small pieces of the page that need no browser, so `npm test` can check them with Node alone.

export const PAUSE_MS = 5000; // the gap between two requests to NIST from this page
export const WIDEST = [0.5, 25]; // the widest range, in microns, a person can ask to see
export const DEFAULT_RANGE = [1, 12];
export const MAX_FILE_BYTES = 4_000_000;
export const MOST_GASES = 9; // as many line colours as the plot has

// Gases people often compare with carbon dioxide and water. Each has an infrared spectrum on NIST measured as a gas.
export const COMMON_GASES = [
  ["Methane", "CH4", "74-82-8"],
  ["Ammonia", "NH3", "7664-41-7"],
  ["Nitrous oxide", "N2O", "10024-97-2"],
  ["Ozone", "O3", "10028-15-6"],
  ["Carbon monoxide", "CO", "630-08-0"],
  ["Sulfur dioxide", "SO2", "7446-09-5"],
  ["Hydrogen sulfide", "H2S", "7783-06-4"],
  ["Nitric oxide", "NO", "10102-43-9"],
  ["Ethane", "C2H6", "74-84-0"],
  ["Acetylene", "C2H2", "74-86-2"],
  ["Methyl chloride", "CH3Cl", "74-87-3"],
  ["Formaldehyde", "CH2O", "50-00-0"],
].map(([name, formula, cas]) => ({ name, formula, cas, label: `${name} (${formula}, CAS ${cas})` }));
const NIST_PAGES = "https://webbook.nist.gov/cgi/cbook.cgi?";

/** The line shown while the page waits before it may ask NIST again. */
export function waitLine(msLeft) {
  const seconds = Math.max(1, Math.ceil(msLeft / 1000));
  return `You can ask NIST again in ${seconds} ${seconds === 1 ? "second" : "seconds"}.`;
}

/** The line shown while one of the picked gases is fetched from NIST. */
export function gettingLine(gasName, number, count, withBackground) {
  const of = count > 1 ? ` (${number} of ${count})` : "";
  const also = withBackground ? " Carbon dioxide and water come with it, which takes about 20 seconds." : "";
  return `Getting ${gasName} from NIST${of}.${also}`;
}

/** The range typed into the From and To boxes, in microns, or null while it is not a range that can be drawn. */
export function readRange(fromText, toText) {
  const low = Number.parseFloat(fromText);
  const high = Number.parseFloat(toText);
  if (!Number.isFinite(low) || !Number.isFinite(high)) return null;
  const [widestLow, widestHigh] = WIDEST;
  const clamped = [Math.max(low, widestLow), Math.min(high, widestHigh)];
  return clamped[1] > clamped[0] ? clamped : null;
}

/** A link to a spectrum on NIST, or "" for anything that does not point at the NIST Chemistry WebBook. */
export function nistLink(url) {
  return typeof url === "string" && url.startsWith(NIST_PAGES) ? url : "";
}

/** Text broken into lines of about `width` characters with <br>, keeping the breaks it already has. */
export function wrap(text, width) {
  return text
    .split("<br>")
    .map((line) => {
      const out = [];
      let current = "";
      for (const word of line.split(" ")) {
        if (current && current.length + word.length + 1 > width) {
          out.push(current);
          current = word;
        } else {
          current = current ? `${current} ${word}` : word;
        }
      }
      if (current) out.push(current);
      return out.join("<br>");
    })
    .join("<br>");
}

/**
 * The server's plot layout dressed in the page's colours: a see-through background, the page's text and line
 * colours, and on a narrow screen a shorter plot with the legend on top and the credit wrapped to fit.
 */
export function themedLayout(layout, colours, narrow) {
  const axis = (given) => ({
    ...given,
    gridcolor: colours.grid,
    linecolor: colours.grid,
    zerolinecolor: colours.grid,
    tickfont: { color: colours.muted },
    title: { ...(given?.title ?? {}), font: { color: colours.text, size: 12 } },
  });
  const annotations = (layout.annotations ?? []).map((note) => {
    const credit = note.xref === "paper";
    // The credit sits a fixed distance under the axis title, whatever the plot's height.
    const place = credit ? { y: 0, yanchor: "top", yshift: -64 } : {};
    return {
      ...note,
      ...place,
      text: credit && narrow ? wrap(note.text, 46) : note.text,
      font: { ...(note.font ?? {}), color: colours.muted, size: credit && narrow ? 9 : note.font?.size },
    };
  });
  const shapes = (layout.shapes ?? []).map((shape) => ({ ...shape, fillcolor: colours.gap }));
  // Room under the axis for the credit, which the server places a little below the plot.
  const margin = { ...(layout.margin ?? {}), b: Math.max(layout.margin?.b ?? 0, 130) };
  if (narrow) {
    margin.l = 36;
    margin.r = 8;
  }
  return {
    ...layout,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: colours.font, color: colours.text, size: 12 },
    xaxis: axis(layout.xaxis),
    yaxis: { ...axis(layout.yaxis), title: narrow ? { text: "" } : axis(layout.yaxis).title },
    legend: narrow
      ? { ...(layout.legend ?? {}), orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { color: colours.text } }
      : { ...(layout.legend ?? {}), font: { color: colours.text } },
    hoverlabel: { font: { family: colours.font } },
    annotations,
    shapes,
    margin,
    height: narrow ? 400 : 480,
    autosize: true,
  };
}
