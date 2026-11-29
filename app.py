"""Minimal web UI.  Run locally:  uv run streamlit run app.py"""
import hmac
import os
import tempfile

import pandas as pd
import streamlit as st

import agent
import store
from config import GITHUB_URL, INCLUDE, LINKEDIN_URL, MAX_PER_DAY, PHONE, RESUME_PATH, SENDER_BIO, SENDER_NAME
from prompts import PERSONAS

st.set_page_config(page_title="Cold Email Agent", page_icon="✉️")
st.title("✉️ Cold Email Agent")


# ---------- 1. password gate (a public app that can send YOUR email needs this) ----------
def check_password() -> bool:
    expected = os.getenv("APP_PASSWORD", "")
    if not expected:
        st.error("APP_PASSWORD is not set. Refusing to run without a password.")
        return False
    if st.session_state.get("authed"):
        return True
    typed = st.text_input("Password", type="password")
    if typed and hmac.compare_digest(typed, expected):
        st.session_state.authed = True
        st.rerun()
    elif typed:
        st.error("Wrong password.")
    return False


if not check_password():
    st.stop()

# ---------- 2. sidebar: who you are ----------
with st.sidebar:
    st.header("About you")
    sender_name = st.text_input("Your name", SENDER_NAME)
    sender_bio = st.text_area("Your bio (the only facts the AI may use)", SENDER_BIO, height=180)
    up = st.file_uploader("Resume PDF (optional, overrides RESUME_PATH)", type="pdf")
    resume_path = RESUME_PATH
    if up:
        folder = st.session_state.setdefault("tmpdir", tempfile.mkdtemp())
        resume_path = os.path.join(folder, "resume.pdf")
        with open(resume_path, "wb") as f:
            f.write(up.getvalue())
    st.caption(f"Sent today: {store.sent_today()} / {MAX_PER_DAY}")

# ---------- 3. contacts: upload a CSV or edit the table ----------
st.subheader("1. Contacts")
upload = st.file_uploader("Upload a CSV (name,email,role,company,note)", type="csv")
df = pd.read_csv(upload if upload else "contacts.csv", dtype=str).fillna("")
df = st.data_editor(df, num_rows="dynamic")

rows = df.to_dict("records")
if not rows:
    st.info("Add at least one contact.")
    st.stop()

# ---------- 4. pick a person and generate a draft ----------
st.subheader("2. Draft")
idx = st.selectbox("Recipient", range(len(rows)),
                   format_func=lambda i: f"{rows[i]['name']} ({rows[i]['role']}) - {rows[i]['email']}")
contact = {k: str(v).strip() for k, v in rows[idx].items()}
contact["role"] = contact["role"].lower()

if contact["role"] not in PERSONAS:
    st.error(f"Role must be one of {sorted(PERSONAS)}.")
    st.stop()

# What to include. Defaults come from config.INCLUDE for this recipient type.
st.markdown("**Include in this email**")
available = {"resume": bool(resume_path) and os.path.isfile(resume_path),
             "linkedin": bool(LINKEDIN_URL), "github": bool(GITHUB_URL), "phone": bool(PHONE)}
opts = {}
for col, (key, label) in zip(st.columns(4), [("resume", "Resume"), ("linkedin", "LinkedIn"),
                                              ("github", "GitHub"), ("phone", "Phone")]):
    opts[key] = col.checkbox(label, value=INCLUDE[contact["role"]][key] and available[key],
                             disabled=not available[key],
                             key=f"inc_{contact['role']}_{key}_{available[key]}")
missing = [k for k, ok in available.items() if not ok]
if missing:
    st.caption(f"Not available: {', '.join(missing)} (set in .env, or upload a resume in the sidebar).")

if st.button("Generate draft"):
    with st.spinner("Asking the model..."):
        try:
            st.session_state.draft = agent.generate_draft(contact, sender_name, sender_bio, opts)
            st.session_state.draft_for = contact["email"]
            st.session_state.draft_opts = dict(opts)
            st.session_state.draft_id = st.session_state.get("draft_id", 0) + 1
        except Exception as e:  # network, quota, bad key...
            st.error(f"LLM error: {e}")

# ---------- 5. review, edit, send ----------
draft = st.session_state.get("draft")
if draft and st.session_state.get("draft_for") == contact["email"]:
    if draft["action"] == "skip":
        st.warning(f"The agent skipped this contact: {draft['reason']}")
    elif draft["action"] == "none":
        st.warning(f"The model did not return a draft: {draft['text']}")
    else:
        st.subheader("3. Review and send")
        n = st.session_state.draft_id  # new key per draft so edits don't stick to old text
        subject = st.text_input("Subject", draft["subject"], key=f"subj_{n}")
        body = st.text_area("Body (signature and opt-out are added automatically)",
                            draft["body"], height=220, key=f"body_{n}")
        if opts != st.session_state.get("draft_opts"):
            st.warning("Your 'Include' choices changed after this draft was written. "
                       "Click Generate draft again so the text matches (e.g. 'attached').")
        with st.expander("Exact email that will be sent"):
            if opts["resume"]:
                st.caption(f"📎 Attachment: {agent.resume_filename(sender_name)}")
            st.text(agent.final_body(body, sender_name, opts))

        if st.button("Send email", type="primary"):
            try:
                agent.deliver(contact["email"], subject, body, sender_name, opts, resume_path)
                st.success(f"Sent to {contact['email']}")
                st.session_state.draft = None
            except Exception as e:
                st.error(f"Not sent: {e}")
