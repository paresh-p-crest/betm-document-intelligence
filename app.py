"""
Phase D, Task 15 (docs/6_TASKS.md): minimal chat UI -- input box, answer,
and a clearly separated citations block below it, per docs/7_UI_DESIGN.md
section 3 ("citations render as a distinct block, never inline-only").
Also includes Phase E, Task 16's comparison example (docs/4_PROMPT_SPEC.md
section 2) as a small "Compare Documents" control above the chat -- its
output appears as a regular message in the same chat thread.

Deliberately plain -- this is a Monday demo of the core loop (ask a
question, get a cited answer), not a polished product. No document
library sidebar or solicitation selector.

Run with: streamlit run app.py
"""
import streamlit as st

from src.aws_config import load_env
from src.rag import (
    answer_question,
    compare_documents,
    list_comparable_documents,
    suggest_comparison_pair,
)

st.set_page_config(page_title="BETM Document Intelligence", layout="centered")
st.title("BETM Document Intelligence")
st.caption("Ask a question about the March 2026 DSP VI auction documents.")

if "config" not in st.session_state:
    st.session_state.config = load_env()
if "messages" not in st.session_state:
    st.session_state.messages = []
if "documents" not in st.session_state:
    st.session_state.documents = list_comparable_documents()


def render_sources(sources: list[dict]) -> None:
    with st.container(border=True):
        st.markdown("**Sources**")
        for source in sources:
            metadata = source["metadata"]
            st.markdown(
                f"- {metadata.get('filename')} — "
                f"{metadata.get('citation_unit_type')} {metadata.get('citation_unit_value')}"
            )


with st.expander("Compare Documents", expanded=False):
    documents = st.session_state.documents
    filenames = [d["filename"] for d in documents]
    suggested = suggest_comparison_pair(documents)
    default_a = next((i for i, d in enumerate(documents) if suggested and d["document_id"] == suggested[0]), 0)
    default_b = next((i for i, d in enumerate(documents) if suggested and d["document_id"] == suggested[1]), min(1, len(documents) - 1))

    col_a, col_b, col_button = st.columns([2, 2, 1])
    with col_a:
        choice_a = st.selectbox("Document A", filenames, index=default_a, key="compare_a")
    with col_b:
        choice_b = st.selectbox("Document B", filenames, index=default_b, key="compare_b")
    with col_button:
        st.write("")  # vertical alignment spacer
        compare_clicked = st.button("Compare")

    if compare_clicked:
        doc_id_a = documents[filenames.index(choice_a)]["document_id"]
        doc_id_b = documents[filenames.index(choice_b)]["document_id"]
        with st.spinner("Comparing documents..."):
            result = compare_documents(st.session_state.config, doc_id_a, doc_id_b)
        header = (
            f"**Comparing:** {result['document_a']['filename']} "
            f"({result['document_a']['date_posted'] or 'date unknown'}) **vs.** "
            f"{result['document_b']['filename']} "
            f"({result['document_b']['date_posted'] or 'date unknown'})\n\n"
        )
        st.session_state.messages.append(
            {"role": "assistant", "content": header + result["comparison"]}
        )
        st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("sources"):
            render_sources(message["sources"])

question = st.chat_input("Ask a question about auction documentation...")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching documents..."):
            result = answer_question(st.session_state.config, question)
        st.markdown(result["answer"])
        render_sources(result["sources"])

    st.session_state.messages.append(
        {"role": "assistant", "content": result["answer"], "sources": result["sources"]}
    )
