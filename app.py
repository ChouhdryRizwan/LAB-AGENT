"""
Simple Streamlit chat UI for LabBot.

Run:
    streamlit run app.py
"""
import os
import streamlit as st
from agent import LabAgent, configure_gemini


st.set_page_config(
    page_title="LabBot",
    layout="centered",
)

with st.sidebar:
    st.title("LabBot")
    default_key = os.getenv("GEMINI_API_KEY", "")
    api_key = st.text_input("Gemini API Key", value=default_key, type="password")
    if st.button("Clear chat"):
        st.session_state.messages = []
        st.rerun()

st.title("LabBot")
st.caption("Conversational chatbot for lab availability.")

if not api_key:
    st.info("Enter your Gemini API key in the sidebar to start.")
    st.stop()


@st.cache_resource(show_spinner=False)
def get_agent(key: str):
    client = configure_gemini(key)
    return LabAgent(client=client, schedule_path="lab_schedule.json")


try:
    agent = get_agent(api_key)
except Exception as e:
    st.error(f"Failed to initialize agent: {e}")
    st.stop()


if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Hi, I am LabBot. Ask me naturally, for example: "
                "Is Room 101 free at 2 PM on Thursday?"
            ),
        }
    ]


for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


user_input = st.chat_input("Type your message")
if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                reply = agent.handle(user_input)
            except Exception as e:
                reply = f"Sorry, something went wrong: {e}"
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
