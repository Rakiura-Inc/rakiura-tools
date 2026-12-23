"""Infrared compare: a gas's infrared spectrum next to carbon dioxide's and water's, 1 to 12 microns.

    uv run streamlit run app.py

A person types a gas, picks it from NIST's matches and sees its spectrum on one plot with carbon dioxide's and
water's. Spectra are fetched from the NIST Chemistry WebBook only when the person asks, and kept in this
browser session's memory only (`st.session_state`): never on disk and never shared between sessions. Set
INFRARED_COMPARE_NIST=off to never ask NIST; the app then draws only JCAMP-DX files a person uploads.
"""

from __future__ import annotations

import dataclasses
import os

import streamlit as st

from infrared_compare import jcamp, nist, notes
from infrared_compare.figure import RANGE_MICRONS, figure
from infrared_compare.jcamp import InfraredError, Spectrum

FETCH_SETTING = "INFRARED_COMPARE_NIST"
WIDEST_MICRONS = (0.5, 25.0)  # the range slider's ends
JCAMP_SUFFIXES = ["jdx", "dx", "jcamp"]
RAKIURA = "https://rakiura.co"

WHAT_TO_LOOK_FOR = (
    "**What to look for.** A peak in the blue line at a wavelength where the shaded carbon dioxide and water "
    "areas are low. There your gas absorbs light that carbon dioxide and water let through, so its feature can "
    "stand out, for example in the air of a planet seen through a telescope. Hover over a curve to read its "
    "wavelength; drag across the plot to zoom in, and double-click to zoom out."
)


def nist_on() -> bool:
    """False when the app is set never to ask NIST."""
    return os.environ.get(FETCH_SETTING, "on").strip().lower() != "off"


def session() -> nist.Session:
    """This browser session's conversation with NIST, kept for as long as the page is open."""
    if "nist" not in st.session_state:
        st.session_state.nist = nist.Session()
    return st.session_state.nist


def background_name(gas: nist.Gas) -> str:
    return f"{gas.name} ({gas.formula})"


# ---------------------------------------------------------------------------------------------
# Asking NIST


def fetch(gas: nist.Gas) -> None:
    """Fetch the gas's spectrum and the two background spectra, and keep them for this session."""
    st.session_state.shown_gas = gas
    st.session_state.spectra = None
    st.session_state.problem = ""
    try:
        with st.spinner(f"Fetching {gas.name}, carbon dioxide and water from NIST. This takes about 20 seconds."):
            spectra = [session().spectrum(gas)]
            spectra += [
                dataclasses.replace(session().spectrum(other), name=background_name(other)) for other in nist.BACKGROUND
            ]
    except InfraredError as problem:
        st.session_state.problem = str(problem)
        return
    st.session_state.spectra = spectra


def search(typed: str) -> None:
    """Look up what was typed; fetch at once when NIST lists one gas."""
    st.session_state.matches, st.session_state.more = [], 0
    st.session_state.spectra, st.session_state.shown_gas, st.session_state.problem = None, None, ""
    try:
        with st.spinner("Asking NIST."):
            matches, more = session().search(typed)
    except InfraredError as problem:
        st.session_state.problem = str(problem)
        return
    st.session_state.matches, st.session_state.more = matches, more
    if len(matches) == 1:
        fetch(matches[0])


def nist_section() -> None:
    with st.form("search"):
        typed = st.text_input("Your gas: a name, formula or CAS number", placeholder="ammonia, NH3 or 7664-41-7")
        if st.form_submit_button("Search NIST", type="primary"):
            search(typed)
    matches = st.session_state.get("matches") or []
    if len(matches) > 1:
        shown = st.session_state.get("shown_gas")
        choice = st.selectbox(
            "NIST lists several molecules. Pick the one you mean.",
            matches,
            index=matches.index(shown) if shown in matches else None,
            format_func=lambda gas: gas.label,
            placeholder="Pick a molecule",
        )
        if st.session_state.get("more"):
            st.caption(f"NIST lists {st.session_state.more} more. Type a fuller name to narrow the list.")
        if choice is not None and choice != shown:
            fetch(choice)
    if st.session_state.get("problem"):
        st.error(st.session_state.problem)
    if st.session_state.get("spectra"):
        show(st.session_state.spectra, key="nist")


