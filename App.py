import streamlit as st
import re
import uuid
from agent_logger import compact, log_event, setup_logging
from Planner_Agent import app  # This imports your compiled StateGraph
from chat_memory import (
    add_message,
    clear_all_history,
    create_chat,
    get_messages,
    init_chat_store,
    list_recent_chats,
    remember_turn,
    retrieve_memory_context,
    update_chat_title,
)

setup_logging()
init_chat_store()

# --- 1. PAGE SETUP ---
st.set_page_config(page_title="Intelligent_EA", page_icon="🏢", layout="wide")


if "theme_mode" not in st.session_state:
    st.session_state.theme_mode = "Light"

def apply_theme():
    if st.session_state.theme_mode == "Dark":
        css = """
        <style>
        .stApp {
            background-color: #0F141B;
            color: #F3F6FA;
        }
        .stApp h1, .stApp h2, .stApp h3, .stApp h4,
        .stApp p, .stApp li, .stApp label, .stApp span,
        [data-testid="stMarkdownContainer"] {
            color: #F3F6FA !important;
        }
        [data-testid="stHeader"] {
            background-color: #0F141B;
        }
        [data-testid="stSidebar"] {
            background-color: #171D26;
            border-right: 1px solid #2B3543;
        }
        [data-testid="stSidebar"] h1,
        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] h3,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] span {
            color: #DDE7F3 !important;
        }
        .stChatMessage {
            border-radius: 12px;
            color: #F3F6FA !important;
            background-color: #1B2330 !important;
            border: 1px solid #354255;
            margin-bottom: 10px;
        }
        .stChatMessage [data-testid="stMarkdownContainer"],
        .stChatMessage p,
        .stChatMessage li {
            color: #F3F6FA !important;
        }
        [data-testid="stBottomBlockContainer"] {
            background-color: #0F141B !important;
            padding-top: 12px;
            border-top: 1px solid #2B3543;
        }
        .stChatInputContainer,
        [data-testid="stChatInput"] {
            border-radius: 10px;
            background-color: #17202B !important;
            border: 1px solid #3D4B60 !important;
            box-shadow: none !important;
        }
        textarea, input {
            color: #F3F6FA !important;
            background-color: #19212C !important;
        }
        textarea::placeholder, input::placeholder {
            color: #A9B8C8 !important;
            opacity: 1 !important;
        }
        .stButton > button {
            background-color: #202A37;
            color: #F3F6FA !important;
            border: 1px solid #3D4B60;
            border-radius: 8px;
            font-weight: 500;
        }
        .stButton > button:hover {
            background-color: #2B3748;
            color: #FFFFFF !important;
            border-color: #5B6F88;
        }
        .stButton > button p,
        .stButton > button span {
            color: #F3F6FA !important;
        }
        .stRadio label,
        .stRadio span {
            color: #DDE7F3 !important;
        }
        .stStatusWidget {
            background-color: #19212C !important;
            border: 1px solid #354255 !important;
            border-radius: 8px;
        }
        .st-expanderHeader, .st-expanderContent {
            background-color: #1B2330 !important;
            color: #F3F6FA !important;
        }
        .stCodeBlock {
            background-color: #111827 !important;
            color: #E5E7EB !important;
        }
        .expert-report {
            font-family: Arial, sans-serif;
            font-size: 1.05em;
            line-height: 1.65em;
            color: #F3F6FA !important;
            background-color: #17202B;
            padding: 22px;
            border-radius: 10px;
            margin-top: 15px;
            border: 1px solid #354255;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
        }
        .expert-report h1, .expert-report h2, .expert-report h3 {
            color: #93C5FD !important;
        }
        .expert-report p, .expert-report li, .expert-report span, .expert-report strong {
            color: #F3F6FA !important;
        }
        .expert-report code {
            color: #BFDBFE !important;
            background-color: #0F172A;
            padding: 2px 5px;
            border-radius: 4px;
        }
        hr {
            border-color: #2B3543 !important;
        }
        </style>
        """
    else:
        css = """
        <style>
        .stApp { background-color: #F8F9FA; color: #202124; }
        .stChatMessage { border-radius: 12px; color: #202124 !important; background-color: #F0F2F5 !important; border: 1px solid #DADCE0; margin-bottom: 10px; }
        .stChatInputContainer { border-radius: 24px; background-color: #FFFFFF !important; border: 1px solid #DADCE0 !important; }
        .stStatusWidget { background-color: #F8F9FA !important; border: 1px solid #E8EAED !important; border-radius: 8px; }
        .st-expanderHeader, .st-expanderContent { background-color: #FFFFFF !important; color: #3C4043 !important; }
        .stCodeBlock { background-color: #F1F3F4 !important; }
        [data-testid="stSidebar"] { background-color: #FFFFFF; border-right: 1px solid #DADCE0; }
        .expert-report { font-family: Arial, sans-serif; font-size: 1.1em; line-height: 1.6em; color: #202124; background-color: #FDFDFD; padding: 20px; border-radius: 12px; margin-top: 15px; }
        .expert-report h1, .expert-report h2, .expert-report h3 { color: #1A73E8; }
        </style>
        """
    st.markdown(css, unsafe_allow_html=True)

