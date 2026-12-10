"""InvoiceIQ Streamlit dashboard.  Run:  streamlit run app.py"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

import streamlit_ui as ui  # noqa: E402

from invoiceiq.export import to_excel  # noqa: E402
from invoiceiq.extractors import EXTRACTORS, ExtractionError, get_extractor  # noqa: E402
from invoiceiq.ingest import SUPPORTED_EXTENSIONS, load_document  # noqa: E402
from invoiceiq.pipeline import process_file  # noqa: E402

SAMPLES = ROOT / "samples"
DEMO = SAMPLES / "invoice_03.png"
TAPE_KEEP = 70  # lines kept on the tape

st.set_page_config(page_title="InvoiceIQ: AI invoice to Excel", page_icon="🧾", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def demo() -> tuple[str | None, list[dict]]:
    """The intro: a real sample invoice and the tape of its real checks."""
    if not DEMO.exists():
        return None, []
    data = DEMO.read_bytes()
    result = process_file(DEMO.name, data, get_extractor("rules"))
    return ui.image_data_uri(load_document(DEMO.name, data).pages[0]), ui.tape_lines(result)


def preview(name: str, data: bytes) -> str | None:
    try:
        return ui.image_data_uri(load_document(name, data).pages[0])
    except Exception:  # an unreadable file still gets processed and reported
        return None


# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Settings")
    engine = st.radio(
        "Extraction engine",
        list(EXTRACTORS),
        format_func=lambda k: EXTRACTORS[k].label,
        help="Rule-based works offline with no API key. "
             "The AI engines handle any layout, messy scans and handwriting.",
    )
    options: dict = {}
    if engine != "rules":
        env_key = "OPENAI_API_KEY" if engine == "openai" else "ANTHROPIC_API_KEY"
        options["api_key"] = st.text_input(
            "API key", value=os.getenv(env_key, ""), type="password",
            help=f"Used only for this session. You can also set {env_key} in the environment.",
        ) or None
        if not options["api_key"]:
            st.markdown(ui.key_hint(EXTRACTORS[engine].label), unsafe_allow_html=True)
        default_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini") if engine == "openai" \
            else os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
        options["model"] = st.text_input("Model", value=default_model)
        options["use_vision"] = st.toggle("Send page images (vision)", value=True,
                                          help="More accurate on scans and complex tables.")
    st.divider()
    with st.expander("How each document is checked"):
        st.markdown(
            "1. **Read**: digital PDFs use their own text; scans are straightened and run through OCR.\n"
            "2. **Extract**: vendor, dates, totals and line items go into one strict format.\n"
            "3. **Reconcile**: qty × price, lines against subtotal, subtotal + tax + shipping − discount "
            "against the total.\n"
            "4. **Export**: verified rows go to Excel; anything that does not add up is highlighted."
        )

# ---------------- hero: upload on the left, live stage on the right ----------------
left, right = st.columns([1.05, 1], gap="large")
with left:
    st.markdown(ui.HERO, unsafe_allow_html=True)
    uploads = st.file_uploader(
        "Drop invoices here",
        type=sorted(ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS),
        accept_multiple_files=True,
        help="PDF, JPG, PNG, TIFF or WEBP. Scans and phone photos are fine.",
    )
    b1, b2 = st.columns(2)
    run_clicked = b1.button("Extract data", type="primary", width="stretch", disabled=not uploads)
    sample_clicked = b2.button("Run the sample batch", width="stretch", disabled=not SAMPLES.exists())
    queue_slot = st.empty()
    message_slot = st.empty()
with right:
    stage_slot = st.empty()


def show_idle_stage() -> None:
    last = st.session_state.get("last_stage")
    if last:  # after a batch: the tape of that batch, without replaying it
        uri, caption, specs = last
        stage_slot.markdown(ui.stage(uri, caption, ui.tape(ui.tape_items(specs, animate=False))),
                            unsafe_allow_html=True)
        return
    uri, specs = demo()
    first_visit = not st.session_state.get("intro_played")
    st.session_state.intro_played = True
    stage_slot.markdown(
        ui.stage(uri, "Sample: invoice_03.png", ui.tape(ui.tape_items(specs, animate=first_visit, start_ms=700))),
        unsafe_allow_html=True,
    )


def run(files: list[tuple[str, bytes]]) -> None:
    try:
        extractor = get_extractor(engine, **options)
    except ExtractionError:
        message_slot.warning(
            f"{EXTRACTORS[engine].label} needs an API key. Paste it in the sidebar, "
            "or choose **Rule-based** to run without one.",
        )
        return

    names = [name for name, _ in files]
    states = ["waiting"] * len(files)
    history = [{"cls": "gap"}, {"l": "NEW BATCH", "r": f"{len(files)} FILE{'' if len(files) == 1 else 'S'}",
                                "cls": "head"}]
    step = 45 if len(files) > 8 else 65
    pause = len(files) <= 20  # let each tape print; skip the show for big batches
    results, uri = [], None

    for i, (name, data) in enumerate(files):
        states[i] = "reading"
        queue_slot.markdown(ui.queue(names, states), unsafe_allow_html=True)
        uri = preview(name, data)
        static = ui.tape_items(history[-TAPE_KEEP:], animate=False)
        stage_slot.markdown(ui.stage(uri, name, ui.tape(static), scanning=True), unsafe_allow_html=True)

        result = process_file(name, data, extractor)
        results.append(result)
        states[i] = result.status
        queue_slot.markdown(ui.queue(names, states, just_settled=i), unsafe_allow_html=True)

        new = ui.tape_lines(result)
        stage_slot.markdown(
            ui.stage(uri, name, ui.tape(static + ui.tape_items(new, animate=True, step_ms=step))),
            unsafe_allow_html=True,
        )
        history += new
        if pause:
            time.sleep(0.25 + len(new) * step / 1000)

    st.session_state.results = results
    st.session_state.files = dict(files)
    st.session_state.queue = (names, states)
    st.session_state.last_stage = (uri, names[-1], history[-TAPE_KEEP:])
    st.rerun()


if run_clicked and uploads:
    run([(f.name, f.getvalue()) for f in uploads])
elif sample_clicked:
    samples = sorted(p for p in SAMPLES.iterdir() if p.suffix.lower() in SUPPORTED_EXTENSIONS)
    run([(p.name, p.read_bytes()) for p in samples])
else:
    show_idle_stage()
    if "queue" in st.session_state:
        queue_slot.markdown(ui.queue(*st.session_state.queue), unsafe_allow_html=True)

results = st.session_state.get("results")
if not results:
    st.stop()

# ---------------- results ----------------
st.markdown('<div class="iq-results-title"><h2>Results</h2></div>', unsafe_allow_html=True)
st.markdown(ui.stats(results), unsafe_allow_html=True)

d1, d2, _ = st.columns([1.2, 1.2, 4])
d1.download_button(
    "Download Excel", to_excel(results), file_name="invoiceiq_export.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", width="stretch",
)
d2.download_button(
    "Download JSON", json.dumps([r.model_dump(exclude={"text"}) for r in results], indent=2),
    file_name="invoiceiq_export.json", mime="application/json", width="stretch",
)

to_review = sum(any(i.severity == "error" for i in r.issues) or r.status == "failed" for r in results)
tab_sum, tab_items, tab_review, tab_doc = st.tabs(
    ["Summary", "Line items", f"Review queue ({to_review})", "Document view"]
)

with tab_sum:
    st.markdown(ui.summary_table(results), unsafe_allow_html=True)
    st.caption("Highlighted values failed a check. "
               "Open Document view to see any invoice next to what was read from it.")

with tab_items:
    st.markdown(ui.items_table(results), unsafe_allow_html=True)

with tab_review:
    st.markdown(ui.review_list(results), unsafe_allow_html=True)

with tab_doc:
    names = [r.source for r in results]
    first_flagged = next((i for i, r in enumerate(results) if r.status != "verified"), 0)
    chosen = st.selectbox("Document", names, index=first_flagged)
    result = results[names.index(chosen)]
    col_img, col_data = st.columns([1.05, 1], gap="large")
    with col_img:
        uri = preview(chosen, st.session_state.files.get(chosen, b""))
        if uri:
            st.markdown(f'<div class="iq-shot"><img src="{uri}" alt="First page of {chosen}"></div>',
                        unsafe_allow_html=True)
    with col_data:
        st.markdown(ui.doc_meta(result), unsafe_allow_html=True)
        if result.error:
            st.error(result.error)
        st.markdown(ui.fields_list(result), unsafe_allow_html=True)
        st.markdown(ui.tape(ui.tape_items(ui.tape_lines(result)[1:], animate=True, start_ms=250), short=True),
                    unsafe_allow_html=True)
        with st.expander("Text read from the document"):
            st.code(result.text or "(no text)", language=None)
