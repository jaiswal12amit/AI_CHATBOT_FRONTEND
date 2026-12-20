import uuid

import streamlit as st

from api_client import call

st.set_page_config(page_title="DocuMind", page_icon="📄", layout="centered")
st.title("📄 DocuMind")
st.caption("Ask questions about your PDFs, Word files and web pages.")
# Streamlit starts a fresh session on every browser refresh, so the chat is saved on the
# server under a random id kept in the page address (?s=...).
st.markdown("<style>[data-stale='true'] { opacity: 1 !important; transition: none !important; }"
            "</style>", unsafe_allow_html=True)  # no faded "white" screen while it thinks
session_id = st.query_params.get("s", "")
if len(session_id) != 32:
    session_id = uuid.uuid4().hex
    st.query_params["s"] = session_id
if "messages" not in st.session_state:
    try:
        st.session_state.messages = call("GET", f"/api/history/{session_id}")["messages"]
    except RuntimeError:
        st.session_state.messages = []
st.session_state.setdefault("pending", None)  # a question the agent is waiting on
st.session_state.setdefault("job", None)      # an upload to run after the screen is drawn


def short(name, size=34):
    return name if len(name) <= size else name[:size - 1] + "…"


def show_sources(sources):
    if not sources:
        return
    with st.expander(f"Sources ({len(sources)})"):
        for s in sources:
            icon = "🌐 " if s.get("kind") == "web" else ""
            st.markdown(f'**[{s["number"]}] {icon}{short(s["location"], 60)}**')
            st.caption(short(s["source"], 70))
            st.text(s["snippet"] + "…")
            if s["url"]:
                st.link_button("Open page", s["url"])


def show_route(message):
    if message.get("route"):
        tools = ", ".join(message.get("tools", [])) or "none"
        note = f' · {message["note"]}' if message.get("note") else ""
        st.caption(f'Route: {message["route"]} · Tools: {tools}{note}')


def show_message(m):
    st.markdown(m["content"])
    if m["role"] == "assistant":
        show_sources(m.get("sources"))
        show_route(m)


def save_history():
    try:
        call("PUT", f"/api/history/{session_id}",
             json={"messages": st.session_state.messages[-60:]})
    except RuntimeError:
        pass  # the chat still works; it just will not survive a refresh


def finish(reply):
    """Store a finished answer, or remember that the agent is waiting for the user."""
    if reply["pending"]:
        st.session_state.pending = {**reply["pending"], "thread_id": reply["thread_id"]}
        save_history()
        return False
    st.session_state.pending = None
    st.session_state.messages.append({
        "role": "assistant", "content": reply["answer"], "sources": reply["sources"],
        "route": reply["route"], "tools": reply["tools"], "note": reply.get("note", "")})
    save_history()
    return True


documents = []
with st.sidebar:
    st.header("Add knowledge")
    file_tab, url_tab = st.tabs(["File", "Web page"])
    with file_tab:
        file = st.file_uploader("PDF or Word", type=["pdf", "docx"])
        if st.button("Add file", disabled=file is None, use_container_width=True):
            st.session_state.job = {"kind": "file", "name": file.name, "data": file.getvalue()}
    with url_tab:
        url = st.text_input("Page address", placeholder="https://...")
        if st.button("Add page", use_container_width=True) and url:
            st.session_state.job = {"kind": "url", "url": url.strip()}

    notice = st.session_state.pop("notice", None)  # result of the last upload
    if notice:
        (st.success if notice[0] == "ok" else st.error)(notice[1])

    st.subheader("Your documents")
    try:
        documents = call("GET", "/api/documents")
        for d in documents:
            left, right = st.columns([5, 1], vertical_alignment="center")
            left.text(short(d["source"].split("://")[-1], 28))
            if right.button("✕", key=d["source"], help="Remove"):
                call("DELETE", "/api/documents", params={"source": d["source"]})
                st.toast(f'Removed {short(d["source"], 30)}')
                st.rerun()
    except RuntimeError as error:
        st.error(str(error))
    st.divider()
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.pending = None
        try:
            call("DELETE", f"/api/history/{session_id}")
        except RuntimeError:
            pass

if not documents:
    st.info("Add a file or web page in the sidebar to start. You can still say hello!")

# 1. Draw everything we already have, so the screen never goes blank.
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        show_message(m)

# 2. The agent paused and needs the user: a clarifying question or a search approval.
pending = st.session_state.pending
if pending:
    choice = None
    with st.chat_message("assistant"):
        if pending["type"] == "clarify":
            st.markdown(pending["question"])
            for option in pending["options"]:
                if st.button(option, key=f"option-{option}"):
                    choice = option
        else:
            st.markdown(f'I want to search the web for: **{pending["query"]}**. Allow it?')
            yes, no = st.columns(2)
            if yes.button("Approve search"):
                choice = "yes"
            if no.button("Don't search"):
                choice = "no"
    if choice:
        try:
            with st.chat_message("assistant"):
                with st.spinner("Working..."):
                    finish(call("POST", "/api/chat/resume",
                                json={"thread_id": pending["thread_id"], "value": choice}))
        except RuntimeError as error:
            st.session_state.pending = None
            st.session_state.messages.append({"role": "assistant", "content": str(error)})
        st.rerun()

# 3. A new question: the spinner sits inside the answer bubble.
if question := st.chat_input("Ask about your documents"):
    st.session_state.pending = None  # a new question replaces any unanswered one
    history = [{"role": m["role"], "content": m["content"][:8000]}
               for m in st.session_state.messages[-6:]]
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                reply = call("POST", "/api/chat", json={"question": question, "history": history})
        except RuntimeError as error:
            st.error(str(error))
            st.session_state.messages.append({"role": "assistant", "content": str(error)})
        else:
            if finish(reply):
                show_message(st.session_state.messages[-1])  # shown in place, no extra rerun
            else:
                st.rerun()

# 4. Slow uploads run last, after the page is drawn.
job, st.session_state.job = st.session_state.job, None
if job:
    try:
        with st.spinner("Reading and indexing the document. This can take a little while..."):
            if job["kind"] == "file":
                result = call("POST", "/api/documents/file",
                              files={"file": (job["name"], job["data"])})
            else:
                result = call("POST", "/api/documents/url", json={"url": job["url"]})
        text = ("Already uploaded, so the old copy was replaced" if result.get("replaced")
                else "Added") + f' ({result["chunks"]} chunks).'
        st.session_state.notice = ("ok", text)
    except RuntimeError as error:
        st.session_state.notice = ("error", str(error))
    st.rerun()