apply_theme()
st.title("🏢 Intelligent Enterprise Analyst")
st.subheader("Multi-Agent Logic: Claude + SQLite + LanceDB")

# --- 2. SESSION STATE (Chat History) ---
if "chat_id" not in st.session_state:
    recent_chats = list_recent_chats()
    st.session_state.chat_id = recent_chats[0]["chat_id"] if recent_chats else create_chat()

st.session_state.messages = get_messages(st.session_state.chat_id)

# --- 3. SIDEBAR CONTROLS ---
with st.sidebar:
    st.header("Appearance")
    selected_theme = st.radio(
        "Theme",
        ["Light", "Dark"],
        index=0 if st.session_state.theme_mode == "Light" else 1,
        horizontal=True,
    )
    if selected_theme != st.session_state.theme_mode:
        st.session_state.theme_mode = selected_theme
        log_event("theme_changed", theme=selected_theme)
        st.rerun()

    st.divider()
    st.header("Chats")
    if st.button("New Chat", use_container_width=True):
        st.session_state.chat_id = create_chat()
        log_event("chat_created", chat_id=st.session_state.chat_id)
        st.rerun()

    for chat in list_recent_chats():
        selected = chat["chat_id"] == st.session_state.chat_id
        label = f"{'• ' if selected else ''}{chat['title']}"
        if st.button(label, key=f"chat_{chat['chat_id']}", use_container_width=True):
            st.session_state.chat_id = chat["chat_id"]
            log_event("chat_selected", chat_id=st.session_state.chat_id, title=chat["title"])
            st.rerun()

    st.divider()
    if st.button("Clear All History", use_container_width=True):
        clear_all_history()
        st.session_state.chat_id = create_chat()
        st.session_state.messages = []
        log_event("history_cleared", chat_id=st.session_state.chat_id)
        st.rerun()

# --- 4. DISPLAY CHAT HISTORY ---
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# --- 5. CHAT INPUT & EXECUTION ---
# --- Assistant Response Block in app.py ---
if prompt := st.chat_input("Enter your query..."):
    # (Display user message logic here)

    # Store and display user prompt
    add_message(st.session_state.chat_id, "user", prompt)
    update_chat_title(st.session_state.chat_id, prompt)
    log_event("turn_start", chat_id=st.session_state.chat_id, user_input=prompt)
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        status_container = st.status("🧠 Orchestrating Agents...", expanded=True)
        
        try:
            # 1. Configuration with persistent Chat ID
            # Use a fresh graph thread per turn; chat continuity comes from chat_memory.py.
            config = {
                "configurable": {"thread_id": f"{st.session_state.chat_id}_{uuid.uuid4().hex[:8]}"},
                "recursion_limit": 15
            }

            # 2. Prepare graph input
            # Memory context handles continuity; tool evidence stays scoped to this turn.
            memory_context = retrieve_memory_context(st.session_state.chat_id, prompt)
            log_event(
                "memory_retrieved",
                chat_id=st.session_state.chat_id,
                user_input=prompt,
                memory_context=compact(memory_context),
            )

            inputs = {
                "input": prompt,
                "memory_context": memory_context,
                "results": [],
                "critic_passed": False,
                "critic_retry_count": 0,
                "critic_feedback": "",
            }
            
            # 3. Execute the Graph with Memory
            final_output = app.invoke(inputs, config=config)
            
            # 4. Display the task logs inside the expander
            # We use a set or check to only show NEW results if you prefer, 
            # but usually, displaying the current turn's results is best.
            for res in final_output.get("results", []):
                # Extract agent name using regex
                agent_match = re.search(r"STATION_(.*)_OUTPUT", res)
                agent_name = agent_match.group(1).upper() if agent_match else "AGENT"
                
                status_container.write(f"✅ Task completed by **{agent_name}**.")
                with status_container.expander(f"View {agent_name} Technical Output"):
                    st.code(res, language="text")

            status_container.update(label="✅ Analysis Process Detailed", state="complete", expanded=False)
            
            # 5. Display the final response
            response_content = final_output["final_response"]
            st.markdown(f"<div class='expert-report'>{response_content}</div>", unsafe_allow_html=True)
            
            # Save to persistent chat history and lightweight semantic memory
            add_message(st.session_state.chat_id, "assistant", response_content)
            remember_turn(st.session_state.chat_id, prompt, response_content)
            log_event(
                "turn_complete",
                chat_id=st.session_state.chat_id,
                final_response=compact(response_content, limit=2000),
                critic_feedback=compact(final_output.get("critic_feedback", "")),
                critic_retry_count=final_output.get("critic_retry_count", 0),
            )

        except Exception as e:
            log_event("turn_error", chat_id=st.session_state.chat_id, error=str(e))
            if "Recursion limit" in str(e):
                status_container.update(label="⚠️ Limit Reached", state="error", expanded=False)
                st.warning("I've reached the search limit for this investigation. Please try narrowing your question.")
            else:
                status_container.update(label="❌ Error in Orchestration", state="error")
                st.error(f"Error: {str(e)}")