# ---------------------------------------------------------------------------------------------
# Files a person uploads


def read_upload(upload, name: str = "") -> Spectrum | None:
    """An uploaded JCAMP-DX file as a Spectrum, or None (with the reason on the page) when it cannot be read."""
    if upload is None:
        return None
    try:
        found = jcamp.parse(upload.getvalue().decode("utf-8", errors="replace"))
    except InfraredError as problem:
        st.error(f"{upload.name}: {problem}")
        return None
    return dataclasses.replace(found, name=name or found.name or upload.name)


def upload_section() -> None:
    st.markdown(
        "On the [NIST Chemistry WebBook](https://webbook.nist.gov/chemistry/), open a gas's infrared spectrum and "
        "choose **Download spectrum in JCAMP-DX format**. Spectra for "
        f"[carbon dioxide]({nist.CARBON_DIOXIDE.page}) and [water]({nist.WATER.page})."
    )
    gas_file = st.file_uploader("Your gas", type=JCAMP_SUFFIXES)
    left, right = st.columns(2)
    files = [
        left.file_uploader("Carbon dioxide (optional)", type=JCAMP_SUFFIXES),
        right.file_uploader("Water (optional)", type=JCAMP_SUFFIXES),
    ]
    gas = read_upload(gas_file)
    if gas is None:
        return
    spectra = [gas]
    for upload, other in zip(files, nist.BACKGROUND, strict=True):
        found = read_upload(upload, background_name(other))
        if found is not None:
            spectra.append(found)
    show(spectra, key="upload")


# ---------------------------------------------------------------------------------------------
# The plot and what goes under it


def show(spectra: list[Spectrum], key: str) -> None:
    left, right = st.columns(2)
    axis = left.radio(
        "Axis",
        ["wavelength", "wavenumber"],
        format_func={"wavelength": "Wavelength (microns)", "wavenumber": "Wavenumber (1/cm)"}.get,
        horizontal=True,
        key=f"{key}-axis",
    )
    microns = right.slider(
        "Wavelength range (microns)", *WIDEST_MICRONS, value=RANGE_MICRONS, step=0.1, key=f"{key}-range"
    )
    st.plotly_chart(figure(spectra, microns, axis, credit=notes.credit(spectra)), key=f"{key}-plot")
    st.markdown(WHAT_TO_LOOK_FOR)
    st.caption(notes.heights_note(microns))
    with st.expander("About these spectra"):
        for found in spectra:
            st.markdown(f"**{found.name}**" + (f" (CAS {found.cas})" if found.cas else ""))
            st.markdown("\n".join(f"- {line}" for line in notes.about(found, microns)))
        if notes.from_nist(spectra):
            st.markdown("**Cite as**")
            st.markdown("\n".join(f"- {line}" for line in notes.citations(spectra)))
            st.markdown(f"NIST's [citation guide]({notes.CITATION_GUIDE}) gives the full form.")


def footer(*, fetching: bool) -> None:
    kept = (
        "They are fetched only when you ask and kept only while this page is open."
        if fetching
        else "Files you upload are read only while this page is open."
    )
    st.divider()
    st.caption(
        f"Spectra come from the [NIST Chemistry WebBook]({notes.WEBBOOK_HOME}), NIST Standard Reference Database "
        "69, copyright the U.S. Secretary of Commerce on behalf of the United States of America, all rights "
        f"reserved ([NIST's terms]({notes.TERMS})). {kept} For your own use: do not publish these plots."
    )
    st.caption(
        f"A [Rakiura]({RAKIURA}) tool. [Source code]({nist.REPOSITORY}). Not affiliated with or endorsed by NIST."
    )


def main() -> None:
    st.set_page_config(page_title="Infrared compare", layout="wide")
    st.title("Infrared compare")
    st.write("See where a gas absorbs infrared light, next to carbon dioxide and water, from 1 to 12 microns.")
    fetching = nist_on()
    if fetching:
        nist_section()
        with st.expander("Or use JCAMP-DX files you downloaded"):
            upload_section()
    else:
        upload_section()
    footer(fetching=fetching)


main()
