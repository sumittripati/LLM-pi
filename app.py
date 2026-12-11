
import os
import json

from pathlib import Path
from uuid import uuid4

import httpx
import streamlit as st

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")


st.set_page_config(
    page_title="Reply Desk AI",
    page_icon="💬",
    layout="centered"
)


# -----------------------------------
# 1. Initialize session state
# -----------------------------------

if "chat_turns" not in st.session_state:
    st.session_state.chat_turns = []
    st.session_state.customer_id = uuid4().hex

# 2. HTTP error handling
# -----------------------------------

def get_error_message(response):

    try:

        data = response.json()

        error = data.get("error")

        if isinstance(error, dict):

            return error.get(
                "message",
                "API request failed"
            )

        return str(
            data.get(
                "detail",
                "API request failed"
            )
        )

    except (ValueError, AttributeError):

        return (
            f"API returned HTTP "
            f"{response.status_code}"
        )


# -----------------------------------
# 3. Stream events from FastAPI
# -----------------------------------

def stream_reply(
    message,
    stream_data,
    classification_slot
):

    timeout = httpx.Timeout(
        120.0,
        connect=10.0
    )

    with httpx.Client(
        timeout=timeout
    ) as client:

        with client.stream(
            "POST",
            f"{API_BASE_URL}/classify/stream",
            json={"message": message, "customer_id": st.session_state.customer_id}
        ) as response:

            if response.status_code != 200:

                response.read()

                raise RuntimeError(
                    get_error_message(response)
                )

            for line in response.iter_lines():

                if not line.strip():

                    continue

                event = json.loads(line)

                event_type = event.get("type")

                if event_type == "classification":

                    classification_slot.info(
                        f"Category: {event['category']} | "
                        f"Urgency: {event['urgency']}"
                    )

                elif event_type == "delta":

                    yield event["text"]

                elif event_type == "done":

                    stream_data["result"] = (
                        event["result"]
                    )

                    return

                elif event_type == "error":

                    raise RuntimeError(
                        event.get(
                            "message",
                            "Streaming failed"
                        )
                    )

    raise RuntimeError(
        "Stream ended without a final result"
    )


# -----------------------------------
# 4. Display final classification
# -----------------------------------

def display_result(result):

    st.subheader("Classification Result")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Category",
        result["category"].replace(
            "_", " "
        ).title()
    )

    col2.metric(
        "Urgency",
        result["urgency"].title()
    )

    col3.metric(
        "Confidence",
        f"{result['confidence'] * 100:.1f}%"
    )

    if result["urgency"] == "high":

        st.warning(
            "High urgency: human review recommended"
        )

    st.subheader("Extracted Entities")

    entities = result["entities"]

    col1, col2 = st.columns(2)

    col1.text("Order ID: " + str(entities["order_id"] or "Not available"))

    col2.text("Product: " + str(entities["product"] or "Not available"))

    st.subheader("Request Usage")

    col1, col2, col3 = st.columns(3)

    cost = result["cost_inr"]

    col1.metric(
        "Estimated Cost",
        f"₹{cost:.6f}"
        if cost is not None
        else "Unknown"
    )

    col2.metric(
        "Total Tokens",
        result["total_tokens"]
    )

    col3.metric(
        "Latency",
        f"{result['latency_seconds']:.2f}s"
    )

    if not result.get(
        "usage_complete",
        True
    ):

        st.warning(
            "Some token usage is unavailable. "
            "Cost information may be incomplete."
        )

    with st.expander("Technical Details"):

        st.text("Model: " + str(result["model_name"]))

        st.text("Input Tokens: " + str(result["input_tokens"]))

        st.text("Output Tokens: " + str(result["output_tokens"]))

        st.text("Classification Cache Hit: " + str(result["cache_hit"]))

        st.json(result)


# -----------------------------------
# 5. Sidebar
# -----------------------------------

st.sidebar.title("Reply Desk")
if st.sidebar.button("New conversation"):
    st.session_state.chat_turns = []
    st.session_state.customer_id = uuid4().hex

st.title("Support chat")
if not st.session_state.chat_turns:
    st.caption("Enter a customer message to get a suggested reply. You can ask follow-up questions here.")

def show_answer(turn):
    if turn.get("error"):
        st.error(turn["error"])
        return
    result = turn["result"]
    st.text(result["suggested_reply"])
    with st.expander("Triage details"):
        display_result(result)

for turn in st.session_state.chat_turns:
    with st.chat_message("user"):
        st.text(turn["message"])
    with st.chat_message("assistant"):
        show_answer(turn)

message = st.chat_input("Type a customer message…", max_chars=int(os.getenv("MAX_MESSAGE_LENGTH", "4000")))
if message and message.strip():
    turn = {"message": message}
    with st.chat_message("user"):
        st.text(message)
    with st.chat_message("assistant"):
        status = st.empty()
        status.caption("Preparing reply…")
        preview = st.empty()
        stream_data = {}
        reply_text = ""
        try:
            for chunk in stream_reply(message, stream_data, status):
                reply_text += chunk
                preview.text(reply_text)
            turn["result"] = stream_data["result"]
        except httpx.TimeoutException:
            turn["error"] = "The reply timed out. Please send your message again."
        except httpx.RequestError:
            turn["error"] = "Could not reach Reply Desk. Check that the API is running."
        except (RuntimeError, ValueError, KeyError) as error:
            turn["error"] = str(error) or "The reply could not be completed."
    st.session_state.chat_turns.append(turn)
    st.rerun()

turns = st.session_state.chat_turns
costs = [turn.get("result", {}).get("cost_inr") for turn in turns]
st.sidebar.metric("Messages sent", len(turns))
st.sidebar.metric("Known estimated cost", f"₹{sum(cost or 0 for cost in costs):.6f}")
if None in costs:
    st.sidebar.caption(f"Requests with unknown cost: {costs.count(None)}")
