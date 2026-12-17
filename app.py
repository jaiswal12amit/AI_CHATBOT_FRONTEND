import streamlit as st

from api_client import call

st.set_page_config(page_title="DocuMind", page_icon="📄", layout="centered")
st.title("📄 DocuMind")
st.caption("Ask questions about your PDFs, Word files and web pages.")
st.session_state.setdefault("messages", [])


def short(name, size=34):
    return name if len(name) <= size else name[:size - 1] + "…"


def show_sources(sources):
    if not sources:
        return
    with st.expander(f"Sources ({len(sources)})"):
        for s in sources:
            st.markdown(f'**[{s["number"]}] {short(s["location"], 60)}**')
            st.caption(short(s["source"], 70))
            st.text(s["snippet"] + "…")
            if s["url"]:
                st.link_button("Open page", s["url"])


def add(path, **payload):
    try:
        with st.spinner("Reading and indexing..."):
            result = call("POST", path, **payload)
        st.success(f'Added {result["chunks"]} chunks')
    except RuntimeError as error:
        st.error(str(error))


documents = []
with st.sidebar:
    st.header("Add knowledge")
    file_tab, url_tab = st.tabs(["File", "Web page"])
    with file_tab:
        file = st.file_uploader("PDF or Word", type=["pdf", "docx"])
        if st.button("Add file", disabled=file is None, use_container_width=True):
            add("/api/documents/file", files={"file": (file.name, file.getvalue())})
    with url_tab:
        url = st.text_input("Page address", placeholder="https://...")
        if st.button("Add page", use_container_width=True) and url:
            add("/api/documents/url", json={"url": url.strip()})

    st.subheader("Your documents")
    try:
        documents = call("GET", "/api/documents")
        for d in documents:
            left, right = st.columns([5, 1], vertical_alignment="center")
            left.text(short(d["source"].split("://")[-1], 28))
            if right.button("✕", key=d["source"], help="Remove"):
                call("DELETE", "/api/documents", params={"source": d["source"]})
                st.rerun()
    except RuntimeError as error:
        st.error(str(error))
    st.divider()
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []

if not documents:
    st.info("Add a file or web page in the sidebar to start.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        show_sources(m.get("sources"))

if question := st.chat_input("Ask about your documents", disabled=not documents):
    st.chat_message("user").markdown(question)
    history = [{"role": m["role"], "content": m["content"][:8000]}
               for m in st.session_state.messages[-6:]]
    with st.chat_message("assistant"):
        try:
            with st.spinner("Searching..."):
                reply = call("POST", "/api/chat",
                             json={"question": question, "history": history})
        except RuntimeError as error:
            st.error(str(error))
        else:
            st.markdown(reply["answer"])
            show_sources(reply["sources"])
            st.session_state.messages += [
                {"role": "user", "content": question},
                {"role": "assistant", "content": reply["answer"], "sources": reply["sources"]}]