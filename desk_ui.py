import os
from uuid import uuid4

import httpx
import streamlit as st

st.title("Reply Desk")
if "customer" not in st.session_state:
    st.session_state.customer = uuid4().hex

with st.form("classify"):
    message = st.text_area("Customer message", max_chars=4000)
    submitted = st.form_submit_button("Classify")

if submitted:
    try:
        base = os.getenv("REPLY_DESK_API_URL", "http://127.0.0.1:8000").rstrip("/")
        response = httpx.post(base + "/classify", json={
            "message": message, "customer_id": st.session_state.customer,
        }, timeout=100)
        response.raise_for_status()
        st.session_state.result = response.json()
    except httpx.HTTPError as error:
        st.session_state.pop("result", None)
        st.error(str(error))

if result := st.session_state.get("result"):
    st.write(result["category"], "·", result["urgency"])
    st.json(result["entities"])
    if result["needs_review"]:
        st.warning("Route to human review.")
    if submitted:
        try:
            st.write_stream(word + " " for word in result["suggested_reply"].split())
        except (ImportError, PermissionError):
            st.markdown(result["suggested_reply"])
    else:
        st.write(result["suggested_reply"])
    cost = result["cost_inr"]
    st.caption("Cost unavailable" if cost is None else f"Cost ₹{cost:.6f}")
