"""One interactive plot: one or more gases' infrared spectra as lines, carbon dioxide's and water's as shaded areas.

NIST's spectra were measured with different or unstated amounts of gas, so each curve is scaled to its own
strongest feature between 1 and 12 microns (lowest point 0, strongest 1). A narrower range is a closer look at the
same curves: their heights do not change, so a stretch where a gas absorbs little stays low. Where a gas absorbs can
be read off the plot; how strongly, compared with another gas, cannot.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
import plotly.graph_objects as go

from .jcamp import MICRONS_PER_CM, Spectrum

RANGE_MICRONS = (1.0, 12.0)  # the range every curve is scaled over, and drawn over unless asked otherwise
Axis = Literal["wavelength", "wavenumber"]

GAS_COLOUR = "#257de0"
# One colour per gas drawn as a line, in order; none is the orange or green of the shaded background gases.
GAS_COLOURS = (GAS_COLOUR, "#b35cf2", "#e8457c", "#e0b020", "#1fb3c9", "#9c7b5c", "#7a8cff", "#f08ad1", "#8fd14f")
BACKGROUND_COLOURS = ("#f47230", "#00b894")
NOT_MEASURED_COLOUR = "#ececec"
QUIET_TEXT_COLOUR = "#666666"
FILL_OPACITY = "4d"  # 30% of the colour, as two hex digits added to it

AXIS_TITLES = {"wavelength": "wavelength (microns)", "wavenumber": "wavenumber (1/cm)"}


def scaled_over(microns: tuple[float, float]) -> tuple[float, float]:
    """The range a curve's heights are measured over: 1 to 12 microns, or wider when the range drawn is wider."""
    low_um, high_um = microns
    return min(low_um, RANGE_MICRONS[0]), max(high_um, RANGE_MICRONS[1])


def between(found: Spectrum, microns: tuple[float, float]) -> np.ndarray:
    """Which of a spectrum's points lie between two wavelengths: True or False for each point."""
    low_um, high_um = microns
    return (found.wavelength_um >= low_um) & (found.wavelength_um <= high_um)


def scaled(found: Spectrum, microns: tuple[float, float] = RANGE_MICRONS) -> tuple[np.ndarray, np.ndarray]:
    """The part of a spectrum between two wavelengths, as a share of the gas's own strongest feature.

    Returns (wavelength in microns, scaled absorbance). 0 is the spectrum's lowest point and 1 its strongest
    feature over `scaled_over(microns)`. The scaling is per gas, so heights are not comparable between gases."""
    inside = between(found, microns)
    wavelength = found.wavelength_um[inside]
    if wavelength.size == 0:
        return wavelength, wavelength
    heights_over = found.absorbance[between(found, scaled_over(microns))]
    lowest = heights_over.min()
    span = heights_over.max() - lowest
    if span == 0:
        return wavelength, np.zeros_like(wavelength)
    return wavelength, (found.absorbance[inside] - lowest) / span


def not_measured(spectra: list[Spectrum], microns: tuple[float, float]) -> list[tuple[float, float]]:
    """The stretches of the range, in microns, where at least one of the spectra has no data."""
    low_um, high_um = microns
    measured_from = max(found.covers_um[0] for found in spectra)
    measured_to = min(found.covers_um[1] for found in spectra)
    gaps = [(low_um, min(measured_from, high_um)), (max(measured_to, low_um), high_um)]
    return [(start, end) for start, end in gaps if end > start]


def _x(microns: np.ndarray | float, axis: Axis) -> np.ndarray | float:
    return MICRONS_PER_CM / microns if axis == "wavenumber" else microns


def _trace(found: Spectrum, microns: tuple[float, float], axis: Axis, colour: str, *, line: bool) -> go.Scatter:
    wavelength, share = scaled(found, microns)
    hover = "%{customdata[0]:.3f} microns, %{customdata[1]:.0f} 1/cm<br>height %{y:.2f}<extra>" + found.name
    return go.Scatter(
        x=_x(wavelength, axis),
        y=share,
        name=found.name,
        mode="lines",
        line={"color": colour, "width": 2 if line else 1},
        fill=None if line else "tozeroy",
        fillcolor=None if line else colour + FILL_OPACITY,
        customdata=np.column_stack([wavelength, MICRONS_PER_CM / wavelength]) if wavelength.size else None,
        hovertemplate=hover + "</extra>",
    )


def figure(
    spectra: list[Spectrum],
    microns: tuple[float, float] = RANGE_MICRONS,
    axis: Axis = "wavelength",
    credit: str = "",
    lines: int = 1,
    background_colours: tuple[str, ...] = BACKGROUND_COLOURS,
) -> go.Figure:
    """The plot: the first `lines` spectra (the person's gases) as lines, the others as shaded areas, on one axis.

    `axis` labels the x axis in wavelength (microns, short on the left) or wavenumber (1/cm, high on the left, so
    every feature stays where it was). `credit` is written in small type under the plot. `background_colours` colours
    the shaded areas in order, so a background gas keeps its colour when another is left out."""
    gases, background = spectra[:lines], spectra[lines:]
    fig = go.Figure()
    for start, end in not_measured(spectra, microns):
        x0, x1 = sorted((_x(start, axis), _x(end, axis)))
        fig.add_vrect(x0=x0, x1=x1, fillcolor=NOT_MEASURED_COLOUR, line_width=0, layer="below")
        fig.add_annotation(
            x=(x0 + x1) / 2, y=0.5, text="No data here<br>for at least one gas", showarrow=False, textangle=-90,
            font={"size": 11, "color": QUIET_TEXT_COLOUR},
        )  # fmt: skip
    for other, colour in zip(background, background_colours, strict=False):
        fig.add_trace(_trace(other, microns, axis, colour, line=False))
    for index, gas in reversed(list(enumerate(gases))):  # the first gas drawn last, on top, and listed first
        fig.add_trace(_trace(gas, microns, axis, GAS_COLOURS[index % len(GAS_COLOURS)], line=True))
    low, high = sorted((_x(microns[0], axis), _x(microns[1], axis)))
    x_range = [high, low] if axis == "wavenumber" else [low, high]
    fig.update_xaxes(title=AXIS_TITLES[axis], range=x_range, showgrid=True, gridcolor="#dddddd")
    fig.update_yaxes(
        title="absorbance, each gas scaled<br>to its own strongest feature", range=[0, 1.05], showticklabels=False
    )
    fig.update_layout(
        template="plotly_white",
        hovermode="closest",
        legend={"traceorder": "reversed"},  # the person's gases first
        margin={"l": 60, "r": 20, "t": 30, "b": 90 if credit else 50},
    )
    if credit:
        fig.add_annotation(
            text=credit, xref="paper", yref="paper", x=0, y=-0.28, xanchor="left", yanchor="top", showarrow=False,
            align="left", font={"size": 10, "color": QUIET_TEXT_COLOUR},
        )  # fmt: skip
    return fig
